"""Phase 1/2A history miner for TheStack via blobless GitHub clones (Q-010).

Draws a deterministic stratified `sample_round=2` subsample from
`data/samples/thestack_sample_1.parquet`, performs blobless clones
(`git clone --filter=blob:none --no-checkout`), runs `git log` at
`max_stars_repo_head_hexsha` (falling back to `HEAD` filtered by
`--snapshot-date`), caches per-(repo, path, head) results for resumable
scaling, and writes `data/metrics/source_code_metrics_round2.csv` plus
`results/history_coverage.csv` updates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sampling_utils import allocate, get_git_commit, write_manifest

DEFAULT_SNAPSHOT_DATE = "2023-03-01"
DEFAULT_CACHE_PATH = Path("data/cache/thestack_history_cache.jsonl")


def parse_snapshot_ts(snapshot_date: str) -> pd.Timestamp:
    ts = pd.Timestamp(snapshot_date)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")
    return ts


def select_stratified_subsample(
    sample_df: pd.DataFrame, n_total: int, seed: int = 43, floor: int = 30
) -> pd.DataFrame:
    """Select deterministic stratified subsample from Round 1 TheStack rows."""
    pop = sample_df["stratum"].value_counts().to_dict()
    eff_floor = min(floor, max(1, n_total // max(1, len(pop))))
    alloc = allocate(pop, min(n_total, len(sample_df)), floor=eff_floor)

    picked = []
    for stratum, target_n in sorted(alloc.items()):
        sub = sample_df[sample_df["stratum"] == stratum].copy()
        sub["_rank"] = [
            hashlib.md5(f"{seed}:{fid}".encode("utf-8")).hexdigest()
            for fid in sub["file_id"].astype(str)
        ]
        sub = sub.sort_values("_rank").head(target_n).drop(columns=["_rank"])
        sub["sample_round"] = 2
        sub["stratum_sample_n"] = int(target_n)
        sub["sample_weight"] = float(pop[stratum] / target_n)
        picked.append(sub)
    return pd.concat(picked, ignore_index=True)


def _cache_key(repo: str, path: str, head: str) -> str:
    return f"{repo}||{path}||{head}"


def load_cache(cache_path: Path) -> dict[str, dict[str, Any]]:
    if not cache_path.exists():
        return {}
    out: dict[str, dict[str, Any]] = {}
    with cache_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            out[rec["key"]] = rec
    return out


def mine_single_repo_files(
    repo: str,
    rows: list[dict[str, Any]],
    snapshot_ts: pd.Timestamp,
    clone_timeout: int = 25,
    log_timeout: int = 20,
) -> list[dict[str, Any]]:
    """Blobless-clone one GitHub repo once and extract log for all sampled files in it."""
    env = {"GIT_TERMINAL_PROMPT": "0", "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    results: list[dict[str, Any]] = []

    try:
        with tempfile.TemporaryDirectory() as tmp:
            clone_res = subprocess.run(
                [
                    "git",
                    "clone",
                    "--filter=blob:none",
                    "--no-checkout",
                    "--quiet",
                    f"https://github.com/{repo}.git",
                    tmp,
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=clone_timeout,
            )
            if clone_res.returncode != 0:
                for r in rows:
                    results.append(
                        {
                            "key": _cache_key(repo, r["path"], r["head"]),
                            "repo": repo,
                            "path": r["path"],
                            "head": r["head"],
                            "churn": None,
                            "last_commit_at": None,
                            "history_status": "clone_failed",
                        }
                    )
                return results

            for r in rows:
                path = r["path"]
                head = r["head"]
                used_ref = head
                log_res = subprocess.run(
                    ["git", "-C", tmp, "log", "--format=%H|%cI", head, "--", path],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=log_timeout,
                )
                if log_res.returncode != 0:
                    used_ref = "HEAD"
                    log_res = subprocess.run(
                        ["git", "-C", tmp, "log", "--format=%H|%cI", "--", path],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=log_timeout,
                    )
                if log_res.returncode != 0:
                    results.append(
                        {
                            "key": _cache_key(repo, path, head),
                            "repo": repo,
                            "path": path,
                            "head": head,
                            "churn": None,
                            "last_commit_at": None,
                            "history_status": "git_log_failed",
                        }
                    )
                    continue

                dates = []
                for line in log_res.stdout.splitlines():
                    if "|" not in line:
                        continue
                    dt = pd.to_datetime(line.rsplit("|", 1)[1], utc=True, errors="coerce")
                    if pd.notna(dt) and dt <= snapshot_ts:
                        dates.append(dt)

                if not dates:
                    results.append(
                        {
                            "key": _cache_key(repo, path, head),
                            "repo": repo,
                            "path": path,
                            "head": head,
                            "churn": None,
                            "last_commit_at": None,
                            "history_status": "no_commits_before_snapshot",
                        }
                    )
                    continue

                latest = max(dates)
                results.append(
                    {
                        "key": _cache_key(repo, path, head),
                        "repo": repo,
                        "path": path,
                        "head": head,
                        "churn": int(len(dates)),
                        "last_commit_at": latest.isoformat(),
                        "history_status": "ok" if used_ref == head else "ok_head_fallback",
                    }
                )
            return results
    except subprocess.TimeoutExpired:
        for r in rows:
            results.append(
                {
                    "key": _cache_key(repo, r["path"], r["head"]),
                    "repo": repo,
                    "path": r["path"],
                    "head": r["head"],
                    "churn": None,
                    "last_commit_at": None,
                    "history_status": "timeout",
                }
            )
        return results
    except Exception:
        for r in rows:
            results.append(
                {
                    "key": _cache_key(repo, r["path"], r["head"]),
                    "repo": repo,
                    "path": r["path"],
                    "head": r["head"],
                    "churn": None,
                    "last_commit_at": None,
                    "history_status": "error",
                }
            )
        return results


def mine_history(
    sample_path: Path,
    out_csv: Path,
    *,
    n_samples: int,
    seed: int,
    snapshot_date: str,
    floor: int,
    workers: int,
    clone_timeout: int,
    log_timeout: int,
    cache_path: Path,
    results_dir: Path,
    is_test: bool,
) -> dict[str, Any]:
    sample_df = pd.read_parquet(sample_path)
    sub_df = select_stratified_subsample(sample_df, n_total=n_samples, seed=seed, floor=floor)
    snapshot_ts = parse_snapshot_ts(snapshot_date)

    cache = load_cache(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    # Group uncached rows by repo so each repo is cloned at most once
    by_repo: dict[str, list[dict[str, Any]]] = {}
    for _, row in sub_df.iterrows():
        repo = str(row["max_stars_repo_name"])
        path = str(row["max_stars_repo_path"])
        head = str(row["max_stars_repo_head_hexsha"])
        k = _cache_key(repo, path, head)
        if k not in cache:
            by_repo.setdefault(repo, []).append({"path": path, "head": head})

    print(
        f"[TheStack History] Target rows={len(sub_df)}, cached={len(sub_df) - sum(len(v) for v in by_repo.values())}, "
        f"repos to clone={len(by_repo)} (workers={workers})",
        flush=True,
    )

    if by_repo:
        t0 = time.time()
        done_repos = 0
        with cache_path.open("a", encoding="utf-8") as cf, ThreadPoolExecutor(
            max_workers=workers
        ) as pool:
            futs = {
                pool.submit(
                    mine_single_repo_files,
                    repo,
                    rows,
                    snapshot_ts,
                    clone_timeout,
                    log_timeout,
                ): repo
                for repo, rows in by_repo.items()
            }
            for fut in as_completed(futs):
                recs = fut.result()
                done_repos += 1
                for rec in recs:
                    cache[rec["key"]] = rec
                    cf.write(json.dumps(rec) + "\n")
                if done_repos % 25 == 0 or done_repos == len(by_repo):
                    cf.flush()
                    ok_so_far = sum(1 for r in cache.values() if r["churn"] is not None)
                    print(
                        f"[TheStack History] {done_repos}/{len(by_repo)} repos cloned "
                        f"({round(time.time() - t0, 1)}s, cache ok={ok_so_far}/{len(cache)})",
                        flush=True,
                    )

    churn_vals = []
    age_vals = []
    neg_flags = []
    statuses = []
    for _, row in sub_df.iterrows():
        rec = cache.get(
            _cache_key(
                str(row["max_stars_repo_name"]),
                str(row["max_stars_repo_path"]),
                str(row["max_stars_repo_head_hexsha"]),
            )
        )
        if not rec or rec["churn"] is None or rec["last_commit_at"] is None:
            churn_vals.append(math.nan)
            age_vals.append(math.nan)
            neg_flags.append(False)
            statuses.append(rec["history_status"] if rec else "missing")
        else:
            dt = pd.to_datetime(rec["last_commit_at"], utc=True)
            age = math.floor((snapshot_ts - dt).total_seconds() / 86400.0)
            churn_vals.append(float(rec["churn"]))
            age_vals.append(float(age))
            neg_flags.append(bool(age < 0))
            statuses.append(rec["history_status"])

    out_df = pd.DataFrame(
        {
            "file_id": sub_df["file_id"].astype(str),
            "corpus": "source_code",
            "stratum": sub_df["stratum"].astype(str),
            "sample_round": 2,
            "sample_weight": sub_df["sample_weight"].astype(float),
            "churn": churn_vals,
            "age_days": age_vals,
            "age_negative": neg_flags,
            "history_source": "github_blobless_clone",
            "history_status": statuses,
            "snapshot_date": snapshot_date,
        }
    )

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_csv, index=False)

    # Update results/history_coverage.csv (preserving skills rows if present)
    cov_path = results_dir / "history_coverage.csv"
    tmp = pd.DataFrame(
        {
            "stratum": out_df["stratum"],
            "ok": out_df["churn"].notna() & out_df["age_days"].notna(),
            "age_negative": out_df["age_negative"].astype(bool),
        }
    )
    cov_new = tmp.groupby("stratum", as_index=False).agg(
        n=("ok", "count"),
        n_ok=("ok", "sum"),
        n_negative_age=("age_negative", "sum"),
    )
    cov_new["corpus_round"] = "source_code_round2" if not is_test else "source_code_test"
    cov_new["ok_share"] = cov_new["n_ok"] / cov_new["n"]

    if not is_test:
        if cov_path.exists():
            old = pd.read_csv(cov_path)
            old = old[old["corpus_round"] != "source_code_round2"]
            cov_all = pd.concat([old, cov_new], ignore_index=True)
        else:
            cov_all = cov_new
        cov_all.to_csv(cov_path, index=False)

    status_counts = out_df["history_status"].value_counts().to_dict()
    ok_n = int(out_df["churn"].notna().sum())
    summary = {
        "corpus": "source_code",
        "sample_round": 2,
        "seed": seed,
        "snapshot_date": snapshot_date,
        "n_requested": int(len(sub_df)),
        "n_ok": ok_n,
        "ok_share": float(ok_n / max(1, len(sub_df))),
        "status_counts": status_counts,
        "output_csv": str(out_csv),
        "script_git_commit": get_git_commit(),
    }
    if not is_test:
        write_manifest(out_csv.with_name("source_code_history_round2_manifest.json"), summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Mine TheStack Churn & Age via blobless git clones.")
    parser.add_argument("--sample-path", type=Path, default=Path("data/samples/thestack_sample_1.parquet"))
    parser.add_argument("--out-csv", type=Path, default=None)
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--cache-path", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--samples", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--snapshot-date", default=DEFAULT_SNAPSHOT_DATE)
    parser.add_argument("--floor", type=int, default=30)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--clone-timeout", type=int, default=25)
    parser.add_argument("--log-timeout", type=int, default=20)
    parser.add_argument("--test", action="store_true", help="Run 50-row test run first.")
    args = parser.parse_args()

    n_samples = 50 if args.test and args.samples == 1000 else args.samples
    out_csv = args.out_csv or (
        Path("data/test/metrics/source_code_metrics_round2_test.csv")
        if args.test
        else Path("data/metrics/source_code_metrics_round2.csv")
    )
    summary = mine_history(
        sample_path=args.sample_path,
        out_csv=out_csv,
        n_samples=n_samples,
        seed=args.seed,
        snapshot_date=args.snapshot_date,
        floor=args.floor,
        workers=args.workers,
        clone_timeout=args.clone_timeout,
        log_timeout=args.log_timeout,
        cache_path=args.cache_path,
        results_dir=args.results_dir,
        is_test=args.test,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
