"""Repository ingestion service.

Handles cloning, snapshotting, language detection, and storage upload.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import tempfile
import uuid
from collections import Counter
from pathlib import Path

from app.db import get_db



_EXT_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".jsx": "javascript",
    ".tsx": "typescript",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".sass": "sass",
    ".less": "less",
    ".json": "json",
    ".xml": "xml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".php": "php",
    ".c": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".r": "r",
    ".lua": "lua",
    ".dart": "dart",
    ".ex": "elixir",
    ".exs": "elixir",
    ".erl": "erlang",
    ".hs": "haskell",
    ".ml": "ocaml",
    ".vue": "vue",
    ".svelte": "svelte",
    ".sql": "sql",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".bat": "batch",
    ".ps1": "powershell",
}

_SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    ".tox",
    "vendor",
    ".mypy_cache",
    ".pytest_cache",
    "egg-info",
}


def _detect_languages(repo_dir: str) -> dict[str, float]:
    """Walk the repo and return language → proportion mapping."""
    counts: Counter[str] = Counter()

    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            lang = _EXT_TO_LANGUAGE.get(ext)
            if lang:
                counts[lang] += 1

    total = sum(counts.values())
    if total == 0:
        return {}

    return {
        lang: round(count / total, 3)
        for lang, count in counts.most_common()
    }


def _repo_name_from_url(url: str) -> str:
    """Extract a human-readable repo name from a git URL."""
    name = url.rstrip("/").split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return name


def _count_files(directory: str) -> int:
    """Count non-hidden source files in the repo."""
    count = 0
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        count += len(files)
    return count


def _run_git(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run a git command with sensible defaults."""
    return subprocess.run(
        ["git"] + args,
        capture_output=True,
        text=True,
        timeout=180,
        **kwargs,
    )





def ensure_storage_buckets() -> None:
    """Create storage buckets if they don't exist. Safe to call repeatedly."""
    db = get_db()
    existing = {b.name for b in db.storage.list_buckets()}
    for bucket in ("snapshots", "artifacts"):
        if bucket not in existing:
            db.storage.create_bucket(bucket, options={"public": True})


def delete_repository(repo_id: str) -> None:
    """Delete a repository and all its snapshots (cascade)."""
    db = get_db()

    repo = db.table("repositories").select("id").eq("id", repo_id).single().execute()
    if not repo.data:
        raise ValueError(f"Repository {repo_id} not found")

    snapshots = (
        db.table("repo_snapshots")
        .select("snapshot_path")
        .eq("repository_id", repo_id)
        .execute()
    )
    for snap in snapshots.data or []:
        if snap.get("snapshot_path"):
            try:
                db.storage.from_("snapshots").remove([snap["snapshot_path"]])
            except Exception:
                pass

    db.table("repositories").delete().eq("id", repo_id).execute()


def create_repository(url: str, name: str | None, branch: str) -> dict:
    """Validate a repo URL and register it in the database."""
    db = get_db()

    if not name:
        name = _repo_name_from_url(url)

    # Prevent duplicate URLs
    existing = (
        db.table("repositories")
        .select("id, name")
        .eq("url", url)
        .execute()
    )
    if existing.data:
        raise ValueError(
            f"Repository '{existing.data[0]['name']}' with this URL is already registered "
            f"(id: {existing.data[0]['id']})"
        )

    result = _run_git(["ls-remote", "--heads", url])
    if result.returncode != 0:
        raise ValueError(
            f"Cannot access repository at {url}. "
            f"Make sure it exists and is public. Git error: {result.stderr.strip()}"
        )

    branches = [
        line.split("refs/heads/")[-1]
        for line in result.stdout.strip().splitlines()
        if "refs/heads/" in line
    ]
    if branch not in branches:
        if "main" in branches:
            branch = "main"
        elif "master" in branches:
            branch = "master"
        elif branches:
            branch = branches[0]

    repo_id = str(uuid.uuid4())
    row = {
        "id": repo_id,
        "url": url,
        "name": name,
        "default_branch": branch,
        "languages": {},
    }

    inserted = db.table("repositories").insert(row).execute()
    return {**inserted.data[0], "snapshot_count": 0}


