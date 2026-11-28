"""Core Phase 2A metric computations (Size, Clone Coverage, Readability, History).

Implements Decisions D-003 through D-008:
- Size: non-blank SLOC ONLY for source code; `tiktoken` cl100k_base ONLY for skills.
- Clone Coverage: all-pairs MinHash (k=5, tau=0.80, num_perm=256, seed=1) with exact
  Jaccard recomputation above `tau - 0.05` and connected-component union-find.
- Readability: SonarSource cognitive complexity (Tier A/B) for source code;
  expanded conditional + constraint lexicon density (`scripts/lexicons.py`) for skills.
- History (GitSkills): `commit_count` and `age_days` at snapshot date without imputation.
"""

from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import tiktoken
from datasketch import MinHash

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cognitive_complexity import compute_cognitive_complexity
from lexicons import LEXICONS, LEXICON_VERSION

WORD_RE = re.compile(r"\w+")
CODE_RE = re.compile(r"[A-Za-z_]\w*|\d+|[^\s\w]")


# ---------------------------------------------------------------------------
# Size
# ---------------------------------------------------------------------------

def count_nonblank_lines(text: str | None) -> int | None:
    """Count non-blank lines of code per file (strip leading UTF-8 BOM)."""
    if text is None:
        return None
    if text.startswith("\ufeff"):
        text = text[1:]
    if text == "":
        return 0
    return sum(1 for line in text.splitlines() if line.strip())


def get_encoder(name: str = "cl100k_base"):
    cache_dir = Path(__file__).resolve().parents[1] / "data" / "cache" / "tiktoken"
    if cache_dir.exists():
        os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(cache_dir))
    return tiktoken.get_encoding(name)


def count_tokens(enc, text: str | None) -> int | None:
    if text is None:
        return None
    return len(enc.encode(text, disallowed_special=()))


def count_tokens_batch(enc, texts: list[str | None], num_threads: int = 8) -> list[int | None]:
    valid_indices = [i for i, t in enumerate(texts) if t is not None]
    valid_texts = [texts[i] for i in valid_indices]
    encoded = enc.encode_batch(valid_texts, disallowed_special=(), num_threads=num_threads)
    out: list[int | None] = [None] * len(texts)
    for idx, toks in zip(valid_indices, encoded):
        out[idx] = len(toks)
    return out


# ---------------------------------------------------------------------------
# Readability (GitSkills)
# ---------------------------------------------------------------------------

def build_matcher(lexicon: dict[str, list[str]]):
    items = sorted(
        ((p.lower(), cat) for cat, ps in lexicon.items() for p in ps),
        key=lambda x: len(x[0]),
        reverse=True,
    )
    cat_of = {p: cat for p, cat in items}
    alts = "|".join(r"\s+".join(map(re.escape, p.split())) for p, _ in items)
    pat = re.compile(rf"(?<![\w'])(?:{alts})(?![\w'])", re.IGNORECASE)
    return pat, cat_of


def skill_readability(text: str | None, n_tokens: int | None, pat, cat_of) -> tuple[float, int, int]:
    if text is None or n_tokens is None or n_tokens <= 0:
        return math.nan, 0, 0
    counts = {"conditional": 0, "constraint": 0}
    norm_text = text.replace("\u2019", "'")
    for m in pat.finditer(norm_text):
        key = " ".join(m.group(0).lower().split())
        counts[cat_of[key]] += 1
    total = counts["conditional"] + counts["constraint"]
    return total / n_tokens, counts["conditional"], counts["constraint"]


# ---------------------------------------------------------------------------
# Clone Coverage (Jaccard + MinHash)
# ---------------------------------------------------------------------------

def shingles(text: str | None, corpus: str, k: int = 5) -> set[str]:
    if not text:
        return set()
    toks = WORD_RE.findall(text.lower()) if corpus == "skills" else CODE_RE.findall(text)
    if not toks:
        return set()
    if len(toks) < k:
        return {" ".join(toks)}
    return {" ".join(toks[i : i + k]) for i in range(len(toks) - k + 1)}


def token_count_for_shingling(text: str | None, corpus: str) -> int:
    if not text:
        return 0
    return len(WORD_RE.findall(text.lower()) if corpus == "skills" else CODE_RE.findall(text))


def minhash_signature(sh: set[str], num_perm: int = 256, seed: int = 1) -> np.ndarray:
    m = MinHash(num_perm=num_perm, seed=seed)
    if sh:
        m.update_batch([s.encode("utf-8") for s in sh])
    return m.hashvalues.copy()


