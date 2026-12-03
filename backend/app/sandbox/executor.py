"""Sandbox executors — run commands in isolated environments.

SubprocessExecutor: runs in temp directories on the host (default).
DockerExecutor: runs inside Docker containers (optional, --docker flag).
"""

from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

WORKSPACE_PREFIX = "ev-validate-"
DEFAULT_TIMEOUT = 120


@dataclass
class ExecutionResult:
    """Result of running a command in the sandbox."""
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
    command: str = ""


@dataclass
class WorkspaceInfo:
    """Tracks a workspace's temp directory and repo root."""
    root: str
    repo_dir: str
    created_at: float = field(default_factory=time.time)


# ── Language / framework command detection ──────────────────────────

_PYTHON_COMMANDS = {
    "install": "pip install -r requirements.txt --quiet",
    "syntax_check": "python -m py_compile {file}",
    "test": "python -m pytest {test_files} -v --tb=short --no-header -q",
}

_NODE_COMMANDS = {
    "install": "npm install --silent",
    "syntax_check": "node --check {file}",
    "test": "npx jest {test_files} --no-coverage --verbose",
}

_GO_COMMANDS = {
    "install": "go mod download",
    "syntax_check": "go vet ./...",
    "test": "go test {test_files} -v",
}

_RUST_COMMANDS = {
    "install": "",
    "syntax_check": "cargo check --quiet",
    "test": "cargo test -- --test-threads=1",
}

_JAVA_MAVEN_COMMANDS = {
    "install": "mvn compile -q -DskipTests",
    "syntax_check": "mvn compile -q -DskipTests",
    "test": "mvn test -q",
}

_LANG_COMMAND_MAP: dict[str, dict[str, str]] = {
    "python": _PYTHON_COMMANDS,
    "javascript": _NODE_COMMANDS,
    "typescript": _NODE_COMMANDS,
    "go": _GO_COMMANDS,
    "rust": _RUST_COMMANDS,
    "java": _JAVA_MAVEN_COMMANDS,
}


def detect_language(analysis: dict) -> str:
    """Return the primary language from an analysis dict."""
    breakdown = analysis.get("language_breakdown", {})
    if not breakdown:
        return "python"
    return max(breakdown, key=lambda k: breakdown[k]).lower()


def detect_commands(analysis: dict) -> dict[str, str]:
    """Pick install/test/syntax commands based on the analysis."""
    lang = detect_language(analysis)
    test_fw = analysis.get("conventions", {}).get("test_framework", "")

    if test_fw in ("pytest", "unittest") or lang == "python":
        cmds = dict(_PYTHON_COMMANDS)
        if test_fw == "unittest":
            cmds["test"] = "python -m pytest {test_files} -v --tb=short -q"
        return cmds

    if test_fw in ("jest", "mocha", "vitest") or lang in ("javascript", "typescript"):
        cmds = dict(_NODE_COMMANDS)
        if test_fw == "mocha":
            cmds["test"] = "npx mocha {test_files}"
        elif test_fw == "vitest":
            cmds["test"] = "npx vitest run {test_files}"
        return cmds

    return _LANG_COMMAND_MAP.get(lang, _PYTHON_COMMANDS).copy()


# ── Base Executor ──────────────────────────────────────────────────

class BaseExecutor:
    """Interface for sandbox executors."""

    def setup_workspace(self, repo_path: str) -> WorkspaceInfo:
        raise NotImplementedError

    def apply_files(self, workspace: WorkspaceInfo, files: list[dict]) -> list[str]:
        raise NotImplementedError

    def run_command(
        self, command: str, cwd: str, timeout: int = DEFAULT_TIMEOUT,
        env: dict[str, str] | None = None,
    ) -> ExecutionResult:
        raise NotImplementedError

    def cleanup(self, workspace: WorkspaceInfo) -> None:
        raise NotImplementedError


# ── Subprocess Executor ────────────────────────────────────────────

class SubprocessExecutor(BaseExecutor):
    """Runs commands in temporary directories on the host machine."""

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        self.timeout = timeout

    def setup_workspace(self, repo_path: str) -> WorkspaceInfo:
        root = tempfile.mkdtemp(prefix=WORKSPACE_PREFIX)
        repo_dir = os.path.join(root, "repo")
        shutil.copytree(
            repo_path, repo_dir,
            ignore=shutil.ignore_patterns(
                ".git", "__pycache__", "node_modules", ".venv",
                "venv", ".tox", ".mypy_cache", "dist", "build",
            ),
        )
        logger.debug("Workspace created: %s", root)
        return WorkspaceInfo(root=root, repo_dir=repo_dir)

    def apply_files(self, workspace: WorkspaceInfo, files: list[dict]) -> list[str]:
        written = []
        for f in files:
            rel_path = f.get("path", "")
            content = f.get("content", "")
            if not rel_path or not content:
                continue
            full_path = os.path.join(workspace.repo_dir, rel_path.replace("/", os.sep))
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as fh:
                fh.write(content)
            written.append(rel_path)
        return written

    def run_command(
        self, command: str, cwd: str, timeout: int | None = None,
        env: dict[str, str] | None = None,
    ) -> ExecutionResult:
        t0 = time.time()
        effective_timeout = timeout or self.timeout
        run_env = {**os.environ, **(env or {})}

        try:
            proc = subprocess.run(
                command,
                cwd=cwd,
                shell=True,
                capture_output=True,
                timeout=effective_timeout,
                env=run_env,
                text=True,
            )
            duration_ms = int((time.time() - t0) * 1000)
            return ExecutionResult(
                exit_code=proc.returncode,
                stdout=proc.stdout[:50_000],
                stderr=proc.stderr[:50_000],
                duration_ms=duration_ms,
                command=command,
            )
        except subprocess.TimeoutExpired:
            duration_ms = int((time.time() - t0) * 1000)
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {effective_timeout}s",
                duration_ms=duration_ms,
                timed_out=True,
                command=command,
            )
        except Exception as exc:
            duration_ms = int((time.time() - t0) * 1000)
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=str(exc),
                duration_ms=duration_ms,
                command=command,
            )

    def cleanup(self, workspace: WorkspaceInfo) -> None:
        try:
            shutil.rmtree(workspace.root, ignore_errors=True)
            logger.debug("Workspace cleaned: %s", workspace.root)
        except Exception:
            pass


