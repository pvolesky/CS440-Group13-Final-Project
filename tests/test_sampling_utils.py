"""Unit tests for Phase 1 sampling utilities."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import pandas as pd

from sampling_utils import allocate, compute_git_blob_sha1, deterministic_hash_rank_key
from mine_thestack_history import parse_snapshot_ts, select_stratified_subsample


class SamplingUtilsTests(unittest.TestCase):
    def test_allocate_respects_total_and_floor(self):
        pop = {"a": 1000, "b": 500, "c": 40}
        alloc = allocate(pop, n_total=200, floor=30)
        self.assertEqual(sum(alloc.values()), 200)
        for k, v in alloc.items():
            self.assertGreaterEqual(v, min(pop[k], 30))
            self.assertLessEqual(v, pop[k])

    def test_allocate_small_stratum_capped_at_population(self):
        pop = {"big": 1000, "tiny": 12}
        alloc = allocate(pop, n_total=100, floor=30)
        self.assertEqual(alloc["tiny"], 12)
        self.assertEqual(alloc["big"], 88)

    def test_allocate_raises_when_total_below_floors(self):
        with self.assertRaises(ValueError):
            allocate({"a": 50, "b": 50, "c": 50}, n_total=60, floor=30)

    def test_deterministic_hash_rank_key(self):
        k1 = deterministic_hash_rank_key(42, "abc")
        k2 = deterministic_hash_rank_key(42, "abc")
        k3 = deterministic_hash_rank_key(43, "abc")
        self.assertEqual(k1, k2)
        self.assertNotEqual(k1, k3)

    def test_git_blob_sha1(self):
        # Known git hash for "hello\n": echo -n "hello\n" | git hash-object --stdin
        self.assertEqual(
            compute_git_blob_sha1("hello\n"),
            "ce013625030ba8dba906f756967f9e9ca394464a",
        )

    def test_select_stratified_subsample_and_snapshot(self):
        df = pd.DataFrame(
            {
                "file_id": [f"id_{i}" for i in range(100)],
                "stratum": ["python"] * 60 + ["c"] * 40,
            }
        )
        sub1 = select_stratified_subsample(df, n_total=40, seed=43, floor=10)
        sub2 = select_stratified_subsample(df, n_total=40, seed=43, floor=10)
        pd.testing.assert_frame_equal(sub1.reset_index(drop=True), sub2.reset_index(drop=True))
        self.assertEqual(len(sub1), 40)
        self.assertTrue((sub1["sample_round"] == 2).all())
        self.assertEqual(str(parse_snapshot_ts("2023-03-01")), "2023-03-01 00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
