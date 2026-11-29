"""Phase 2B visualization generator for Figures 1-3 (Decisions D-009, D-011, D-014).

Implements `.gemini/skills/distribution_visualization/SKILL.md`:
- Figure 1 (`fig1_histograms`): 5x2 raw binned histograms, linear scale (10 panels)
- Figure 1b (`fig1b_histograms_log`): 5x2 raw binned histograms, log/symlog scale (10 panels)
- Figure 2 (`fig2_ecdf_ks`): 2x3 ECDFs with two-sample KS annotations, linear scale (5 panels + legend)
- Figure 2b (`fig2b_ecdf_ks_log`): 2x3 ECDFs with two-sample KS annotations, log/symlog scale (5 panels + legend)
- Figure 3 (`fig3_minmax_wasserstein`): 2x3 min-max normalized overlap plots (5 panels + legend)
- Figure 3b (`fig3b_minmax_sensitivity`): log1p + min-max sensitivity variant
- `figures/captions.md`: descriptive captions tied to `comparison_stats.csv`
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, NullFormatter, SymmetricalLogLocator
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_metrics import (
    METRICS_SPEC,
    MetricSpec,
    clean,
    generate_demo_frames,
    load_metric_frames,
    metric_series,
    minmax,
    run_comparisons,
)

COLOR_CODE = "#0072B2"
COLOR_SKILLS = "#D55E00"
COLOR_OVERLAP = "0.6"
FIG1_LOG_METRICS = {"size", "churn", "age", "clone_coverage", "readability"}
FIG2_LOG_METRICS = {"size", "churn", "age", "clone_coverage", "readability"}


def _configure_rcparams() -> None:
    plt.rcParams.update(
        {
            "font.size": 8,
            "axes.titlesize": 8.5,
            "axes.labelsize": 7.5,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7.5,
            "figure.titlesize": 9.5,
        }
    )


def ecdf(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    arr = np.sort(clean(x))
    y = np.arange(1, len(arr) + 1) / len(arr)
    return arr, y


def overlap_curve(a01: np.ndarray, b01: np.ndarray, bins: int = 50):
    edges = np.linspace(0.0, 1.0, bins + 1)
    fa, _ = np.histogram(a01, edges, density=True)
    fb, _ = np.histogram(b01, edges, density=True)
    mid = 0.5 * (edges[1:] + edges[:-1])
    return mid, fa, fb, np.minimum(fa, fb)


def choose_histogram_bins(
    values: np.ndarray,
    *,
    keep_log_full: bool = False,
) -> tuple[np.ndarray, bool, float, int, float | None]:
    """Choose histogram bins targeting 10-20 nonzero populated buckets.

    For `keep_log_full=True` (strictly positive panels of log-scaled metrics
    such as Size and Age), keeps the full-range 40-bin log-spaced histogram.
    Otherwise zooms `hi` to the highest quantile in
    `[100, 99.5, 99, 98, 95, 90, 85, 80]` where 10-20 bins are nonzero and
    the bulk distribution is spread across the bins rather than collapsed into
    one bar with single-point outliers.

    Returns `(edges, use_log_x, hi_val, tail_count, zoom_quantile)`.
    """
    vals = clean(values)
    lo, hi_full = float(vals.min()), float(vals.max())
    if lo == hi_full:
        return np.linspace(lo - 0.5, hi_full + 0.5, 11), False, hi_full, 0, None

    if keep_log_full and lo > 0:
        edges = np.logspace(np.log10(lo), np.log10(hi_full), 41)
        return edges, True, hi_full, 0, None

    is_int = bool(np.all(np.isclose(vals, np.round(vals))))
    fallback: tuple[np.ndarray, float, int, float | None] | None = None

    for q in (100.0, 99.5, 99.0, 98.0, 95.0, 90.0, 85.0, 80.0):
        hi = float(np.percentile(vals, q))
        if hi <= lo:
            continue
        sub = vals[(vals >= lo) & (vals <= hi)]
        if len(sub) == 0:
            continue

        candidate_edges: list[np.ndarray] = []
        if is_int and 9 <= (hi - lo) <= 20:
            candidate_edges.append(np.arange(lo - 0.5, round(hi) + 1.5, 1.0))
        for nb in (16, 18, 20, 14, 12):
            if is_int and (hi - lo) < nb:
                continue
            candidate_edges.append(np.linspace(lo, hi, nb + 1))

        for edges in candidate_edges:
            counts, _ = np.histogram(sub, bins=edges)
            nz = int((counts > 0).sum())
            if not (10 <= nz <= 20):
                continue
            significant_bins = int((counts >= max(2, 0.005 * len(sub))).sum())
            unit_int_bins = is_int and np.allclose(np.diff(edges), 1.0)
            max_share = float(counts.max() / len(sub))
            tail_n = int((vals > hi).sum())
            zoom_q = None if q == 100.0 else q
            if fallback is None and (unit_int_bins or max_share <= 0.75):
                fallback = (edges, hi, tail_n, zoom_q)
            if significant_bins >= 8 and (unit_int_bins or max_share <= 0.55):
                return edges, False, hi, tail_n, zoom_q

    if fallback is not None:
        return fallback[0], False, fallback[1], fallback[2], fallback[3]

    hi = float(np.percentile(vals, 95.0))
    if hi <= lo:
        hi = hi_full
    edges = np.linspace(lo, hi, 17)
    return edges, False, hi, int((vals > hi).sum()), (None if hi == hi_full else 95.0)


def _symlog_linthresh(values: np.ndarray) -> float | None:
    """Return largest power of 10 <= min positive value, or None if no positive values."""
    vals = clean(values)
    pos = vals[vals > 0]
    if len(pos) == 0:
        return None
    return float(10.0 ** np.floor(np.log10(float(pos.min()))))


def _style_symlog_x(
    ax,
    linthresh: float,
    hi: float,
    *,
    linscale: float = 0.50,
    max_ticks: int = 6,
    right_mult: float = 1.25,
) -> None:
    """Apply clean symlog x-axis scaling with non-overlapping decade ticks."""
    ax.set_xscale("symlog", linthresh=linthresh, linscale=linscale)
    min_exp = int(round(np.log10(linthresh)))
    max_exp = max(min_exp, int(np.floor(np.log10(hi * right_mult))))
    exps = list(range(min_exp, max_exp + 1))
    step = 1
    while len(exps[::step]) + 1 > max_ticks:
        step += 1
    chosen_exps = exps[::step]
    ax.xaxis.set_major_locator(FixedLocator([0.0] + [10.0 ** e for e in chosen_exps]))
    if step == 1:
        ax.xaxis.set_minor_locator(
            SymmetricalLogLocator(base=10, linthresh=linthresh, subs=np.arange(2, 10))
        )
    else:
        skipped = [10.0 ** e for e in exps if e not in set(chosen_exps)]
        if skipped:
            ax.xaxis.set_minor_locator(FixedLocator(skipped))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlim(left=-0.12 * linthresh, right=hi * right_mult)


def _format_bound(x: float) -> str:
    if abs(x) >= 100 or np.isclose(x, round(x)):
        return f"{x:,.0f}"
    if abs(x) >= 1:
        return f"{x:.2f}"
    return f"{x:.3f}"


def _add_demo_watermark(ax) -> None:
    ax.text(
        0.5,
        0.5,
        "DEMO DATA",
        transform=ax.transAxes,
        fontsize=18,
        color="gray",
        alpha=0.28,
        ha="center",
        va="center",
        rotation=30,
        fontweight="bold",
        zorder=10,
    )


def _format_p(p: float) -> str:
    if not np.isfinite(p):
        return "p = N/A"
    if p < 0.001:
        return "p < 0.001"
    return f"p = {p:.3f}"


def _save_fig(fig, out_dir: Path, stem: str, formats: list[str], dpi: int) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for fmt in formats:
        fig.savefig(out_dir / f"{stem}.{fmt}", dpi=dpi)
    plt.close(fig)


def plot_fig1_histograms(
    code_df: pd.DataFrame,
    skills_df: pd.DataFrame,
    out_dir: Path,
    formats: list[str],
    dpi: int,
    demo: bool,
    log_scale: bool = False,
) -> list[str]:
    fig, axes = plt.subplots(5, 2, figsize=(7.2, 8.8), constrained_layout=True)
    bin_notes: list[str] = []

    for row_idx, spec in enumerate(METRICS_SPEC):
        a = clean(metric_series(code_df, spec.column))
        b = clean(metric_series(skills_df, spec.column))
        row_use_log = log_scale and spec.key in FIG1_LOG_METRICS and len(a) > 0 and len(b) > 0

        for col_idx, (vals, cname, color, unit) in enumerate(
            [
                (a, "Source Code", COLOR_CODE, spec.code_unit),
                (b, "Agent Skills", COLOR_SKILLS, spec.skills_unit),
            ]
        ):
            ax = axes[row_idx, col_idx]
            if len(vals) == 0:
                ax.text(
                    0.5,
                    0.5,
                    "Pending data\n(awaiting dataset / history source)",
                    transform=ax.transAxes,
                    ha="center",
                    va="center",
                    fontsize=7.5,
                    color="0.4",
                )
                ax.set_title(f"{spec.label} - {cname} (n=0)")
                ax.set_xlabel(unit)
                ax.set_ylabel("Count")
                if demo:
                    _add_demo_watermark(ax)
                continue

            lo, hi_full = float(vals.min()), float(vals.max())
            linthresh = _symlog_linthresh(vals) if (row_use_log and lo == 0.0) else None
            pos = vals[vals > 0] if linthresh is not None else np.array([], dtype=float)
            min_pos = float(pos.min()) if len(pos) > 0 else 0.0
            use_symlog = row_use_log and lo == 0.0 and linthresh is not None and hi_full > min_pos

            if use_symlog:
                n_zero = int((vals == 0).sum())
                log_edges = np.logspace(np.log10(min_pos), np.log10(hi_full), 40)
                ax.hist(pos, bins=log_edges, color=color, alpha=0.85, edgecolor="white", linewidth=0.3)

                linscale = 0.50
                decades = max(np.log10(hi_full) - np.log10(min_pos), 0.5)
                bin_dec = decades / (len(log_edges) - 1)
                zero_w = linthresh * float(np.clip(bin_dec / linscale, 0.18, 0.45))
                ax.bar(
                    0.0,
                    n_zero,
                    width=zero_w,
                    align="edge",
                    color=color,
                    alpha=0.85,
                    edgecolor="white",
                    linewidth=0.3,
                )
                _style_symlog_x(ax, linthresh=linthresh, hi=hi_full, linscale=linscale, max_ticks=6, right_mult=1.25)
                ax.set_title(f"{spec.label} - {cname} (n={len(vals):,})")
                ax.set_xlabel(f"{unit} (symlog scale)")
                ax.set_ylabel("Files (count)")
                zero_pct = 100.0 * n_zero / len(vals)
                ax.text(
                    0.97,
                    0.95,
                    f"x=0: {n_zero:,} ({zero_pct:.1f}%)",
                    transform=ax.transAxes,
                    ha="right",
                    va="top",
                    fontsize=6.2,
                    bbox=dict(boxstyle="round,pad=0.2", facecolor="white", alpha=0.85, edgecolor="0.8"),
                )
                bin_desc = f"symlog 0+39 (linthresh={linthresh:g}, x=0: {n_zero:,})"
                bin_notes.append(f"{spec.key}/{cname}: {bin_desc}")
                if demo:
                    _add_demo_watermark(ax)
                continue

            edges, is_log, hi_val, tail_n, zoom_q = choose_histogram_bins(
                vals, keep_log_full=(row_use_log and lo > 0)
            )
            plot_vals = vals if is_log else vals[vals <= hi_val]
            counts, _ = np.histogram(plot_vals, bins=edges)
            nz_bins = int((counts > 0).sum())

            ax.hist(plot_vals, bins=edges, color=color, alpha=0.85, edgecolor="white", linewidth=0.3)
            if is_log:
                ax.set_xscale("log")
            scale_lbl = " (log scale)" if is_log else (f" (≤p{zoom_q:g})" if zoom_q is not None else "")
            ax.set_title(f"{spec.label} - {cname} (n={len(vals):,})")
            ax.set_xlabel(f"{unit}{scale_lbl}")
            ax.set_ylabel("Files (count)")

            if tail_n > 0:
                tail_pct = 100.0 * tail_n / len(vals)
                ax.text(
                    0.97,
                    0.95,
                    f">{_format_bound(hi_val)}: {tail_n:,} ({tail_pct:.1f}%)",
                    transform=ax.transAxes,
                    ha="right",
                    va="top",
                    fontsize=6.2,
                    bbox=dict(boxstyle="round,pad=0.2", facecolor="white", alpha=0.85, edgecolor="0.8"),
                )

            bin_desc = "log 40" if is_log else f"{len(edges)-1} bins ≤{_format_bound(hi_val)} ({nz_bins} nz)"
            bin_notes.append(f"{spec.key}/{cname}: {bin_desc}")
            if demo:
                _add_demo_watermark(ax)

    stem = "fig1b_histograms_log" if log_scale else "fig1_histograms"
    title = (
        "Figure 1b: Raw Metric Distributions by File — Log/Symlog Scale (Source Code vs. Agent Skills)"
        if log_scale
        else "Figure 1: Raw Metric Distributions by File (Source Code vs. Agent Skills)"
    )
    fig.suptitle(title)
    _save_fig(fig, out_dir, stem, formats, dpi)
    return bin_notes


def plot_fig2_ecdf_ks(
    code_df: pd.DataFrame,
    skills_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    out_dir: Path,
    formats: list[str],
    dpi: int,
    demo: bool,
    log_scale: bool = False,
) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 4.8), constrained_layout=True)
    axes_flat = axes.ravel()
    stats_by_key = stats_df.set_index("metric").to_dict(orient="index")

    for idx, spec in enumerate(METRICS_SPEC):
        ax = axes_flat[idx]
        st = stats_by_key[spec.key]
        a = clean(metric_series(code_df, spec.column))
        b = clean(metric_series(skills_df, spec.column))

        # Consistency assertion against comparison_stats.csv
        assert int(st["n_code"]) == len(a) and int(st["n_skills"]) == len(b), (
            f"Count mismatch on {spec.key}: stats=({st['n_code']}, {st['n_skills']}) vs data=({len(a)}, {len(b)})"
        )

        combined = np.concatenate([a, b]) if (len(a) + len(b)) > 0 else np.array([])
        scale_mode = "linear"
        if log_scale and len(combined) >= 2:
            c_min = float(combined.min())
            c_med = float(np.median(combined))
            c_p99 = float(np.percentile(combined, 99))
            want_log = spec.key in FIG2_LOG_METRICS or (
                not spec.bounded_01 and c_min > 0 and c_med > 0 and (c_p99 / c_med) > 20.0
            )
            if want_log:
                if c_min > 0:
                    scale_mode = "log"
                else:
                    linthresh = _symlog_linthresh(combined)
                    hi_full = float(combined.max())
                    if linthresh is not None and hi_full > linthresh:
                        scale_mode = "symlog"

        if len(a) > 0:
            xa, ya = ecdf(a)
            ax.step(xa, ya, where="post", color=COLOR_CODE, linewidth=1.3, label="Source Code")
        if len(b) > 0:
            xb, yb = ecdf(b)
            ax.step(xb, yb, where="post", color=COLOR_SKILLS, linewidth=1.3, label="Agent Skills")

        if scale_mode == "log" and len(combined) > 0 and float(combined.min()) > 0:
            ax.set_xscale("log")
        elif scale_mode == "symlog":
            linthresh = _symlog_linthresh(combined)
            hi_full = float(combined.max())
            assert linthresh is not None
            decades = np.log10(hi_full) - np.log10(linthresh)
            linscale = 0.85 if decades > 5 else 0.55
            _style_symlog_x(ax, linthresh=linthresh, hi=hi_full, linscale=linscale, max_ticks=6, right_mult=1.4)

        d_loc = st["ks_D_location"]
        if np.isfinite(d_loc) and (scale_mode != "log" or d_loc > 0):
            ax.axvline(d_loc, color="0.35", linestyle="--", linewidth=0.9)

        if np.isfinite(st["ks_D"]):
            verdict = "yes" if bool(st["differs_alpha05"]) else "no"
            ann = (
                f"D = {st['ks_D']:.3f}, {_format_p(st['ks_p'])}\n"
                f"differs at α=0.05: {verdict}\n"
                f"n_code={len(a):,}, n_skills={len(b):,}"
            )
            if bool(st["differs_alpha05"]) != bool(st["differs_alpha05_holm"]):
                h_v = "yes" if bool(st["differs_alpha05_holm"]) else "no"
                ann += f"\n(Holm: {h_v})"
        else:
            ann = f"Comparison pending\nn_code={len(a):,}, n_skills={len(b):,}"

        ax.text(
            0.97,
            0.06,
            ann,
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=6.5,
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.85, edgecolor="0.8"),
        )

        unit_str = spec.code_unit if spec.same_unit else f"{spec.code_unit} | {spec.skills_unit}"
        scale_str = "" if scale_mode == "linear" else f" ({scale_mode})"
        ax.set_title(spec.label)
        ax.set_xlabel(f"{unit_str}{scale_str}" + ("" if spec.same_unit else "\n(diff. units - see Fig. 3)"))
        ax.set_ylabel("ECDF")
        ax.set_ylim(0.0, 1.02)
        if demo:
            _add_demo_watermark(ax)

    # 6th cell: Legend & methodological note
    leg_ax = axes_flat[5]
    leg_ax.axis("off")
    handles = [
        plt.Line2D([0], [0], color=COLOR_CODE, lw=1.8, label="Source Code (TheStack)"),
        plt.Line2D([0], [0], color=COLOR_SKILLS, lw=1.8, label="Agent Skills (GitSkills)"),
        plt.Line2D([0], [0], color="0.35", lw=1.0, ls="--", label="KS D location"),
    ]
    leg_ax.legend(handles=handles, loc="center", frameon=True)
    leg_ax.text(
        0.5,
        0.18,
        "D = max vertical distance between ECDFs.\nTwo-sample KS test at α = 0.05\n(Holm-adjusted across 5 metrics).",
        ha="center",
        va="center",
        fontsize=7,
        color="0.25",
    )

    stem = "fig2b_ecdf_ks_log" if log_scale else "fig2_ecdf_ks"
    title = (
        "Figure 2b: Empirical Cumulative Distribution Functions & Two-Sample KS Tests (Log/Symlog Scale)"
        if log_scale
        else "Figure 2: Empirical Cumulative Distribution Functions & Two-Sample KS Tests"
    )
    fig.suptitle(title)
    _save_fig(fig, out_dir, stem, formats, dpi)


def plot_fig3_minmax(
    code_df: pd.DataFrame,
    skills_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    out_dir: Path,
    formats: list[str],
    dpi: int,
    demo: bool,
    log1p_minmax: bool = False,
) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 4.8), constrained_layout=True)
    axes_flat = axes.ravel()
    stats_by_key = stats_df.set_index("metric").to_dict(orient="index")

    for idx, spec in enumerate(METRICS_SPEC):
        ax = axes_flat[idx]
        st = stats_by_key[spec.key]
        a = clean(metric_series(code_df, spec.column))
        b = clean(metric_series(skills_df, spec.column))

        assert int(st["n_code"]) == len(a) and int(st["n_skills"]) == len(b)

        a_t = np.log1p(np.maximum(a, 0.0)) if log1p_minmax else a
        b_t = np.log1p(np.maximum(b, 0.0)) if log1p_minmax else b
        a01, a_deg = minmax(a_t)
        b01, b_deg = minmax(b_t)

        if len(a01) == 0 or len(b01) == 0 or bool(st["minmax_degenerate"]) or a_deg or b_deg:
            # Still draw available single-corpus curve if non-degenerate
            if len(b01) > 0 and not b_deg:
                edges = np.linspace(0, 1, 51)
                fb, _ = np.histogram(b01, edges, density=True)
                mid = 0.5 * (edges[1:] + edges[:-1])
                ax.step(mid, fb, where="mid", color=COLOR_SKILLS, lw=1.2)
            ax.text(
                0.5,
                0.65,
                f"Comparison pending / degenerate\nn_code={len(a):,}, n_skills={len(b):,}",
                transform=ax.transAxes,
                ha="center",
                va="center",
                fontsize=7,
                color="0.35",
            )
        else:
            mid, fa, fb, ov_curve = overlap_curve(a01, b01, bins=50)
            ax.step(mid, fa, where="mid", color=COLOR_CODE, lw=1.2, label="Source Code")
            ax.step(mid, fb, where="mid", color=COLOR_SKILLS, lw=1.2, label="Agent Skills")
            ax.fill_between(mid, 0, ov_curve, step="mid", color=COLOR_OVERLAP, alpha=0.5)

            ann = (
                f"W = {st['wasserstein_minmax']:.3f}\n"
                f"Overlap = {st['overlap_coef']:.3f}\n"
                f"n_code={len(a):,}, n_skills={len(b):,}"
            )
            ax.text(
                0.97,
                0.95,
                ann,
                transform=ax.transAxes,
                ha="right",
                va="top",
                fontsize=6.5,
                bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.85, edgecolor="0.8"),
            )

        prefix = "log1p min-max" if log1p_minmax else "min-max"
        unit_str = spec.code_unit if spec.same_unit else f"{spec.code_unit} | {spec.skills_unit}"
        title_str = f"{spec.label}\n({unit_str})" if len(unit_str) > 16 else f"{spec.label} ({unit_str})"
        ax.set_title(title_str)
        ax.set_xlabel(f"{prefix} normalized {spec.label.lower()}")
        ax.set_ylabel("Density")
        ax.set_xlim(0.0, 1.0)
        if demo:
            _add_demo_watermark(ax)

    leg_ax = axes_flat[5]
    leg_ax.axis("off")
    handles = [
        plt.Line2D([0], [0], color=COLOR_CODE, lw=1.8, label="Source Code (TheStack)"),
        plt.Line2D([0], [0], color=COLOR_SKILLS, lw=1.8, label="Agent Skills (GitSkills)"),
        plt.Rectangle((0, 0), 1, 1, facecolor=COLOR_OVERLAP, alpha=0.5, label="Overlap region"),
    ]
    leg_ax.legend(handles=handles, loc="center", frameon=True)
    leg_ax.text(
        0.5,
        0.18,
        "W = Wasserstein distance on [0, 1]\nmin-max normalized distributions.\nOverlap = shared density area.",
        ha="center",
        va="center",
        fontsize=7,
        color="0.25",
    )

    stem = "fig3b_minmax_sensitivity" if log1p_minmax else "fig3_minmax_wasserstein"
    title = (
        "Figure 3b: log1p + Min-Max Normalized Overlap & Wasserstein Distance (Sensitivity)"
        if log1p_minmax
        else "Figure 3: Min-Max Normalized Distribution Overlap & Wasserstein Distance"
    )
    fig.suptitle(title)
    _save_fig(fig, out_dir, stem, formats, dpi)


def write_captions(
    out_dir: Path,
    stats_df: pd.DataFrame,
    manifest: dict[str, Any],
    bin_notes: list[str],
    demo: bool,
    bin_notes_log: list[str] | None = None,
) -> None:
    tag = " [DEMO SYNTHETIC DATA]" if demo else ""
    skills_snap = manifest.get("skills_snapshot_date", "2026-07-24")
    code_snap = manifest.get("code_snapshot_date", "2023-03-01")

    lines = [
        f"# Figure Captions{tag}",
        "",
        f"- **Snapshot dates:** GitSkills = `{skills_snap}`; TheStack = `{code_snap}`.",
        f"- **Cross-unit metrics:** Size (`non-blank LOC` vs. `tokens`) and Readability (`cognitive complexity` vs. `conditional+constraint density`).",
        "- **Statistical note:** \"95% confidence\" indicates a two-sample Kolmogorov-Smirnov test at `alpha = 0.05` (with Holm adjustment across the 5 tests).",
        "",
        "## Figure 1 (`fig1_histograms`)",
        f"Raw per-file binned histograms (counts) on linear x-axes across the five metrics for Source Code (`#0072B2`) and Agent Skills (`#D55E00`). Binning rules: {'; '.join(bin_notes) if bin_notes else 'linear per metric'}.",
        "",
        "## Figure 1b (`fig1b_histograms_log`)",
        f"Log/symlog-scaled raw per-file binned histograms (counts) across the full unclipped ranges of all five metrics (`log` when strictly positive; `symlog` with a separate `x=0` bar when exact zeros exist). Binning rules: {'; '.join(bin_notes_log) if bin_notes_log else 'log/symlog per metric'}.",
        "",
        "## Figure 2 (`fig2_ecdf_ks`)",
        "Empirical cumulative distribution functions (ECDFs) on linear x-axes with two-sample KS `D` statistics, `p`-values at `alpha = 0.05`, and dashed lines at `ks_D_location`.",
        "",
        "## Figure 2b (`fig2b_ecdf_ks_log`)",
        "Log/symlog-scaled empirical cumulative distribution functions (ECDFs) across the same unclipped distributions and two-sample KS annotations as Figure 2 (`log` for Size and Churn; `symlog` for Age, Clone Coverage, and Readability).",
        "",
        "## Figure 3 (`fig3_minmax_wasserstein`)",
        "Per-corpus min-max normalized density histograms (50 bins on `[0, 1]`) with shaded overlap (`min(f_code, f_skills)`), normalized Wasserstein distance `W`, and overlap coefficient.",
        "",
        "## Figure 3b (`fig3b_minmax_sensitivity`)",
        "`log1p` + per-corpus min-max normalized density histograms (50 bins on `[0, 1]`) with shaded overlap, normalized Wasserstein distance `W`, and overlap coefficient (`comparison_stats_minmax_log1p.csv`).",
        "",
        "## Summary Statistics (`comparison_stats.csv`)",
        stats_df[
            [
                "metric",
                "n_code",
                "n_skills",
                "ks_D",
                "ks_p",
                "ks_p_holm",
                "wasserstein_raw",
                "wasserstein_minmax",
                "overlap_coef",
            ]
        ].to_string(index=False),
        "",
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "captions.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Figures 1-3 (and log variants 1b-3b) for metric distributions.")
    parser.add_argument("--metrics-dir", type=Path, default=Path("data/metrics"))
    parser.add_argument("--stats", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--fig", choices=["1", "2", "3", "all"], default="all")
    parser.add_argument("--formats", nargs="+", default=["png", "pdf"])
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--demo-n", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    _configure_rcparams()
    out_dir = args.out_dir or (Path("figures/demo") if args.demo else Path("figures"))

    if args.demo:
        code_df, skills_df = generate_demo_frames(n=args.demo_n, seed=args.seed)
        stats_df = run_comparisons(code_df, skills_df, bootstrap_n=0, seed=args.seed)
        sens_df = run_comparisons(code_df, skills_df, log1p_minmax=True, bootstrap_n=0, seed=args.seed)
        manifest: dict[str, Any] = {}
    else:
        code_df, skills_df, _ = load_metric_frames(args.metrics_dir)
        stats_path = args.stats or Path("results/comparison_stats.csv")
        if stats_path.exists():
            stats_df = pd.read_csv(stats_path)
        else:
            stats_df = run_comparisons(code_df, skills_df, bootstrap_n=0, seed=args.seed)
        sens_path = stats_path.parent / "comparison_stats_minmax_log1p.csv"
        if sens_path.exists():
            sens_df = pd.read_csv(sens_path)
        else:
            sens_df = run_comparisons(code_df, skills_df, log1p_minmax=True, bootstrap_n=0, seed=args.seed)
        man_path = args.metrics_dir / "metrics_manifest.json"
        manifest = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {}

    bin_notes_linear: list[str] = []
    bin_notes_log: list[str] = []
    if args.fig in ("1", "all"):
        bin_notes_linear = plot_fig1_histograms(
            code_df, skills_df, out_dir, args.formats, args.dpi, args.demo, log_scale=False
        )
        bin_notes_log = plot_fig1_histograms(
            code_df, skills_df, out_dir, args.formats, args.dpi, args.demo, log_scale=True
        )
    if args.fig in ("2", "all"):
        plot_fig2_ecdf_ks(code_df, skills_df, stats_df, out_dir, args.formats, args.dpi, args.demo, log_scale=False)
        plot_fig2_ecdf_ks(code_df, skills_df, stats_df, out_dir, args.formats, args.dpi, args.demo, log_scale=True)
    if args.fig in ("3", "all"):
        plot_fig3_minmax(code_df, skills_df, stats_df, out_dir, args.formats, args.dpi, args.demo, log1p_minmax=False)
        plot_fig3_minmax(code_df, skills_df, sens_df, out_dir, args.formats, args.dpi, args.demo, log1p_minmax=True)

    write_captions(out_dir, stats_df, manifest, bin_notes_linear, args.demo, bin_notes_log=bin_notes_log)
    print(f"Saved figures and captions to {out_dir}")


if __name__ == "__main__":
    main()
