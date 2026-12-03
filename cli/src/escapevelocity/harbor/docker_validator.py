"""Execution-based validation of task packages inside Docker.

Runs the task's own verifier (tests/test.sh) in the task image twice:
at the base commit and with the reference patch applied. From the two runs
it derives the SWE-bench lists:

    FAIL_TO_PASS = feature tests that fail at base and pass with the patch
    PASS_TO_PASS = existing tests that pass both at base and with the patch
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .harness import dockerfile
from .repos import RepoConfig


@dataclass
class RunOutcome:
    results: dict[str, str] = field(default_factory=dict)
    solve_ok: bool = True
    reward: float | None = None
    pytest_log: str = ""
    solve_log: str = ""
    seconds: float = 0.0
    error: str = ""


def docker_available() -> bool:
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True, timeout=20,
        )
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class DockerValidator:
    def __init__(self, repo: RepoConfig, base_commit: str, timeout: int = 900):
        self.repo = repo
        self.base_commit = base_commit
        self.timeout = timeout
        digest = hashlib.sha256(dockerfile(repo, base_commit).encode()).hexdigest()[:8]
        self.image = f"escapevelocity/{repo.key}:{base_commit[:12]}-{digest}"

    def ensure_image(self) -> float:
        """Build the task environment image once; later builds hit the cache."""
        t0 = time.time()
        inspect = subprocess.run(
            ["docker", "image", "inspect", self.image], capture_output=True,
        )
        if inspect.returncode == 0:
            return 0.0
        ctx = Path(tempfile.mkdtemp(prefix="ev-env-"))
        try:
            with open(ctx / "Dockerfile", "w", encoding="utf-8", newline="\n") as fh:
                fh.write(dockerfile(self.repo, self.base_commit))
            proc = subprocess.run(
                ["docker", "build", "-t", self.image, str(ctx)],
                capture_output=True, timeout=1800,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    "docker build failed:\n" + proc.stderr.decode("utf-8", "replace")[-3000:]
                )
        finally:
            shutil.rmtree(ctx, ignore_errors=True)
        return time.time() - t0

    def run(
        self,
        tests_dir: Path,
        solution_dir: Path | None = None,
        mode: str = "collect",
        scope: str = "",
    ) -> RunOutcome:
        # Files are copied in and out with `docker cp` instead of bind mounts, so this
        # also works when `ev` itself runs inside a container that talks to the host's
        # Docker daemon (host paths and container paths need not match).
        t0 = time.time()
        logs = Path(tempfile.mkdtemp(prefix="ev-logs-"))
        script = "mkdir -p /logs/verifier; "
        if solution_dir is not None:
            script += (
                "bash /solution/solve.sh > /logs/verifier/solve.log 2>&1 "
                "|| { touch /logs/verifier/solve_failed; exit 3; }; "
            )
        script += f"EV_MODE={mode} EV_SCOPE={scope} bash /tests/test.sh > /logs/verifier/stdout.txt 2>&1"
        name = f"ev-verify-{uuid.uuid4().hex[:12]}"

        out = RunOutcome()
        create = subprocess.run(
            ["docker", "create", "--name", name, "--network", "none", self.image, "bash", "-c", script],
            capture_output=True,
        )
        if create.returncode != 0:
            out.error = "docker create failed: " + create.stderr.decode("utf-8", "replace")[-500:]
            out.solve_ok = solution_dir is None
            shutil.rmtree(logs, ignore_errors=True)
            return out
        try:
            subprocess.run(["docker", "cp", str(Path(tests_dir).resolve()), f"{name}:/tests"],
                           capture_output=True, check=True)
            if solution_dir is not None:
                subprocess.run(["docker", "cp", str(Path(solution_dir).resolve()), f"{name}:/solution"],
                               capture_output=True, check=True)
            try:
                subprocess.run(["docker", "start", "-a", name], capture_output=True, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                subprocess.run(["docker", "kill", name], capture_output=True)
                out.error = f"verifier timed out after {self.timeout}s"
            subprocess.run(["docker", "cp", f"{name}:/logs/verifier/.", str(logs)], capture_output=True)
        except subprocess.CalledProcessError as exc:
            out.error = "docker cp failed: " + (exc.stderr or b"").decode("utf-8", "replace")[-500:]
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)

        out.solve_ok = not (logs / "solve_failed").exists()
        out.solve_log = _read(logs / "solve.log")
        out.pytest_log = _read(logs / "pytest.log")
        try:
            out.results = json.loads(_read(logs / "test_results.json") or "{}")
        except ValueError:
            out.results = {}
        reward_txt = _read(logs / "reward.txt").strip()
        if reward_txt:
            try:
                out.reward = float(reward_txt)
            except ValueError:
                pass
        out.seconds = round(time.time() - t0, 1)
        shutil.rmtree(logs, ignore_errors=True)
        return out


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def failure_excerpt(pytest_log: str, limit: int = 6000) -> str:
    """The most useful part of a pytest log for an LLM repair prompt."""
    if not pytest_log:
        return "(no pytest output)"
    markers = ("= FAILURES =", "= ERRORS =", "short test summary")
    start = min((pytest_log.find(m) for m in markers if m in pytest_log), default=-1)
    text = pytest_log[start:] if start >= 0 else pytest_log
    if len(text) > limit:
        text = text[:limit // 2] + "\n...\n" + text[-limit // 2:]
    return text


def calibrate(
    validator: DockerValidator,
    stage_dir: Path,
    feature_paths: list[str],
    min_fail_to_pass: int = 2,
    updated_paths: list[str] | tuple = (),
) -> dict:
    """Measure the task at base and with the reference patch, in parallel.

    ``updated_paths`` are existing test files whose expectations the feature
    changes; they ship with the hidden tests. Their tests are classified one by
    one: fail at base and pass with the patch -> FAIL_TO_PASS, pass in both ->
    PASS_TO_PASS, pass at base and fail with the patch -> broken.
    """
    tests_dir = Path(stage_dir) / "tests"
    solution_dir = Path(stage_dir) / "solution"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_base = pool.submit(validator.run, tests_dir, None, "collect")
        f_sol = pool.submit(validator.run, tests_dir, solution_dir, "collect")
        base, sol = f_base.result(), f_sol.result()

    feature_set = set(feature_paths)

    def is_feature(node_id: str) -> bool:
        return node_id.split("::")[0] in feature_set

    report: dict = {
        "valid": False,
        "reason": "",
        "patch_applies": sol.solve_ok,
        "base_seconds": base.seconds,
        "solution_seconds": sol.seconds,
        "fail_to_pass": [],
        "pass_to_pass": [],
        "feature_total": 0,
        "feature_failing_with_solution": [],
        "feature_passing_at_base": [],
        "broken_existing": [],
        "solution_failures": "",
    }

    if not sol.solve_ok:
        report["reason"] = "reference patch does not apply"
        report["solution_failures"] = sol.solve_log[-3000:]
        return report

    updated_set = set(updated_paths)
    feature_ids = sorted({n for n in (*base.results, *sol.results) if is_feature(n)})
    changed_expectations = sorted(
        n for n in (*base.results, *sol.results)
        if n.split("::")[0] in updated_set
        and sol.results.get(n) == "passed" and base.results.get(n) != "passed"
    )
    report["feature_total"] = len(feature_ids)
    report["fail_to_pass"] = [
        n for n in feature_ids
        if sol.results.get(n) == "passed" and base.results.get(n) != "passed"
    ] + sorted(set(changed_expectations))
    report["updated_existing_f2p"] = sorted(set(changed_expectations))
    report["feature_failing_with_solution"] = [
        n for n in feature_ids if sol.results.get(n) not in ("passed", "skipped")
    ]
    report["feature_passing_at_base"] = [
        n for n in feature_ids if base.results.get(n) == "passed"
    ]
    report["pass_to_pass"] = sorted(
        n for n, outcome in base.results.items()
        if not is_feature(n) and outcome == "passed" and sol.results.get(n) == "passed"
    )
    report["broken_existing"] = sorted(
        n for n, outcome in base.results.items()
        if not is_feature(n) and outcome == "passed" and sol.results.get(n) != "passed"
    )

    if not sol.results:
        report["reason"] = "test run produced no results (collection or environment error)"
    elif not feature_ids:
        report["reason"] = "feature tests were not collected (import or syntax error)"
    elif report["broken_existing"]:
        report["reason"] = f"reference patch breaks {len(report['broken_existing'])} existing test(s)"
    elif len(report["fail_to_pass"]) < min_fail_to_pass:
        report["reason"] = (
            f"only {len(report['fail_to_pass'])} feature test(s) fail before and pass after "
            f"(need {min_fail_to_pass})"
        )
    else:
        report["valid"] = True
        report["reason"] = "ok"

    if report["feature_failing_with_solution"] or report["broken_existing"] or not report["valid"]:
        report["solution_failures"] = failure_excerpt(sol.pytest_log)
    return report
