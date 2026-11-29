"""Phase 1 stratified sampler for TheStack (bigcode/the-stack, non-dedup).

Stratifies by language (`lang`: top-K languages by shard count + `other`) using
seeded shard and row-group selection via PyArrow over authenticated `hf://` Parquet
URIs, verifying Git blob SHA-1 against `hexsha`.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import fsspec
import pandas as pd
import pyarrow.parquet as pq
from dotenv import load_dotenv
from huggingface_hub import HfApi

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sampling_utils import (
    allocate,
    compute_git_blob_sha1,
    get_git_commit,
    write_manifest,
)

REPO_ID = "bigcode/the-stack"
DEFAULT_REVISION = "153f6301d232928d7f90d09b37fceb4fadc2c950"
DEFAULT_SNAPSHOT_DATE = "2023-03-01"
SHARD_CACHE_PATH = Path("data/cache/thestack_shards.json")
TIER_AB_LANGUAGES = ("c", "c++", "go", "java", "javascript", "python", "typescript")


def _hf_dataset_path(rel_path: str, revision: str | None) -> str:
    if revision:
        return f"datasets/{REPO_ID}@{revision}/{rel_path}"
    return f"datasets/{REPO_ID}/{rel_path}"

SELECTED_COLUMNS = [
    "content",
    "hexsha",
    "lang",
    "ext",
    "size",
    "avg_line_length",
    "max_line_length",
    "alphanum_fraction",
    "max_stars_repo_path",
    "max_stars_repo_name",
    "max_stars_repo_head_hexsha",
    "max_stars_repo_licenses",
    "max_stars_count",
]


def _list_lang_shards(
    api: HfApi, token: str, lang: str, revision: str | None = None
) -> tuple[str, list[str]]:
    shards = sorted(
        entry.path
        for entry in api.list_repo_tree(
            REPO_ID, path_in_repo=f"data/{lang}", repo_type="dataset", revision=revision, token=token
        )
        if getattr(entry, "path", "").endswith(".parquet")
    )
    return lang, shards


def _discover_language_shards(
    api: HfApi,
    token: str,
    top_k_langs: int,
    allowed_languages: list[str] | None = None,
    revision: str | None = DEFAULT_REVISION,
) -> tuple[str, dict[str, list[str]], dict[str, int]]:
    info = api.dataset_info(REPO_ID, revision=revision, token=token)
    revision_sha = info.sha

    if SHARD_CACHE_PATH.exists():
        cached = json.loads(SHARD_CACHE_PATH.read_text(encoding="utf-8"))
        if cached.get("revision_sha") == revision_sha and cached.get("shards_by_lang"):
            shards_by_lang = cached["shards_by_lang"]
        else:
            shards_by_lang = {}
    else:
        shards_by_lang = {}

    if not shards_by_lang:
        print(f"[TheStack] Discovering shards across languages (rev={revision_sha[:12]})...", flush=True)
        lang_dirs = sorted(
            entry.path.split("/", 1)[1]
            for entry in api.list_repo_tree(
                REPO_ID, path_in_repo="data", repo_type="dataset", revision=revision_sha, token=token
            )
            if getattr(entry, "path", "").startswith("data/")
        )
        shards_by_lang = {}
        with ThreadPoolExecutor(max_workers=16) as pool:
            futs = [pool.submit(_list_lang_shards, api, token, lg, revision_sha) for lg in lang_dirs]
            for fut in as_completed(futs):
                lg, shards = fut.result()
                if shards:
                    shards_by_lang[lg] = shards
        SHARD_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SHARD_CACHE_PATH.write_text(
            json.dumps({"revision_sha": revision_sha, "shards_by_lang": shards_by_lang}),
            encoding="utf-8",
        )
        print(f"[TheStack] Cached shard map for {len(shards_by_lang)} languages", flush=True)

    if allowed_languages:
        allowed_set = {lg.strip().lower() for lg in allowed_languages}
        strata_shards = {
            lg: shards_by_lang[lg]
            for lg in sorted(allowed_set)
            if lg in shards_by_lang
        }
        pop_proxy = {s: len(paths) for s, paths in strata_shards.items()}
        return revision_sha, strata_shards, pop_proxy

    ranked = sorted(shards_by_lang.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    top_langs = {k: v for k, v in ranked[:top_k_langs]}
    other_shards = [p for _, paths in ranked[top_k_langs:] for p in paths]

    strata_shards = dict(top_langs)
    if other_shards:
        strata_shards["other"] = other_shards

    pop_proxy = {s: len(paths) for s, paths in strata_shards.items()}
    return revision_sha, strata_shards, pop_proxy


def _sample_from_shard(
    fs,
    rel_path: str,
    take_n: int,
    seed: int,
    rng: random.Random,
    available_cols: list[str] | None = None,
    revision: str | None = None,
) -> tuple[pd.DataFrame, list[int]]:
    hf_path = _hf_dataset_path(rel_path, revision)
    with fs.open(hf_path, "rb") as f:
        pf = pq.ParquetFile(f)
        cols = available_cols or [c for c in SELECTED_COLUMNS if c in pf.schema_arrow.names]
        rg_indices = list(range(pf.num_row_groups))
        rng.shuffle(rg_indices)
        picked_rgs: list[int] = []
        frames: list[pd.DataFrame] = []
        collected = 0
        for rg in rg_indices:
            if collected >= take_n:
                break
            picked_rgs.append(rg)
            df_rg = pf.read_row_group(rg, columns=cols).to_pandas()
            df_rg = df_rg[df_rg["content"].notna() & df_rg["hexsha"].notna()].copy()
            if df_rg.empty:
                continue
            df_rg["_sort_key"] = [
                hashlib.md5(f"{seed}:{h}".encode("utf-8")).hexdigest()
                for h in df_rg["hexsha"]
            ]
            df_rg = df_rg.sort_values("_sort_key").drop(columns=["_sort_key"])
            need = take_n - collected
            frames.append(df_rg.head(need))
            collected += min(need, len(df_rg))
    gc.collect()
    return (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()), picked_rgs


def sample_thestack(
    *,
    n_samples: int,
    seed: int,
    snapshot_date: str,
    sample_round: int,
    top_k_langs: int,
    floor: int,
    out_dir: Path,
    test_dir: Path,
    out_format: str,
    is_test: bool,
    allowed_languages: list[str] | None = None,
    shards_per_stratum: int = 1,
    revision: str | None = DEFAULT_REVISION,
) -> dict[str, Any]:
    token = os.getenv("HF_TOKEN")
    if not token:
        raise RuntimeError(
            "HF_TOKEN is not set in environment or .env. Cannot access bigcode/the-stack."
        )

    api = HfApi(token=token)
    fs = fsspec.filesystem("hf", token=token)

    # Fast gated-access probe before enumerating languages
    probe_path = _hf_dataset_path("data/python/train-00000-of-00206.parquet", revision)
    try:
        with fs.open(probe_path, "rb") as f:
            pq.ParquetFile(f)
    except Exception as exc:
        msg = str(exc)
        if "403" in msg or "Forbidden" in msg or "gated" in msg.lower():
            raise PermissionError(
                "Access to gated dataset 'bigcode/the-stack' returned HTTP 403 Forbidden. "
                "Please visit https://huggingface.co/datasets/bigcode/the-stack, "
                "accept the dataset terms, and ensure HF_TOKEN has read access."
            ) from exc
        raise

    revision_sha, strata_shards, pop_proxy = _discover_language_shards(
        api,
        token,
        top_k_langs=top_k_langs,
        allowed_languages=allowed_languages,
        revision=revision,
    )

    eff_floor = min(floor, max(1, n_samples // max(1, len(pop_proxy)))) if is_test else floor
    # Scale shard counts to approximate row counts (~10k rows/shard) so allocate() never caps at shard count
    alloc_pop = {s: max(c * 10_000, eff_floor) for s, c in pop_proxy.items()}
    alloc = allocate(alloc_pop, n_samples, floor=eff_floor)

    rng = random.Random(seed)
    frames: list[pd.DataFrame] = []
    chosen_shards: dict[str, list[dict[str, Any]]] = {}

    for stratum, target_n in sorted(alloc.items()):
        shard_pool = list(strata_shards[stratum])
        rng.shuffle(shard_pool)
        picked_for_stratum: list[pd.DataFrame] = []
        used_info: list[dict[str, Any]] = []
        rows_remaining = target_n
        n_target_shards = max(1, min(shards_per_stratum, len(shard_pool)))
        per_shard_cap = (target_n + n_target_shards - 1) // n_target_shards

        for rel_path in shard_pool:
            if rows_remaining <= 0:
                break
            want_now = min(rows_remaining, per_shard_cap)
            df_shard, rgs = _sample_from_shard(
                fs, rel_path, want_now, seed, rng, revision=revision_sha
            )
            used_info.append({"shard": rel_path, "row_groups": rgs})
            if not df_shard.empty:
                picked_for_stratum.append(df_shard)
                rows_remaining -= len(df_shard)

        chosen_shards[stratum] = used_info
        if picked_for_stratum:
            combined = pd.concat(picked_for_stratum, ignore_index=True)
            combined = combined.drop_duplicates(subset=["hexsha"]).head(target_n)
            combined.insert(0, "file_id", combined["hexsha"])
            combined.insert(1, "corpus", "source_code")
            combined.insert(2, "stratum", stratum)
            combined.insert(3, "stratum_population", int(pop_proxy[stratum]))
            combined.insert(4, "stratum_sample_n", int(target_n))
            combined.insert(5, "sample_weight", float(pop_proxy[stratum] / target_n))
            combined.insert(6, "sample_round", int(sample_round))
            frames.append(combined)
        print(f"[TheStack] stratum={stratum}: sampled {target_n - rows_remaining}/{target_n}", flush=True)

    sample_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if not sample_df.empty:
        sample_df["blob_sha1_matches_hexsha"] = [
            compute_git_blob_sha1(str(c)) == str(h)
            for c, h in zip(sample_df["content"], sample_df["hexsha"])
        ]
        sha_match_rate = float(sample_df["blob_sha1_matches_hexsha"].mean())
        null_rates = {
            col: float(sample_df[col].isna().mean())
            for col in ["file_id", "content", "lang", "hexsha", "max_stars_repo_name", "max_stars_repo_path"]
            if col in sample_df.columns
        }
    else:
        sha_match_rate = 0.0
        null_rates = {}

    if is_test:
        test_dir.mkdir(parents=True, exist_ok=True)
        out_file = test_dir / f"thestack_test_sample_{sample_round}.{out_format}"
        if out_format == "parquet":
            sample_df.to_parquet(out_file, index=False)
        else:
            sample_df.to_csv(out_file, index=False)
        summary = {
            "corpus": "source_code",
            "repo_id": REPO_ID,
            "revision_sha": revision_sha,
            "sample_round": sample_round,
            "seed": seed,
            "snapshot_date": snapshot_date,
            "n_requested": n_samples,
            "n_returned": int(len(sample_df)),
            "blob_sha1_match_rate": sha_match_rate,
            "null_rates": null_rates,
            "allocation_by_stratum": alloc,
            "output_file": str(out_file),
        }
        write_manifest(test_dir / "thestack_test_summary.json", summary)
        return summary

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"thestack_sample_{sample_round}.{out_format}"
    if out_format == "parquet":
        sample_df.to_parquet(out_file, index=False)
    else:
        sample_df.to_csv(out_file, index=False)

    manifest = {
        "corpus": "source_code",
        "dataset_id": REPO_ID,
        "revision_sha": revision_sha,
        "release": "bigcode/the-stack v1.1/v1.2 (non-deduplicated)",
        "sample_round": sample_round,
        "seed": seed,
        "snapshot_date": snapshot_date,
        "population_proxy_unit": "parquet_shard_count",
        "population_by_stratum": pop_proxy,
        "allocation_by_stratum": alloc,
        "row_count": int(len(sample_df)),
        "blob_sha1_match_rate": sha_match_rate,
        "null_rates": null_rates,
        "shards_used_by_stratum": chosen_shards,
        "output_file": str(out_file),
        "script_git_commit": get_git_commit(),
    }
    write_manifest(out_dir / f"thestack_sample_{sample_round}_manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Stratified remote sampler for TheStack.")
    parser.add_argument("--samples", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--snapshot-date", default=DEFAULT_SNAPSHOT_DATE)
    parser.add_argument("--sample-round", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--top-k-langs", type=int, default=15)
    parser.add_argument(
        "--tier-ab-only",
        action="store_true",
        help="Restrict sampling to Tier A/B Cognitive Complexity languages (Python, JS, TS, Java, C, C++, Go).",
    )
    parser.add_argument("--shards-per-stratum", type=int, default=1)
    parser.add_argument("--floor", type=int, default=30)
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
    allowed_langs = list(TIER_AB_LANGUAGES) if args.tier_ab_only else None
    try:
        res = sample_thestack(
            n_samples=n_samples,
            seed=args.seed,
            snapshot_date=args.snapshot_date,
            sample_round=args.sample_round,
            top_k_langs=args.top_k_langs,
            floor=args.floor,
            out_dir=args.out_dir,
            test_dir=args.test_dir,
            out_format=args.format,
            is_test=args.test,
            allowed_languages=allowed_langs,
            shards_per_stratum=args.shards_per_stratum,
            revision=args.revision,
        )
    except PermissionError as exc:
        print(f"GATED ACCESS REQUIRED: {exc}", file=sys.stderr)
        sys.exit(2)

    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
