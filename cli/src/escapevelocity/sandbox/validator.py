"""Four-gate task validator — proves generated code actually works.

Gate 1  Build          Apply implementation, check syntax / compilation
Gate 2  Feature Tests  Run feature tests WITH implementation → must PASS
Gate 3  Regression     Run regression tests WITH implementation → must PASS
Gate 4  Differential   Run feature tests WITHOUT implementation → must FAIL
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Callable

from .executor import (
    BaseExecutor,
    ExecutionResult,
    WorkspaceInfo,
    detect_commands,
    detect_language,
)

logger = logging.getLogger(__name__)


@dataclass
class GateResult:
    """Outcome of a single validation gate."""
    gate: str
    gate_number: int
    passed: bool
    output: str
    stderr: str = ""
    duration_ms: int = 0
    command: str = ""
    details: dict = field(default_factory=dict)


@dataclass
class ValidationResult:
    """Full validation outcome for one task package."""
    gates: list[GateResult] = field(default_factory=list)
    certified: bool = False
    total_duration_ms: int = 0
    skipped: bool = False
    skip_reason: str = ""


@dataclass
class ValidationEvent:
    """Progress event from the validator."""
    task_index: int
    gate: str
    status: str          # started | passed | failed | skipped
    message: str
    duration_ms: int = 0


def _extract_test_paths(tests: list[dict]) -> list[str]:
    """Get file paths from test definitions."""
    return [t["path"] for t in tests if t.get("path") and t.get("content")]


def _format_test_files_arg(paths: list[str]) -> str:
    """Join test file paths for command-line usage."""
    return " ".join(p.replace("\\", "/") for p in paths)


def _has_file(directory: str, name: str) -> bool:
    return os.path.isfile(os.path.join(directory, name))


class TaskValidator:
    """Validates a single task package against the 4 gates."""

    def __init__(
        self,
        executor: BaseExecutor,
        analysis: dict,
        install_timeout: int = 180,
        test_timeout: int = 120,
    ):
        self.executor = executor
        self.analysis = analysis
        self.commands = detect_commands(analysis)
        self.language = detect_language(analysis)
        self.install_timeout = install_timeout
        self.test_timeout = test_timeout

    def validate_task(
        self,
        repo_path: str,
        task: dict,
        task_index: int = 0,
        on_event: Callable[[ValidationEvent], None] | None = None,
    ) -> ValidationResult:
        """Run all 4 gates on a task package.

        Returns early if any gate fails (gates are sequential).
        """
        impl = task.get("implementation", {})
        tests = task.get("tests", {})
        impl_files = impl.get("files", [])
        feature_tests = tests.get("feature_tests", [])
        regression_tests = tests.get("regression_tests", [])

        if not impl_files:
            return ValidationResult(
                skipped=True,
                skip_reason="No implementation files in task package",
            )

        if not feature_tests:
            return ValidationResult(
                skipped=True,
                skip_reason="No feature tests in task package",
            )

        def emit(gate: str, status: str, message: str, duration_ms: int = 0):
            if on_event:
                on_event(ValidationEvent(
                    task_index=task_index, gate=gate,
                    status=status, message=message,
                    duration_ms=duration_ms,
                ))

        t_start = time.time()
        gates: list[GateResult] = []

        # ── Gate 1: Build ──────────────────────────────────────
        emit("build", "started", "Checking implementation builds correctly")
        gate1 = self._gate_build(repo_path, impl_files)
        gates.append(gate1)
        emit("build", "passed" if gate1.passed else "failed",
             f"Build {'passed' if gate1.passed else 'failed'}",
             gate1.duration_ms)
        if not gate1.passed:
            return ValidationResult(
                gates=gates, certified=False,
                total_duration_ms=int((time.time() - t_start) * 1000),
            )

        # ── Gate 2: Feature Tests ──────────────────────────────
        emit("feature_tests", "started", "Running feature tests with implementation")
        gate2 = self._gate_feature_tests(repo_path, impl_files, feature_tests)
        gates.append(gate2)
        emit("feature_tests", "passed" if gate2.passed else "failed",
             f"Feature tests {'passed' if gate2.passed else 'failed'}",
             gate2.duration_ms)
        if not gate2.passed:
            return ValidationResult(
                gates=gates, certified=False,
                total_duration_ms=int((time.time() - t_start) * 1000),
            )

        # ── Gate 3: Regression Tests ───────────────────────────
        if regression_tests:
            emit("regression", "started", "Running regression tests")
            gate3 = self._gate_regression(repo_path, impl_files, regression_tests)
            gates.append(gate3)
            emit("regression", "passed" if gate3.passed else "failed",
                 f"Regression tests {'passed' if gate3.passed else 'failed'}",
                 gate3.duration_ms)
            if not gate3.passed:
                return ValidationResult(
                    gates=gates, certified=False,
                    total_duration_ms=int((time.time() - t_start) * 1000),
                )
        else:
            gates.append(GateResult(
                gate="regression", gate_number=3, passed=True,
                output="No regression tests to run (skipped)",
                details={"skipped": True},
            ))

        # ── Gate 4: Differential ───────────────────────────────
        emit("differential", "started",
             "Running feature tests WITHOUT implementation (should fail)")
        gate4 = self._gate_differential(repo_path, feature_tests)
        gates.append(gate4)
        emit("differential", "passed" if gate4.passed else "failed",
             f"Differential test {'passed' if gate4.passed else 'failed'}",
             gate4.duration_ms)

        all_pass = all(g.passed for g in gates)
        total_ms = int((time.time() - t_start) * 1000)

        return ValidationResult(
            gates=gates,
            certified=all_pass,
            total_duration_ms=total_ms,
        )

    # ── Gate implementations ───────────────────────────────────

    def _gate_build(
        self, repo_path: str, impl_files: list[dict],
    ) -> GateResult:
        """Gate 1: apply implementation, check it compiles / has no syntax errors."""
        workspace = self.executor.setup_workspace(repo_path)
        try:
            self.executor.apply_files(workspace, impl_files)
            results: list[ExecutionResult] = []

            for f in impl_files:
                path = f.get("path", "")
                if not path:
                    continue

                cmd_template = self.commands.get("syntax_check", "")
                if not cmd_template or "{file}" not in cmd_template:
                    continue

                cmd = cmd_template.format(file=path.replace("\\", "/"))
                r = self.executor.run_command(
                    cmd, workspace.repo_dir, timeout=30,
                )
                results.append(r)

                if r.exit_code != 0:
                    return GateResult(
                        gate="build", gate_number=1, passed=False,
                        output=r.stdout,
                        stderr=r.stderr,
                        duration_ms=r.duration_ms,
                        command=cmd,
                        details={"failed_file": path},
                    )

            combined_output = "\n".join(
                r.stdout for r in results if r.stdout
            ) if results else "All files passed syntax check"

            total_ms = sum(r.duration_ms for r in results) if results else 0

            return GateResult(
                gate="build", gate_number=1, passed=True,
                output=combined_output or "Build passed",
                duration_ms=total_ms,
            )
        finally:
            self.executor.cleanup(workspace)

    def _gate_feature_tests(
        self,
        repo_path: str,
        impl_files: list[dict],
        feature_tests: list[dict],
    ) -> GateResult:
        """Gate 2: apply impl + feature tests, run tests → must PASS."""
        workspace = self.executor.setup_workspace(repo_path)
        try:
            self.executor.apply_files(workspace, impl_files)
            self.executor.apply_files(workspace, feature_tests)

            self._run_install(workspace)

            test_paths = _extract_test_paths(feature_tests)
            return self._run_tests(
                workspace, test_paths, gate="feature_tests", gate_number=2,
                expect_pass=True,
            )
        finally:
            self.executor.cleanup(workspace)

    def _gate_regression(
        self,
        repo_path: str,
        impl_files: list[dict],
        regression_tests: list[dict],
    ) -> GateResult:
        """Gate 3: apply impl + regression tests, run → must PASS."""
        workspace = self.executor.setup_workspace(repo_path)
        try:
            self.executor.apply_files(workspace, impl_files)
            self.executor.apply_files(workspace, regression_tests)

            self._run_install(workspace)

            test_paths = _extract_test_paths(regression_tests)
            return self._run_tests(
                workspace, test_paths, gate="regression", gate_number=3,
                expect_pass=True,
            )
        finally:
            self.executor.cleanup(workspace)

    def _gate_differential(
        self,
        repo_path: str,
        feature_tests: list[dict],
    ) -> GateResult:
        """Gate 4: apply ONLY feature tests (no impl), run → must FAIL.

        This proves the tests actually detect the new feature. If tests
        pass without the implementation, they are trivial / useless.
        """
        workspace = self.executor.setup_workspace(repo_path)
        try:
            self.executor.apply_files(workspace, feature_tests)

            self._run_install(workspace)

            test_paths = _extract_test_paths(feature_tests)
            return self._run_tests(
                workspace, test_paths, gate="differential", gate_number=4,
                expect_pass=False,
            )
        finally:
            self.executor.cleanup(workspace)

    # ── Helpers ─────────────────────────────────────────────────

    def _run_install(self, workspace: WorkspaceInfo) -> ExecutionResult | None:
        """Run dependency install if applicable."""
        install_cmd = self.commands.get("install", "")
        if not install_cmd:
            return None

        has_reqs = (
            _has_file(workspace.repo_dir, "requirements.txt")
            or _has_file(workspace.repo_dir, "package.json")
            or _has_file(workspace.repo_dir, "go.mod")
            or _has_file(workspace.repo_dir, "Cargo.toml")
            or _has_file(workspace.repo_dir, "pom.xml")
        )
        if not has_reqs:
            return None

        result = self.executor.run_command(
            install_cmd, workspace.repo_dir, timeout=self.install_timeout,
        )
        if result.exit_code != 0:
            logger.warning(
                "Install command failed (exit %d): %s",
                result.exit_code, result.stderr[:200],
            )
        return result

    def _run_tests(
        self,
        workspace: WorkspaceInfo,
        test_paths: list[str],
        gate: str,
        gate_number: int,
        expect_pass: bool,
    ) -> GateResult:
        """Run test files and check if the result matches expectations."""
        if not test_paths:
            return GateResult(
                gate=gate, gate_number=gate_number,
                passed=expect_pass,
                output="No test files to run",
                details={"skipped": True},
            )

        test_files_arg = _format_test_files_arg(test_paths)
        cmd_template = self.commands.get("test", "python -m pytest {test_files} -v -q")
        cmd = cmd_template.format(test_files=test_files_arg)

        env = {}
        if self.language == "python":
            env["PYTHONDONTWRITEBYTECODE"] = "1"

        result = self.executor.run_command(
            cmd, workspace.repo_dir, timeout=self.test_timeout, env=env,
        )

        if result.timed_out:
            return GateResult(
                gate=gate, gate_number=gate_number, passed=False,
                output=f"Tests timed out after {self.test_timeout}s",
                stderr=result.stderr,
                duration_ms=result.duration_ms,
                command=cmd,
                details={"timed_out": True},
            )

        tests_passed = result.exit_code == 0

        if expect_pass:
            gate_passed = tests_passed
        else:
            gate_passed = not tests_passed

        return GateResult(
            gate=gate, gate_number=gate_number,
            passed=gate_passed,
            output=result.stdout,
            stderr=result.stderr,
            duration_ms=result.duration_ms,
            command=cmd,
            details={
                "exit_code": result.exit_code,
                "tests_passed": tests_passed,
                "expected_pass": expect_pass,
            },
        )


# ── Batch validator (runs all tasks) ───────────────────────────────

def validate_all_tasks(
    repo_path: str,
    tasks: list[dict],
    analysis: dict,
    executor: BaseExecutor,
    on_event: Callable[[ValidationEvent], None] | None = None,
) -> list[ValidationResult]:
    """Validate every task package against the 4 gates."""
    validator = TaskValidator(executor=executor, analysis=analysis)
    results: list[ValidationResult] = []

    for i, task in enumerate(tasks):
        result = validator.validate_task(
            repo_path=repo_path,
            task=task,
            task_index=i,
            on_event=on_event,
        )
        results.append(result)

    return results
