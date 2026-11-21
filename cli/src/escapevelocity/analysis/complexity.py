"""Cyclomatic and cognitive complexity computation from AST nodes.

Uses tree-sitter parse trees to count decision points (cyclomatic)
and nested/compound logic (cognitive). Supports all 12 parser languages.
"""

from __future__ import annotations

import tree_sitter

from escapevelocity.analysis.models import ASTNode, ComplexityScore
from escapevelocity.analysis.parser import _get_parser

# ── Decision-point node types per language family ────────────────

_BRANCH_TYPES_PY = {
    "if_statement", "elif_clause", "for_statement", "while_statement",
    "except_clause", "with_statement", "assert_statement",
    "conditional_expression", "boolean_operator",
    "match_statement", "case_clause",
}

_BRANCH_TYPES_CLIKE = {
    "if_statement", "for_statement", "for_in_statement", "while_statement",
    "do_statement", "switch_case", "catch_clause", "ternary_expression",
    "binary_expression",
}

_BRANCH_TYPES_RUBY = {
    "if", "elsif", "unless", "case", "when", "while", "until",
    "for", "rescue", "conditional", "binary",
}

_BRANCH_TYPES_GO = {
    "if_statement", "for_statement", "expression_case", "default_case",
    "type_case", "select_statement", "communication_case",
    "binary_expression",
}

_BRANCH_TYPES_RUST = {
    "if_expression", "if_let_expression", "for_expression",
    "while_expression", "while_let_expression", "loop_expression",
    "match_arm", "binary_expression",
}

_LANG_BRANCH_MAP: dict[str, set[str]] = {
    "python": _BRANCH_TYPES_PY,
    "ruby": _BRANCH_TYPES_RUBY,
    "go": _BRANCH_TYPES_GO,
    "rust": _BRANCH_TYPES_RUST,
}

_NESTING_TYPES = {
    "if_statement", "if_expression", "if_let_expression",
    "for_statement", "for_in_statement", "for_expression",
    "while_statement", "while_expression", "while_let_expression",
    "do_statement", "try_statement", "with_statement",
    "match_statement", "match_expression", "loop_expression",
    "if", "unless", "while", "until", "for", "case",
}


def _get_branch_types(language: str) -> set[str]:
    return _LANG_BRANCH_MAP.get(language, _BRANCH_TYPES_CLIKE)


def _count_cyclomatic(node: tree_sitter.Node, language: str) -> int:
    branch_types = _get_branch_types(language)
    count = 1

    def walk(n: tree_sitter.Node) -> None:
        nonlocal count
        if n.type in branch_types:
            if n.type == "binary_expression":
                op = n.child_by_field_name("operator")
                if op and op.type in ("&&", "||", "and", "or"):
                    count += 1
            elif n.type == "binary" or n.type == "boolean_operator":
                count += 1
            else:
                count += 1
        for child in n.children:
            walk(child)

    walk(node)
    return count


def _count_cognitive(node: tree_sitter.Node, depth: int = 0) -> int:
    total = 0

    for child in node.children:
        if child.type in _NESTING_TYPES:
            total += 1 + depth
            total += _count_cognitive(child, depth + 1)
        elif child.type in ("elif_clause", "elsif", "else_clause", "else",
                            "except_clause", "rescue", "catch_clause",
                            "finally_clause", "ensure"):
            total += 1
            total += _count_cognitive(child, depth + 1)
        elif child.type == "boolean_operator" or child.type == "binary" or (
            child.type == "binary_expression"
            and child.child_by_field_name("operator")
            and child.child_by_field_name("operator").type in ("&&", "||")
        ):
            total += 1
            total += _count_cognitive(child, depth)
        else:
            total += _count_cognitive(child, depth)

    return total


def _max_nesting_depth(node: tree_sitter.Node, depth: int = 0) -> int:
    max_d = depth
    for child in node.children:
        if child.type in _NESTING_TYPES:
            max_d = max(max_d, _max_nesting_depth(child, depth + 1))
        else:
            max_d = max(max_d, _max_nesting_depth(child, depth))
    return max_d


def compute_complexity(node: ASTNode, source: bytes, language: str) -> ComplexityScore:
    try:
        parser = _get_parser(language)
    except ValueError:
        return ComplexityScore(loc=node.end_line - node.start_line + 1)

    body = node.body_text.encode("utf-8") if isinstance(node.body_text, str) else (node.body_text or b"")
    if not body:
        return ComplexityScore(loc=node.end_line - node.start_line + 1)

    tree = parser.parse(body)
    lines = body.split(b"\n")
    sloc = sum(1 for line in lines if line.strip())

    return ComplexityScore(
        cyclomatic=_count_cyclomatic(tree.root_node, language),
        cognitive=_count_cognitive(tree.root_node),
        loc=node.end_line - node.start_line + 1,
        sloc=sloc,
        max_nesting=_max_nesting_depth(tree.root_node),
    )


def compute_file_complexity(source: bytes, language: str) -> ComplexityScore:
    try:
        parser = _get_parser(language)
    except ValueError:
        lines = source.split(b"\n")
        return ComplexityScore(loc=len(lines))

    tree = parser.parse(source)
    lines = source.split(b"\n")
    sloc = sum(1 for line in lines if line.strip())

    return ComplexityScore(
        cyclomatic=_count_cyclomatic(tree.root_node, language),
        cognitive=_count_cognitive(tree.root_node),
        loc=len(lines),
        sloc=sloc,
        max_nesting=_max_nesting_depth(tree.root_node),
    )
