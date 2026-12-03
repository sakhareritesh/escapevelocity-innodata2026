"""Tester Agent -- generates feature tests and regression tests."""

from __future__ import annotations

from .architect import build_codebase_context
from .claude_client import ClaudeClient
from .prompts import (
    TESTER_OUTPUT_SCHEMA,
    TESTER_REGEN_SUFFIX,
    TESTER_SYSTEM,
    TESTER_USER,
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


def _summarize_implementation(implementation: dict) -> str:
    files = implementation.get("files", [])
    if not files:
        return "(no implementation files)"
    lines = []
    for f in files:
        action = f.get("action", "modify")
        path = f.get("path", "?")
        desc = f.get("description", "")
        content = f.get("content", "")
        loc = content.count("\n") + 1 if content else 0
        lines.append(f"[{action.upper()}] {path} ({loc} lines) -- {desc}")
        if content:
            preview = content[:500]
            lines.append(f"```\n{preview}\n```")
    return "\n\n".join(lines)


def generate_tests(
    spec: dict,
    implementation: dict,
    analysis: dict,
    client: ClaudeClient,
) -> dict:
    """Generate feature tests and regression tests for an implementation.

    Returns a dict with: feature_tests, regression_tests, test_notes,
    coverage_summary.
    """

    context = build_codebase_context(analysis)
    system = TESTER_SYSTEM.format(codebase_context=context)

    conv = analysis.get("conventions", {})
    test_framework = conv.get("test_framework", "unknown")
    test_conventions = []
    if conv.get("naming"):
        test_conventions.append(f"Naming: {conv['naming']}")
    if conv.get("docstring_style"):
        test_conventions.append(f"Docstring: {conv['docstring_style']}")

    regen_suffix = ""
    test_feedback = spec.get("_test_feedback", "")
    if test_feedback:
        missing = spec.get("_missing_tests", [])
        weak = spec.get("_weak_tests", [])
        regen_suffix = TESTER_REGEN_SUFFIX.format(
            feedback=test_feedback,
            missing_tests="\n".join(f"- {m}" for m in missing) if missing else "(none)",
            weak_tests="\n".join(f"- {w}" for w in weak) if weak else "(none)",
        )

    user = TESTER_USER.format(
        title=spec.get("title", "Untitled"),
        summary=spec.get("summary", ""),
        target_file=spec.get("target_file", ""),
        difficulty=spec.get("difficulty", "medium"),
        requirements_text=_format_requirements(spec),
        acceptance_text=_format_list(spec.get("acceptance_criteria", [])),
        edge_cases_text=_format_list(spec.get("edge_cases", [])),
        implementation_summary=_summarize_implementation(implementation),
        test_framework=test_framework,
        test_conventions="\n".join(test_conventions) or "(follow existing test patterns)",
        regen_suffix=regen_suffix,
    )

    result = client.complete_structured(
        system=system,
        user_message=user,
        output_schema=TESTER_OUTPUT_SCHEMA,
        tool_name="generate_tests",
        cache_system=True,
        max_tokens=8192,
    )

    if isinstance(result, str):
        return {"feature_tests": [], "regression_tests": [], "test_notes": result, "coverage_summary": {}}
    if not isinstance(result, dict):
        return {"feature_tests": [], "regression_tests": [], "test_notes": str(result), "coverage_summary": {}}
    return result
