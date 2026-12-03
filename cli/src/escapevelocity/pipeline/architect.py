"""Architect Agent — selects and frames coding tasks from extension points."""

from __future__ import annotations

from .budget import structured_call
from .claude_client import ClaudeClient
from .source_context import public_api, upstream_changes
from .prompts import (
    ARCHITECT_OUTPUT_SCHEMA,
    ARCHITECT_SYSTEM,
    ARCHITECT_USER,
    CODEBASE_CONTEXT_TEMPLATE,
)


def build_codebase_context(analysis: dict) -> str:
    """Build the XML codebase context string from a Cartographer result dict."""

    lang_breakdown = analysis.get("language_breakdown", {})
    lang_lines = [
        f"  {lang}: {pct * 100:.1f}%"
        for lang, pct in sorted(lang_breakdown.items(), key=lambda x: x[1], reverse=True)
    ]

    conv = analysis.get("conventions", {})
    conv_lines = [f"  {k}: {v}" for k, v in conv.items() if v and v != "unknown"]

    complexity = analysis.get("complexity_summary", {})
    test = analysis.get("test_infra", {})

    ep_lines = []
    for ep in analysis.get("extension_points", [])[:30]:
        ep_lines.append(
            f"  [{ep.get('score', 0):.3f}] {ep.get('type', 'unknown'):20s} "
            f"{ep.get('name', '?'):30s} in {ep.get('file', '?')} "
            f"(LOC:{ep.get('loc', 0)}, CC:{ep.get('cyclomatic_complexity', 0)}, "
            f"tested:{ep.get('has_tests', False)})"
        )

    return CODEBASE_CONTEXT_TEMPLATE.format(
        languages="\n".join(lang_lines) or "  (unknown)",
        conventions="\n".join(conv_lines) or "  (not detected)",
        avg_cc=complexity.get("avg_cyclomatic", 0),
        max_cc=complexity.get("max_cyclomatic", 0),
        files_analyzed=complexity.get("files_analyzed", 0),
        test_framework=test.get("framework", "unknown"),
        test_file_count=test.get("test_file_count", 0),
        test_count=test.get("test_count", 0),
        ep_count=analysis.get("extension_point_count", 0),
        extension_points="\n".join(ep_lines),
    )


def select_tasks(
    analysis: dict,
    client: ClaudeClient,
    num_tasks: int = 5,
    repo_path: str = "",
    guard=None,
) -> list[dict]:
    """Use the Architect agent to select coding tasks from the analysis.

    Returns a list of task dicts with: title, description, target_file,
    target_name, extension_type, difficulty, rationale, skills_tested.
    """

    context = build_codebase_context(analysis)
    system = ARCHITECT_SYSTEM.format(codebase_context=context)
    upstream_text = ""
    if repo_path:
        upstream_text, analysis["_upstream"] = upstream_changes(repo_path)
    user = ARCHITECT_USER.format(
        num_tasks=num_tasks,
        public_api=public_api(repo_path, analysis) if repo_path else "(not available)",
        upstream_changes=upstream_text or "(none found)",
    )

    result = structured_call(
        client, system=system, user=user, schema=ARCHITECT_OUTPUT_SCHEMA,
        tool_name="select_tasks", max_tokens=6000, guard=guard, label="architect",
    )

    if isinstance(result, list):
        tasks = result
    else:
        tasks = result.get("tasks", [])
    return [t for t in tasks if isinstance(t, dict)]
