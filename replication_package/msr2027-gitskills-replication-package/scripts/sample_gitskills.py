"""Phase 1 stratified sampler for GitSkills (mvaccargiu/gitskills).

Implements a two-pass remote sampler over Hugging Face Parquet shards:
- Pass A (DuckDB): projects only metadata/strata keys (no `content`), counts
  stratum populations, computes proportional allocations with a floor, selects
  deterministic seeded keys (`md5(seed || ':' || file_sha)`), computes
  corpus-wide `exact_copies` counts per `file_sha`, and joins repo metadata.
- Pass B (PyArrow over `hf://`): reads only the shards and columns needed for
  the selected `file_sha` keys using `pyarrow.compute.is_in` filtering.
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import duckdb
import fsspec
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from dotenv import load_dotenv
from huggingface_hub import HfApi

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sampling_utils import allocate, get_git_commit, write_manifest

REPO_ID = "mvaccargiu/gitskills"
DEFAULT_REVISION = "ebab17454a7c236f8f26b183567f1a126f42e3f8"
DEFAULT_SNAPSHOT_DATE = "2026-07-24"


def _hf_repo_prefix(revision: str | None) -> str:
    if revision:
        return f"hf://datasets/{REPO_ID}@{revision}"
    return f"hf://datasets/{REPO_ID}"

PASS_B_COLUMNS = [
    "file_sha",
    "repo_full_name",
    "path",
    "filename",
    "location_class",
    "discovered_at",
    "content",
    "content_fetched",
    "frontmatter_valid",
    "name",
    "description",
    "body_chars",
    "history_fetched",
    "dedup_primary",
    "first_commit_at",
    "last_commit_at",
    "commit_count",
    "sibling_count",
    "sibling_bytes",
    "has_scripts",
    "has_references",
]


def _stratum_expr(sample_round: int) -> str:
    if sample_round == 1:
        return (
            "coalesce(location_class, 'unknown') || '__' || "
            "CASE WHEN history_fetched = 1 AND commit_count IS NOT NULL "
            "AND last_commit_at IS NOT NULL THEN 'has_history' ELSE 'no_history' END"
        )
    return "coalesce(location_class, 'unknown')"


def _candidate_filter(sample_round: int) -> str:
    base = "dedup_primary = 1 AND content_fetched = 1 AND file_sha IS NOT NULL"
    if sample_round == 2:
        return (
            base
            + " AND history_fetched = 1 AND commit_count IS NOT NULL AND last_commit_at IS NOT NULL"
        )
    return base


def _fetch_shard_rows(shard_uri: str, wanted_shas: list[str]) -> pd.DataFrame:
    hf_path = shard_uri.removeprefix("hf://")
    fs = fsspec.filesystem("hf")
    wanted_arr = pa.array(wanted_shas)
    matched_frames: list[pd.DataFrame] = []
    with fs.open(hf_path, "rb") as f:
        pf = pq.ParquetFile(f)
        for batch in pf.iter_batches(batch_size=32768, columns=PASS_B_COLUMNS):
            mask = pc.and_(
                pc.equal(batch["dedup_primary"], 1),
                pc.is_in(batch["file_sha"], value_set=wanted_arr),
            )
            sub = batch.filter(mask)
            if sub.num_rows > 0:
                matched_frames.append(sub.to_pandas())
    gc.collect()
    return pd.concat(matched_frames, ignore_index=True) if matched_frames else pd.DataFrame()


def sample_gitskills(
    *,
    n_samples: int,
    seed: int,
    snapshot_date: str,
    sample_round: int,
    floor: int,
    out_dir: Path,
    test_dir: Path,
    out_format: str,
    is_test: bool,
    workers: int = 2,
    revision: str | None = DEFAULT_REVISION,
) -> dict[str, Any]:
    api = HfApi()
    revision_sha = api.dataset_info(REPO_ID, revision=revision).sha
    repo_prefix = _hf_repo_prefix(revision_sha)
    artifacts_glob = f"{repo_prefix}/data/artifacts/*.parquet"
    repos_glob = f"{repo_prefix}/data/repos/*.parquet"
    con = duckdb.connect()

    stratum_sql = _stratum_expr(sample_round)
    where_sql = _candidate_filter(sample_round)

    # Pass A.1: stratum population counts (no content column read)
    print(f"[GitSkills] Pass A.1: counting stratum populations (rev={revision_sha[:12]})...", flush=True)
    pop_df = con.execute(
        f"""
        SELECT {stratum_sql} AS stratum, count(*)::BIGINT AS n
        FROM '{artifacts_glob}'
        WHERE {where_sql}
        GROUP BY 1
        ORDER BY 1
        """
    ).df()
    pop = {str(r["stratum"]): int(r["n"]) for _, r in pop_df.iterrows()}
    print(f"[GitSkills] Pass A.1 done: {sum(pop.values())} candidates across {len(pop)} strata", flush=True)

    eff_floor = min(floor, max(1, n_samples // max(1, len(pop)))) if is_test else floor
    alloc = allocate(pop, n_samples, floor=eff_floor)

    alloc_df = pd.DataFrame(
        [
            {
                "stratum": s,
                "stratum_population": pop[s],
                "stratum_sample_n": alloc[s],
                "sample_weight": pop[s] / alloc[s],
            }
            for s in sorted(alloc)
        ]
    )
    con.register("alloc_tbl", alloc_df)

    # Pass A.2: deterministic seeded selection + shard path (no content column read)
    print("[GitSkills] Pass A.2: selecting deterministic row keys...", flush=True)
    selected_keys_df = con.execute(
        f"""
        WITH candidates AS (
            SELECT
                file_sha,
                repo_full_name,
                path,
                __shard_path,
                {stratum_sql} AS stratum,
                md5(concat('{seed}:', file_sha)) AS sort_key
            FROM read_parquet('{artifacts_glob}', filename='__shard_path')
            WHERE {where_sql}
        ),
        ranked AS (
            SELECT
                c.*,
                a.stratum_population,
                a.stratum_sample_n,
                a.sample_weight,
                row_number() OVER (PARTITION BY c.stratum ORDER BY c.sort_key) AS rn
            FROM candidates c
            JOIN alloc_tbl a USING (stratum)
        )
        SELECT
            file_sha,
            repo_full_name,
            path,
            __shard_path,
            stratum,
            stratum_population,
            stratum_sample_n,
            sample_weight
        FROM ranked
        WHERE rn <= stratum_sample_n
        """
    ).df()
    print(f"[GitSkills] Pass A.2 done: {len(selected_keys_df)} keys across {selected_keys_df['__shard_path'].nunique()} shards", flush=True)

    con.register("selected_keys", selected_keys_df[["file_sha", "repo_full_name", "path"]])

    # Pass A.3: exact copy counts across ALL occurrences + repo metadata (no content read)
    print("[GitSkills] Pass A.3: querying exact_copies and repo metadata...", flush=True)
    meta_df = con.execute(
        f"""
        WITH exact_counts AS (
            SELECT a.file_sha, count(*)::BIGINT AS exact_copies
            FROM '{artifacts_glob}' a
            SEMI JOIN selected_keys s ON a.file_sha = s.file_sha
            GROUP BY a.file_sha
        ),
        repo_meta AS (
            SELECT
                full_name,
                stars AS repo_stars,
                forks AS repo_forks,
                is_fork AS repo_is_fork,
                language AS repo_language,
                license AS repo_license
            FROM '{repos_glob}'
        )
        SELECT
            s.file_sha,
            s.repo_full_name,
            s.path,
            coalesce(ec.exact_copies, 1) AS exact_copies,
            rm.repo_stars,
            rm.repo_forks,
            rm.repo_is_fork,
            rm.repo_language,
            rm.repo_license
        FROM selected_keys s
        LEFT JOIN exact_counts ec ON s.file_sha = ec.file_sha
        LEFT JOIN repo_meta rm ON s.repo_full_name = rm.full_name
        """
    ).df()
    print(f"[GitSkills] Pass A.3 done: {len(meta_df)} metadata rows", flush=True)

    # Pass B: fetch content + columns only for the selected rows per shard
    shard_groups = (
        selected_keys_df.groupby("__shard_path")["file_sha"]
        .apply(list)
        .to_dict()
    )
    print(f"[GitSkills] Pass B: reading {len(shard_groups)} shards with {workers} workers...", flush=True)
    shard_frames: list[pd.DataFrame] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(_fetch_shard_rows, shard_uri, shas): shard_uri
            for shard_uri, shas in shard_groups.items()
        }
        done_cnt = 0
        for fut in as_completed(futs):
            part_df = fut.result()
            done_cnt += 1
            print(f"[GitSkills] Pass B shard {done_cnt}/{len(shard_groups)} fetched ({len(part_df)} matched)", flush=True)
            if not part_df.empty:
                shard_frames.append(part_df)

    fetched_df = pd.concat(shard_frames, ignore_index=True) if shard_frames else pd.DataFrame()
    sample_df = (
        selected_keys_df.drop(columns=["__shard_path"])
        .merge(meta_df, on=["file_sha", "repo_full_name", "path"], how="left")
        .merge(fetched_df, on=["file_sha", "repo_full_name", "path"], how="left")
    )
    sample_df.insert(0, "file_id", sample_df["file_sha"])
    sample_df.insert(1, "corpus", "skills")
    sample_df.insert(6, "sample_round", int(sample_round))
    sample_df = sample_df.sort_values(["stratum", "file_id"]).reset_index(drop=True)

    # Coverage and null diagnostics
    sample_df["has_usable_history"] = (
        sample_df["commit_count"].notna() & sample_df["last_commit_at"].notna()
    )
    history_coverage = (
        sample_df.groupby("stratum", as_index=False)
        .agg(
            n=("file_id", "count"),
            n_with_history=("has_usable_history", "sum"),
            non_null_content=("content", lambda s: int(s.notna().sum())),
        )
    )
    history_coverage["history_share"] = (
        history_coverage["n_with_history"] / history_coverage["n"]
    )
    sample_df = sample_df.drop(columns=["has_usable_history"])

    null_rates = {
        col: float(sample_df[col].isna().mean())
        for col in [
            "file_id",
            "content",
            "location_class",
            "commit_count",
            "last_commit_at",
            "first_commit_at",
            "repo_language",
        ]
    }

    if is_test:
        test_dir.mkdir(parents=True, exist_ok=True)
        out_file = test_dir / f"gitskills_test_sample_{sample_round}.{out_format}"
        if out_format == "parquet":
            sample_df.to_parquet(out_file, index=False)
        else:
            sample_df.to_csv(out_file, index=False)

        summary = {
            "corpus": "skills",
            "repo_id": REPO_ID,
            "revision_sha": revision_sha,
            "sample_round": sample_round,
            "seed": seed,
            "snapshot_date": snapshot_date,
            "n_requested": n_samples,
            "n_returned": int(len(sample_df)),
            "shards_read": len(shard_groups),
            "population_by_stratum": pop,
            "allocation_by_stratum": alloc,
            "null_rates": null_rates,
            "history_coverage_by_stratum": history_coverage.to_dict(orient="records"),
            "commit_count_dtype": str(sample_df["commit_count"].dtype),
            "last_commit_at_dtype": str(sample_df["last_commit_at"].dtype),
            "output_file": str(out_file),
        }
        write_manifest(test_dir / "gitskills_test_summary.json", summary)
        return summary

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"gitskills_sample_{sample_round}.{out_format}"
    if out_format == "parquet":
        sample_df.to_parquet(out_file, index=False)
    else:
        sample_df.to_csv(out_file, index=False)

    manifest = {
        "corpus": "skills",
        "dataset_id": REPO_ID,
        "revision_sha": revision_sha,
        "release": "GitSkills July 2026 (Parquet)",
        "sample_round": sample_round,
        "seed": seed,
        "snapshot_date": snapshot_date,
        "filters": where_sql,
        "stratum_definition": stratum_sql,
        "floor": eff_floor,
        "population_total": sum(pop.values()),
        "population_by_stratum": pop,
        "allocation_by_stratum": alloc,
        "row_count": int(len(sample_df)),
        "shards_read_count": len(shard_groups),
        "null_rates": null_rates,
        "history_coverage_by_stratum": history_coverage.to_dict(orient="records"),
        "overall_history_share": float(
            history_coverage["n_with_history"].sum() / max(1, len(sample_df))
        ),
        "output_file": str(out_file),
        "script_git_commit": get_git_commit(),
    }
    write_manifest(out_dir / f"gitskills_sample_{sample_round}_manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Stratified remote sampler for GitSkills.")
    parser.add_argument("--samples", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--snapshot-date", default=DEFAULT_SNAPSHOT_DATE)
    parser.add_argument("--sample-round", type=int, choices=[1, 2], default=1)
    parser.add_argument("--floor", type=int, default=30)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--revision",
        default=DEFAULT_REVISION,
        help="Hugging Face dataset revision/commit SHA (default: pinned study snapshot).",
    )
    parser.add_argument("--test", action="store_true", help="Run ~100-row validation sample.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/samples"))
    parser.add_argument("--test-dir", type=Path, default=Path("data/test"))
    parser.add_argument("--format", choices=["parquet", "csv"], default="parquet")
    args = parser.parse_args()

    load_dotenv(".env")
    n_samples = 100 if args.test and args.samples == 5000 else args.samples
    res = sample_gitskills(
        n_samples=n_samples,
        seed=args.seed,
        snapshot_date=args.snapshot_date,
        sample_round=args.sample_round,
        floor=args.floor,
        out_dir=args.out_dir,
        test_dir=args.test_dir,
        out_format=args.format,
        is_test=args.test,
        workers=args.workers,
        revision=args.revision,
    )
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
