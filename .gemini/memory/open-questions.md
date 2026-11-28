# Open questions

Each entry has a provisional default (what the repo assumes today) and the files to touch when it is resolved.
To resolve: draft a proposal that closes the question, logs a decision, and updates the listed files.

> Note: `GEMINI.md` now aligns on `open-questions.md` (some skill files still mention `questions.md`).

## Q-001: World of Code (WoC) access route and placeholder cleanup
- **Status:** resolved (decision D-001; later superseded by D-010)
- **Resolution:** Initially confirmed Dataset 3 as World of Code; later superseded by blobless GitHub clones (`datasets/GitHubHistory/intent.md`, `D-010`) under `Q-010`.

## Q-002: Stratification variables, target sample size (`N=5000` vs `5,000-10,000`), and `HF_TOKEN` access
- **Status:** resolved (decision D-002)
- **Resolution:** Confirmed `N=5000` stratified sampling with proportional allocation (floor `30`) and default strata from `remote_dataset_mining/SKILL.md`; `HF_TOKEN` is present in `.env`.

## Q-003: TheStack Readability metric conflict (Cognitive Complexity vs. 0-1 Composite Score)
- **Status:** resolved (decision D-003)
- **Resolution:** Confirmed `GEMINI.md` is authoritative (Cognitive Complexity); updated `datasets/TheStack/intent.md`.

## Q-004: Language scope for Tier A/B Cognitive Complexity on TheStack
- **Status:** resolved (decision D-004)
- **Resolution:** Reduced scope to languages with true Cognitive Complexity implementations (Tier A/B), omitting unsupported languages rather than using cyclomatic complexity proxies.

## Q-005: GitSkills Readability lexicon (`CORE v1` vs. extended terms for "etc.") and text scope
- **Status:** resolved (decision D-005)
- **Resolution:** Approved expanding the lexicon to include the proposed extension from `readability_scoring/SKILL.md` (`CORE v1` + extended conditional/constraint terms in `scripts/lexicons.py`).

## Q-006: Snapshot date(s), observation window, and canonical repo/fork convention for Churn and Age
- **Status:** resolved (decision D-006)
- **Resolution:** Approved per-corpus snapshot dates, all-time revision counts, and `max_stars_repo_*` as canonical TheStack repo.

## Q-007: Source Code Size definition (physical LOC vs. non-blank SLOC) and tokenizer choice
- **Status:** resolved (decision D-007)
- **Resolution:** Use **non-blank lines of code (`sloc_nonblank`)** exclusively for source code Size (no tokens for source code) and **tokens (`tiktoken` `cl100k_base`)** exclusively for skills Size (no LOC for skills).

## Q-008: Clone Coverage parameters (`k`, `tau`, `--min-tokens`) and in-sample vs. corpus-wide scope
- **Status:** resolved (decision D-008)
- **Resolution:** Approved `k=5`, `tau=0.80`, `num_perm=256`, sensitivity at `tau in {0.7, 0.8, 0.9}` and `--min-tokens 50`, plus remote `GROUP BY` `exact_copies` for GitSkills.

## Q-009: Visualization scope (`GEMINI.md` Visualization vs. Objectives vs. `scripts/compare_history.py`)
- **Status:** resolved (decision D-009)
- **Resolution:** Figures 1–3 in `GEMINI.md` Visualization are authoritative via a new `scripts/plot_distributions.py`; existing `scripts/compare_history.py` stays intact.

## Q-010: Source-code Churn & Age history source (WoC key vs. SWH vs. blobless clones)
- **Status:** resolved (decision D-010)
- **Resolution:** Scaled blobless GitHub clone mining (`scripts/mine_thestack_history.py`) to all `N=5000` Round 1 TheStack files, resolving `4,472/5,000` (`89.44%`) files (`84.2%–95.6%` per stratum) after WoC API key generation was unavailable and SWH REST API proved capped at `120 req/hr` without path-filtered commit logs.
- **Affected files:** `scripts/mine_thestack_history.py`, `data/metrics/source_code_metrics_round2.csv`, `results/history_coverage.csv`.

## Q-011: Gated access for `bigcode/the-stack` on Hugging Face
- **Status:** resolved
- **Resolution:** Dataset access terms approved; `sample_thestack.py` and `probe_schemas.py` now read `bigcode/the-stack` cleanly via `.env`.

## Q-012: Low source-code Readability sample size (`n=874`) in Round 1
- **Status:** resolved (decision D-012)
- **Resolution:** Drew a dedicated `N=5,000` Round 3 sample restricted to the 7 Tier A/B languages (`c`, `c++`, `go`, `java`, `javascript`, `python`, `typescript`), increasing scored source-code Readability datapoints from `874` to `4,189` (`83.8%`).

## Q-013: Negative GitSkills ages (`43` files) at `2026-07-20` snapshot date
- **Status:** resolved (decision D-013)
- **Resolution:** Shifted `--skills-snapshot-date` from `2026-07-20` to `2026-07-24` UTC (day after GitSkills' latest commit at `2026-07-23T21:24:27Z`), preserving exact relative distances with `0` negative ages and no clipping.
