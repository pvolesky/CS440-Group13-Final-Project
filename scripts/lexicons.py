"""Frozen, versioned lexicons for GitSkills Readability (Decision D-005).

Matches GEMINI.md and `.gemini/skills/readability_scoring/SKILL.md`:
- `CORE_V1`: exact terms named in GEMINI.md
- `EXTENDED_V1`: approved extension (D-005) covering `"etc."` across all skills
"""

from __future__ import annotations

LEXICON_VERSION = "EXTENDED_V1"

CORE_V1: dict[str, list[str]] = {
    "conditional": [
        "if",
        "unless",
        "otherwise",
        "when",
        "depends on",
    ],
    "constraint": [
        "must",
        "shall",
        "required",
        "do not",
        "never",
    ],
}

EXTENDED_V1: dict[str, list[str]] = {
    "conditional": [
        *CORE_V1["conditional"],
        "whenever",
        "else",
        "depending on",
        "provided that",
        "in case of",
    ],
    "constraint": [
        *CORE_V1["constraint"],
        "must not",
        "shall not",
        "requires",
        "don't",
        "always",
        "mandatory",
        "prohibited",
        "forbidden",
    ],
}

LEXICONS: dict[str, dict[str, list[str]]] = {
    "CORE_V1": CORE_V1,
    "EXTENDED_V1": EXTENDED_V1,
}
