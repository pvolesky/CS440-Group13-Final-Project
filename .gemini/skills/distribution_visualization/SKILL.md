---
name: distribution_visualization
description: Produce the three publication-quality figures for the MSR 2027 challenge - binned histograms (Figure 1), ECDFs with two-sample KS annotations (Figure 2), and min-max normalized overlap plots with Wasserstein distance (Figure 3) - comparing source code and agent skills across Size, Churn, Age, Clone Coverage, and Readability. Use this skill whenever a task involves matplotlib, histograms, ECDF plots, KDE or overlap shading, log-scaled bins, figure layout, colors, captions, or exporting PNG/PDF figures - even if the user just says "plot the distributions".
---

# Distribution visualization (Phase 2B)

Inputs: `data/metrics/source_code_metrics.csv`, `data/metrics/skills_metrics.csv`, and `results/comparison_stats.csv` (see `metric_comparison` for the contract and for how the statistics are computed). Never recompute statistics inside plotting code - import the functions from the comparison module so figures and tables cannot disagree.

Note: GEMINI.md's Objectives section mentions violin/box plots and KDEs, but the **Visualization section is authoritative** (histograms, ECDFs, overlap plots). Treat violin/box plots as optional extras only if the user asks.

## Script standards
- One script, `scripts/plot_distributions.py`, with `argparse`: `--metrics-dir`, `--stats`, `--out-dir figures/`, `--fig {1,2,3,all}`, `--formats png pdf`, `--dpi 300`, `--demo`, `--seed`.
- Use the `Agg` backend (headless). Deterministic output; no `plt.show()`.
- Export every figure as PNG (300 dpi) **and** PDF/vector. File names: `fig1_histograms`, `fig2_ecdf_ks`, `fig3_minmax_wasserstein`.
- Colorblind-safe palette, same in all figures: source code `#0072B2` (blue), skills `#D55E00` (vermillion). Overlap shading in grey.
- Fonts 7-9 pt at final size; target full page width about 7.2 in (two-column IEEE/ACM). Use `constrained_layout=True`.
- Title each panel with the metric and its unit, e.g. "Size (LOC | tokens)". Annotate `n` per panel. Axis labels always state the unit and any log scaling.
- `--demo` stamps a diagonal "DEMO DATA" watermark on every panel (see `metric_comparison`).

## Figure 1 - histograms of raw metrics (10 panels)
- Layout: **5 rows (metrics) x 2 columns (source code | skills)**, so the page stays legible.
- x = raw metric values in bins, y = **frequency (counts)**. Do not normalize to density here; if the two corpora have different `n`, say so in the panel annotation.
- Bin rule per metric (decide from data, write the decision in the caption):
  - strictly positive and heavy-tailed (min > 0 and p99 / median > 20): log-spaced bins `np.logspace(log10(min), log10(max), 40)` with a log x-axis, label "(log scale)";
  - contains zeros (e.g. `max_jaccard`, many-zero readability): linear bins; for heavy-tailed + zeros use a `symlog` axis or a separate zero bar, never `log10(0)`;
  - bounded metrics (`clone_coverage` in [0, 1]): linear 0-1 bins (e.g. 40).
- Use the **same bin edges for both corpora within a metric row** wherever the unit is the same (churn, age, clone coverage). For Size and Readability the units differ (LOC vs tokens; count vs density), so each column gets its own x-axis and label; do not share x.
- Keep the y-axis linear counts; if a spike dominates (e.g. many files at exactly 0 or 1), annotate it instead of switching to log y.

## Figure 2 - ECDFs with two-sample KS (5 panels)
- Layout: 2 x 3 grid, five panels for the metrics, sixth cell holds the legend and a note ("D = max vertical distance between ECDFs; test at alpha = 0.05").
- Both corpora on **one axes per metric**, step-style ECDF; use a log x-axis under the same rule as Figure 1.
- Annotate from `comparison_stats.csv`: `D`, `p` (use `p < 0.001` formatting), the **verdict** "differs at alpha = 0.05: yes/no" (also show the Holm-adjusted verdict, in smaller text, if it disagrees), and `n` for both groups.
- Draw a dashed vertical line at `ks_D_location` (where the ECDFs are furthest apart) with a small bracket showing D, when that value is available.
- For different-unit metrics (Size, Readability) the raw-axis ECDFs are still shown (they are descriptive), but add a short note under the panel "different units - see Fig. 3 for shape comparison".

```python
import numpy as np

def ecdf(x):
    x = np.sort(np.asarray(x, dtype=float)[np.isfinite(x)])
    y = np.arange(1, len(x) + 1) / len(x)
    return x, y            # plot with ax.step(x, y, where="post")
```

## Figure 3 - min-max normalized overlap (5 panels)
- Layout: 2 x 3 grid as in Figure 2.
- Normalize each distribution with its own min and max (`metric_comparison.minmax`), then draw both on [0, 1] as shared-bin density histograms or KDEs (50 bins / same bandwidth). **Shade the overlap** = the area under `min(f_code, f_skills)`.
- Annotate: Wasserstein distance on the normalized values (`wasserstein_minmax`), the overlap coefficient, and `n`. Label the axis "min-max normalized <metric>".
- If a distribution was degenerate (`minmax_degenerate`), draw a note instead of a misleading plot.
- If the log1p/winsorized sensitivity variant exists, put it in a separate figure file (`fig3b_minmax_sensitivity`), never in place of the headline.

```python
def overlap_curve(a01, b01, bins=50):
    edges = np.linspace(0, 1, bins + 1)
    fa, _ = np.histogram(a01, edges, density=True)
    fb, _ = np.histogram(b01, edges, density=True)
    mid = 0.5 * (edges[1:] + edges[:-1])
    return mid, fa, fb, np.minimum(fa, fb)    # ax.fill_between(mid, 0, np.minimum(fa, fb), step="mid", color="0.6", alpha=.5)
```

## Captions and honesty
Generate a `figures/captions.md` with a draft caption per figure that states: sample sizes, sample rounds used, snapshot dates, bin/axis rules, which metrics are cross-unit, and the alpha = 0.05 meaning. Do not write interpretive claims ("skills are more complex than code") - only descriptive ones tied to the numbers in `comparison_stats.csv`.

## Checks before you call a figure done
1. Opens at 100% zoom without overlapping labels; text legible at the target width.
2. Every panel has a metric title, unit, `n`, and the log/linear scale stated.
3. Colors match across the three figures and are distinguishable in grayscale.
4. Numbers on figures equal the numbers in `results/comparison_stats.csv` (assert this in the script).
5. Running with the same inputs and `--seed` produces identical files (PNG hash may differ by library version; compare the PDF text layer or the underlying numbers).
6. `--demo` output is watermarked and absent from `figures/` and the README.

## Memory updates
`decisions.md` (bin rules, palette, layouts, normalization variant shown), `questions.md` (extra plot types), `lessons-learned.md` (matplotlib/SciPy versions, rendering quirks), `README.md` section 4 (embed final figures when real data exists).
