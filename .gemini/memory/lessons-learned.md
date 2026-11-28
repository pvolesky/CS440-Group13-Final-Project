# Lessons learned

Append new entries at the bottom, newest last. Keep each entry short and actionable.

Template:

## L-000: <one-line lesson>
- **Context:** what we were doing
- **What happened:** the surprise or failure
- **Takeaway:** what to do differently; link any test or doc that now guards against it

## L-001: Memory filename mismatch between GEMINI.md and .gemini/memory/
- **Context:** Auditing persistent memory files in Phase 0.
- **What happened:** `GEMINI.md` and `.gemini/skills/*/SKILL.md` instruct updating `questions.md`, whereas the actual file in `.gemini/memory/` is `open-questions.md`.
- **Takeaway:** Log and resolve open questions in `.gemini/memory/open-questions.md` until/unless renamed.

## L-002: Avoid filtering on `content IS NOT NULL` in GitSkills DuckDB Pass A queries
- **Context:** Remote schema probing and stratified sampling of `mvaccargiu/gitskills` (`data/artifacts/*.parquet`, 31 shards, ~6.45 GB, 1 row group per shard).
- **What happened:** Filtering `WHERE content IS NOT NULL` in Pass A forced DuckDB to fetch the multi-GB `content` column over `hf://`, whereas `dedup_primary = 1 AND content_fetched = 1` selects the exact 1,877,981 unique-content representatives in ~3-4s without reading `content`.
- **Takeaway:** Keep Pass A strictly on metadata columns (`dedup_primary = 1 AND content_fetched = 1`) and stream `content` only in Pass B via PyArrow column projection.

## L-003: GitSkills `last_commit_at` extends 3 days past `mining_runs.finished_at`
- **Context:** Checking GitSkills commit date bounds before running Age calculations.
- **What happened:** `mining_runs.finished_at` ends at `2026-07-20T22:26:56Z`, while `artifacts.last_commit_at` reaches `2026-07-23T21:24:27Z` because GitSkills' history-enrichment pass ran 3 days after discovery.
- **Takeaway:** Use `2026-07-24` UTC as the GitSkills snapshot date (`D-013`) so relative distances are preserved with zero negative ages (and still flag `age_negative` without clipping if an earlier date is ever passed).

## L-004: TheStack shard-level sampling vs. row-level uniform sampling
- **Context:** Stratified sampling of `bigcode/the-stack` (`N=5000` across top-15 languages + `other`).
- **What happened:** Because Parquet shards in TheStack contain ~10k+ rows each, sampling from one seeded shard and row group per stratum concentrated the `other` stratum (`n=901`) in a single shuffled shard (`data/julia/train-00003-of-00004.parquet`).
- **Takeaway:** Record the exact shards and row groups used in the manifest and document shard-level clustering as a threat to validity (or cap rows per shard when diversifying `other`).

## L-005: Software Heritage Archive REST API limits vs. blobless Git clones
- **Context:** Evaluating alternatives to World of Code (`Q-010`) for TheStack Churn and Age.
- **What happened:** Probing `archive.softwareheritage.org/api/1/` returned HTTP 200 on `/content/`, `/revision/`, `/revision/.../log/`, and `/origin/.../visit/latest/`, but with a strict anonymous rate limit of `120 requests/hour` (`X-Ratelimit-Limit: 120`) and no path-filtered commit log endpoint (`-- <path>`). By contrast, `git clone --filter=blob:none --no-checkout` against GitHub resolved `4,472/5,000` (`89.44%`) files across all 16 strata.
- **Takeaway:** SWH REST API cannot practically compute per-file Churn/Age at `N=5,000` under its 120 req/hr limit; blobless GitHub clones (`scripts/mine_thestack_history.py`, `D-010`) with resumable JSONL caching are fast and reliable.

## L-006: TheStack Round 1 non-code dilution and C/C++ `tree-sitter` parse errors
- **Context:** Computing SonarSource Cognitive Complexity on TheStack (`D-004`, `D-012`).
- **What happened:** Over half (`55.1%`) of Round 1's top-15 shards were data/markup formats (`JSON`, `HTML`, `CSV`, `Text`, `XML`, `Markdown`, `Jupyter Notebook`, `CSS`), yielding only `874` scored files. Drawing a dedicated Round 3 Tier A/B sample (`N=5,000` across `c`, `c++`, `go`, `java`, `javascript`, `python`, `typescript`, dispatching `.tsx` to the TSX grammar) raised coverage to `4,189` (`83.8%`), with nearly all remaining parse errors concentrated in C (`537/748`) and C++ (`184/628`) due to preprocessor directives and macros.
- **Takeaway:** Always stratify Readability across supported programming languages (`--tier-ab-only`), dispatch `.tsx` to `tree-sitter-typescript`'s TSX grammar, and report per-language parse error rates transparently.

## L-007: Shard-count proxy must be scaled before `allocate()` when total shards < `N`
- **Context:** Running `scripts/sample_thestack.py --tier-ab-only --samples 5000`.
- **What happened:** The 7 Tier A/B languages have `1,715` total Parquet shards (`< 5,000`), so passing raw shard counts to `allocate()` capped the sample at `1,715` rows instead of `5,000`.
- **Takeaway:** Scale shard counts by approximate rows per shard (`10,000`) before calling `allocate()` in `scripts/sample_thestack.py`, while recording raw shard counts in the manifest.

## L-008: Preserve cross-corpus rows when running single-corpus Phase 2A updates
- **Context:** Re-running `scripts/compute_metrics.py --corpus skills` or `--corpus source_code` independently.
- **What happened:** Writing `results/clone_coverage_sensitivity.csv` or `results/history_coverage.csv` directly overwrote rows belonging to the other corpus.
- **Takeaway:** Merge and replace only the active corpus/round rows in `results/clone_coverage_sensitivity.csv` and `results/history_coverage.csv` inside `scripts/compute_metrics.py` and `scripts/mine_thestack_history.py`.
