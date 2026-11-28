"""Unit tests for Phase 2B statistical comparisons and visualization."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from compare_metrics import compare, generate_demo_frames, holm, run_comparisons
from plot_distributions import (
    choose_histogram_bins,
    plot_fig1_histograms,
    plot_fig2_ecdf_ks,
    plot_fig3_minmax,
)


class CompareAndPlotTests(unittest.TestCase):
    def test_compare_identity_and_shift(self):
        rng = np.random.default_rng(123)
        x = rng.normal(0.0, 1.0, size=500)
        same = compare(x, x, same_unit=True)
        self.assertEqual(same["ks_D"], 0.0)
        self.assertEqual(same["ks_p"], 1.0)
        self.assertEqual(same["wasserstein_raw"], 0.0)
        self.assertAlmostEqual(same["overlap_coef"], 1.0)

        y = rng.normal(2.0, 1.0, size=500)
        shifted = compare(x, y, same_unit=True)
        self.assertGreater(shifted["ks_D"], 0.5)
        self.assertTrue(shifted["differs_alpha05"])
        self.assertAlmostEqual(shifted["wasserstein_raw"], 2.0, delta=0.2)

    def test_scale_invariance_of_minmax_metrics(self):
        rng = np.random.default_rng(9)
        a = rng.lognormal(1.0, 0.5, size=200)
        b = rng.lognormal(1.5, 0.6, size=200)
        r1 = compare(a, b, same_unit=False)
        r2 = compare(a * 1000.0, b, same_unit=False)
        self.assertAlmostEqual(r1["wasserstein_minmax"], r2["wasserstein_minmax"], places=10)
        self.assertAlmostEqual(r1["overlap_coef"], r2["overlap_coef"], places=10)
        self.assertNotAlmostEqual(r1["ks_D"], r2["ks_D"])

    def test_holm_and_constant_array(self):
        p = np.array([0.01, 0.04, 0.03, 0.2, 0.5])
        adj = holm(p)
        self.assertTrue(np.all(adj >= p))
        self.assertTrue(np.all(adj <= 1.0))

        const_res = compare(np.ones(50), np.ones(50) * 2.0, same_unit=True)
        self.assertTrue(const_res["minmax_degenerate"])

    def test_choose_histogram_bins_targets_10_to_20_nonzero(self):
        rng = np.random.default_rng(11)
        heavy_tail = np.concatenate([rng.lognormal(1.0, 0.9, size=990), np.array([5000.0] * 10)])
        edges, is_log, hi, tail_n, _ = choose_histogram_bins(heavy_tail, keep_log_full=False)
        self.assertFalse(is_log)
        counts, _ = np.histogram(heavy_tail[heavy_tail <= hi], bins=edges)
        nz = int((counts > 0).sum())
        self.assertGreaterEqual(nz, 10)
        self.assertLessEqual(nz, 20)
        self.assertGreater(tail_n, 0)

    def test_demo_plotting_outputs_all_figures(self):
        code_df, skills_df = generate_demo_frames(n=100, seed=7)
        stats_df = run_comparisons(code_df, skills_df, bootstrap_n=0, seed=7)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            plot_fig1_histograms(code_df, skills_df, out_dir, ["png", "pdf"], 150, demo=True)
            plot_fig2_ecdf_ks(code_df, skills_df, stats_df, out_dir, ["png", "pdf"], 150, demo=True)
            plot_fig3_minmax(code_df, skills_df, stats_df, out_dir, ["png", "pdf"], 150, demo=True)
            for stem in ("fig1_histograms", "fig2_ecdf_ks", "fig3_minmax_wasserstein"):
                self.assertTrue((out_dir / f"{stem}.png").exists())
                self.assertTrue((out_dir / f"{stem}.pdf").exists())


if __name__ == "__main__":
    unittest.main()
