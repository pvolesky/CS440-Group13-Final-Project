---
name: clone_coverage_jaccard
description: Compute Clone Coverage - near-duplicate detection with Jaccard similarity over k-token shingles (MinHash, datasketch) for TheStack source files and GitSkills skill files. Use this skill whenever a task involves duplicates, near-duplicates, clones, Jaccard similarity, shingling, MinHash, LSH, deduplication, copy detection, or the Clone Coverage column - even if the user only says "how much is copied".
---

# Clone Coverage (Phase 2A)

## Definition
Clone Coverage uses **Jaccard similarity** between shingle sets to find near-duplicates *within each corpus* (never across corpora). Jaccard(A, B) = |A ∩ B| / |A ∪ B| over sets of k-token shingles.

Per-file outputs (the histogram/ECDF metric is `max_jaccard`, which is continuous in [0, 1]):

| Column | Meaning |
|---|---|
| `max_jaccard` | highest Jaccard between this file and any *other* file in the same sample (**primary metric**) |
| `nearest_id` | `file_id` of that closest file |
| `n_near_dups` | number of other files with Jaccard >= `tau` |
| `is_near_dup` | `n_near_dups >= 1` |
| `clone_group_id` | connected component id of the near-duplicate graph (union-find) |

Corpus-level headline: **clone coverage = share of files with `is_near_dup`**. Report it per corpus and per stratum.

Spec defaults (write them to the manifest; every one is a CLI flag): `k=5`, `tau=0.80`, `num_perm=256`, `seed=1`. The user's spec does not fix `k` or `tau`; log them in `decisions.md` and run a sensitivity table at `tau in {0.7, 0.8, 0.9}`.

## Shingling
- **Skills:** lowercase, words via `re.findall(r"\w+", text.lower())`, 5-word shingles.
- **Code:** keep case, tokens via `re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", text)`, 5-token shingles. (Language-agnostic; no parsing.)
- Fewer than `k` tokens: use a single shingle containing all tokens. Empty files: `max_jaccard = NaN`, excluded and counted.

```python
import re
import numpy as np
from datasketch import MinHash

WORD = re.compile(r"\w+")
CODE = re.compile(r"[A-Za-z_]\w*|\d+|[^\s\w]")

def shingles(text: str, corpus: str, k: int = 5) -> set[str]:
    toks = WORD.findall(text.lower()) if corpus == "skills" else CODE.findall(text)
    if not toks:
        return set()
    if len(toks) < k:
        return {" ".join(toks)}
    return {" ".join(toks[i:i + k]) for i in range(len(toks) - k + 1)}

def signature(sh: set[str], num_perm: int = 256, seed: int = 1) -> np.ndarray:
    m = MinHash(num_perm=num_perm, seed=seed)
    for s in sh:
        m.update(s.encode("utf-8"))
    return m.hashvalues.copy()

def exact_jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if (a or b) else float("nan")
```

## All-pairs comparison (preferred for N <= ~20k)
`MinHashLSH` only returns candidates near the threshold, which **truncates** the `max_jaccard` distribution below `tau`. For a full histogram/ECDF over [0, 1], compare all signature pairs. With N = 5000 and 256 permutations this is cheap in chunks:

```python
def max_jaccard_all_pairs(sig: np.ndarray, chunk: int = 64):
    n = sig.shape[0]
    best = np.zeros(n)
    arg = np.full(n, -1, dtype=int)
    for i0 in range(0, n, chunk):
        blk = sig[i0:i0 + chunk]                                  # (c, perm)
        est = (blk[:, None, :] == sig[None, :, :]).mean(axis=2)   # (c, n) estimated Jaccard
        for r in range(blk.shape[0]):
            est[r, i0 + r] = -1.0                                 # exclude self
        arg[i0:i0 + blk.shape[0]] = est.argmax(axis=1)
        best[i0:i0 + blk.shape[0]] = est.max(axis=1)
    return best, arg
```
Then, for every pair with estimated Jaccard >= `tau - 0.05`, **recompute exact Jaccard** on the shingle sets and use that value (the estimate's standard error is about sqrt(J(1-J)/num_perm), roughly 0.03 at J=0.5 with 256 permutations). Use `n_near_dups`/`clone_group_id` from the exact values. For samples above ~20k files, switch to `MinHashLSH(threshold=tau, num_perm=num_perm)` and say that `max_jaccard` is then only resolved above the threshold.

## Corpus-specific notes
- **GitSkills:** about half of all `SKILL.md` occurrences are byte-identical copies, and only one representative per distinct content carries text. A sample of representatives therefore contains **no exact duplicates by construction**; its clone coverage reflects near-duplicates only. For a supplementary exact-copy signal, run a remote `GROUP BY content_hash` (projecting only the hash column) and join `exact_copies` (group size) onto the sample. Report both and never merge them into one number silently.
- **TheStack:** use the non-dedup release (see `remote_dataset_mining`). Strata by language mean clones mostly occur within a language; do not also require same-language matches unless the user asks.
- Very small files (license headers, `__init__.py`, one-line skills) are trivially "cloned". Report clone coverage with and without files under a minimum token count (`--min-tokens`, default 0, sensitivity at 50).

## Threats to validity (put in `lessons-learned.md` and the README)
Clone detection **inside a 5000-file sample** underestimates the clone rate of the full corpus, because a file's near-duplicates are unlikely to have been sampled alongside it. Both corpora are affected, but not equally (different population sizes and duplication structure), so cross-corpus comparisons of Clone Coverage are comparisons of *within-sample* duplication. If the user wants population-level coverage, the alternative is a streamed MinHash pass over the whole corpus that stores only signatures; that is a major change to the "no full scan" guard rail and needs explicit approval.

## Output columns (Phase 2A contract)
`file_id, corpus, stratum, max_jaccard, nearest_id, n_near_dups, is_near_dup, clone_group_id, exact_copies (skills, optional), k, tau, num_perm`

## Tests (two-stage workflow, 100 records)
1. Identical texts give Jaccard 1.0; texts with disjoint vocabulary give 0.0.
2. **Planted clones:** take 100 real files, then add 10 extra copies of 10 of them, each with 2-3 words changed. Every planted copy must have `is_near_dup=True` and `nearest_id` equal to its source, and each of those 10 sources must now be flagged too. The other 90 files must keep the scores they had before the planting.
3. Estimated vs exact Jaccard on 200 random pairs: mean absolute error below 0.03.
4. Determinism: two runs with the same `--seed` produce identical CSVs.

## Memory updates
`decisions.md` (k, tau, num_perm, tokenization regexes, all-pairs vs LSH), `questions.md` (population-level vs in-sample coverage; minimum file size), `lessons-learned.md` (runtime, memory), `references.md` (datasketch version).
