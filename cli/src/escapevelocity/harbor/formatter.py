"""Write pipeline results as Harbor 0.25 task packages.

    <task>/
      instruction.md          the only file the evaluated agent sees
      task.toml               Harbor config + metadata (base_commit, license, ...)
      environment/Dockerfile  repo cloned at base_commit, deps installed
      solution/solve.sh       oracle: git apply the reference patch
      solution/patch.diff
      tests/test.sh           verifier entry point (writes /logs/verifier/reward.txt)
      tests/grade.py          FAIL_TO_PASS / PASS_TO_PASS grading
      tests/ev_pytest_plugin.py
      tests/fail_to_pass.json
      tests/pass_to_pass.json
      tests/feature/...       hidden feature tests, copied into the repo at verification
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from escapevelocity.patching import make_patch, normalize_path
from escapevelocity.specnorm import normalize_spec

from .harness import GRADE_PY, PYTEST_PLUGIN, SOLVE_SH, TEST_SH_PYTHON, dockerfile
from .repos import RepoConfig

GENERATOR = "escapevelocity 1.0.0"


def slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "task"


def task_dir_name(index: int, title: str) -> str:
    return f"task-{index:02d}-{slugify(title, 40)}"


def _write(path: Path, content: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    if executable:
        try:
            path.chmod(0o755)
        except OSError:
            pass


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        items = []
        for k, v in value.items():
            if v is None:
                continue
            key = k if re.fullmatch(r"[A-Za-z0-9_-]+", str(k)) else _toml_value(str(k))
            items.append(f"{key} = {_toml_value(v)}")
        return "{ " + ", ".join(items) + " }" if items else "{}"
    s = str(value)
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")
    return f'"{s}"'


def _toml_table(name: str, values: dict) -> str:
    lines = [f"[{name}]"]
    for k, v in values.items():
        if v is None:
            continue
        lines.append(f"{k} = {_toml_value(v)}")
    return "\n".join(lines)


def feature_test_files(task: dict) -> list[dict]:
    files = []
    for ft in (task.get("tests") or {}).get("feature_tests", []) or []:
        path = normalize_path(ft.get("path", ""))
        content = ft.get("content", "")
        if path and content:
            files.append({"path": path, "content": content})
    return files


def guess_test_ids(task: dict) -> list[str]:
    """Static fallback when Docker calibration is unavailable."""
    ids = []
    for f in feature_test_files(task):
        for m in re.finditer(r"^def (test_\w+)", f["content"], re.M):
            ids.append(f"{f['path']}::{m.group(1)}")
        for cls in re.finditer(r"^class (Test\w+).*?(?=^\S|\Z)", f["content"], re.M | re.S):
            for m in re.finditer(r"^\s+def (test_\w+)", cls.group(0), re.M):
                ids.append(f"{f['path']}::{cls.group(1)}::{m.group(1)}")
    return ids


def render_instruction(task: dict, repo: RepoConfig, base_commit: str) -> str:
    task = normalize_spec(dict(task))
    title = task.get("title", "Untitled task")
    lines = [f"# {title}", ""]

    lines += [
        "## Context",
        "",
        f"You are working in the `{repo.name}` repository ({repo.language}), checked out at "
        f"commit `{base_commit}` in `/app`. All existing tests pass at this commit. "
        f"The test suite runs with `{repo.test_cmd}`.",
        "",
    ]
    target = task.get("target_file", "")
    target_name = task.get("target_name", "")
    if target:
        where = f"`{target}`" + (f" (`{target_name}`)" if target_name else "")
        lines += [f"The main code for this feature lives in {where}.", ""]

    summary = task.get("summary") or task.get("description", "")
    if summary:
        lines += ["## Feature", "", summary, ""]

    interface = str(task.get("public_interface") or "").strip()
    if interface:
        lines += ["## Public interface", "", interface, ""]

    reqs = task.get("requirements") or []
    if reqs:
        lines += ["## Requirements", ""]
        for i, req in enumerate(reqs, 1):
            if isinstance(req, dict):
                prio = req.get("priority", "must").upper()
                rid = req.get("id") or f"R{i}"
                lines.append(f"- **[{prio}] {rid}:** {req.get('description', '')}")
            else:
                lines.append(f"- {req}")
        lines.append("")

    for heading, key in (
        ("Acceptance criteria", "acceptance_criteria"),
        ("Edge cases", "edge_cases"),
    ):
        items = task.get(key) or []
        if items:
            lines += [f"## {heading}", ""] + [f"- {x}" for x in items] + [""]

    constraints = list(task.get("constraints") or [])
    updated = (task.get("tests") or {}).get("updated_existing_tests") or []
    if updated:
        constraints.append(
            "Do not delete existing tests. All existing tests must keep passing, except expectations this "
            f"feature deliberately changes in {', '.join(f'`{u}`' for u in updated)}; the hidden test suite "
            "contains the updated versions of those tests."
        )
    else:
        constraints.append("Do not modify or delete existing tests; the existing test suite must keep passing.")
    constraints.append("Hidden tests will exercise the public behaviour described above.")
    lines += ["## Constraints", ""] + [f"- {c}" for c in constraints] + [""]

    return "\n".join(lines)


def render_task_toml(
    task: dict,
    repo: RepoConfig,
    base_commit: str,
    package_name: str,
    stats: dict,
) -> str:
    difficulty = str(task.get("difficulty", "medium")).lower()
    keywords = [repo.key, repo.language, "feature", difficulty]
    for s in task.get("skills_tested") or []:
        kw = slugify(str(s), 30)
        if kw and kw not in keywords:
            keywords.append(kw)

    quality = (task.get("quality_score") or {}).get("overall_score")
    metadata = {
        "base_commit": base_commit,
        "repository": repo.name,
        "repository_url": repo.url.removesuffix(".git"),
        "license": repo.license,
        "language": repo.language,
        "test_runner": repo.test_runner,
        "category": "feature-development",
        "difficulty": difficulty,
        "target_file": task.get("target_file") or None,
        "generator": GENERATOR,
        "models": task.get("_models") or None,
        "quality_score": round(float(quality), 3) if quality is not None else None,
        **stats,
    }

    parts = [
        'schema_version = "1.4"',
        f"source = {_toml_value(repo.url.removesuffix('.git'))}",
        "",
        _toml_table("task", {
            "name": package_name,
            "description": task.get("title", ""),
            "keywords": keywords[:10],
        }),
        "",
        _toml_table("metadata", metadata),
        "",
        _toml_table("verifier", {"timeout_sec": 900.0}),
        "",
        _toml_table("agent", {"timeout_sec": 3600.0}),
        "",
        _toml_table("environment", {"build_timeout_sec": 1200.0}),
        "",
    ]
    return "\n".join(parts)


def write_task_package(
    task_dir: Path,
    task: dict,
    repo: RepoConfig,
    base_commit: str,
    patch: str,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
    stats: dict | None = None,
) -> Path:
    if repo.harness != "pytest":
        raise NotImplementedError(
            f"Harbor verifier is implemented for pytest repositories; '{repo.name}' uses {repo.harness}."
        )

    task_dir = Path(task_dir)
    if task_dir.exists():
        shutil.rmtree(task_dir)
    task_dir.mkdir(parents=True)

    package_name = f"escapevelocity/{repo.key}-{slugify(task.get('title', 'task'), 50)}"
    stats = {
        "fail_to_pass_count": len(fail_to_pass),
        "pass_to_pass_count": len(pass_to_pass),
        **(stats or {}),
    }

    _write(task_dir / "instruction.md", render_instruction(task, repo, base_commit))
    _write(task_dir / "task.toml", render_task_toml(task, repo, base_commit, package_name, stats))
    _write(task_dir / "environment" / "Dockerfile", dockerfile(repo, base_commit))

    _write(task_dir / "solution" / "solve.sh", SOLVE_SH, executable=True)
    _write(task_dir / "solution" / "patch.diff", patch)

    tests_dir = task_dir / "tests"
    _write(tests_dir / "test.sh", TEST_SH_PYTHON, executable=True)
    _write(tests_dir / "grade.py", GRADE_PY)
    _write(tests_dir / "ev_pytest_plugin.py", PYTEST_PLUGIN)
    _write(tests_dir / "fail_to_pass.json", json.dumps(fail_to_pass, indent=2) + "\n")
    _write(tests_dir / "pass_to_pass.json", json.dumps(pass_to_pass, indent=2) + "\n")
    for f in feature_test_files(task):
        _write(tests_dir / "feature" / f["path"], f["content"])

    return task_dir


def solution_patch(task: dict, repo_path: str, base_commit: str) -> str:
    harbor = task.get("harbor") or {}
    if harbor.get("patch"):
        return harbor["patch"]
    files = {
        normalize_path(f["path"]): f["content"]
        for f in (task.get("implementation") or {}).get("files", [])
        if f.get("path") and f.get("content")
    }
    return make_patch(repo_path, base_commit, files) if repo_path else ""


def export_harbor_tasks(
    tasks: list[dict],
    repo_config: RepoConfig,
    base_commit: str,
    output_dir: str,
    repo_path: str = "",
    include_unvalidated: bool = False,
) -> list[str]:
    """Export tasks as Harbor packages.

    Tasks validated in Docker carry ``task["harbor"]`` with the measured
    FAIL_TO_PASS / PASS_TO_PASS lists and are always exported. Unvalidated
    tasks are exported only when ``include_unvalidated`` is set, using
    statically guessed test ids.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    n = 0
    for task in tasks:
        harbor = task.get("harbor") or {}
        validated = bool(harbor.get("valid"))
        if not validated and not include_unvalidated:
            continue
        patch = solution_patch(task, repo_path, base_commit)
        if not patch:
            continue

        n += 1
        if validated:
            f2p, p2p = harbor["fail_to_pass"], harbor["pass_to_pass"]
            stats = {
                "validated_in_docker": True,
                **({"mutation_score": harbor["mutation_score"]} if "mutation_score" in harbor else {}),
            }
        else:
            f2p, p2p = guess_test_ids(task), []
            stats = {"validated_in_docker": False}

        task_dir = out / task_dir_name(n, task.get("title", f"task {n}"))
        write_task_package(task_dir, task, repo_config, base_commit, patch, f2p, p2p, stats)
        task["harbor_dir"] = str(task_dir)
        created.append(str(task_dir))

    return created
