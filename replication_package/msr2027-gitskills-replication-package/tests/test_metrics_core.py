"""Unit tests for Phase 2A metrics: Size, Clone Coverage, Readability, History."""

import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from cognitive_complexity import compute_cognitive_complexity
from lexicons import LEXICONS, LEXICON_VERSION
from metrics_core import (
    build_matcher,
    compute_clone_coverage,
    compute_gitskills_history,
    count_nonblank_lines,
    count_tokens,
    exact_jaccard,
    get_encoder,
    minhash_signature,
    shingles,
    skill_readability,
)


class SizeTests(unittest.TestCase):
    def test_count_nonblank_lines(self):
        self.assertEqual(count_nonblank_lines("a\nb\n"), 2)
        self.assertEqual(count_nonblank_lines("a\n\nb\n   \n"), 2)
        self.assertEqual(count_nonblank_lines("\ufeffa\nb"), 2)
        self.assertEqual(count_nonblank_lines(""), 0)
        self.assertIsNone(count_nonblank_lines(None))

    def test_count_tokens_special_strings(self):
        enc = get_encoder("cl100k_base")
        self.assertEqual(count_tokens(enc, "hello world"), 2)
        self.assertGreater(count_tokens(enc, "<|endoftext|>"), 0)
        self.assertIsNone(count_tokens(enc, None))


class ReadabilityTests(unittest.TestCase):
    def test_skill_readability_core_and_extended(self):
        text = "If the file exists, you must not overwrite it unless told otherwise."
        enc = get_encoder("cl100k_base")
        n_tok = count_tokens(enc, text)

        pat_core, cat_core = build_matcher(LEXICONS["CORE_V1"])
        score_c, n_cond_c, n_cons_c = skill_readability(text, n_tok, pat_core, cat_core)
        self.assertEqual(n_cond_c, 3)  # if, unless, otherwise
        self.assertEqual(n_cons_c, 1)  # must
        self.assertAlmostEqual(score_c, 4 / n_tok)

        pat_ext, cat_ext = build_matcher(LEXICONS[LEXICON_VERSION])
        score_e, n_cond_e, n_cons_e = skill_readability(text, n_tok, pat_ext, cat_ext)
        self.assertEqual(n_cond_e, 3)
        self.assertEqual(n_cons_e, 1)  # must not matched once (longest phrase)
        self.assertAlmostEqual(score_e, 4 / n_tok)

    def test_word_boundaries_and_whitespace(self):
        pat_core, cat_core = build_matcher(LEXICONS["CORE_V1"])
        _, cond, cons = skill_readability("verify the result whenever ready", 5, pat_core, cat_core)
        self.assertEqual((cond, cons), (0, 0))

        _, cond2, cons2 = skill_readability("Do   NOT\ndo\nnot skip", 6, pat_core, cat_core)
        self.assertEqual((cond2, cons2), (0, 2))

        score, _, _ = skill_readability("", 0, pat_core, cat_core)
        self.assertTrue(math.isnan(score))

    def test_cognitive_complexity_python_and_tier_b(self):
        # SonarSource canonical example: for containing an if => 1 + 2 = 3
        py_code = "def f(xs):\n    for x in xs:\n        if x > 0:\n            return x\n    return 0\n"
        self.assertEqual(compute_cognitive_complexity(py_code, "Python").score, 3.0)

        js_code = "function f(xs) { for (const x of xs) { if (x > 0) { return x; } } return 0; }"
        self.assertEqual(compute_cognitive_complexity(js_code, "JavaScript").score, 3.0)

        ts_code = "function f(xs: number[]): number { for (const x of xs) { if (x > 0) { return x; } } return 0; }"
        self.assertEqual(compute_cognitive_complexity(ts_code, "TypeScript").score, 3.0)

        java_code = "class A { int f(int[] xs) { for (int x : xs) { if (x > 0) { return x; } } return 0; } }"
        self.assertEqual(compute_cognitive_complexity(java_code, "Java").score, 3.0)

        c_code = "int f(int n) { for (int i=0; i<n; i++) { if (i > 0) { return i; } } return 0; }"
        self.assertEqual(compute_cognitive_complexity(c_code, "C").score, 3.0)

        cpp_code = "int f(int n) { for (int i=0; i<n; i++) { if (i > 0) { return i; } } return 0; }"
        self.assertEqual(compute_cognitive_complexity(cpp_code, "C++").score, 3.0)

        go_code = (
            "package p\n"
            "func f(xs []int) int {\n"
            "    for _, x := range xs {\n"
            "        if x > 0 {\n"
            "            return x\n"
            "        }\n"
            "    }\n"
            "    return 0\n"
            "}\n"
        )
        self.assertEqual(compute_cognitive_complexity(go_code, "Go").score, 3.0)

    def test_cognitive_complexity_else_if_boolean_recursion_unsupported(self):
        js_branch = "function g(a, b) { if (a && b || !a) { return 1; } else if (b) { return 2; } else { return 3; } }"
        # if (+1), && (+1), || (+1), else if (+1), else (+1) => 5
        self.assertEqual(compute_cognitive_complexity(js_branch, "JavaScript").score, 5.0)

        js_rec = "function fact(n) { if (n <= 1) return 1; return n * fact(n - 1); }"
        # if (+1) + recursive call fact (+1) => 2
        self.assertEqual(compute_cognitive_complexity(js_rec, "JavaScript").score, 2.0)

        unsup = compute_cognitive_complexity("puts 'hi'", "Ruby")
        self.assertTrue(math.isnan(unsup.score))
        self.assertEqual(unsup.status, "unsupported_language")


