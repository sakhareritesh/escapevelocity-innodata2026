"""Tester Agent: writes the hidden feature-test module of a task."""

from __future__ import annotations

from .budget import structured_call
from .prompts import TESTER_OUTPUT_SCHEMA, TESTER_SYSTEM, TESTER_USER
from .source_context import test_conventions
from .specs import render_spec

MAX_OUTPUT_TOKENS = 6000
MAX_PATCH_CHARS = 14000


def tester_prompts(
    task: dict,
    patch: str,
    repo_path: str,
    test_path: str,
    test_cmd: str,
    repo_notes: str,
) -> tuple[str, str]:
    if len(patch) > MAX_PATCH_CHARS:
        patch = patch[:MAX_PATCH_CHARS] + "\n... (patch truncated)"
    system = TESTER_SYSTEM.format(repo_notes=repo_notes)
    user = TESTER_USER.format(
        spec_text=render_spec(task),
        patch=patch,
        test_conventions=test_conventions(repo_path, task.get("target_file", "")),
        test_path=test_path,
        test_cmd=test_cmd,
    )
    return system, user


def generate_tests(
    task: dict,
    patch: str,
    repo_path: str,
    client,
    test_path: str,
    test_cmd: str = "python -m pytest",
    repo_notes: str = "",
    guard=None,
    label: str = "tester",
) -> dict:
    """Return {"path", "content", "tests", "notes"} for the feature-test module."""
    system, user = tester_prompts(task, patch, repo_path, test_path, test_cmd, repo_notes)
    out = structured_call(
        client, system=system, user=user, schema=TESTER_OUTPUT_SCHEMA,
        tool_name="write_feature_tests", max_tokens=MAX_OUTPUT_TOKENS, guard=guard, label=label,
    )
    content = (out.get("test_file_content") or "").replace("\r\n", "\n")
    if content and not content.endswith("\n"):
        content += "\n"
    compile(content, test_path, "exec")   # raises SyntaxError on a broken module
    return {
        "path": test_path,
        "content": content,
        "tests": out.get("tests") or [],
        "notes": out.get("test_notes", ""),
    }
