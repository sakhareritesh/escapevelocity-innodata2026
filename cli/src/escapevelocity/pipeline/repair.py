"""Repair Agent: fixes a candidate task from the real Docker test output."""

from __future__ import annotations

from escapevelocity.patching import EditResult, apply_edits

from .budget import structured_call
from .implementer import syntax_errors
from .prompts import EDIT_RULES, REPAIR_OUTPUT_SCHEMA, REPAIR_SYSTEM, REPAIR_USER
from .source_context import changed_regions
from .specs import render_spec

MAX_OUTPUT_TOKENS = 8000


def _details(report: dict) -> str:
    lines = []
    if report.get("broken_existing"):
        lines.append("Existing tests broken by the reference solution:")
        lines += [f"  - {t}" for t in report["broken_existing"][:15]]
    if report.get("feature_failing_with_solution"):
        lines.append("Feature tests FAILING with the reference solution:")
        lines += [f"  - {t}" for t in report["feature_failing_with_solution"][:15]]
    if report.get("feature_passing_at_base"):
        lines.append("Feature tests that already PASS on the original code (they test old behaviour):")
        lines += [f"  - {t}" for t in report["feature_passing_at_base"][:15]]
    lines.append(
        f"Feature tests that fail before and pass after: {len(report.get('fail_to_pass', []))}"
        f" of {report.get('feature_total', 0)}"
    )
    return "\n".join(lines)


def repair_prompts(
    task: dict,
    report: dict,
    repo_path: str,
    files: dict[str, str],
    test_path: str,
    test_content: str,
    repo_notes: str,
) -> tuple[str, str]:
    system = REPAIR_SYSTEM.format(edit_rules=EDIT_RULES, repo_notes=repo_notes)
    user = REPAIR_USER.format(
        spec_text=render_spec(task),
        reason=report.get("reason", "unknown"),
        details=_details(report),
        changed_regions=changed_regions(repo_path, files),
        test_path=test_path,
        test_content=test_content,
        failure_log=report.get("solution_failures") or "(no output captured)",
    )
    return system, user


def repair_task(
    task: dict,
    report: dict,
    repo_path: str,
    files: dict[str, str],
    test_path: str,
    test_content: str,
    client,
    repo_notes: str = "",
    guard=None,
    label: str = "repair",
) -> tuple[dict, EditResult, str]:
    """Return (raw model output, patched files, new test module content)."""
    system, user = repair_prompts(task, report, repo_path, files, test_path, test_content, repo_notes)
    out = structured_call(
        client, system=system, user=user, schema=REPAIR_OUTPUT_SCHEMA,
        tool_name="repair_task", max_tokens=MAX_OUTPUT_TOKENS, guard=guard, label=label,
    )
    result = apply_edits(
        repo_path, out.get("edits") or [], out.get("new_files") or [], start_files=files,
    )
    result.errors.extend(syntax_errors(result.files))

    new_tests = (out.get("test_file_content") or "").replace("\r\n", "\n").strip()
    if new_tests:
        new_tests += "\n"
        try:
            compile(new_tests, test_path, "exec")
        except SyntaxError as exc:
            result.errors.append(f"{test_path}:{exc.lineno}: SyntaxError: {exc.msg}")
            new_tests = ""
    return out, result, new_tests or test_content