# ── Docker Executor ────────────────────────────────────────────────

class DockerExecutor(BaseExecutor):
    """Runs commands inside Docker containers for full isolation.

    Requires Docker to be installed and running.
    """

    _BASE_IMAGES = {
        "python": "python:3.12-slim",
        "javascript": "node:20-slim",
        "typescript": "node:20-slim",
        "go": "golang:1.22-bookworm",
        "rust": "rust:1.77-slim",
        "java": "maven:3.9-eclipse-temurin-21",
    }

    def __init__(
        self,
        timeout: int = DEFAULT_TIMEOUT,
        memory_limit: str = "512m",
        cpu_count: int = 1,
        network_disabled: bool = True,
        language: str = "python",
    ):
        try:
            import docker
        except ImportError:
            raise ImportError(
                "Docker support requires the 'docker' package. "
                "Install it with: pip install docker"
            )
        self.client = docker.from_env()
        self.timeout = timeout
        self.memory_limit = memory_limit
        self.cpu_count = cpu_count
        self.network_disabled = network_disabled
        self.language = language
        self.image = self._BASE_IMAGES.get(language, "python:3.12-slim")
        self._containers: list = []

    def setup_workspace(self, repo_path: str) -> WorkspaceInfo:
        root = tempfile.mkdtemp(prefix=WORKSPACE_PREFIX)
        repo_dir = os.path.join(root, "repo")
        shutil.copytree(
            repo_path, repo_dir,
            ignore=shutil.ignore_patterns(
                ".git", "__pycache__", "node_modules", ".venv",
                "venv", ".tox", ".mypy_cache", "dist", "build",
            ),
        )
        return WorkspaceInfo(root=root, repo_dir=repo_dir)

    def apply_files(self, workspace: WorkspaceInfo, files: list[dict]) -> list[str]:
        written = []
        for f in files:
            rel_path = f.get("path", "")
            content = f.get("content", "")
            if not rel_path or not content:
                continue
            full_path = os.path.join(workspace.repo_dir, rel_path.replace("/", os.sep))
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as fh:
                fh.write(content)
            written.append(rel_path)
        return written

    def run_command(
        self, command: str, cwd: str, timeout: int | None = None,
        env: dict[str, str] | None = None,
    ) -> ExecutionResult:
        t0 = time.time()
        effective_timeout = timeout or self.timeout

        container = None
        try:
            container = self.client.containers.run(
                image=self.image,
                command=["sh", "-c", command],
                volumes={
                    os.path.abspath(cwd): {"bind": "/workspace", "mode": "rw"},
                },
                working_dir="/workspace",
                mem_limit=self.memory_limit,
                nano_cpus=self.cpu_count * 1_000_000_000,
                network_disabled=self.network_disabled,
                environment=env or {},
                detach=True,
                stdout=True,
                stderr=True,
            )
            self._containers.append(container)

            result = container.wait(timeout=effective_timeout)
            logs = container.logs(stdout=True, stderr=True).decode(
                "utf-8", errors="replace"
            )
            duration_ms = int((time.time() - t0) * 1000)

            return ExecutionResult(
                exit_code=result.get("StatusCode", -1),
                stdout=logs[:50_000],
                stderr="",
                duration_ms=duration_ms,
                command=command,
            )
        except Exception as exc:
            duration_ms = int((time.time() - t0) * 1000)
            timed_out = "timed out" in str(exc).lower() or "read timed out" in str(exc).lower()
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=str(exc),
                duration_ms=duration_ms,
                timed_out=timed_out,
                command=command,
            )
        finally:
            if container:
                try:
                    container.remove(force=True)
                except Exception:
                    pass

    def cleanup(self, workspace: WorkspaceInfo) -> None:
        for c in self._containers:
            try:
                c.remove(force=True)
            except Exception:
                pass
        self._containers.clear()
        try:
            shutil.rmtree(workspace.root, ignore_errors=True)
        except Exception:
            pass


def create_executor(
    use_docker: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
    language: str = "python",
) -> BaseExecutor:
    """Factory — returns a Docker or Subprocess executor."""
    if use_docker:
        return DockerExecutor(timeout=timeout, language=language)
    return SubprocessExecutor(timeout=timeout)
