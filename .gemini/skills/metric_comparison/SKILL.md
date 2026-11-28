---
name: metric_comparison
description: Compare source-code and agent-skill metric distributions statistically - two-sample Kolmogorov-Smirnov test (D statistic, alpha 0.05), min-max normalization, Wasserstein distance, overlap coefficient, multiple-testing correction, and the metrics-table contract between Phase 2A and 2B. Use this skill whenever a task involves KS test, ECDF statistics, Wasserstein or earth mover's distance, normalization, distribution overlap, effect sizes, significance, or writing scripts/compare_*.py - even if the user just says "compare the distributions".
---

# Metric comparison (Phase 2A output, Phase 2B statistics)

## Phase 2 data contract
Phase 2A writes; Phase 2B reads. Agree on this so the two phases can run in parallel.

```
data/metrics/source_code_metrics.csv
data/metrics/skills_metrics.csv
data/metrics/metrics_manifest.json     # tokenizer, lexicon_version, k/tau/num_perm, snapshot dates, seeds, sample rounds, script commit
```
One row per file; columns (NaN where a metric is unavailable; never impute):
`file_id, corpus, stratum, sample_round, sample_weight, size, size_unit, loc, tokens, churn, age_days, max_jaccard, is_near_dup, readability, readability_method, cc_per_loc`
(see the per-metric skills for the extra columns each one adds).

**Canonical metric names and sources for the five comparisons**

| metric | column | code unit | skills unit |
|---|---|---|---|
| `size` | `size` | LOC | tokens |
| `churn` | `churn` | revisions | revisions |
| `age` | `age_days` | days | days |
| `clone_coverage` | `max_jaccard` | Jaccard [0, 1] | Jaccard [0, 1] |
| `readability` | `readability` | cognitive complexity (count) | conditional+constraint density (ratio) |

**Demo mode:** while Phase 2A is unfinished, Phase 2B scripts must support `--demo`, which generates synthetic lognormal/beta data with the same columns and stamps every figure with a large "DEMO DATA" watermark. Demo output must never be written into `results/` or `figures/` without that watermark.

## What each test can legitimately say
- **Same unit** (`churn`, `age`, `clone_coverage`): raw KS and raw Wasserstein are interpretable (revisions, days, Jaccard).
- **Different units** (`size`: LOC vs tokens; `readability`: count vs density): raw KS/Wasserstein are *not* interpretable as distances. Report them only with the min-max normalized values (shape comparison) and label the figure accordingly. For `size`, additionally compare `loc` vs `loc` and `tokens` vs `tokens` using the secondary columns from `size_and_tokenization`; for `readability`, compare `cc_per_loc` supplementarily.
- **Weights:** if allocation was not proportional, rows carry `sample_weight`. `scipy.stats.ks_2samp` ignores weights; either use proportional allocation (preferred, so weights are ~constant) or resample rows with probability proportional to weight before testing, and say which was done. `wasserstein_distance` accepts `u_weights`/`v_weights`.

## Core functions
```python
import numpy as np
from scipy import stats

ALPHA = 0.05

def clean(x):
    x = np.asarray(x, dtype=float)
    return x[np.isfinite(x)]

def minmax(x):
    """Scale one distribution to [0, 1] with its own min and max. Returns (scaled, degenerate_flag)."""
    x = clean(x)
    lo, hi = x.min(), x.max()
    if hi == lo:
        return np.zeros_like(x), True
    return (x - lo) / (hi - lo), False

def overlap_coefficient(a01, b01, bins=50):
    """Shared-bin overlap of two [0,1] samples: sum of min(p_i, q_i). 1 = identical, 0 = disjoint."""
    edges = np.linspace(0.0, 1.0, bins + 1)
    pa, _ = np.histogram(a01, edges)
    pb, _ = np.histogram(b01, edges)
    return float(np.minimum(pa / pa.sum(), pb / pb.sum()).sum())

def holm(pvals):
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (len(p) - rank) * p[idx])
        adj[idx] = min(1.0, running)
    return adj

def compare(code, skills, same_unit: bool):
    a, b = clean(code), clean(skills)
    ks = stats.ks_2samp(a, b, alternative="two-sided", method="auto")
    a01, a_deg = minmax(a)
    b01, b_deg = minmax(b)
    return {
        "n_code": len(a), "n_skills": len(b),
        "ks_D": float(ks.statistic), "ks_p": float(ks.pvalue),
        "ks_D_location": float(getattr(ks, "statistic_location", np.nan)),   # SciPy >= 1.10
        "differs_alpha05": bool(ks.pvalue < ALPHA),
        "wasserstein_raw": float(stats.wasserstein_distance(a, b)) if same_unit else np.nan,
        "wasserstein_minmax": float(stats.wasserstein_distance(a01, b01)),
        "overlap_coef": overlap_coefficient(a01, b01),
        "minmax_degenerate": a_deg or b_deg,
    }
```

## Rules for the results table
Write `results/comparison_stats.csv` with one row per metric: the dict above plus `ks_p_holm` (Holm adjustment across the 5 tests), `differs_alpha05_holm`, `same_unit`, `notes`.

1. **The spec's "95% confidence" means the KS test at alpha = 0.05** (reject H0 "same distribution" when p < 0.05). It is not a confidence interval; say "differs at alpha = 0.05" in figures and text.
2. **With n of about 5000 per group, almost any difference is "significant".** Always report and plot the effect size **D** (and Wasserstein/overlap) alongside the verdict; interpret D, not p. Do not invent thresholds like "D > 0.2 is large".
3. **Ties and discrete data** (churn, many-zero readability, `max_jaccard = 0` or 1 spikes): `ks_2samp`'s p-values assume continuous data and are only approximate with ties. Note this in the table's `notes` column when more than ~5% of values are tied.
4. **Min-max** uses each distribution's own min and max (the spec's approach), which makes units comparable but lets one outlier squash the bulk toward 0 for heavy-tailed metrics. Keep that as the headline, and add a clearly labeled sensitivity variant (log1p before min-max, or winsorize at the 99th percentile). Never replace the headline silently.
5. Degenerate (constant) distributions: set `minmax_degenerate = True`, report `NaN`-safe results, and surface the problem.
6. Optional `--bootstrap B` (default 1000, seeded): percentile 95% intervals for D and Wasserstein by resampling both groups; report them as uncertainty of the *estimates*, separately from the KS verdict.
7. Compare **within the same sample round**, or state the pooling rule when combining Sample 1 and 2.
8. Never drop NaN rows silently: store `n_code`, `n_skills`, and the dropped counts per metric.

## Tests
- Same sample against itself: `D = 0`, `p = 1`, Wasserstein = 0, overlap = 1.
- `Normal(0, 1)` vs `Normal(2, 1)`, n = 5000 each, fixed seed: `D` is large, `differs_alpha05 = True`, `wasserstein_raw` is about 2.
- Multiplying one sample by 1000 changes `wasserstein_raw` and `ks_D` (the raw ECDFs move apart) but leaves `wasserstein_minmax` and `overlap_coef` unchanged, because each sample is min-max scaled with its own range. This is exactly why raw tests are invalid across different units.
- Holm: `holm([0.01, 0.04, 0.03, 0.2, 0.5])` returns adjusted values that are all >= the inputs and <= 1, and preserve the ordering.
- Constant array input returns the degenerate flag without raising.

## Memory updates
`decisions.md` (alpha, Holm, min-max variant, weights policy, which metrics are same-unit), `questions.md` (supplementary like-for-like comparisons), `lessons-learned.md` (tie behavior, SciPy version), `references.md` (SciPy version).
