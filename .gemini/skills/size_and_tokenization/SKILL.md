---
name: size_and_tokenization
description: Compute the Size metric - lines of code (LOC) per TheStack source file and token count per GitSkills skill file using a standard tokenizer (tiktoken). Use this skill whenever a task involves counting lines, LOC, SLOC, tokens, token counts, choosing or configuring a tokenizer, tiktoken, text length, or the Size column of the metrics tables - even if the user just says "how big are these files".
---

# Size: LOC for source code, tokens for skills (Phase 2A)

## Definitions

| Corpus | Primary `size` | Unit |
|---|---|---|
| Source code (TheStack) | physical lines in the file (LOC) | lines |
| Agent skills (GitSkills) | token count of the skill text | tokens |

Both corpora also get the *other* unit as a secondary column (`tokens` for code, `loc` for skills) so Phase 2B can make a unit-matched comparison in addition to the spec's LOC-vs-tokens comparison (see `metric_comparison`).

## Line counting
```python
def count_lines(text: str | None) -> int | None:
    """Physical lines. Counts '\n' (so CRLF works) and adds 1 for a final unterminated line."""
    if text is None:
        return None
    if text == "":
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)

def count_nonblank_lines(text: str | None) -> int | None:
    if text is None:
        return None
    return sum(1 for line in text.splitlines() if line.strip())
```
- Primary `size` for code is `loc = count_lines(content)`. Also output `sloc_nonblank`. "LOC" is ambiguous (physical vs non-blank vs non-comment); the physical definition is the default because it is language-independent. Log it in `decisions.md` and ask the user in `questions.md` whether they want non-blank LOC instead.
- Strip a leading BOM (`\ufeff`) before counting. Old-Mac `\r`-only files are rare; ignore but note.

## Token counting
Default tokenizer: **`tiktoken` with `cl100k_base`**, a widely used, reproducible BPE tokenizer. It is configurable with `--tokenizer` (e.g. `o200k_base`) and the choice is written to the output manifest.

```python
import tiktoken

def get_encoder(name: str = "cl100k_base"):
    return tiktoken.get_encoding(name)          # downloads vocab on first use; see offline note

def count_tokens(enc, text: str | None) -> int | None:
    if text is None:
        return None
    return len(enc.encode(text, disallowed_special=()))   # skill/code text may contain "<|endoftext|>" etc.
```
Notes:
- **Always pass `disallowed_special=()`.** Without it `encode` raises on text that contains special-token strings, which is plausible in prompt-engineering skills.
- Use `enc.encode_batch(texts, num_threads=8)` for throughput on 5,000 rows.
- tiktoken fetches its vocabulary file on first use. If the sandbox has no network, set `TIKTOKEN_CACHE_DIR` to a pre-populated folder and say so in `lessons-learned.md`. Do not silently switch to a whitespace tokenizer.
- Tokens are used as the denominator for the skill Readability score (`readability_scoring`). Use the **same** tokenizer and the **same** text there.
- Sensitivity check (once, in Phase 2A): recompute tokens with a second tokenizer and report Spearman rho between the two counts. A value near 1 means the tokenizer choice does not matter for the ECDFs.

## Edge cases
- `content is None` (non-representative GitSkills rows) gives `NaN`; empty string gives 0. Report how many rows were dropped and why. Exclude zero-size rows from log-scale plots but keep them in the CSV with a `size_zero` flag.
- Very large files: do not truncate silently. If a length cap is applied, add a `truncated` flag.
- Do not strip YAML front matter or code fences from skills for Size - Size is whole-file by definition. (A stripped variant is allowed only as a labeled sensitivity analysis.)

## Output columns (Phase 2A contract)
`file_id, corpus, stratum, size, size_unit, loc, sloc_nonblank, tokens, tokenizer, size_zero`

## Tests
- `count_lines("a\nb\n") == 2`, `count_lines("a\nb") == 2`, `count_lines("a\r\nb\r\n") == 2`, `count_lines("") == 0`, `count_lines(None) is None`.
- `count_tokens(get_encoder(), "hello world") == 2` for `cl100k_base`.
- `count_tokens(get_encoder(), "<|endoftext|>")` does not raise.
- Running on 100 rows of each corpus produces plausible distributions (code LOC median in the tens to low hundreds; skills in the hundreds to low thousands of tokens) - if not, inspect for truncation or null handling.

## Memory updates
`decisions.md` (LOC definition, tokenizer and version), `questions.md` (physical vs non-blank LOC), `references.md` (tiktoken version), `lessons-learned.md` (offline cache setup).
