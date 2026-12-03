"""Specifier Agent — generates detailed requirements for coding tasks."""

from __future__ import annotations

from .architect import build_codebase_context
from .claude_client import ClaudeClient
from .prompts import (
    SPECIFIER_OUTPUT_SCHEMA,
    SPECIFIER_REGEN_SUFFIX,
    SPECIFIER_SYSTEM,
    SPECIFIER_USER,
)


def generate_spec(
    task: dict,
    analysis: dict,
    client: ClaudeClient,
) -> dict:
    """Generate a complete requirements specification for a coding task.

    If the task contains ``_regen_feedback`` / ``_regen_suggestions`` keys
    (set by the scorer after a failed pass), the prompt includes that
    feedback so the LLM corrects the issues.
    """

    context = build_codebase_context(analysis)
    system = SPECIFIER_SYSTEM.format(codebase_context=context)

    user = SPECIFIER_USER.format(
        title=task.get("title", "Untitled"),
        description=task.get("description", ""),
        target_file=task.get("target_file", ""),
        target_name=task.get("target_name", ""),
        difficulty=task.get("difficulty", "medium"),
    )

    regen_feedback = task.get("_regen_feedback", "")
    regen_suggestions = task.get("_regen_suggestions", [])
    if regen_feedback:
        user += SPECIFIER_REGEN_SUFFIX.format(
            feedback=regen_feedback,
            suggestions="\n".join(f"- {s}" for s in regen_suggestions) if regen_suggestions else "(none)",
        )

    spec = client.complete_structured(
        system=system,
        user_message=user,
        output_schema=SPECIFIER_OUTPUT_SCHEMA,
        tool_name="generate_spec",
        cache_system=True,
    )

    if isinstance(spec, list):
        spec = spec[0] if spec and isinstance(spec[0], dict) else {}
    if not isinstance(spec, dict):
        spec = {}

    if not spec.get("title"):
        spec["title"] = task.get("title", "Untitled")
    spec["difficulty"] = task.get("difficulty", "medium")
    spec["target_file"] = task.get("target_file", "")
    spec["target_name"] = task.get("target_name", "")
    spec["extension_type"] = task.get("extension_type", "")
    spec["skills_tested"] = task.get("skills_tested", [])
    spec["rationale"] = task.get("rationale", "")

    return spec
