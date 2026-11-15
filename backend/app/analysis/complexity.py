"""Cyclomatic and cognitive complexity computation from AST nodes.

Uses tree-sitter parse trees to count decision points (cyclomatic)
and nested/compound logic (cognitive).
"""

from __future__ import annotations

import tree_sitter

from app.analysis.models import ASTNode, ComplexityScore

# ── Decision-point node types per language ───────────────────────

_BRANCH_TYPES_PY = {
    "if_statement", "elif_clause", "for_statement", "while_statement",
    "except_clause", "with_statement", "assert_statement",
    "conditional_expression", "boolean_operator",
    "match_statement", "case_clause",
}

_BRANCH_TYPES_JS = {
    "if_statement", "for_statement", "for_in_statement", "while_statement",
    "do_statement", "switch_case", "catch_clause", "ternary_expression",
    "binary_expression",  # && and || only
}

_NESTING_TYPES = {
    "if_statement", "for_statement", "for_in_statement", "while_statement",
    "do_statement", "try_statement", "with_statement", "match_statement",
}


def _count_cyclomatic(node: tree_sitter.Node, language: str) -> int:
    """Count cyclomatic complexity by walking the tree for decision points."""
    branch_types = _BRANCH_TYPES_PY if language == "python" else _BRANCH_TYPES_JS
    count = 1  # base path

    def walk(n: tree_sitter.Node) -> None:
        nonlocal count
        if n.type in branch_types:
            if n.type == "binary_expression":
                op = n.child_by_field_name("operator")
                if op and op.type in ("&&", "||", "and", "or"):
                    count += 1
            else:
                count += 1
        for child in n.children:
            walk(child)

    walk(node)
    return count


def _count_cognitive(node: tree_sitter.Node, depth: int = 0) -> int:
    """Count cognitive complexity: increments for nesting and breaks in linear flow."""
    total = 0

    for child in node.children:
        if child.type in _NESTING_TYPES:
            total += 1 + depth
            total += _count_cognitive(child, depth + 1)
        elif child.type in ("elif_clause", "else_clause", "except_clause",
                            "catch_clause", "finally_clause"):
            total += 1
            total += _count_cognitive(child, depth + 1)
        elif child.type == "boolean_operator" or (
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
    """Find the maximum nesting depth."""
    max_d = depth
    for child in node.children:
        if child.type in _NESTING_TYPES:
            max_d = max(max_d, _max_nesting_depth(child, depth + 1))
        else:
            max_d = max(max_d, _max_nesting_depth(child, depth))
    return max_d


def compute_complexity(node: ASTNode, source: bytes, language: str) -> ComplexityScore:
    """Compute complexity metrics for a single AST node."""
    import tree_sitter as ts

    lang_mod = {
        "python": "tree_sitter_python",
        "javascript": "tree_sitter_javascript",
        "typescript": "tree_sitter_typescript",
    }.get(language)
    if not lang_mod:
        return ComplexityScore(loc=node.end_line - node.start_line + 1)

    import importlib
    mod = importlib.import_module(lang_mod)
    ts_lang = ts.Language(mod.language())
    parser = ts.Parser(ts_lang)

    body = node.body_text.encode("utf-8") if isinstance(node.body_text, str) else node.body_text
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
    """Compute aggregate complexity for an entire file."""
    import tree_sitter as ts

    lang_mods = {
        "python": "tree_sitter_python",
        "javascript": "tree_sitter_javascript",
        "typescript": "tree_sitter_typescript",
    }
    lang_mod = lang_mods.get(language)
    if not lang_mod:
        lines = source.split(b"\n")
        return ComplexityScore(loc=len(lines))

    import importlib
    mod = importlib.import_module(lang_mod)
    ts_lang = ts.Language(mod.language())
    parser = ts.Parser(ts_lang)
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
