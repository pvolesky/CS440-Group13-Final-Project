# Figure Captions

- **Snapshot dates:** GitSkills = `2026-07-24`; TheStack = `2023-03-01`.
- **Cross-unit metrics:** Size (`non-blank LOC` vs. `tokens`) and Readability (`cognitive complexity` vs. `conditional+constraint density`).
- **Statistical note:** "95% confidence" indicates a two-sample Kolmogorov-Smirnov test at `alpha = 0.05` (with Holm adjustment across the 5 tests).

## Figure 1 (`fig1_histograms`)
Raw per-file binned histograms (counts) on linear x-axes across the five metrics for Source Code (`#0072B2`) and Agent Skills (`#D55E00`). Binning rules: size/Source Code: 16 bins ≤945 (16 nz); size/Agent Skills: 16 bins ≤15,227 (16 nz); churn/Source Code: 13 bins ≤13 (13 nz); churn/Agent Skills: 19 bins ≤19 (19 nz); age/Source Code: 20 bins ≤10,162 (14 nz); age/Agent Skills: 16 bins ≤253 (16 nz); clone_coverage/Source Code: 20 bins ≤0.984 (20 nz); clone_coverage/Agent Skills: 16 bins ≤0.035 (10 nz); readability/Source Code: 20 bins ≤20 (20 nz); readability/Agent Skills: 16 bins ≤0.033 (16 nz).

## Figure 1b (`fig1b_histograms_log`)
Log/symlog-scaled raw per-file binned histograms (counts) across the full unclipped ranges of all five metrics (`log` when strictly positive; `symlog` with a separate `x=0` bar when exact zeros exist). Binning rules: size/Source Code: log 40; size/Agent Skills: log 40; churn/Source Code: log 40; churn/Agent Skills: log 40; age/Source Code: log 40; age/Agent Skills: symlog 0+39 (linthresh=1, x=0: 7); clone_coverage/Source Code: symlog 0+39 (linthresh=0.001, x=0: 329); clone_coverage/Agent Skills: symlog 0+39 (linthresh=0.001, x=0: 1,411); readability/Source Code: symlog 0+39 (linthresh=1, x=0: 1,641); readability/Agent Skills: symlog 0+39 (linthresh=0.0001, x=0: 653).

## Figure 2 (`fig2_ecdf_ks`)
Empirical cumulative distribution functions (ECDFs) on linear x-axes with two-sample KS `D` statistics, `p`-values at `alpha = 0.05`, and dashed lines at `ks_D_location`.

## Figure 2b (`fig2b_ecdf_ks_log`)
Log/symlog-scaled empirical cumulative distribution functions (ECDFs) across the same unclipped distributions and two-sample KS annotations as Figure 2 (`log` for Size and Churn; `symlog` for Age, Clone Coverage, and Readability).

## Figure 3 (`fig3_minmax_wasserstein`)
Per-corpus min-max normalized density histograms (50 bins on `[0, 1]`) with shaded overlap (`min(f_code, f_skills)`), normalized Wasserstein distance `W`, and overlap coefficient.

## Figure 3b (`fig3b_minmax_sensitivity`)
`log1p` + per-corpus min-max normalized density histograms (50 bins on `[0, 1]`) with shaded overlap, normalized Wasserstein distance `W`, and overlap coefficient (`comparison_stats_minmax_log1p.csv`).

## Summary Statistics (`comparison_stats.csv`)
        metric  n_code  n_skills     ks_D         ks_p    ks_p_holm  wasserstein_raw  wasserstein_minmax  overlap_coef
          size    5000      5000 0.748800 0.000000e+00 0.000000e+00              NaN            0.048321      0.374400
         churn    4472      5000 0.138545 5.850586e-40 5.850586e-40         6.324441            0.002765      0.953448
           age    4472      5000 0.996740 0.000000e+00 0.000000e+00      1207.593693            0.074959      0.517164
clone_coverage    4999      5000 0.532565 0.000000e+00 0.000000e+00         0.070248            0.071499      0.515076
   readability    4189      5000 0.608260 0.000000e+00 0.000000e+00              NaN            0.080930      0.223782
