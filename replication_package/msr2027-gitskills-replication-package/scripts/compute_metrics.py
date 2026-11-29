"""Phase 2A metric computation pipeline for GitSkills and TheStack.

Reads Phase 1 stratified samples (`data/samples/<corpus>_sample_<round>.parquet`),
computes all available metrics per Decisions D-003 through D-008:
- GitSkills (`skills`): Size (tokens via tiktoken cl100k_base), Churn, Age,
  Clone Coverage (all-pairs MinHash + exact Jaccard + exact_copies),
  Readability (expanded lexicon density).
- TheStack (`source_code`): Size (sloc_nonblank), Clone Coverage (all-pairs
  MinHash + exact Jaccard), Readability (Tier A/B SonarSource Cognitive
  Complexity). Churn/Age are mined separately via blobless GitHub clones in
  `scripts/mine_thestack_history.py` (`data/metrics/source_code_metrics_round2.csv`).

Writes Phase 2 data contract outputs:
- `data/metrics/skills_metrics.csv`
- `data/metrics/source_code_metrics.csv`
- `data/metrics/metrics_manifest.json`
- `results/history_coverage.csv`
- `results/clone_coverage_sensitivity.csv`
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cognitive_complexity import compute_cognitive_complexity
from lexicons import LEXICONS, LEXICON_VERSION
from metrics_core import (
    build_matcher,
    compute_clone_coverage,
    compute_gitskills_history,
    count_nonblank_lines,
    count_tokens_batch,
    get_encoder,
    skill_readability,
)
from sampling_utils import get_git_commit, write_manifest


def compute_skills_metrics(
    sample_df: pd.DataFrame,
    *,
    snapshot_date: str,
    tokenizer_name: str,
    lexicon_version: str,
    k: int,
    tau: float,
    num_perm: int,
    seed: int,
    min_tokens: int,
    round2_df: pd.DataFrame | None = None,
    skip_clone_coverage: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    enc = get_encoder(tokenizer_name)
    texts = [None if pd.isna(x) else str(x) for x in sample_df["content"].tolist()]
    tokens = count_tokens_batch(enc, texts)

    out = pd.DataFrame(
        {
            "file_id": sample_df["file_id"].astype(str),
            "corpus": "skills",
            "stratum": sample_df["stratum"].astype(str),
            "sample_round": sample_df["sample_round"].astype(int),
            "sample_weight": sample_df["sample_weight"].astype(float),
            "size": pd.Series(tokens, dtype="float64"),
            "size_unit": "tokens",
            "loc": np.nan,  # Per D-007: do not compute LOC for skills
            "tokens": pd.Series(tokens, dtype="float64"),
            "tokenizer": tokenizer_name,
            "size_zero": pd.Series(tokens, dtype="float64").fillna(-1) == 0,
        }
    )

    # Readability
    pat, cat_of = build_matcher(LEXICONS[lexicon_version])
    read_rows = [skill_readability(t, tok, pat, cat_of) for t, tok in zip(texts, tokens)]
    out["readability"] = [r[0] for r in read_rows]
    out["readability_unit"] = "conditional_constraint_per_token"
    out["readability_method"] = f"lexicon_{lexicon_version}"
    out["readability_status"] = [
        "ok" if np.isfinite(r[0]) else "zero_or_null_tokens" for r in read_rows
    ]
    out["n_conditional"] = [r[1] for r in read_rows]
    out["n_constraint"] = [r[2] for r in read_rows]
    out["cognitive_complexity"] = np.nan
    out["cc_per_loc"] = np.nan
    out["lexicon_version"] = lexicon_version

    # History (Churn & Age)
    hist_r1 = compute_gitskills_history(sample_df, snapshot_date)
    for col in hist_r1.columns:
        out[col] = hist_r1[col].values

    cov_frames = []
    for label, df_h, h_df in [
        ("skills_round1", sample_df, hist_r1),
        *(
            [("skills_round2", round2_df, compute_gitskills_history(round2_df, snapshot_date))]
            if round2_df is not None and not round2_df.empty
            else []
        ),
    ]:
        tmp = pd.DataFrame(
            {
                "stratum": df_h["stratum"].astype(str),
                "ok": h_df["churn"].notna() & h_df["age_days"].notna(),
                "age_negative": h_df["age_negative"].astype(bool),
            }
        )
        grp = tmp.groupby("stratum", as_index=False).agg(
            n=("ok", "count"),
            n_ok=("ok", "sum"),
            n_negative_age=("age_negative", "sum"),
        )
        grp["corpus_round"] = label
        grp["ok_share"] = grp["n_ok"] / grp["n"]
        cov_frames.append(grp)
    coverage_df = pd.concat(cov_frames, ignore_index=True)

    # Clone Coverage (within Sample 1) + sensitivity table
    sens_rows: list[dict[str, Any]] = []
    if skip_clone_coverage:
        out["max_jaccard"] = np.nan
        out["nearest_id"] = ""
        out["n_near_dups"] = 0
        out["is_near_dup"] = False
        out["clone_group_id"] = -1
    else:
        print(f"[GitSkills] Computing Clone Coverage (N={len(texts)}, min_tokens={min_tokens})...", flush=True)
        cc_main, sens_0 = compute_clone_coverage(
            out["file_id"].tolist(),
            texts,
            "skills",
            k=k,
            tau=tau,
            num_perm=num_perm,
            seed=seed,
            min_tokens=min_tokens,
            tau_sweep=(0.70, 0.80, 0.90),
        )
        out["max_jaccard"] = cc_main["max_jaccard"].values
        out["nearest_id"] = cc_main["nearest_id"].values
        out["n_near_dups"] = cc_main["n_near_dups"].values
        out["is_near_dup"] = cc_main["is_near_dup"].values
        out["clone_group_id"] = cc_main["clone_group_id"].values
        sens_rows.extend(sens_0)

        other_mt = 50 if min_tokens == 0 else 0
        print(f"[GitSkills] Computing Clone Coverage sensitivity (min_tokens={other_mt})...", flush=True)
        _, sens_other = compute_clone_coverage(
            out["file_id"].tolist(),
            texts,
            "skills",
            k=k,
            tau=tau,
            num_perm=num_perm,
            seed=seed,
            min_tokens=other_mt,
            tau_sweep=(0.70, 0.80, 0.90),
        )
        sens_rows.extend(sens_other)

    out["exact_copies"] = (
        sample_df["exact_copies"].values if "exact_copies" in sample_df.columns else np.nan
    )
    out["k"] = k
    out["tau"] = tau
    out["num_perm"] = num_perm

    return out, coverage_df, sens_rows


def compute_source_code_metrics(
    sample_df: pd.DataFrame,
    *,
    snapshot_date: str,
    k: int,
    tau: float,
    num_perm: int,
    seed: int,
    min_tokens: int,
    skip_clone_coverage: bool = False,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    texts = [None if pd.isna(x) else str(x) for x in sample_df["content"].tolist()]
    slocs = [count_nonblank_lines(t) for t in texts]

    out = pd.DataFrame(
        {
            "file_id": sample_df["file_id"].astype(str),
            "corpus": "source_code",
            "stratum": sample_df["stratum"].astype(str),
            "sample_round": sample_df["sample_round"].astype(int),
            "sample_weight": sample_df["sample_weight"].astype(float),
            "size": pd.Series(slocs, dtype="float64"),
            "size_unit": "sloc_nonblank",
            "loc": pd.Series(slocs, dtype="float64"),
            "tokens": np.nan,  # Per D-007: do not compute tokens for source code
            "tokenizer": "none",
            "size_zero": pd.Series(slocs, dtype="float64").fillna(-1) == 0,
        }
    )

    # Readability: Tier A/B cognitive complexity only (D-004), dispatching .tsx to TSX grammar
    langs = sample_df["lang"].tolist() if "lang" in sample_df.columns else sample_df["stratum"].tolist()
    exts = sample_df["ext"].tolist() if "ext" in sample_df.columns else [None] * len(langs)
    effective_langs = [
        "tsx" if (ext is not None and str(ext).strip().lower().lstrip(".") == "tsx") else lg
        for lg, ext in zip(langs, exts)
    ]
    cc_results = [compute_cognitive_complexity(t, lg) for t, lg in zip(texts, effective_langs)]
    cc_scores = np.array([r.score for r in cc_results], dtype=float)
    out["readability"] = cc_scores
    out["readability_unit"] = "cognitive_complexity"
    out["readability_method"] = [r.method for r in cc_results]
    out["readability_status"] = [r.status for r in cc_results]
    out["n_conditional"] = np.nan
    out["n_constraint"] = np.nan
    out["cognitive_complexity"] = cc_scores
    out["cc_per_loc"] = np.where(
        np.isfinite(cc_scores) & (out["loc"] > 0),
        cc_scores / out["loc"],
        np.nan,
    )
    out["lexicon_version"] = "none"

    # Churn & Age for TheStack are mined via blobless GitHub clones in scripts/mine_thestack_history.py (D-010)
    out["churn"] = np.nan
    out["age_days"] = np.nan
    out["age_negative"] = False
    out["history_source"] = "github_blobless_clone"
    out["history_status"] = "mined_in_round2_script"
    out["snapshot_date"] = snapshot_date

    sens_rows: list[dict[str, Any]] = []
    if skip_clone_coverage:
        out["max_jaccard"] = np.nan
        out["nearest_id"] = ""
        out["n_near_dups"] = 0
        out["is_near_dup"] = False
        out["clone_group_id"] = -1
    else:
        cc_main, sens_0 = compute_clone_coverage(
            out["file_id"].tolist(),
            texts,
            "source_code",
            k=k,
            tau=tau,
            num_perm=num_perm,
            seed=seed,
            min_tokens=min_tokens,
            tau_sweep=(0.70, 0.80, 0.90),
        )
        out["max_jaccard"] = cc_main["max_jaccard"].values
        out["nearest_id"] = cc_main["nearest_id"].values
        out["n_near_dups"] = cc_main["n_near_dups"].values
        out["is_near_dup"] = cc_main["is_near_dup"].values
        out["clone_group_id"] = cc_main["clone_group_id"].values
        sens_rows.extend(sens_0)

        other_mt = 50 if min_tokens == 0 else 0
        _, sens_other = compute_clone_coverage(
            out["file_id"].tolist(),
            texts,
            "source_code",
            k=k,
            tau=tau,
            num_perm=num_perm,
            seed=seed,
            min_tokens=other_mt,
            tau_sweep=(0.70, 0.80, 0.90),
        )
        sens_rows.extend(sens_other)

    out["exact_copies"] = np.nan
    out["k"] = k
    out["tau"] = tau
    out["num_perm"] = num_perm

    return out, sens_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute Phase 2A metrics from sampled datasets.")
    parser.add_argument("--samples-dir", type=Path, default=Path("data/samples"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/metrics"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--corpus", choices=["skills", "source_code", "all"], default="all")
    parser.add_argument("--tokenizer", default="cl100k_base")
    parser.add_argument("--lexicon-version", default=LEXICON_VERSION)
    parser.add_argument("--skills-snapshot-date", default="2026-07-24")
    parser.add_argument("--code-snapshot-date", default="2023-03-01")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--tau", type=float, default=0.80)
    parser.add_argument("--num-perm", type=int, default=256)
    parser.add_argument("--min-tokens", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--only-round3", action="store_true", help="Compute only TheStack Round 3 Tier A/B readability.")
    parser.add_argument("--test", action="store_true", help="Run on data/test/*_test_sample_1.parquet.")
    args = parser.parse_args()

    load_dotenv(".env")
    out_dir = Path("data/test/metrics") if args.test else args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    args.results_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {
        "tokenizer": args.tokenizer,
        "lexicon_version": args.lexicon_version,
        "clone_k": args.k,
        "clone_tau": args.tau,
        "clone_num_perm": args.num_perm,
        "clone_min_tokens": args.min_tokens,
        "clone_seed": args.seed,
        "skills_snapshot_date": args.skills_snapshot_date,
        "code_snapshot_date": args.code_snapshot_date,
        "script_git_commit": get_git_commit(),
        "corpora": {},
    }
    sens_all: list[dict[str, Any]] = []

    if args.corpus in ("skills", "all"):
        p1 = (
            Path("data/test/gitskills_test_sample_1.parquet")
            if args.test
            else args.samples_dir / "gitskills_sample_1.parquet"
        )
        p2 = (
            Path("data/test/gitskills_test_sample_2.parquet")
            if args.test
            else args.samples_dir / "gitskills_sample_2.parquet"
        )
        if p1.exists():
            df1 = pd.read_parquet(p1)
            df2 = pd.read_parquet(p2) if p2.exists() else None
            skills_out, cov_df, sens_s = compute_skills_metrics(
                df1,
                snapshot_date=args.skills_snapshot_date,
                tokenizer_name=args.tokenizer,
                lexicon_version=args.lexicon_version,
                k=args.k,
                tau=args.tau,
                num_perm=args.num_perm,
                seed=args.seed,
                min_tokens=args.min_tokens,
                round2_df=df2,
            )
            skills_out.to_csv(out_dir / "skills_metrics.csv", index=False)
            cov_path = args.results_dir / "history_coverage.csv"
            if cov_path.exists():
                old_cov = pd.read_csv(cov_path)
                old_cov = old_cov[~old_cov["corpus_round"].isin(cov_df["corpus_round"].unique())]
                cov_df = pd.concat([cov_df, old_cov], ignore_index=True)
            cov_df.to_csv(cov_path, index=False)
            if df2 is not None and not df2.empty:
                skills_r2, _, _ = compute_skills_metrics(
                    df2,
                    snapshot_date=args.skills_snapshot_date,
                    tokenizer_name=args.tokenizer,
                    lexicon_version=args.lexicon_version,
                    k=args.k,
                    tau=args.tau,
                    num_perm=args.num_perm,
                    seed=args.seed,
                    min_tokens=args.min_tokens,
                    skip_clone_coverage=True,
                )
                skills_r2.to_csv(out_dir / "skills_metrics_round2.csv", index=False)
            sens_all.extend(sens_s)
            manifest["corpora"]["skills"] = {
                "rows_round1": int(len(skills_out)),
                "rows_round2": int(len(df2)) if df2 is not None else 0,
            }
            print(f"[GitSkills] Wrote {len(skills_out)} rows to {out_dir / 'skills_metrics.csv'}")
        else:
            print(f"[GitSkills] Sample not found at {p1}; skipping.")

    if args.corpus in ("source_code", "all"):
        p1 = (
            Path("data/test/thestack_test_sample_1.parquet")
            if args.test
            else args.samples_dir / "thestack_sample_1.parquet"
        )
        p3 = (
            Path("data/test/thestack_test_sample_3.parquet")
            if args.test
            else args.samples_dir / "thestack_sample_3.parquet"
        )
        if not args.only_round3:
            if p1.exists():
                df_c = pd.read_parquet(p1)
                code_out, sens_c = compute_source_code_metrics(
                    df_c,
                    snapshot_date=args.code_snapshot_date,
                    k=args.k,
                    tau=args.tau,
                    num_perm=args.num_perm,
                    seed=args.seed,
                    min_tokens=args.min_tokens,
                )
                code_out.to_csv(out_dir / "source_code_metrics.csv", index=False)
                sens_all.extend(sens_c)
                manifest["corpora"]["source_code"] = {"rows_round1": int(len(code_out))}
                print(f"[TheStack] Wrote {len(code_out)} rows to {out_dir / 'source_code_metrics.csv'}")
            else:
                print(f"[TheStack] Sample not found at {p1}; skipping.")

        if p3.exists():
            df_c3 = pd.read_parquet(p3)
            code_r3, _ = compute_source_code_metrics(
                df_c3,
                snapshot_date=args.code_snapshot_date,
                k=args.k,
                tau=args.tau,
                num_perm=args.num_perm,
                seed=args.seed,
                min_tokens=args.min_tokens,
                skip_clone_coverage=True,
            )
            code_r3.to_csv(out_dir / "source_code_metrics_round3.csv", index=False)
            manifest["corpora"].setdefault("source_code", {})["rows_round3_readability"] = int(len(code_r3))
            print(f"[TheStack] Wrote {len(code_r3)} Tier A/B rows to {out_dir / 'source_code_metrics_round3.csv'}")

    sens_path = args.results_dir / "clone_coverage_sensitivity.csv"
    if sens_all:
        new_sens = pd.DataFrame(sens_all)
        if args.corpus != "all" and sens_path.exists():
            old_sens = pd.read_csv(sens_path)
            old_sens = old_sens[~old_sens["corpus"].isin(new_sens["corpus"].unique())]
            new_sens = pd.concat([old_sens, new_sens], ignore_index=True)
        new_sens.to_csv(sens_path, index=False)
    write_manifest(out_dir / "metrics_manifest.json", manifest)


if __name__ == "__main__":
    main()
