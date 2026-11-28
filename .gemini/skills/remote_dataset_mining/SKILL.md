---
name: remote_dataset_mining
description: Stream, query, schema-probe, and stratified-sample the GitSkills (mvaccargiu/gitskills) and TheStack (bigcode/the-stack) Hugging Face datasets without downloading them in full. Use this skill whenever a task involves loading, sampling, filtering, inspecting, or test-running either corpus, drawing the N=5000 stratified samples, handling the churn/age coverage problem, or writing any Phase 1 script - even if the user only says "get the data", "pull a sample", or "check the schema". Also defines the Phase 1 output contract that Phase 2 scripts depend on.
---

# Remote dataset mining and stratified sampling (Phase 1)

## Non-negotiables (from GEMINI.md)

1. **Never download a full dataset.** GitSkills is ~13 GB; TheStack is ~6 TB. Query, stream, or aggregate remotely; download only the sampled rows and the fields needed.
2. **Two-stage workflow.** Always run a ~100-row test run first (`--test`), inspect it, then scale up.
3. **CLI only.** Every script lives in `scripts/`, uses `argparse` (`--output`, `--samples`, `--seed`, `--snapshot-date`, `--test`), and writes CSV/JSON/Parquet to disk.
4. **Keep identifying fields** (hashes, repo names, paths) in every output so rows can be joined to World of Code and re-fetched.
5. **Reuse before writing.** Inspect `scripts/` first. Minor backward-compatible changes are fine; anything structural must be explained to the user and approved first.

## What is known about each corpus (verified from dataset cards, Nov 2026)

### GitSkills (`mvaccargiu/gitskills`, CC-BY-4.0, public, Parquet)
- Four configs: `artifacts` (3,797,117 rows), `artifact_siblings` (7,264,865), `repos` (282,200), `mining_runs` (7).
- Collected July 2026. The exact collection window is in `mining_runs` (start/end timestamps) - use it as the default snapshot date and record it.
- `artifacts` has one row per discovered `SKILL.md` **occurrence** (repo, path, basename, location class, content hash).
- **Only one representative per distinct content (1,877,981 groups) has full text, parsed front matter, and body size.** The other ~50.5% of rows are verbatim copies with no text. Sample from representatives (rows with non-null content) unless the user decides otherwise.
- **Commit history (first/last commit, `commit_count`, `last_commit_at`) exists only for 458,548 files in standard locations plus a size-stratified sample of the rest.** This is the root of the churn/age coverage problem: rows without history cannot contribute to Churn or Age.
- `repos` has stars, primary language, fork flag, license, created/last-push dates; join on repo name for stratification variables.
- Exact `artifacts` column names are **not** on the card besides what GEMINI.md names (`commit_count`, `last_commit_at`). Discover the rest in the schema probe; never guess.

### TheStack (`bigcode/the-stack`, gated)
- **Gated:** the user must accept the terms on the dataset page; scripts read the token from `HF_TOKEN` (never hardcode, never log).
- `bigcode/the-stack` is the **non-deduplicated** release; `bigcode/the-stack-dedup` is near-deduplicated. Clone Coverage needs the non-dedup one - do not swap them. Record the release version from the card's changelog in the manifest.
- Fields: `content`, `size`, `lang`, `ext`, `avg_line_length`, `max_line_length`, `alphanum_fraction`, `hexsha` (unique git hash of the file), and `max_{stars|forks|issues}_repo_{path,name,head_hexsha,licenses}` plus counts and event datetimes.
- A file appearing in several repos is attributed to one repo per axis (stars/forks/issues). Use `max_stars_repo_*` as the canonical repo and log this in `decisions.md`.
- 358 languages. Per-language loading: `load_dataset("bigcode/the-stack", data_dir="data/<lang>", split="train", streaming=True)`.
- Churn and Age are **not in the dataset** - see `.gemini/skills/history_metrics/SKILL.md`.

## Workflow

### Step 0 - Schema probe (metadata only, no row data)
```python
from huggingface_hub import HfApi
files = HfApi().list_repo_files("mvaccargiu/gitskills", repo_type="dataset")
parquet = [f for f in files if f.endswith(".parquet")]   # discover real paths; never guess them
```
Then read one Parquet footer / first row group to print column names and dtypes. Save to `data/samples/schema_<corpus>.json` and note the findings in `.gemini/memory/references.md`.

### Step 1 - Test run (`--test`, ~100 rows)
Pass only when all of these hold; write the summary to `data/test/<corpus>_test_summary.json` and update `project-status.md`:
- connectivity works and bytes transferred are small;
- schema matches the probe; null rates printed for every needed column;
- GitSkills: `commit_count` / `last_commit_at` dtypes and null rate known; `content` non-null for representatives;
- TheStack: recompute the git blob hash for each row (`hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()` where `b = content.encode("utf-8")`) and report the fraction equal to `hexsha`. This tells Phase 2 how reliably WoC lookups by blob hash will join. Unmatched rows are logged, not silently dropped;
- the output files are written in the Phase 1 contract format below.

### Step 2 - Pass A: lightweight scan (no `content`)
Project only id, strata keys, and history-availability flags. Compute population counts per stratum.

