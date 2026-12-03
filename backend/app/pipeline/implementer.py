"""Implementer Agent -- generates reference implementations from task specs."""

from __future__ import annotations

from .architect import build_codebase_context
from .claude_client import ClaudeClient
from .prompts import (
    IMPLEMENTER_OUTPUT_SCHEMA,
    IMPLEMENTER_SYSTEM,
    IMPLEMENTER_USER,
)


def _format_requirements(spec: dict) -> str:
    lines = []
    for req in spec.get("requirements", []):
        priority = req.get("priority", "must").upper()
        lines.append(f"[{priority}] {req.get('id', '?')}: {req.get('description', '')}")
    return "\n".join(lines) or "(none)"


def _format_list(items: list) -> str:
    if not items:
        return "(none)"
    return "\n".join(f"- {item}" for item in items)


def _format_conventions(spec: dict) -> str:
    conv = spec.get("conventions", {})
    if not conv:
        return "(follow existing codebase patterns)"
    parts = []
    if conv.get("naming"):
        parts.append(f"Naming: {conv['naming']}")
    if conv.get("style"):
        parts.append(f"Style: {conv['style']}")
    if conv.get("patterns"):
        parts.append(f"Patterns: {conv['patterns']}")
    return "\n".join(parts) or "(follow existing codebase patterns)"


def generate_implementation(
    spec: dict,
    analysis: dict,
    client: ClaudeClient,
) -> dict:
    """Generate a reference implementation for a validated task specification.

    Returns a dict with: files, implementation_notes, requirements_addressed.
    """

    context = build_codebase_context(analysis)
    system = IMPLEMENTER_SYSTEM.format(codebase_context=context)

    user = IMPLEMENTER_USER.format(
        title=spec.get("title", "Untitled"),
        summary=spec.get("summary", ""),
        target_file=spec.get("target_file", ""),
        target_name=spec.get("target_name", ""),
        difficulty=spec.get("difficulty", "medium"),
        extension_type=spec.get("extension_type", ""),
        requirements_text=_format_requirements(spec),
        acceptance_text=_format_list(spec.get("acceptance_criteria", [])),
        edge_cases_text=_format_list(spec.get("edge_cases", [])),
        constraints_text=_format_list(spec.get("constraints", [])),
        conventions_text=_format_conventions(spec),
    )

    result = client.complete_structured(
        system=system,
        user_message=user,
        output_schema=IMPLEMENTER_OUTPUT_SCHEMA,
        tool_name="generate_implementation",
        cache_system=True,
        max_tokens=8192,
    )

    if isinstance(result, str):
        return {"files": [], "implementation_notes": result, "requirements_addressed": []}
    if not isinstance(result, dict):
        return {"files": [], "implementation_notes": str(result), "requirements_addressed": []}
    if "files" not in result:
        for v in result.values():
            if isinstance(v, dict) and "files" in v:
                return v
        result["files"] = result.get("files", [])
    return result