class CloneCoverageTests(unittest.TestCase):
    def test_identical_disjoint_and_planted_clones(self):
        a = shingles("alpha beta gamma delta epsilon zeta eta", "skills", k=5)
        b = shingles("alpha beta gamma delta epsilon zeta eta", "skills", k=5)
        c = shingles("one two three four five six seven", "skills", k=5)
        self.assertEqual(exact_jaccard(a, b), 1.0)
        self.assertEqual(exact_jaccard(a, c), 0.0)

        # Planted clone detection & determinism
        base_texts = [
            " ".join(f"tok_{i}_{w}" for w in range(30))
            for i in range(15)
        ]
        # Plant a near-duplicate of base_texts[0] with 1 word altered at the end
        planted = base_texts[0].replace("tok_0_29", "tok_0_changed")
        texts = base_texts + [planted]
        ids = [f"id_{i}" for i in range(len(texts))]

        df1 = compute_clone_coverage(ids, texts, "skills", k=5, tau=0.80, num_perm=256, seed=1)
        df2 = compute_clone_coverage(ids, texts, "skills", k=5, tau=0.80, num_perm=256, seed=1)
        pd.testing.assert_frame_equal(df1, df2)

        self.assertTrue(df1.loc[15, "is_near_dup"])
        self.assertEqual(df1.loc[15, "nearest_id"], "id_0")
        self.assertTrue(df1.loc[0, "is_near_dup"])
        self.assertFalse(df1.loc[1, "is_near_dup"])

    def test_minhash_mae_under_003(self):
        rng = np.random.default_rng(7)
        vocab = [f"w{i}" for i in range(60)]
        errs = []
        for _ in range(100):
            t1 = " ".join(rng.choice(vocab, size=40, replace=True))
            t2 = " ".join(rng.choice(vocab, size=40, replace=True))
            s1, s2 = shingles(t1, "skills", 5), shingles(t2, "skills", 5)
            ej = exact_jaccard(s1, s2)
            mh1 = minhash_signature(s1, 256, 1)
            mh2 = minhash_signature(s2, 256, 1)
            est = float((mh1 == mh2).mean())
            errs.append(abs(ej - est))
        self.assertLess(float(np.mean(errs)), 0.03)


class HistoryTests(unittest.TestCase):
    def test_gitskills_history_and_nulls(self):
        df = pd.DataFrame(
            {
                "commit_count": [7, None],
                "last_commit_at": ["2026-01-01T00:00:00Z", None],
            }
        )
        out = compute_gitskills_history(df, "2026-07-01")
        self.assertEqual(out.loc[0, "churn"], 7)
        self.assertEqual(out.loc[0, "age_days"], 181.0)
        self.assertEqual(out.loc[0, "history_status"], "ok")
        self.assertTrue(math.isnan(out.loc[1, "churn"]))
        self.assertTrue(math.isnan(out.loc[1, "age_days"]))
        self.assertEqual(out.loc[1, "history_status"], "missing_history")


if __name__ == "__main__":
    unittest.main()
