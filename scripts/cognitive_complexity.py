"""SonarSource Cognitive Complexity (Tier A: complexipy; Tier B: tree-sitter).

Implements Decision D-004 and `.gemini/skills/readability_scoring/SKILL.md`:
- Tier A (Python): `complexipy.code_complexity`
- Tier B (JavaScript, TypeScript, TSX, Java, C, C++, Go): `tree-sitter` AST walk
  following SonarSource rules:
  1. +1 + nesting for nesting-incrementing control structures (`if`, `switch`,
     `for`, `while`, `do/while`, `catch`, ternary `? :`), where `else if` / `elif`
     adds +1 without extra nesting increment (its body stays at the `if`'s nesting),
     and `else` adds +1 without nesting penalty.
  2. +1 (no nesting penalty) for `else`, `goto`/labeled `break`/`continue`,
     and each maximal sequence of identical binary logical operators (`&&` / `||`).
  3. +1 per direct recursive call inside a named function/method.
  4. Nested functions/lambdas/arrow functions increase nesting depth for inner
     control structures without adding an increment themselves.
- Unsupported languages return `(nan, "unsupported_language", "none")` without proxy fallback.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import complexipy
from tree_sitter import Language, Node, Parser
import tree_sitter_c
import tree_sitter_cpp
import tree_sitter_go
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript


@dataclass(frozen=True)
class ComplexityResult:
    score: float
    status: str
    method: str


_LANG_ALIASES: dict[str, str] = {
    "python": "python",
    "javascript": "javascript",
    "js": "javascript",
    "jsx": "javascript",
    "typescript": "typescript",
    "ts": "typescript",
    "tsx": "tsx",
    "java": "java",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "go": "go",
    "golang": "go",
}

_TS_LANGUAGES: dict[str, Language] = {
    "javascript": Language(tree_sitter_javascript.language()),
    "typescript": Language(tree_sitter_typescript.language_typescript()),
    "tsx": Language(tree_sitter_typescript.language_tsx()),
    "java": Language(tree_sitter_java.language()),
    "c": Language(tree_sitter_c.language()),
    "cpp": Language(tree_sitter_cpp.language()),
    "go": Language(tree_sitter_go.language()),
}

_PARSERS: dict[str, Parser] = {
    name: Parser(lang) for name, lang in _TS_LANGUAGES.items()
}

SUPPORTED_LANGUAGES = frozenset({"python", *_TS_LANGUAGES.keys()})

# Node classifications across Tier B tree-sitter grammars
_FUNC_NODES = frozenset({
    "function_declaration",
    "function_definition",
    "method_declaration",
    "arrow_function",
    "function_expression",
    "func_literal",
    "constructor_declaration",
    "lambda_expression",
})

_LOOP_AND_CATCH_NODES = frozenset({
    "for_statement",
    "for_in_statement",
    "for_of_statement",
    "enhanced_for_statement",
    "while_statement",
    "do_statement",
    "switch_statement",
    "expression_switch_statement",
    "type_switch_statement",
    "select_statement",
    "catch_clause",
    "conditional_expression",
    "ternary_expression",
})

_IF_NODES = frozenset({
    "if_statement",
})

_ELSE_NODES = frozenset({
    "else_clause",
})

_JUMP_NODES = frozenset({
    "goto_statement",
})

_LABELED_JUMP_NODES = frozenset({
    "break_statement",
    "continue_statement",
})

_BINARY_EXPR_NODES = frozenset({
    "binary_expression",
})

_CALL_NODES = frozenset({
    "call_expression",
    "method_invocation",
})


def normalize_language(lang: str | None) -> str | None:
    if not lang:
        return None
    return _LANG_ALIASES.get(lang.strip().lower())


def _node_text(node: Node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _extract_func_name(node: Node, src: bytes) -> str | None:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(name_node, src)
    decl = node.child_by_field_name("declarator")
    while decl is not None:
        inner_name = decl.child_by_field_name("declarator") or decl.child_by_field_name("name")
        if decl.type in ("identifier", "field_identifier"):
            return _node_text(decl, src)
        if inner_name is None:
            break
        decl = inner_name
    return None


def _extract_call_name(node: Node, src: bytes) -> str | None:
    fn = node.child_by_field_name("function") or node.child_by_field_name("name")
    if fn is None:
        return None
    if fn.type in ("identifier", "field_identifier", "property_identifier"):
        return _node_text(fn, src)
    if fn.type in ("member_expression", "selector_expression", "field_expression"):
        prop = fn.child_by_field_name("property") or fn.child_by_field_name("field")
        if prop is not None:
            return _node_text(prop, src)
    return None


def _binary_operator(node: Node, src: bytes) -> str | None:
    op = node.child_by_field_name("operator")
    if op is not None:
        return _node_text(op, src)
    for ch in node.children:
        if not ch.is_named:
            txt = _node_text(ch, src)
            if txt in ("&&", "||"):
                return txt
    return None


def _has_label(node: Node) -> bool:
    if node.child_by_field_name("label") is not None:
        return True
    return any(ch.type in ("statement_identifier", "label_name", "identifier") for ch in node.children)


def _walk_logical_sequence(node: Node, src: bytes, current_op: str | None) -> int:
    """Count transitions across maximal sequences of `&&` and `||`."""
    if node.type not in _BINARY_EXPR_NODES:
        return 0
    op = _binary_operator(node, src)
    if op not in ("&&", "||"):
        return 0
    inc = 1 if op != current_op else 0
    left = node.child_by_field_name("left")
    right = node.child_by_field_name("right")
    if left is not None:
        inc += _walk_logical_sequence(left, src, op)
    if right is not None:
        inc += _walk_logical_sequence(right, src, op)
    return inc


def _score_tree_sitter(code: str, lang_key: str) -> ComplexityResult:
    parser = _PARSERS[lang_key]
    src = code.encode("utf-8")
    tree = parser.parse(src)
    root = tree.root_node
    if root.has_error:
        return ComplexityResult(math.nan, "parse_error", f"tree_sitter_{lang_key}")

    total = 0

    def walk(
        node: Node,
        nesting: int,
        func_name: str | None,
        is_else_if: bool = False,
        logical_parent_seen: bool = False,
    ) -> None:
        nonlocal total
        ntype = node.type

        # Function boundaries increase nesting for inner constructs, and reset recursion target
        if ntype in _FUNC_NODES:
            inner_name = _extract_func_name(node, src) or func_name
            next_nesting = nesting + 1 if func_name is not None else 0
            for ch in node.children:
                walk(ch, next_nesting, inner_name, False, False)
            return

        if ntype in _IF_NODES:
            if is_else_if:
                # SonarSource: `else if` gets +1 without nesting penalty; body stays at same nesting
                total += 1
                next_nesting = nesting
            else:
                total += 1 + nesting
                next_nesting = nesting + 1

            alt = node.child_by_field_name("alternative")
            for ch in node.children:
                if ch == alt:
                    if alt.type == "if_statement":
                        walk(ch, nesting, func_name, is_else_if=True, logical_parent_seen=False)
                    elif alt.type == "else_clause":
                        # Check whether else_clause wraps a single `if_statement` (`else if`)
                        named = [c for c in alt.children if c.is_named]
                        if len(named) == 1 and named[0].type == "if_statement":
                            walk(named[0], nesting, func_name, is_else_if=True, logical_parent_seen=False)
                        else:
                            total += 1
                            for ech in alt.children:
                                walk(ech, next_nesting, func_name, False, False)
                    else:
                        total += 1
                        walk(ch, next_nesting, func_name, False, False)
                else:
                    walk(ch, next_nesting, func_name, False, False)
            return

        if ntype in _LOOP_AND_CATCH_NODES:
            total += 1 + nesting
            for ch in node.children:
                walk(ch, nesting + 1, func_name, False, False)
            return

        if ntype in _JUMP_NODES or (ntype in _LABELED_JUMP_NODES and _has_label(node)):
            total += 1
            return

        if ntype in _BINARY_EXPR_NODES:
            op = _binary_operator(node, src)
            if op in ("&&", "||"):
                if not logical_parent_seen:
                    total += _walk_logical_sequence(node, src, None)
                # Still traverse children for nested calls/ternaries without recounting boolean chains
                for ch in node.children:
                    walk(ch, nesting, func_name, False, True)
                return

        if ntype in _CALL_NODES and func_name is not None:
            called = _extract_call_name(node, src)
            if called == func_name:
                total += 1

        for ch in node.children:
            walk(ch, nesting, func_name, False, False)

    walk(root, 0, None)
    return ComplexityResult(float(total), "ok", f"tree_sitter_{lang_key}")


def _score_python(code: str) -> ComplexityResult:
    try:
        res = complexipy.code_complexity(code)
    except Exception:
        return ComplexityResult(math.nan, "parse_error", "complexipy")
    return ComplexityResult(float(res.complexity), "ok", "complexipy")


def compute_cognitive_complexity(code: str | None, lang: str | None) -> ComplexityResult:
    """Compute SonarSource cognitive complexity for supported Tier A/B languages."""
    if code is None:
        return ComplexityResult(math.nan, "null_content", "none")
    norm = normalize_language(lang)
    if norm is None:
        return ComplexityResult(math.nan, "unsupported_language", "none")
    if norm == "python":
        return _score_python(code)
    return _score_tree_sitter(code, norm)
