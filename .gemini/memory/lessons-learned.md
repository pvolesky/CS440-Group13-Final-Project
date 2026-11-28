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
- **What happened:** `mining_runs.finished_at` ends at `2026-07-20T22:26:56Z`, while `artifacts.last_commit_at` reaches `2026-07-23T21:24:27Z` (history was fetched slightly after discovery or reflects committer timezones).
- **Takeaway:** Use `2026-07-20` as the `mining_runs` snapshot date and flag negative-age rows via `age_negative` / `ok_negative_age` without silently clipping.

## L-004: TheStack shard-level sampling vs. row-level uniform sampling
- **Context:** Stratified sampling of `bigcode/the-stack` (`N=5000` across top-15 languages + `other`).
- **What happened:** Because Parquet shards in TheStack contain ~10k+ rows each, sampling from one seeded shard and row group per stratum concentrated the `other` stratum (`n=901`) in a single shuffled shard (`data/julia/train-00003-of-00004.parquet`).
- **Takeaway:** Record the exact shards and row groups used in the manifest and document shard-level clustering as a threat to validity (or cap rows per shard when diversifying `other`).

## L-005: Software Heritage Archive REST API limits vs. blobless Git clones
- **Context:** Evaluating alternatives to World of Code (`Q-010`) for TheStack Churn and Age.
- **What happened:** Probing `archive.softwareheritage.org/api/1/` returned HTTP 200 on `/content/`, `/revision/`, `/revision/.../log/`, and `/origin/.../visit/latest/`, but with a strict anonymous rate limit of `120 requests/hour` (`X-Ratelimit-Limit: 120`) and no path-filtered commit log endpoint (`-- <path>`). By contrast, `git clone --filter=blob:none --no-checkout` against GitHub succeeded on `16/20` random TheStack test repos in `20.03s` (~1 repo/sec, with 3 deleted/private repos failing fast and 1 large monorepo timing out at 20s).
- **Takeaway:** SWH REST API cannot practically compute per-file Churn/Age for `N=5000` files under its 120 req/hr limit; blobless Git clones (already specified in `GEMINI.md`) are viable if the user approves mining via GitHub or a stratified subsample.