def exact_jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return math.nan
    return len(a & b) / len(a | b)


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def compute_clone_coverage(
    file_ids: list[str],
    texts: list[str | None],
    corpus: str,
    *,
    k: int = 5,
    tau: float = 0.80,
    num_perm: int = 256,
    seed: int = 1,
    min_tokens: int = 0,
    chunk: int = 64,
    tau_sweep: tuple[float, ...] | None = None,
) -> pd.DataFrame | tuple[pd.DataFrame, list[dict]]:
    """All-pairs MinHash with exact Jaccard refinement above `min(tau_sweep) - 0.05`."""
    n = len(file_ids)
    sh_sets: list[set[str]] = []
    valid_mask = np.zeros(n, dtype=bool)
    tok_counts = np.zeros(n, dtype=int)

    for i, text in enumerate(texts):
        tc = token_count_for_shingling(text, corpus)
        tok_counts[i] = tc
        if text and tc > 0 and tc >= min_tokens:
            sh = shingles(text, corpus, k=k)
            if sh:
                sh_sets.append(sh)
                valid_mask[i] = True
                continue
        sh_sets.append(set())

    valid_idx = np.where(valid_mask)[0]
    m = len(valid_idx)
    taus = sorted(set(tau_sweep)) if tau_sweep else [tau]
    min_tau = min(taus)

    max_j = np.full(n, np.nan, dtype=float)
    nearest_id = [""] * n
    n_near_dups = np.zeros(n, dtype=int)
    clone_group_id = np.full(n, -1, dtype=int)
    dup_by_tau = {t: np.zeros(m, dtype=int) for t in taus}

    if m >= 2:
        sigs = np.vstack(
            [minhash_signature(sh_sets[i], num_perm=num_perm, seed=seed) for i in valid_idx]
        )
        cand_thresh = max(0.0, min_tau - 0.05)
        uf = _UnionFind(m)

        best_val = np.zeros(m, dtype=float)
        best_arg = np.full(m, -1, dtype=int)

        for i0 in range(0, m, chunk):
            blk = sigs[i0 : i0 + chunk]
            est = (blk[:, None, :] == sigs[None, :, :]).mean(axis=2)
            for r in range(blk.shape[0]):
                est[r, i0 + r] = -1.0

            row_arg = est.argmax(axis=1)
            row_max = est.max(axis=1)

            for r in range(blk.shape[0]):
                u = i0 + r
                best_val[u] = float(row_max[r])
                best_arg[u] = int(row_arg[r])

                cands = set(np.where(est[r] >= cand_thresh)[0].tolist())
                if best_arg[u] >= 0:
                    cands.add(best_arg[u])

                exact_best = -1.0
                exact_best_v = best_arg[u]
                for v in cands:
                    if v == u:
                        continue
                    ej = exact_jaccard(sh_sets[valid_idx[u]], sh_sets[valid_idx[v]])
                    if ej > exact_best:
                        exact_best = ej
                        exact_best_v = v
                    for t_val in taus:
                        if ej >= t_val:
                            dup_by_tau[t_val][u] += 1
                    if ej >= tau:
                        uf.union(u, v)

                if exact_best >= cand_thresh:
                    best_val[u] = exact_best
                    best_arg[u] = exact_best_v

        for u, orig_i in enumerate(valid_idx):
            max_j[orig_i] = best_val[u]
            nearest_id[orig_i] = str(file_ids[valid_idx[best_arg[u]]]) if best_arg[u] >= 0 else ""
            n_near_dups[orig_i] = int(dup_by_tau[tau][u])
            clone_group_id[orig_i] = int(uf.find(u))
    elif m == 1:
        orig_i = int(valid_idx[0])
        max_j[orig_i] = 0.0
        clone_group_id[orig_i] = 0

    main_df = pd.DataFrame(
        {
            "file_id": file_ids,
            "max_jaccard": max_j,
            "nearest_id": nearest_id,
            "n_near_dups": n_near_dups,
            "is_near_dup": n_near_dups >= 1,
            "clone_group_id": clone_group_id,
            "shingle_token_count": tok_counts,
        }
    )
    if tau_sweep is None:
        return main_df

    sens_rows = []
    for t_val in taus:
        near_cnt = int((dup_by_tau[t_val] >= 1).sum())
        sens_rows.append(
            {
                "corpus": corpus,
                "k": k,
                "tau": t_val,
                "min_tokens": min_tokens,
                "n_evaluated": m,
                "n_excluded": int(n - m),
                "near_dup_count": near_cnt,
                "clone_coverage_share": float(near_cnt / m) if m > 0 else math.nan,
                "mean_max_jaccard": float(np.nanmean(max_j)) if m > 0 else math.nan,
            }
        )
    return main_df, sens_rows


# ---------------------------------------------------------------------------
# History (GitSkills)
# ---------------------------------------------------------------------------

def compute_gitskills_history(df: pd.DataFrame, snapshot_date: str) -> pd.DataFrame:
    snap = pd.Timestamp(snapshot_date, tz="UTC")
    ts = pd.to_datetime(df["last_commit_at"], utc=True, errors="coerce")
    churn = pd.to_numeric(df["commit_count"], errors="coerce")
    age_days = (snap - ts).dt.total_seconds() / 86400.0
    age_negative = age_days < 0

    status = np.where(
        churn.isna() | ts.isna(),
        "missing_history",
        np.where(age_negative, "ok_negative_age", "ok"),
    )
    return pd.DataFrame(
        {
            "churn": churn,
            "age_days": np.floor(age_days),
            "age_negative": age_negative.fillna(False),
            "history_source": "gitskills_fields",
            "history_status": status,
            "snapshot_date": snapshot_date,
        }
    )
