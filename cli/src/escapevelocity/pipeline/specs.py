"""Plain-text rendering of a task specification for agent prompts."""

from __future__ import annotations

import re

from escapevelocity.specnorm import normalize_spec


def render_spec(task: dict) -> str:
    task = normalize_spec(dict(task))
    lines = [f"Title: {task.get('title', 'Untitled')}"]
    if task.get("summary"):
        lines.append(f"Summary: {task['summary']}")
    if task.get("target_file"):
        target = task["target_file"]
        if task.get("target_name"):
            target += f" ({task['target_name']})"
        lines.append(f"Main location: {target}")
    if task.get("public_interface"):
        lines += ["", "Public interface:", str(task["public_interface"]).strip()]

    reqs = task.get("requirements") or []
    if reqs:
        lines += ["", "Requirements:"]
        for i, r in enumerate(reqs, 1):
            if isinstance(r, dict):
                lines.append(
                    f"- [{str(r.get('priority', 'must')).upper()}] {r.get('id') or f'R{i}'}: "
                    f"{r.get('description', '')}"
                )
            else:
                lines.append(f"- {r}")

    for title, key in (
        ("Acceptance criteria", "acceptance_criteria"),
        ("Edge cases", "edge_cases"),
        ("Constraints", "constraints"),
    ):
        items = task.get(key) or []
        if items:
            lines += ["", f"{title}:"] + [f"- {x}" for x in items]

    locs = task.get("code_locations") or task.get("files_to_modify") or []
    if locs:
        lines += ["", "Code locations: " + ", ".join(str(x) for x in locs)]
    return "\n".join(lines)


def test_module_path(task: dict, test_dir: str = "tests") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(task.get("title", "task")).lower()).strip("_")
    return f"{test_dir}/test_ev_{slug[:40].rstrip('_') or 'task'}.py"
