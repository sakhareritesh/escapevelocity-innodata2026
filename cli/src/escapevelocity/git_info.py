"""Git repository detection for local project analysis."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field


@dataclass
class GitCommitInfo:
    sha: str
    sha_short: str
    message: str
    author: str
    date: str


@dataclass
class GitInfo:
    is_git_repo: bool = False
    head_sha: str = ""
    head_sha_short: str = ""
    branch: str = ""
    remote_url: str = ""
    total_commits: int = 0
    recent_commits: list[GitCommitInfo] = field(default_factory=list)
    dirty: bool = False
    untracked_count: int = 0


def _run_git(args: list[str], cwd: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def detect_git_info(project_path: str, commit_limit: int = 10) -> GitInfo:
    """Detect git repository info for a local project directory.

    Works even from subdirectories — git rev-parse finds the repo root.
    """
    info = GitInfo()

    try:
        result = _run_git(["rev-parse", "--git-dir"], cwd=project_path)
        if result.returncode != 0:
            return info
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return info

    info.is_git_repo = True

    try:
        result = _run_git(["rev-parse", "HEAD"], cwd=project_path)
        if result.returncode == 0:
            info.head_sha = result.stdout.strip()
            info.head_sha_short = info.head_sha[:8]
    except Exception:
        pass

    try:
        result = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=project_path)
        if result.returncode == 0:
            info.branch = result.stdout.strip()
    except Exception:
        pass

    try:
        result = _run_git(["remote", "get-url", "origin"], cwd=project_path)
        if result.returncode == 0:
            info.remote_url = result.stdout.strip()
    except Exception:
        pass

    try:
        result = _run_git(["rev-list", "--count", "HEAD"], cwd=project_path)
        if result.returncode == 0:
            info.total_commits = int(result.stdout.strip())
    except Exception:
        pass

    try:
        result = _run_git(["status", "--porcelain"], cwd=project_path)
        if result.returncode == 0:
            lines = [l for l in result.stdout.strip().splitlines() if l.strip()]
            info.dirty = len(lines) > 0
            info.untracked_count = sum(1 for l in lines if l.startswith("??"))
    except Exception:
        pass

    try:
        fmt = "%H%n%h%n%s%n%an%n%aI"
        sep = "---EV_SEP---"
        result = _run_git([
            "log", f"--max-count={commit_limit}",
            f"--format={fmt}{sep}",
        ], cwd=project_path)
        if result.returncode == 0:
            blocks = result.stdout.strip().split(sep)
            for block in blocks:
                lines = block.strip().splitlines()
                if len(lines) < 5:
                    continue
                info.recent_commits.append(GitCommitInfo(
                    sha=lines[0].strip(),
                    sha_short=lines[1].strip(),
                    message=lines[2].strip(),
                    author=lines[3].strip(),
                    date=lines[4].strip(),
                ))
    except Exception:
        pass

    return info