def list_repositories() -> list[dict]:
    """Return all repositories with snapshot counts."""
    db = get_db()

    repos = db.table("repositories").select("*").order("created_at", desc=True).execute()

    result = []
    for repo in repos.data:
        snap_count = (
            db.table("repo_snapshots")
            .select("id", count="exact")
            .eq("repository_id", repo["id"])
            .execute()
        )
        result.append({**repo, "snapshot_count": snap_count.count or 0})

    return result


def get_repository(repo_id: str) -> dict:
    """Return a single repository with its snapshots."""
    db = get_db()

    repo = db.table("repositories").select("*").eq("id", repo_id).single().execute()
    if not repo.data:
        raise ValueError(f"Repository {repo_id} not found")

    snapshots = (
        db.table("repo_snapshots")
        .select("*")
        .eq("repository_id", repo_id)
        .order("created_at", desc=True)
        .execute()
    )

    snap_count = len(snapshots.data) if snapshots.data else 0
    return {
        **repo.data,
        "snapshot_count": snap_count,
        "snapshots": snapshots.data or [],
    }


def create_snapshot(repo_id: str, commit_sha: str | None) -> dict:
    """Clone the repo, archive it at a specific commit, upload to storage."""
    db = get_db()

    repo = db.table("repositories").select("*").eq("id", repo_id).single().execute()
    if not repo.data:
        raise ValueError(f"Repository {repo_id} not found")

    repo_data = repo.data
    tmp_dir = tempfile.mkdtemp(prefix="ev_snapshot_")
    clone_dir = os.path.join(tmp_dir, "repo")

    try:
        # Clone with limited depth for speed
        clone_result = _run_git([
            "clone",
            "--depth", "100",
            "--branch", repo_data["default_branch"],
            repo_data["url"],
            clone_dir,
        ])
        if clone_result.returncode != 0:
            raise RuntimeError(f"Git clone failed: {clone_result.stderr.strip()}")

        # Resolve commit SHA
        if commit_sha:
            checkout = _run_git(["checkout", commit_sha], cwd=clone_dir)
            if checkout.returncode != 0:
                # Commit not in shallow clone — try fetching it
                fetch = _run_git(
                    ["fetch", "--depth=1", "origin", commit_sha],
                    cwd=clone_dir,
                )
                if fetch.returncode == 0:
                    checkout = _run_git(["checkout", "FETCH_HEAD"], cwd=clone_dir)

                if checkout.returncode != 0:
                    # Last resort — full clone
                    _run_git(["fetch", "--unshallow"], cwd=clone_dir)
                    checkout = _run_git(["checkout", commit_sha], cwd=clone_dir)

                if checkout.returncode != 0:
                    raise ValueError(
                        f"Commit {commit_sha[:12]} not found in this repository. "
                        f"Make sure the commit SHA exists and belongs to the "
                        f"'{repo_data['default_branch']}' branch."
                    )

            # Confirm we're at the right commit
            head = _run_git(["rev-parse", "HEAD"], cwd=clone_dir)
            if head.returncode == 0:
                commit_sha = head.stdout.strip()
        else:
            head = _run_git(["rev-parse", "HEAD"], cwd=clone_dir)
            if head.returncode != 0:
                raise RuntimeError(f"Cannot resolve HEAD: {head.stderr.strip()}")
            commit_sha = head.stdout.strip()

        # Check for duplicate snapshot
        existing = (
            db.table("repo_snapshots")
            .select("id")
            .eq("repository_id", repo_id)
            .eq("commit_sha", commit_sha)
            .execute()
        )
        if existing.data:
            raise ValueError(
                f"Snapshot for commit {commit_sha[:8]} already exists "
                f"(id: {existing.data[0]['id']})"
            )

        # Detect languages
        languages = _detect_languages(clone_dir)

        # Update repo languages if this is more recent info
        if languages:
            db.table("repositories").update({"languages": languages}).eq(
                "id", repo_id
            ).execute()

        # Count files
        file_count = _count_files(clone_dir)

        # Get short log message for this commit
        log_result = _run_git(
            ["log", "-1", "--pretty=format:%s", commit_sha], cwd=clone_dir
        )
        commit_message = log_result.stdout.strip() if log_result.returncode == 0 else ""

        # Create tar.gz archive
        archive_name = f"{commit_sha}.tar.gz"
        archive_path = os.path.join(tmp_dir, archive_name)
        with tarfile.open(archive_path, "w:gz") as tar:
            tar.add(clone_dir, arcname="repo")

        archive_size = os.path.getsize(archive_path)

        # Upload to Supabase Storage
        storage_path = f"{repo_id}/{archive_name}"
        with open(archive_path, "rb") as f:
            db.storage.from_("snapshots").upload(
                storage_path,
                f.read(),
                file_options={"content-type": "application/gzip"},
            )

        # Save snapshot record
        snapshot_id = str(uuid.uuid4())
        row = {
            "id": snapshot_id,
            "repository_id": repo_id,
            "commit_sha": commit_sha,
            "branch": repo_data["default_branch"],
            "snapshot_path": storage_path,
            "metadata": {
                "archive_size_bytes": archive_size,
                "file_count": file_count,
                "languages": languages,
                "commit_message": commit_message,
            },
        }

        inserted = db.table("repo_snapshots").insert(row).execute()
        return inserted.data[0]

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def list_commits(repo_id: str, limit: int = 20) -> list[dict]:
    """Fetch recent commits for a repository using git log."""
    db = get_db()

    repo = db.table("repositories").select("*").eq("id", repo_id).single().execute()
    if not repo.data:
        raise ValueError(f"Repository {repo_id} not found")

    repo_data = repo.data
    log_format = "%H%n%h%n%s%n%an%n%aI"
    separator = "---COMMIT_SEP---"

    result = _run_git([
        "log",
        f"--max-count={limit}",
        f"--format={log_format}{separator}",
        f"--remotes=origin/{repo_data['default_branch']}",
        repo_data["default_branch"],
    ])

    if result.returncode != 0:
        tmp_dir = tempfile.mkdtemp(prefix="ev_commits_")
        try:
            clone_result = _run_git([
                "clone", "--bare", "--depth", str(limit),
                "--branch", repo_data["default_branch"],
                repo_data["url"], os.path.join(tmp_dir, "repo.git"),
            ])
            if clone_result.returncode != 0:
                raise RuntimeError(f"Git clone failed: {clone_result.stderr.strip()}")

            result = _run_git([
                "log",
                f"--max-count={limit}",
                f"--format={log_format}{separator}",
            ], cwd=os.path.join(tmp_dir, "repo.git"))

            if result.returncode != 0:
                raise RuntimeError(f"Git log failed: {result.stderr.strip()}")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    existing_shas = set()
    snaps = (
        db.table("repo_snapshots")
        .select("commit_sha")
        .eq("repository_id", repo_id)
        .execute()
    )
    for s in snaps.data or []:
        existing_shas.add(s["commit_sha"])

    commits = []
    raw_commits = result.stdout.strip().split(separator)
    for block in raw_commits:
        lines = block.strip().splitlines()
        if len(lines) < 5:
            continue
        sha_full = lines[0].strip()
        sha_short = lines[1].strip()
        message = lines[2].strip()
        author = lines[3].strip()
        date = lines[4].strip()
        commits.append({
            "sha": sha_full,
            "sha_short": sha_short,
            "message": message,
            "author": author,
            "date": date,
            "has_snapshot": sha_full in existing_shas,
        })

    return commits


def get_snapshot(snapshot_id: str) -> dict:
    """Return a single snapshot by ID."""
    db = get_db()
    result = db.table("repo_snapshots").select("*").eq("id", snapshot_id).single().execute()
    if not result.data:
        raise ValueError(f"Snapshot {snapshot_id} not found")
    return result.data


def download_snapshot(snapshot_id: str, extract_to: str) -> str:
    """Download a snapshot archive from storage and extract it.

    Returns the path to the extracted 'repo' directory.
    """
    db = get_db()
    snapshot = get_snapshot(snapshot_id)

    archive_bytes = db.storage.from_("snapshots").download(snapshot["snapshot_path"])

    archive_path = os.path.join(extract_to, "snapshot.tar.gz")
    with open(archive_path, "wb") as f:
        f.write(archive_bytes)

    with tarfile.open(archive_path, "r:gz") as tar:
        tar.extractall(extract_to, filter="data")

    return os.path.join(extract_to, "repo")
