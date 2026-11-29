"""Step 0: Remote schema and metadata probe for GitSkills and TheStack.

Queries Hugging Face Hub metadata, Parquet schemas (via DuckDB footer reads),
and the small GitSkills `mining_runs` table without downloading full datasets.
Writes JSON summaries to `data/samples/schema_gitskills.json` and
`data/samples/schema_thestack.json`.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import duckdb
from datasets import load_dataset
from dotenv import load_dotenv
from huggingface_hub import HfApi


def _json_default(obj: Any) -> str:
    return str(obj)


def _gitskills_config_name(path: str) -> str:
    parts = path.split("/")
    if len(parts) >= 3 and parts[0] == "data":
        return parts[1]
    if len(parts) >= 2:
        return parts[0]
    return "default"


def probe_gitskills(api: HfApi, out_path: Path) -> dict[str, Any]:
    repo_id = "mvaccargiu/gitskills"
    info = api.dataset_info(repo_id)
    files = api.list_repo_files(repo_id, repo_type="dataset")
    parquet_files = sorted(f for f in files if f.endswith(".parquet"))

    configs: dict[str, list[str]] = defaultdict(list)
    for pf in parquet_files:
        configs[_gitskills_config_name(pf)].append(pf)

    con = duckdb.connect()
    schemas: dict[str, list[dict[str, str]]] = {}
    row_counts: dict[str, int] = {}
    for cfg, paths in sorted(configs.items()):
        first_uri = f"hf://datasets/{repo_id}/{paths[0]}"
        desc = con.execute(f"DESCRIBE SELECT * FROM '{first_uri}'").fetchall()
        schemas[cfg] = [
            {"column_name": r[0], "column_type": r[1], "null": r[2]} for r in desc
        ]
        if cfg in ("mining_runs", "repos", "artifacts"):
            glob_dir = "/".join(paths[0].split("/")[:-1])
            glob_uri = f"hf://datasets/{repo_id}/{glob_dir}/*.parquet" if glob_dir else first_uri
            cnt = con.execute(f"SELECT count(*) FROM '{glob_uri}'").fetchone()[0]
            row_counts[cfg] = int(cnt)

    mining_runs_rows: list[dict[str, Any]] = []
    if "mining_runs" in configs:
        mr_dir = "/".join(configs["mining_runs"][0].split("/")[:-1])
        mr_uri = f"hf://datasets/{repo_id}/{mr_dir}/*.parquet"
        mr_df = con.execute(f"SELECT * FROM '{mr_uri}'").df()
        mining_runs_rows = mr_df.to_dict(orient="records")

    summary = {
        "repo_id": repo_id,
        "revision_sha": info.sha,
        "parquet_file_counts": {k: len(v) for k, v in sorted(configs.items())},
        "parquet_files_sample": {k: v[:5] for k, v in sorted(configs.items())},
        "schemas": schemas,
        "row_counts": row_counts,
        "mining_runs": mining_runs_rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, default=_json_default) + "\n", encoding="utf-8")
    return summary


def probe_thestack(api: HfApi, token: str | None, out_path: Path) -> dict[str, Any]:
    repo_id = "bigcode/the-stack"
    info = api.dataset_info(repo_id, token=token)
    lang_dirs = sorted(
        entry.path.split("/", 1)[1]
        for entry in api.list_repo_tree(repo_id, path_in_repo="data", repo_type="dataset", token=token)
        if getattr(entry, "path", "").startswith("data/")
    )

    sample_lang = "python" if "python" in lang_dirs else lang_dirs[0]
    sample_lang_shards = sorted(
        entry.path
        for entry in api.list_repo_tree(
            repo_id, path_in_repo=f"data/{sample_lang}", repo_type="dataset", token=token
        )
        if getattr(entry, "path", "").endswith(".parquet")
    )

    features: dict[str, str] = {}
    gated_status = "ok"
    gated_error: str | None = None
    try:
        ds = load_dataset(
            repo_id,
            data_dir=f"data/{sample_lang}",
            split="train",
            streaming=True,
            token=token,
        )
        features = {name: str(feat) for name, feat in ds.features.items()}
    except Exception as exc:
        gated_status = "gated_access_denied"
        gated_error = f"{type(exc).__name__}: {exc}"

    summary = {
        "repo_id": repo_id,
        "revision_sha": info.sha,
        "language_count": len(lang_dirs),
        "languages_sample": lang_dirs[:30],
        "all_languages": lang_dirs,
        "schema_probe_language": sample_lang,
        "schema_probe_shard_count": len(sample_lang_shards),
        "schema_probe_shards_head": sample_lang_shards[:5],
        "gated_status": gated_status,
        "gated_error": gated_error,
        "features": features,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, default=_json_default) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe remote schemas for GitSkills and TheStack.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/samples"))
    parser.add_argument("--corpus", choices=["gitskills", "thestack", "all"], default="all")
    args = parser.parse_args()

    load_dotenv(".env")
    hf_token = os.getenv("HF_TOKEN")
    api = HfApi(token=hf_token)

    if args.corpus in ("gitskills", "all"):
        gs = probe_gitskills(api, args.out_dir / "schema_gitskills.json")
        print(f"[GitSkills] sha={gs['revision_sha']} configs={gs['parquet_file_counts']}")
        print(f"  row_counts={gs['row_counts']}")
        for cfg, cols in gs["schemas"].items():
            print(f"  {cfg}: {[c['column_name'] for c in cols]}")
        print(f"  mining_runs rows: {len(gs['mining_runs'])}")

    if args.corpus in ("thestack", "all"):
        ts = probe_thestack(api, hf_token, args.out_dir / "schema_thestack.json")
        print(f"[TheStack] sha={ts['revision_sha']} languages={ts['language_count']} gated_status={ts['gated_status']}")
        if ts["features"]:
            print(f"  features: {list(ts['features'].keys())}")
        elif ts["gated_error"]:
            print(f"  gated_error: {ts['gated_error'].splitlines()[0]}")


if __name__ == "__main__":
    main()