**GitSkills** - query Parquet remotely with column projection:
```python
import duckdb
con = duckdb.connect()                      # needs a recent DuckDB with hf:// support
# gated data only: con.execute("CREATE SECRET hf (TYPE HUGGINGFACE, TOKEN '...')")  # token from env, never printed
pop = con.execute("""
    SELECT <stratum_expr> AS stratum, count(*) AS n
    FROM 'hf://datasets/mvaccargiu/gitskills/<discovered parquet path or glob>'
    WHERE <content IS NOT NULL / representative filter>
    GROUP BY 1
""").df()
```
If DuckDB's `hf://` access is unavailable, fall back to `load_dataset(..., streaming=True).select_columns([...])` and confirm on the test run that content bytes are not being pulled.

**TheStack** - a full scan is infeasible even with column projection. Stratify by `lang` (and optionally size bucket), read `data/<lang>/` shard listings via `list_repo_files`, pick **randomly chosen shards and row groups** per language with a seeded RNG, and sample rows from those. Record the shard names used and list "shard-level sampling may not equal row-level uniform sampling" as a threat to validity in `lessons-learned.md`.

### Step 3 - Allocation and seeded selection
Strata are **not defined in GEMINI.md** ("each strata outlined below" has nothing below it). Before scaling, log this in `questions.md` and propose defaults:
- TheStack: `lang` (top-K languages by file count + an "other" stratum), optionally x size tercile.
- GitSkills: location class x has-history flag, optionally x repo language or size tercile.

Use proportional allocation with a floor so small strata remain analyzable:
```python
def allocate(pop: dict[str, int], n_total: int, floor: int = 30) -> dict[str, int]:
    base = {s: min(c, floor) for s, c in pop.items()}
    remaining = n_total - sum(base.values())
    if remaining < 0:
        raise ValueError("n_total is smaller than the sum of strata floors")
    room = {s: pop[s] - base[s] for s in pop}
    total_room = sum(room.values())
    if total_room == 0:
        return base
    raw = {s: remaining * room[s] / total_room for s in pop}
    alloc = {s: base[s] + min(room[s], int(raw[s])) for s in pop}
    leftover = n_total - sum(alloc.values())
    for s in sorted(pop, key=lambda k: raw[k] - int(raw[k]), reverse=True):
        if leftover <= 0:
            break
        if alloc[s] < pop[s]:
            alloc[s] += 1
            leftover -= 1
    return alloc
```
Select rows **deterministically**: within each stratum, rank rows by `md5(f"{seed}:{id}")` and keep the first `alloc[stratum]`. This is reproducible, order-independent, and works in SQL (`row_number() OVER (PARTITION BY stratum ORDER BY md5(...))`) or in a streaming pass. Record `sample_weight = stratum_population / stratum_sample_n` so non-proportional allocation can be corrected later.

### Step 4 - Pass B: fetch only the selected rows
Fetch `content` and all contract fields for the selected ids only (`WHERE id IN (...)` / shard-targeted reads). Never re-scan the corpus.

### Step 5 - Churn/Age coverage check, then optional second sample
After Sample 1, report per stratum the share of rows with usable history (GitSkills: both `commit_count` and `last_commit_at` non-null; TheStack: successful WoC join - see `history_metrics`). If any stratum falls below its floor of usable rows, or overall coverage is too low for a stable ECDF, draw **Sample 2** restricted to candidates that have the metadata, using the same allocation logic and a different `--seed`, and set `sample_round=2`. Never mix rounds without the `sample_round` column, and state clearly that Sample 2 conditions on history availability (selection bias).

## Phase 1 output contract (Phase 2 scripts rely on this)
```
data/samples/thestack_sample_<round>.parquet
data/samples/gitskills_sample_<round>.parquet
data/samples/<corpus>_sample_<round>_manifest.json
```
Required columns in both samples: `file_id` (TheStack `hexsha`; GitSkills content hash), `corpus` (`source_code` | `skills`), `stratum`, `stratum_population`, `stratum_sample_n`, `sample_weight`, `sample_round`, `content`, plus every native identifying field (repo, path, hash, language, `commit_count`, `last_commit_at`, `max_stars_repo_*`, ...). Parquet is the default because `content` contains newlines; support `--format csv` for the user's convenience.

The manifest records: dataset id and revision (HF commit sha), release/version, seed, `--snapshot-date`, filters, per-stratum populations and allocations, shard list (TheStack), row counts, and script git commit.

## Common mistakes
- Treating a non-representative GitSkills row as a skill with text (its `content` is null).
- Sampling TheStack with `ds.take(n)` - that returns the first rows of one shard, not a stratified sample.
- Swapping in `the-stack-dedup`, which suppresses exactly the duplication Clone Coverage measures.
- Dropping `hexsha` or the repo/path fields - World of Code lookups then become impossible.
- Using a pandas `.sample(random_state=...)` after a non-deterministic scan order.

## Memory updates
`questions.md` (strata, unit of analysis, WoC access), `decisions.md` (allocation rule, canonical repo, snapshot dates), `references.md` (dataset cards, revision shas), `lessons-learned.md` (throughput, auth quirks), `project-status.md` (Phase 1 progress). Update `README.md` sections 2-3 when scripts land.
