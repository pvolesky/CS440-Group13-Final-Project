"""Phase 2B statistical comparisons between source code and agent skills metrics.

Implements `.gemini/skills/metric_comparison/SKILL.md` and Decision D-009:
- Two-sample Kolmogorov-Smirnov test (`alpha = 0.05`, Holm-adjusted across metrics)
- Min-max normalization (`[0, 1]`) and `log1p` + min-max sensitivity variant
- Wasserstein distance (raw for same-unit metrics; min-max normalized for all)
- Shared-bin overlap coefficient (`bins = 50`)
- Optional seeded bootstrap 95% intervals (`--bootstrap B`)
- `--demo` mode with synthetic lognormal/beta data (`results/demo/` by default)
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

ALPHA = 0.05


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    column: str
    code_unit: str
    skills_unit: str
    same_unit: bool
    bounded_01: bool = False


METRICS_SPEC: list[MetricSpec] = [
    MetricSpec("size", "Size", "size", "non-blank LOC", "tokens", same_unit=False),
    MetricSpec("churn", "Churn", "churn", "revisions", "revisions", same_unit=True),
    MetricSpec("age", "Age", "age_days", "days", "days", same_unit=True),
    MetricSpec(
        "clone_coverage",
        "Clone Coverage",
        "max_jaccard",
        "Jaccard [0, 1]",
        "Jaccard [0, 1]",
        same_unit=True,
        bounded_01=True,
    ),
    MetricSpec(
        "readability",
        "Readability",
        "readability",
        "cognitive complexity",
        "lexicon density",
        same_unit=False,
    ),
]


def clean(x: Any) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    return arr[np.isfinite(arr)]


def minmax(x: Any) -> tuple[np.ndarray, bool]:
    """Scale one distribution to [0, 1] with its own min and max."""
    arr = clean(x)
    if len(arr) == 0:
        return arr, True
    lo, hi = float(arr.min()), float(arr.max())
    if hi == lo:
        return np.zeros_like(arr), True
    return (arr - lo) / (hi - lo), False


def overlap_coefficient(a01: np.ndarray, b01: np.ndarray, bins: int = 50) -> float:
    if len(a01) == 0 or len(b01) == 0:
        return float("nan")
    edges = np.linspace(0.0, 1.0, bins + 1)
    pa, _ = np.histogram(a01, edges)
    pb, _ = np.histogram(b01, edges)
    sa, sb = pa.sum(), pb.sum()
    if sa == 0 or sb == 0:
        return float("nan")
    return float(np.minimum(pa / sa, pb / sb).sum())


def holm(pvals: list[float] | np.ndarray) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    adj = np.full_like(p, np.nan)
    valid_idx = np.where(np.isfinite(p))[0]
    if len(valid_idx) == 0:
        return adj
    pv = p[valid_idx]
    order = np.argsort(pv)
    out = np.empty_like(pv)
    running = 0.0
    m = len(pv)
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * pv[idx])
        out[idx] = min(1.0, running)
    adj[valid_idx] = out
    return adj


def tie_fraction(x: np.ndarray) -> float:
    if len(x) <= 1:
        return 0.0
    return 1.0 - (len(np.unique(x)) / len(x))


def compare(
    code: Any,
    skills: Any,
    *,
    same_unit: bool,
    log1p_minmax: bool = False,
    bootstrap_n: int = 0,
    seed: int = 42,
) -> dict[str, Any]:
    raw_code = np.asarray(code, dtype=float)
    raw_skills = np.asarray(skills, dtype=float)
    a = raw_code[np.isfinite(raw_code)]
    b = raw_skills[np.isfinite(raw_skills)]
    dropped_code = int(len(raw_code) - len(a))
    dropped_skills = int(len(raw_skills) - len(b))

    if len(a) == 0 or len(b) == 0:
        return {
            "n_code": len(a),
            "n_skills": len(b),
            "dropped_code": dropped_code,
            "dropped_skills": dropped_skills,
            "ks_D": np.nan,
            "ks_p": np.nan,
            "ks_D_location": np.nan,
            "differs_alpha05": np.nan,
            "wasserstein_raw": np.nan,
            "wasserstein_minmax": np.nan,
            "overlap_coef": np.nan,
            "minmax_degenerate": True,
            "ks_D_ci95_low": np.nan,
            "ks_D_ci95_high": np.nan,
            "w_mm_ci95_low": np.nan,
            "w_mm_ci95_high": np.nan,
            "tie_frac_code": tie_fraction(a),
            "tie_frac_skills": tie_fraction(b),
        }

    ks = stats.ks_2samp(a, b, alternative="two-sided", method="auto")
    a_trans = np.log1p(np.maximum(a, 0.0)) if log1p_minmax else a
    b_trans = np.log1p(np.maximum(b, 0.0)) if log1p_minmax else b
    a01, a_deg = minmax(a_trans)
    b01, b_deg = minmax(b_trans)
    w_raw = float(stats.wasserstein_distance(a, b)) if same_unit else np.nan
    w_mm = float(stats.wasserstein_distance(a01, b01))
    ov = overlap_coefficient(a01, b01)

    d_lo = d_hi = w_lo = w_hi = np.nan
    if bootstrap_n > 0:
        rng = np.random.default_rng(seed)
        d_boot = np.empty(bootstrap_n, dtype=float)
        w_boot = np.empty(bootstrap_n, dtype=float)
        na, nb = len(a), len(b)
        for idx in range(bootstrap_n):
            sa = a[rng.integers(0, na, size=na)]
            sb = b[rng.integers(0, nb, size=nb)]
            d_boot[idx] = stats.ks_2samp(sa, sb, alternative="two-sided", method="auto").statistic
            sa_t = np.log1p(np.maximum(sa, 0.0)) if log1p_minmax else sa
            sb_t = np.log1p(np.maximum(sb, 0.0)) if log1p_minmax else sb
            sa01, _ = minmax(sa_t)
            sb01, _ = minmax(sb_t)
            w_boot[idx] = stats.wasserstein_distance(sa01, sb01)
        d_lo, d_hi = map(float, np.percentile(d_boot, [2.5, 97.5]))
        w_lo, w_hi = map(float, np.percentile(w_boot, [2.5, 97.5]))

    return {
        "n_code": len(a),
        "n_skills": len(b),
        "dropped_code": dropped_code,
        "dropped_skills": dropped_skills,
        "ks_D": float(ks.statistic),
        "ks_p": float(ks.pvalue),
        "ks_D_location": float(getattr(ks, "statistic_location", np.nan)),
        "differs_alpha05": bool(ks.pvalue < ALPHA),
        "wasserstein_raw": w_raw,
        "wasserstein_minmax": w_mm,
        "overlap_coef": ov,
        "minmax_degenerate": bool(a_deg or b_deg),
        "ks_D_ci95_low": d_lo,
        "ks_D_ci95_high": d_hi,
        "w_mm_ci95_low": w_lo,
        "w_mm_ci95_high": w_hi,
        "tie_frac_code": tie_fraction(a),
        "tie_frac_skills": tie_fraction(b),
    }


def generate_demo_frames(n: int = 500, seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    code_df = pd.DataFrame(
        {
            "file_id": [f"code_{i}" for i in range(n)],
            "corpus": "source_code",
            "stratum": "demo",
            "sample_round": 1,
            "sample_weight": 1.0,
            "size": np.round(rng.lognormal(mean=4.0, sigma=1.1, size=n)).clip(1),
            "size_unit": "sloc_nonblank",
            "loc": np.round(rng.lognormal(mean=4.0, sigma=1.1, size=n)).clip(1),
            "tokens": np.nan,
            "churn": np.round(rng.lognormal(mean=1.4, sigma=0.9, size=n)).clip(1),
            "age_days": np.round(rng.lognormal(mean=5.8, sigma=0.9, size=n)).clip(0),
            "max_jaccard": rng.beta(1.3, 4.0, size=n),
            "readability": np.round(rng.lognormal(mean=1.5, sigma=1.0, size=n)),
            "readability_method": "demo",
            "cc_per_loc": rng.lognormal(mean=-2.0, sigma=0.7, size=n),
        }
    )
    skills_df = pd.DataFrame(
        {
            "file_id": [f"skill_{i}" for i in range(n)],
            "corpus": "skills",
            "stratum": "demo",
            "sample_round": 1,
            "sample_weight": 1.0,
            "size": np.round(rng.lognormal(mean=6.3, sigma=0.8, size=n)).clip(1),
            "size_unit": "tokens",
            "loc": np.nan,
            "tokens": np.round(rng.lognormal(mean=6.3, sigma=0.8, size=n)).clip(1),
            "churn": np.round(rng.lognormal(mean=0.7, sigma=0.7, size=n)).clip(1),
            "age_days": np.round(rng.lognormal(mean=4.4, sigma=1.0, size=n)).clip(0),
            "max_jaccard": rng.beta(1.7, 3.0, size=n),
            "readability": rng.beta(1.5, 18.0, size=n),
            "readability_method": "demo",
            "cc_per_loc": np.nan,
        }
    )
    return code_df, skills_df


def load_metric_frames(
    metrics_dir: Path,
    *,
    use_round2_history: bool = True,
    use_round3_readability: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, bool]]:
    """Load source_code and skills metric tables with consistent Round 2/3 pooling."""
    code_path = metrics_dir / "source_code_metrics.csv"
    code_r2_path = metrics_dir / "source_code_metrics_round2.csv"
    code_r3_path = metrics_dir / "source_code_metrics_round3.csv"
    skills_path = metrics_dir / "skills_metrics.csv"
    skills_r2_path = metrics_dir / "skills_metrics_round2.csv"

    code_df = pd.read_csv(code_path) if code_path.exists() else pd.DataFrame()
    skills_df = pd.read_csv(skills_path) if skills_path.exists() else pd.DataFrame()
    meta = {
        "skills_round2_history_used": False,
        "code_round2_history_used": False,
        "code_round3_readability_used": False,
    }

    if use_round2_history and code_r2_path.exists() and not code_df.empty:
        c_r2_df = pd.read_csv(code_r2_path)
        if not c_r2_df.empty and {"churn", "age_days"}.issubset(c_r2_df.columns):
            code_df.attrs["history_override_df"] = c_r2_df
            meta["code_round2_history_used"] = True

    if use_round3_readability and code_r3_path.exists() and not code_df.empty:
        c_r3_df = pd.read_csv(code_r3_path)
        if not c_r3_df.empty and "readability" in c_r3_df.columns:
            code_df.attrs["readability_override_df"] = c_r3_df
            meta["code_round3_readability_used"] = True

    if use_round2_history and skills_r2_path.exists() and not skills_df.empty:
        r2_df = pd.read_csv(skills_r2_path)
        if not r2_df.empty and {"churn", "age_days"}.issubset(r2_df.columns):
            # Keep Round 1 rows for Size/Clone/Readability; attach Round 2 series via attr
            skills_df.attrs["history_override_df"] = r2_df
            meta["skills_round2_history_used"] = True

    return code_df, skills_df, meta


def metric_series(df: pd.DataFrame, column: str) -> np.ndarray:
    if df.empty or column not in df.columns:
        return np.array([], dtype=float)
    if column in ("churn", "age_days") and "history_override_df" in df.attrs:
        hist_df = df.attrs["history_override_df"]
        if column in hist_df.columns:
            return hist_df[column].values
    if column == "readability" and "readability_override_df" in df.attrs:
        read_df = df.attrs["readability_override_df"]
        if column in read_df.columns:
            return read_df[column].values
    return df[column].values


def run_comparisons(
    code_df: pd.DataFrame,
    skills_df: pd.DataFrame,
    *,
    log1p_minmax: bool = False,
    bootstrap_n: int = 0,
    seed: int = 42,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    used_code_r2_hist = "history_override_df" in code_df.attrs
    used_code_r3_read = "readability_override_df" in code_df.attrs
    used_r2_hist = "history_override_df" in skills_df.attrs
    for idx, spec in enumerate(METRICS_SPEC):
        code_vals = metric_series(code_df, spec.column)
        skill_vals = metric_series(skills_df, spec.column)
        res = compare(
            code_vals,
            skill_vals,
            same_unit=spec.same_unit,
            log1p_minmax=log1p_minmax,
            bootstrap_n=bootstrap_n,
            seed=seed + idx,
        )
        notes = []
        if res["n_code"] == 0 or res["n_skills"] == 0:
            notes.append("incomplete_corpus_data")
        if used_code_r2_hist and spec.column in ("churn", "age_days"):
            notes.append("code_sample_round2_used")
        if used_code_r3_read and spec.column == "readability":
            notes.append("code_sample_round3_readability_used")
        if used_r2_hist and spec.column in ("churn", "age_days"):
            notes.append("skills_sample_round2_used")
        if not spec.same_unit:
            notes.append("different_units_raw_ks_wasserstein_non_comparable")
        if res["tie_frac_code"] > 0.05 or res["tie_frac_skills"] > 0.05:
            notes.append("gt_5pct_ties_ks_p_approximate")
        if res["minmax_degenerate"]:
            notes.append("minmax_degenerate")

        rows.append(
            {
                "metric": spec.key,
                "label": spec.label,
                "column": spec.column,
                "code_unit": spec.code_unit,
                "skills_unit": spec.skills_unit,
                "same_unit": spec.same_unit,
                **res,
                "notes": "; ".join(notes),
            }
        )

    out_df = pd.DataFrame(rows)
    out_df["ks_p_holm"] = holm(out_df["ks_p"].values)
    out_df["differs_alpha05_holm"] = np.where(
        np.isfinite(out_df["ks_p_holm"]), out_df["ks_p_holm"] < ALPHA, np.nan
    )
    return out_df


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare source code and skills metric distributions.")
    parser.add_argument("--metrics-dir", type=Path, default=Path("data/metrics"))
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--demo", action="store_true", help="Run on synthetic demo data.")
    parser.add_argument("--demo-n", type=int, default=500)
    args = parser.parse_args()

    out_dir = args.out_dir or (Path("results/demo") if args.demo else Path("results"))
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.demo:
        code_df, skills_df = generate_demo_frames(n=args.demo_n, seed=args.seed)
    else:
        code_df, skills_df, _ = load_metric_frames(args.metrics_dir)

    stats_df = run_comparisons(
        code_df,
        skills_df,
        log1p_minmax=False,
        bootstrap_n=args.bootstrap,
        seed=args.seed,
    )
    stats_df.to_csv(out_dir / "comparison_stats.csv", index=False)

    sens_df = run_comparisons(
        code_df,
        skills_df,
        log1p_minmax=True,
        bootstrap_n=0,
        seed=args.seed,
    )
    sens_df.to_csv(out_dir / "comparison_stats_minmax_log1p.csv", index=False)

    print(stats_df[["metric", "n_code", "n_skills", "ks_D", "ks_p", "ks_p_holm", "wasserstein_minmax", "overlap_coef"]].to_string(index=False))


if __name__ == "__main__":
    main()
