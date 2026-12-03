"""Convert pipeline results into Harbor-compatible task package directories."""

from __future__ import annotations

import json
import re
import textwrap
from pathlib import Path

from .repos import RepoConfig


def export_harbor_tasks(
    tasks: list[dict],
    repo_config: RepoConfig,
    base_commit: str,
    output_dir: str,
) -> list[str]:
    """Export pipeline task results as Harbor task package directories.

    Returns a list of created directory paths.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    created = []

    for i, task in enumerate(tasks):
        if not task.get("implementation", {}).get("files"):
            continue

        task_dir = out / f"task_{i + 1:02d}"
        task_dir.mkdir(parents=True, exist_ok=True)

        _write_task_toml(task_dir, task, repo_config, base_commit, i + 1)
        _write_instruction_md(task_dir, task)
        _write_solution(task_dir, task, repo_config)
        _write_tests(task_dir, task, repo_config)
        _write_environment(task_dir, repo_config, base_commit)

        created.append(str(task_dir))

    return created


def _write_task_toml(
    task_dir: Path,
    task: dict,
    repo_config: RepoConfig,
    base_commit: str,
    task_num: int,
) -> None:
    slug = _slugify(task.get("title", f"task-{task_num}"))
    difficulty = task.get("difficulty", "medium").upper()

    content = textwrap.dedent(f"""\
        [task]
        id = "ev-{slug}"
        version = "1.0.0"
        title = {_toml_str(task.get("title", f"Task {task_num}"))}
        difficulty = "{difficulty}"

        [repository]
        url = "{repo_config.url}"
        name = "{repo_config.name}"
        base_commit = "{base_commit}"
        language = "{repo_config.language}"

        [environment]
        test_runner = "{repo_config.test_runner}"
        install_cmd = {_toml_str(repo_config.install_cmd)}
        test_cmd = {_toml_str(repo_config.test_cmd)}

        [metadata]
        generator = "escapevelocity"
        generator_version = "1.0.0"
    """)
    (task_dir / "task.toml").write_text(content, encoding="utf-8")


def _write_instruction_md(task_dir: Path, task: dict) -> None:
    title = task.get("title", "Untitled Task")
    summary = task.get("summary", task.get("description", ""))
    difficulty = task.get("difficulty", "medium")
    target_file = task.get("target_file", "")
    requirements = task.get("requirements", [])
    acceptance = task.get("acceptance_criteria", [])
    edge_cases = task.get("edge_cases", [])
    constraints = task.get("constraints", [])

    lines = [f"# {title}", ""]

    if summary:
        lines.extend([summary, ""])

    lines.extend([f"**Difficulty:** {difficulty}", ""])

    if target_file:
        lines.extend([f"**Target file:** `{target_file}`", ""])

    if requirements:
        lines.extend(["## Requirements", ""])
        for req in requirements:
            if isinstance(req, dict):
                priority = req.get("priority", "must").upper()
                desc = req.get("description", "")
                lines.append(f"- **[{priority}]** {desc}")
            else:
                lines.append(f"- {req}")
        lines.append("")

    if acceptance:
        lines.extend(["## Acceptance Criteria", ""])
        for criterion in acceptance:
            lines.append(f"- {criterion}")
        lines.append("")

    if edge_cases:
        lines.extend(["## Edge Cases", ""])
        for case in edge_cases:
            lines.append(f"- {case}")
        lines.append("")

    if constraints:
        lines.extend(["## Constraints", ""])
        for c in constraints:
            lines.append(f"- {c}")
        lines.append("")

    (task_dir / "instruction.md").write_text("\n".join(lines), encoding="utf-8")


def _write_solution(task_dir: Path, task: dict, repo_config: RepoConfig) -> None:
    sol_dir = task_dir / "solution"
    sol_dir.mkdir(exist_ok=True)

    impl = task.get("implementation", {})
    files = impl.get("files", [])

    patch_lines = []
    for f in files:
        file_path = f.get("path", "")
        content = f.get("content", "")
        action = f.get("action", "modify")

        if not file_path or not content:
            continue

        content_lines = content.splitlines()

        if action == "create":
            patch_lines.append(f"--- /dev/null")
            patch_lines.append(f"+++ b/{file_path}")
            patch_lines.append(f"@@ -0,0 +1,{len(content_lines)} @@")
            for line in content_lines:
                patch_lines.append(f"+{line}")
        else:
            patch_lines.append(f"--- a/{file_path}")
            patch_lines.append(f"+++ b/{file_path}")
            patch_lines.append(f"@@ -1,0 +1,{len(content_lines)} @@")
            for line in content_lines:
                patch_lines.append(f"+{line}")

        patch_lines.append("")

    patch_content = "\n".join(patch_lines)
    (sol_dir / "patch.diff").write_text(patch_content, encoding="utf-8")

    for f in files:
        file_path = f.get("path", "")
        content = f.get("content", "")
        if file_path and content:
            full_path = sol_dir / file_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")


def _write_tests(task_dir: Path, task: dict, repo_config: RepoConfig) -> None:
    tests_dir = task_dir / "tests"
    tests_dir.mkdir(exist_ok=True)

    tests = task.get("tests", {})
    feature_tests = tests.get("feature_tests", [])
    regression_tests = tests.get("regression_tests", [])

    fail_to_pass = []
    for ft in feature_tests:
        path = ft.get("path", "")
        content = ft.get("content", "")
        if path and content:
            full_path = tests_dir / path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            test_names = _extract_test_names(content, repo_config.language)
            if test_names:
                fail_to_pass.extend(test_names)
            else:
                fail_to_pass.append(path)

    pass_to_pass = []
    for rt in regression_tests:
        path = rt.get("path", "")
        content = rt.get("content", "")
        if path and content:
            full_path = tests_dir / path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            test_names = _extract_test_names(content, repo_config.language)
            if test_names:
                pass_to_pass.extend(test_names)
            else:
                pass_to_pass.append(path)

    (tests_dir / "fail_to_pass.json").write_text(
        json.dumps(fail_to_pass, indent=2), encoding="utf-8"
    )
    (tests_dir / "pass_to_pass.json").write_text(
        json.dumps(pass_to_pass, indent=2), encoding="utf-8"
    )

    _write_test_runner(tests_dir, repo_config)


def _write_test_runner(tests_dir: Path, repo_config: RepoConfig) -> None:
    if repo_config.language == "python":
        script = textwrap.dedent("""\
            #!/bin/bash
            set -e
            cd /workspace
            python -m pytest "$@" -v --tb=short
        """)
    elif repo_config.language == "typescript":
        script = textwrap.dedent("""\
            #!/bin/bash
            set -e
            cd /workspace
            pnpm vitest run "$@"
        """)
    elif repo_config.language == "cpp":
        script = textwrap.dedent("""\
            #!/bin/bash
            set -e
            cd /workspace/build
            ctest --output-on-failure "$@"
        """)
    else:
        script = textwrap.dedent(f"""\
            #!/bin/bash
            set -e
            cd /workspace
            {repo_config.test_cmd} "$@"
        """)

    runner_path = tests_dir / "run_tests.sh"
    runner_path.write_text(script, encoding="utf-8")


def _write_environment(
    task_dir: Path,
    repo_config: RepoConfig,
    base_commit: str,
) -> None:
    env_dir = task_dir / "environment"
    env_dir.mkdir(exist_ok=True)

    dockerfile = textwrap.dedent(f"""\
        FROM {repo_config.base_image}

        {repo_config.dockerfile_extra.strip()}

        WORKDIR /workspace

        RUN git clone {repo_config.url} . && \\
            git checkout {base_commit}

        RUN {repo_config.install_cmd}

        COPY . /task
    """)

    (env_dir / "Dockerfile").write_text(dockerfile, encoding="utf-8")


def _extract_test_names(content: str, language: str) -> list[str]:
    names = []
    if language == "python":
        for m in re.finditer(r"def (test_\w+)", content):
            names.append(m.group(1))
        for m in re.finditer(r"class (Test\w+)", content):
            names.append(m.group(1))
    elif language in ("typescript", "javascript"):
        for m in re.finditer(r'(?:it|test)\s*\(\s*["\']([^"\']+)', content):
            names.append(m.group(1))
        for m in re.finditer(r'describe\s*\(\s*["\']([^"\']+)', content):
            names.append(m.group(1))
    elif language == "cpp":
        for m in re.finditer(r"TEST(?:_F)?\s*\(\s*(\w+)\s*,\s*(\w+)", content):
            names.append(f"{m.group(1)}.{m.group(2)}")
    return names


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug[:60]


def _toml_str(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
