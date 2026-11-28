---
name: readability_scoring
description: Compute the Readability metric - cognitive complexity for TheStack source files, and the conditional-plus-constraint word density score for GitSkills skill files. Use this skill whenever a task involves cognitive complexity, cyclomatic complexity, lizard, complexipy, tree-sitter complexity, conditional words, constraint words, imperative words, the skill reading-difficulty or structural-complexity score, lexicons, or the Readability column - even if the user only says "how hard is this to read".
---

# Readability (Phase 2A)

The two corpora use **different formulas** (as specified in GEMINI.md). They are not on the same scale, so read the comparability section before comparing them.

## Agent skills: structural complexity score (spec formula)

```
score = (count_conditional + count_constraint) / total_token_count
```
- Conditional words (cognitive complexity of the instructions) and constraint words (constraint density via imperatives).
- `total_token_count` is the **same tokenizer and same text** as Size (`size_and_tokenization`).
- Count every occurrence, not unique words. Output the components too (`n_conditional`, `n_constraint`), not just the ratio.

### Lexicon - frozen, versioned
**CORE v1 (verbatim from the spec; the only lexicon used for headline results):**
- conditional: `if`, `unless`, `otherwise`, `when`, `depends on`
- constraint: `must`, `shall`, `required`, `do not`, `never`

**PROPOSED EXTENSION (agent suggestion, NOT approved; compute only as a labeled sensitivity analysis, and ask the user via `questions.md` before it goes in any figure):**
- conditional: `whenever`, `else`, `depending on`, `provided that`, `in case of`
- constraint: `must not`, `shall not`, `requires`, `don't`, `always`, `mandatory`, `prohibited`, `forbidden`

The spec says "etc." after both lists, so the lexicon is an open decision. Store the final lists in `scripts/lexicons.py` (or `lexicons.json`) with a `LEXICON_VERSION` string; any change bumps the version and is logged in `decisions.md`. Never edit lists inline in a metric script.

### Matching rules
- Lowercase; convert curly apostrophes to `'`; collapse internal whitespace.
- Whole-word/phrase matching only (so `if` does not match inside `verify`, `when` not inside `whenever`).
- Multi-word phrases match across any whitespace (`do   not`, `do\nnot`).
- Overlaps resolve to the **longest** phrase (`must not` beats `must` when both are in the lexicon), counted once.
- Default: score the whole file text (consistent with Size). Optional sensitivity flags `--strip-frontmatter` and `--strip-code-blocks`; label any plot that uses them.

```python
import re

def build_matcher(lexicon: dict[str, list[str]]):
    items = sorted(((p.lower(), cat) for cat, ps in lexicon.items() for p in ps),
                   key=lambda x: len(x[0]), reverse=True)           # longest phrase first
    cat_of = {p: cat for p, cat in items}
    alts = "|".join(r"\s+".join(map(re.escape, p.split())) for p, _ in items)
    pat = re.compile(rf"(?<![\w'])(?:{alts})(?![\w'])", re.IGNORECASE)
    return pat, cat_of

def skill_readability(text: str, n_tokens: int, pat, cat_of):
    counts = {"conditional": 0, "constraint": 0}
    text = text.replace("\u2019", "'")
    for m in pat.finditer(text):
        key = " ".join(m.group(0).lower().split())
        counts[cat_of[key]] += 1
    total = counts["conditional"] + counts["constraint"]
    score = total / n_tokens if n_tokens else float("nan")
    return score, counts["conditional"], counts["constraint"]
```

## Source code: cognitive complexity
Use **cognitive complexity as defined by SonarSource** (G. Ann Campbell's white paper). In short: +1 for each control-flow break (`if`, `else if`, `else`, ternary, `switch`, `for`, `while`, `do/while`, `catch`, labeled `break`/`continue`, `goto`), plus a **nesting penalty** equal to the current nesting depth for the nesting-sensitive structures, +1 per *sequence* of like boolean operators, and +1 for recursion; no increment for shorthand that merely improves readability. Function-level scores are summed to a **file score** (`cognitive_complexity`).

Cognitive complexity needs a parser, and TheStack spans 358 languages. **Ask the user before choosing a scope** (log in `questions.md`); the recommended plan is the tiered one below:

| Tier | Languages | Tool | Column |
|---|---|---|---|
| A (true cognitive complexity) | Python | `complexipy` (verify its Python API/CLI on the test run) | `cognitive_complexity` |
| B (true cognitive complexity) | a short list of popular languages (e.g. JavaScript/TypeScript, Java, C/C++, Go) | tree-sitter grammars with a documented node-type table implementing the rules above | `cognitive_complexity` |
| C (proxy only) | languages without a Tier A/B implementation | `lizard` cyclomatic complexity (`lizard.analyze_file.analyze_source_code(filename, code)` -> sum `function.cyclomatic_complexity`) | `readability_proxy` |

Rules:
- **Never mix tiers inside one column.** Proxy values go in `readability_proxy` with `readability_method = "lizard_ccn"`; the headline Readability figure uses only `cognitive_complexity` rows. Report coverage (share of sampled files with a true score, per language).
- Files that fail to parse get `NaN` plus `readability_status`; count and report them. Do not score them 0.
- Also output `cc_per_loc = cognitive_complexity / loc` (see comparability below).
- Implement Tier B as a small, tested module (`scripts/cognitive_complexity.py`) with one unit test per rule; a Tier B implementation is a new file, so it needs no approval, but describe it to the user.

## Comparability warning
- Skill score: a **density** in [0, 1) (words per token). Code score: an **unbounded count** per file. These have different units, so a raw-value KS test between them is not meaningful; the spec's min-max normalization (Figure 3) removes the unit but not the heavy-tail problem.
- To offer a like-for-like view, also compute `cc_per_loc` for code (complexity per line) and, optionally, `(n_conditional + n_constraint) / loc` for skills. Flag these as supplementary in outputs and figure captions.
- State direction explicitly in captions: higher = harder to read for both scores.

## Output columns (Phase 2A contract)
`file_id, corpus, stratum, readability, readability_unit, readability_method, readability_status, n_conditional, n_constraint, cognitive_complexity, readability_proxy, cc_per_loc, lexicon_version`
(`readability` is the headline column: skills score for skills; `cognitive_complexity` for code.)

## Tests
- Skills, CORE lexicon: `"If the file exists, you must not overwrite it unless told otherwise."` gives conditional = 3 (`if`, `unless`, `otherwise`), constraint = 1 (`must`), so score = 4 / n_tokens. With the extended lexicon, `must not` takes precedence and constraint stays 1.
- `"verify the result"` gives 0 matches (no `if` inside `verify`). `"Do   NOT"` and `"do\nnot"` each count as one `do not` constraint (case-insensitive, flexible whitespace). `"whenever"` does not count as `when` under the CORE lexicon.
- Empty text or `n_tokens == 0` gives `NaN`, not an exception.
- Code: hand-computed examples from the SonarSource white paper (a function with a `for` containing an `if` scores 1 + 2 = 3) must match exactly for every language in Tier A/B.
- Same input, same lexicon version, same output (determinism).

## Memory updates
`decisions.md` (lexicon version and contents, tier scope, file-score aggregation), `questions.md` (extended lexicon, language scope, density variants), `references.md` (SonarSource white paper, complexipy/lizard/tree-sitter versions), `lessons-learned.md` (parse failure rates per language).
