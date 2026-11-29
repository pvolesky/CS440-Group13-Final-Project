# Figures, Metrics, and Parameters Explanation

This document explains the methodology, chosen parameters, metric definitions, statistical comparisons, and visual design behind the linear base figures ([fig1_histograms.png](../figures/fig1_histograms.png), [fig2_ecdf_ks.png](../figures/fig2_ecdf_ks.png), [fig3_minmax_wasserstein.png](../figures/fig3_minmax_wasserstein.png)) and their logarithmic/sensitivity counterparts ([fig1b_histograms_log.png](../figures/fig1b_histograms_log.png), [fig2b_ecdf_ks_log.png](../figures/fig2b_ecdf_ks_log.png), [fig3b_minmax_sensitivity.png](../figures/fig3b_minmax_sensitivity.png)) comparing **Source Code** ([TheStack](https://huggingface.co/datasets/bigcode/the-stack)) and **Agent Skills** ([GitSkills](https://huggingface.co/datasets/mvaccargiu/gitskills)).

---

## 1. Datasets, Stratified Sampling, and Snapshot Parameters

| Parameter | Source Code (`bigcode/the-stack`) | Agent Skills (`mvaccargiu/gitskills`) | Rationale |
|---|---|---|---|
| **Dataset Release / Revision** | Non-deduplicated release (`153f6301d232928d7f90d09b37fceb4fadc2c950`) | Parquet release (`ebab17454a7c236f8f26b183567f1a126f42e3f8`) | Non-dedup TheStack is required for Clone Coverage; GitSkills unique-content representatives (`dedup_primary=1`) avoid duplicate null-content rows. |
| **Round 1 Sample (`seed=42`)** | `N = 5,000` (`99.84%` Git blob SHA-1 match to `hexsha`) | `N = 5,000` (`1,877,981` unique-content representatives) | Used for **Size**, **Clone Coverage**, and **Readability**. |
| **Round 1 Stratification** | Top-15 languages by shard count + `other` (16 strata, floor `30`) | `location_class × has_history` (6 strata, floor `30`) | Proportional allocation with floor `30` ensures small strata remain analyzable. |
| **Round 2 Sample (`seed=43`)** | `N = 5,000` Round 1 files mined via blobless GitHub clones (`4,472` / `89.44%` resolved; `84.2%–95.6%` per stratum) | `N = 5,000` from `458,137` history-available representatives across 3 `location_class` strata (`100%` history) | Used for **Churn** and **Age** because GitSkills Round 1 only had `25.32%` history coverage and WoC/SWH APIs were unavailable for TheStack. |
| **Round 3 Sample (`seed=44`, Readability)** | `N = 5,000` stratified across the 7 Tier A/B languages (`c`, `c++`, `go`, `java`, `javascript`, `python`, `typescript`; `3` shards/stratum, `99.88%` SHA-1 match; **`4,189` / `83.8%` parsed**) | Uses Round 1 (`N = 5,000`, `100%` scored) | Dedicated Tier A/B sample avoids diluting source-code Readability with non-code formats (`JSON`, `HTML`, `CSV`, `Text`, `XML`, `Markdown`, `CSS`, `Jupyter Notebook`) in Round 1 (`D-012`). |
| **Snapshot Date (`D-006`, `D-013`)** | `2023-03-01` (UTC) | `2026-07-24` (UTC, day after GitSkills' latest `last_commit_at`, `2026-07-23T21:24:27Z`) | Per-corpus collection cutoffs prevent negative ages from mismatched corpus dates; shifting from `2026-07-20` to `2026-07-24` covers GitSkills' post-discovery commit-history fetch (`0` negative ages, preserving relative distances without clipping). |

### Why Blobless GitHub Clones Replaced WoC / SWH for Source Code History (`D-010`)
- **World of Code (`python-woc`):** Remote API key generation was unavailable (`Q-010`).
- **Software Heritage Archive (`archive.softwareheritage.org`):** Probing `/api/1/` confirmed an anonymous rate limit of `120 requests/hour` (`X-Ratelimit-Limit: 120`) and no path-filtered commit log endpoint (`-- <path>`), making per-file lineage walks across thousands of files infeasible over the REST API.
- **Blobless GitHub Clones (`git clone --filter=blob:none --no-checkout`):** Approved under `GEMINI.md`'s VCS mining rule. Using `max_stars_repo_name`, `max_stars_repo_head_hexsha`, and `max_stars_repo_path` resolved `4,472/5,000` (`89.44%`) files cleanly (`413` deleted/private repos, `106` large-repo timeouts, `9` with no commits prior to snapshot). Unresolved rows remain `NaN` (never imputed).

---

## 2. Metric Definitions and Chosen Parameters

| Overarching Metric | Source Code Definition | Agent Skills Definition | Cross-Unit? | Key Parameters & Scope |
|---|---|---|---|---|
| **Size** (`D-007`) | Non-blank lines of code per file (`sloc_nonblank`, stripping leading BOM) | BPE token count via `tiktoken` (`cl100k_base`, `disallowed_special=()`) | **Yes (Cross-unit)** | Per `D-007`, tokens are not computed for code and LOC is not computed for skills. |
| **Churn** (`D-006`) | All-time commit count touching `max_stars_repo_path` up to `max_stars_repo_head_hexsha` / `2023-03-01` | `commit_count` from GitSkills `artifacts` | **No (Same unit: revisions)** | All-time counts (no 365-day window cap) to align with GitSkills `commit_count`. |
| **Age** (`D-006`, `D-013`) | `floor((snapshot_date - last_commit_at) / 86400s)` at `2023-03-01` | `floor((snapshot_date - last_commit_at) / 86400s)` at `2026-07-24` | **No (Same unit: days)** | Measures staleness at each corpus's post-collection snapshot date (`0` negative ages in both corpora). |
| **Clone Coverage** (`D-008`) | `max_jaccard` to nearest other file in sample (5-token case-sensitive shingles) | `max_jaccard` to nearest other file in sample (5-word lowercase shingles) | **No (Same unit: Jaccard `[0, 1]`)** | All-pairs MinHash (`k=5`, `num_perm=256`, `seed=1`, `tau=0.80`) with exact Jaccard recomputation above `tau - 0.05`; sensitivity checks at `tau in {0.70, 0.80, 0.90}` and `--min-tokens in {0, 50}`. GitSkills supplements with corpus-wide `exact_copies`. |
| **Readability** (`D-003`, `D-004`, `D-005`, `D-012`) | SonarSource Cognitive Complexity summed across functions (`cognitive_complexity`) | `(n_conditional + n_constraint) / total_tokens` | **Yes (Cross-unit)** | Code uses Round 3 (`N=5,000` Tier A/B sample): Tier A (`complexipy` for Python) and Tier B (`tree-sitter` for JS, TS/TSX, Java, C, C++, Go), omitting parse errors (`811`, mostly C/C++ preprocessor/macro headers) without proxy fallback (`n=4,189`). Skills use frozen `EXTENDED_V1` lexicon (`scripts/lexicons.py`) with longest-phrase boundary matching. |

---

## 3. Summary of Quantitative Findings (`results/comparison_stats.csv`)

### Per-Corpus Descriptive Summaries
| Metric | Source Code (`n`, Mean, Median, IQR, Range) | Agent Skills (`n`, Mean, Median, IQR, Range) |
|---|---|---|
| **Size** | `n=5,000`, mean `275.21`, med `61.0` (`20.0–154.0`), `1–19,833` `sloc_nonblank` | `n=5,000`, mean `1,905.03`, med `1,336.5` (`584.0–2,396.75`), `2–30,646` tokens |
| **Churn** | `n=4,472`, mean `8.45`, med `1.0` (`1.0–4.0`), `1–1,466` revisions | `n=5,000`, mean `2.13`, med `1.0` (`1.0–2.0`), `1–188` revisions |
| **Age** | `n=4,472`, mean `1,291.65`, med `1,084.0` (`677.5–1,713.25`), `68–10,162` days | `n=5,000`, mean `84.06`, med `77.0` (`37.0–121.0`), `0–1,813` days |
| **Clone Coverage** | `n=4,999`, mean `0.1336`, med `0.0430` (`0.0156–0.1680`), `1.58%` near-dups (`tau=0.80`) | `n=5,000`, mean `0.0668`, med `0.0039` (`0.0000–0.0117`), `1.34%` near-dups (`tau=0.80`); `exact_copies` mean `1.975` |
| **Readability** | `n=4,189` (Round 3 Tier A/B), mean `55.40`, med `2.0` (`0.0–14.0`), `0–9,375` (`cc_per_loc` med `0.0402`) | `n=5,000`, mean `0.00851`, med `0.00759` (`0.00315–0.01229`), `0–0.1000` |

### Statistical Comparison Metrics (`bootstrap = 1,000`, `alpha = 0.05` with Holm Adjustment)
| Metric | KS `D` `[95% Bootstrap CI]` | `p` (Holm) | Differs (`α=0.05`)? | Raw Wasserstein | Min-Max Wasserstein (`log1p` sensitivity) | Overlap Coef (`log1p` sensitivity) |
|---|---|---:|:---:|---:|---:|---:|
| **Size** *(cross-unit)* | `0.7488` `[0.7376, 0.7620]` | `< 0.001` | Yes | `N/A` | `0.0483` (`0.2817`) | `0.3744` (`0.3118`) |
| **Churn** *(same unit)* | `0.1385` `[0.1237, 0.1550]` | `< 0.001` | Yes | `6.324` rev | `0.0028` (`0.0306`) | `0.9534` (`0.6492`) |
| **Age** *(same unit)* | `0.9967` `[0.9953, 0.9983]` | `< 0.001` | Yes | `1,207.59` days | `0.0750` (`0.0256`) | `0.5172` (`0.7868`) |
| **Clone Coverage** *(same unit)* | `0.5326` `[0.5157, 0.5478]` | `< 0.001` | Yes | `0.0702` Jacc | `0.0715` (`0.0904`) | `0.5151` (`0.4541`) |
| **Readability** *(cross-unit)* | `0.6083` `[0.5935, 0.6228]` | `< 0.001` | Yes | `N/A` | `0.0809` (`0.0993`) | `0.2238` (`0.4968`) |

---

## 4. Detailed Explanation of Each Figure

### Figure 1 (Linear: [fig1_histograms.png](../figures/fig1_histograms.png)) & Figure 1b (Log/Symlog: [fig1b_histograms_log.png](../figures/fig1b_histograms_log.png))
- **Purpose:** Displays the raw, unnormalized empirical distribution (file counts per bin) for each corpus side-by-side (`Source Code` in blue `#0072B2`, `Agent Skills` in vermillion `#D55E00`).
- **Paired Linear vs. Log/Symlog Views (`D-011`, `D-014`):**
  - **Figure 1 (`fig1_histograms`, Linear):** Uses `choose_histogram_bins` on linear x-axes across all 10 panels (targeting `10–20` nonzero bins with quantile upper bounds `<=p99.5`, `<=p95`, `<=p90`, `<=p85`, `<=p80` and excluded tail annotations) so bulk shapes stay readable on raw linear scales.
  - **Figure 1b (`fig1b_histograms_log`, Log/Symlog):** Displays the **full unclipped range** across all 10 panels on logarithmic x-axes (`log` with 40 log-spaced bins when strictly positive; `symlog` with `linthresh = 10^floor(log10(min_positive))`, a separate `x=0` bar, 39 log-spaced positive bins, and an exact zero-count annotation whenever exact zeros exist, never `log10(0)`):
    - **Size - Source Code (`1–19,833` SLOC) & Size - Agent Skills (`2–30,646` tokens):** Both panels use 40 log-spaced bins (`log`), showing a near log-normal peak around `60–100` non-blank lines (plus a secondary spike at `1` line) for source code and a clean log-normal peak around `1,000–2,000` tokens for agent skills.
    - **Churn - Source Code (`1–1,466` rev) & Agent Skills (`1–188` rev):** Both panels use 40 log-spaced bins (`log`), showing heavy concentration at `1` commit (`~56%` of resolved source files vs. `~66%` of skills) alongside source code's much heavier multi-commit right tail (`mean 8.45` vs. `2.13`).
    - **Age - Source Code (`68–10,162` days, `log`, 40 bins) & Agent Skills (`0–1,813` days, `symlog`, `linthresh=1`, `x=0: 7` / `0.1%` + 39 log bins):** Source code forms a smooth log-normal peak around `10^3` (`1,084` median days), whereas agent skills peak around `10^2` (`77` median days) with a right tail reaching `1,813` days.
    - **Clone Coverage - Source Code (`0–0.984`, `symlog`, `linthresh=1e-3`, `x=0: 329` / `6.6%` + 39 log bins) & Agent Skills (`0–0.998`, `symlog`, `linthresh=1e-3`, `x=0: 1,411` / `28.2%` + 39 log bins):** Source code shows broad mid-to-high shingle overlap across `0.004–0.98` (`median = 0.043`), while unique-content skill representatives concentrate at `0` (`28.2%`) and `1/256 ≈ 0.0039` with a distinct secondary near-duplicate hump near `0.5–1.0`. Note that within-sample `N=5,000` detection underestimates corpus-wide near-duplication, and GitSkills exact copies (`~50.5%` of raw occurrences) are captured separately via `exact_copies`.
    - **Readability - Source Code (`0–9,375` cognitive complexity, `symlog`, `linthresh=1`, `x=0: 1,641` / `39.2%` + 39 log bins) & Agent Skills (`0–0.1` lexicon density, `symlog`, `linthresh=1e-4`, `x=0: 653` / `13.1%` + 39 log bins):** Source code shows a large zero-complexity spike (`39.2%`) alongside positive scores extending across four decades (`1–9,375`), while agent skills combine a `13.1%` zero-match bar with a unimodal log-scale peak near `10^-2` (`0.0076` median density).

### Figure 2 (Linear: [fig2_ecdf_ks.png](../figures/fig2_ecdf_ks.png)) & Figure 2b (Log/Symlog: [fig2b_ecdf_ks_log.png](../figures/fig2b_ecdf_ks_log.png))
- **Purpose:** Overlays both corpora on a single ECDF (`P(X <= x)`) per metric using **all finite unclipped data** (`step` curves), annotating the two-sample Kolmogorov–Smirnov statistic `D` (max vertical gap between ECDFs, marked by the dashed vertical line at `ks_D_location`), `p`-value (`alpha = 0.05`, Holm-adjusted across 5 tests), and sample sizes (`n_code`, `n_skills`). **Figure 2** renders all five metrics on linear x-axes; **Figure 2b** renders the exact same ECDFs and KS statistics on logarithmic x-axes (`log` for Size and Churn; `symlog` for Age with `linthresh=1`, Clone Coverage with `linthresh=1e-3`, and Readability with `linthresh=1e-4`) so both zero-valued spikes and multi-decade right tails remain legible (`D-014`).
- **Interpretation Rules:**
  - Because `n` is large (`4,189–5,000`), even modest differences achieve `p < 0.001` (`differs at α=0.05: yes` for all 5 metrics, and high tie fractions in discrete metrics like Churn make KS `p`-values approximate). Effect magnitude should therefore be read from **`D`**:
    - **Age (`D = 0.997`)** separates almost completely (`99.7%` gap at `270` days) because GitSkills (`2026` snapshot of a new artifact type) is orders of magnitude younger than legacy GitHub source code.
    - **Size (`D = 0.749`)** and **Readability (`D = 0.608`)** are cross-unit comparisons: their raw ECDFs reflect different measurement scales (`SLOC` vs. `tokens`; `cognitive complexity` vs. `density`), so shape comparison relies on Figure 3.
    - **Clone Coverage (`D = 0.533` at `J = 0.0078`)** shows source files are much more likely to share low/moderate shingle overlap (`0.02–0.50`) than unique-content skill representatives, even though near-duplicate rates above `tau = 0.80` are similar (`1.58%` vs. `1.34%`).
    - **Churn (`D = 0.139` at `3` revisions)** has the **smallest** KS distance of all 5 metrics: both distributions share a steep step at `1` revision, differing primarily in source code's heavier upper tail (`mean 8.45` vs. `2.13`).

### Figure 3: Min-Max Normalized Overlap & Wasserstein Distance ([fig3_minmax_wasserstein.png](../figures/fig3_minmax_wasserstein.png)) & Sensitivity Figure 3b ([fig3b_minmax_sensitivity.png](../figures/fig3b_minmax_sensitivity.png))
- **Purpose:** Scales each corpus independently onto `[0, 1]` via `(x - min) / (max - min)` (`50` shared density bins), shades the overlapping density area `min(f_code, f_skills)` in grey, and reports the normalized **Wasserstein (Earth Mover's) distance** `W` and **Overlap coefficient** (`sum_i min(p_i, q_i)`).
- **Why Both Figure 3 and Figure 3b Are Provided:**
  - **Figure 3 (Specification Headline):** Uses raw min-max normalization per `GEMINI.md`. Because every metric has extreme right-tail outliers (`19,833` SLOC, `1,466` commits, `9,375` cognitive complexity), dividing by `max - min` compresses the bulk of the distribution near `0.0–0.1` (making Churn look `0.953` overlapped and Size `W = 0.048` despite very different body shapes).
  - **Figure 3b (`log1p` Sensitivity):** Applies `log(1 + x)` before min-max normalization to reveal bulk shape differences without outlier compression:
    - **Size** separates cleanly into two distinct log-normal humps (`Overlap = 0.312`, `W = 0.282`), showing source code files concentrate lower in their log-range than skill files.
    - **Age** reveals nearly matching unimodal log-shapes (`Overlap = 0.787`, `W = 0.026`) once scaled onto `[0, 1]`, meaning their relative age shapes are similar even though their raw timescales differ by an order of magnitude (`~1,084` vs. `~77` days).
    - **Readability** highlights a clear structural contrast (`Overlap = 0.497`, `W = 0.099`): parsed source code has a massive spike at `0` cognitive complexity (`log1p(0) = 0`), whereas agent skills exhibit a broader mid-range shoulder (`0.05–0.20`) of non-zero conditional/constraint instruction density.
