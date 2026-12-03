"""Specifier Agent: turns a task idea into a precise, source-grounded specification."""

from __future__ import annotations

from escapevelocity.specnorm import normalize_spec

from .architect import build_codebase_context
from .budget import structured_call
from .prompts import (
    SPECIFIER_OUTPUT_SCHEMA,
    SPECIFIER_REGEN_SUFFIX,
    SPECIFIER_SYSTEM,
    SPECIFIER_USER,
)
from .source_context import task_source_context

MAX_OUTPUT_TOKENS = 4096


def generate_spec(
    task: dict,
    analysis: dict,
    client,
    repo_path: str = "",
    guard=None,
    label: str = "specifier",
) -> dict:
    """Generate a complete requirements specification for a coding task.

    If the task carries ``_regen_feedback`` / ``_regen_suggestions`` (set after
    a failed quality check) the prompt includes that feedback.
    """
    system = SPECIFIER_SYSTEM.format(codebase_context=build_codebase_context(analysis))
    user = SPECIFIER_USER.format(
        title=task.get("title", "Untitled"),
        description=task.get("description", ""),
        target_file=task.get("target_file", ""),
        target_name=task.get("target_name", ""),
        difficulty=task.get("difficulty", "medium"),
        source_context=task_source_context(repo_path, task, budget=300),
    )

    if task.get("_regen_feedback"):
        suggestions = task.get("_regen_suggestions") or []
        user += SPECIFIER_REGEN_SUFFIX.format(
            feedback=task["_regen_feedback"],
            suggestions="\n".join(f"- {s}" for s in suggestions) or "(none)",
        )

    spec = structured_call(
        client, system=system, user=user, schema=SPECIFIER_OUTPUT_SCHEMA,
        tool_name="generate_spec", max_tokens=MAX_OUTPUT_TOKENS, guard=guard, label=label,
    )
    spec = normalize_spec(spec)

    for key in ("difficulty", "target_file", "target_name", "extension_type",
                "skills_tested", "rationale", "description"):
        spec.setdefault(key, task.get(key, "" if key != "skills_tested" else []))
    spec["difficulty"] = task.get("difficulty", spec.get("difficulty", "medium"))
    spec["target_file"] = task.get("target_file", spec.get("target_file", ""))
    spec["target_name"] = task.get("target_name", spec.get("target_name", ""))
    return spec
