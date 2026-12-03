"""Implementer Agent: writes the reference solution as search/replace edits
against the real source code."""

from __future__ import annotations

from escapevelocity.patching import EditResult, apply_edits

from .budget import structured_call
from .prompts import (
    EDIT_RULES,
    IMPLEMENTER_OUTPUT_SCHEMA,
    IMPLEMENTER_RETRY_SUFFIX,
    IMPLEMENTER_SYSTEM,
    IMPLEMENTER_USER,
)
from .source_context import task_source_context
from .specs import render_spec

MAX_OUTPUT_TOKENS = 6000


def implementer_prompts(task: dict, repo_path: str, repo_notes: str) -> tuple[str, str]:
    system = IMPLEMENTER_SYSTEM.format(edit_rules=EDIT_RULES, repo_notes=repo_notes)
    user = IMPLEMENTER_USER.format(
        spec_text=render_spec(task),
        source_context=task_source_context(repo_path, task, budget=420),
    )
    return system, user


def syntax_errors(files: dict[str, str]) -> list[str]:
    errors = []
    for path, content in files.items():
        if not path.endswith(".py"):
            continue
        try:
            compile(content, path, "exec")
        except SyntaxError as exc:
            errors.append(f"{path}:{exc.lineno}: SyntaxError: {exc.msg}")
    return errors


def generate_implementation(
    task: dict,
    repo_path: str,
    client,
    repo_notes: str = "",
    previous_errors: list[str] | None = None,
    guard=None,
    label: str = "implementer",
) -> tuple[dict, EditResult]:
    """Ask the model for edits and apply them in memory.

    Returns the raw model output and the applied result (``result.files`` maps
    each touched path to its new content; ``result.errors`` lists edits that
    could not be applied or files that no longer compile).
    """
    system, user = implementer_prompts(task, repo_path, repo_notes)
    if previous_errors:
        user += IMPLEMENTER_RETRY_SUFFIX.format(errors="\n".join(f"- {e}" for e in previous_errors))

    out = structured_call(
        client, system=system, user=user, schema=IMPLEMENTER_OUTPUT_SCHEMA,
        tool_name="write_solution", max_tokens=MAX_OUTPUT_TOKENS, guard=guard, label=label,
    )
    result = apply_edits(repo_path, out.get("edits") or [], out.get("new_files") or [])
    result.errors.extend(syntax_errors(result.files))
    return out, result
