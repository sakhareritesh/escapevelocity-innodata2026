"""Turn agent edits into concrete file contents and git-applyable patches."""

from __future__ import annotations

import difflib
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EditResult:
    files: dict[str, str] = field(default_factory=dict)
    created: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)


def normalize_path(path: str) -> str:
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def read_repo_file(repo_path: str, rel_path: str) -> str | None:
    p = Path(repo_path) / rel_path
    if not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def _replace_once(text: str, search: str, replace: str) -> tuple[str | None, str]:
    search = search.replace("\r\n", "\n")
    replace = replace.replace("\r\n", "\n")
    if not search.strip():
        return None, "empty search block"

    count = text.count(search)
    if count == 1:
        return text.replace(search, replace, 1), ""
    if count > 1:
        return None, f"search block matches {count} times; include more surrounding lines"

    # Fall back to a line match that ignores trailing whitespace and blank edges.
    lines = text.split("\n")
    s_lines = [ln.rstrip() for ln in search.split("\n")]
    while s_lines and not s_lines[0].strip():
        s_lines.pop(0)
    while s_lines and not s_lines[-1].strip():
        s_lines.pop()
    if not s_lines:
        return None, "empty search block"

    stripped = [ln.rstrip() for ln in lines]
    hits = [
        i for i in range(len(lines) - len(s_lines) + 1)
        if stripped[i:i + len(s_lines)] == s_lines
    ]
    if len(hits) != 1:
        reason = "not found" if not hits else f"matches {len(hits)} times"
        return None, f"search block {reason} in file"

    start = hits[0]
    r_lines = replace.split("\n")
    if r_lines and r_lines[-1] == "" and search.endswith("\n"):
        r_lines = r_lines[:-1]
    new_lines = lines[:start] + r_lines + lines[start + len(s_lines):]
    return "\n".join(new_lines), ""


def apply_edits(
    repo_path: str,
    edits: list[dict],
    new_files: list[dict] | None = None,
    start_files: dict[str, str] | None = None,
) -> EditResult:
    """Apply search/replace edits (and whole new files) on top of the repository.

    ``start_files`` holds already-modified contents so repairs can stack on a
    previous solution.
    """
    result = EditResult(files=dict(start_files or {}))

    for f in new_files or []:
        path = normalize_path(f.get("path", ""))
        content = f.get("content", "")
        if not path or not content:
            continue
        if not content.endswith("\n"):
            content += "\n"
        result.files[path] = content
        if read_repo_file(repo_path, path) is None:
            result.created.add(path)

    for i, e in enumerate(edits or []):
        path = normalize_path(e.get("path", ""))
        if not path:
            result.errors.append(f"edit {i + 1}: missing path")
            continue
        current = result.files.get(path)
        if current is None:
            current = read_repo_file(repo_path, path)
        if current is None:
            result.errors.append(
                f"edit {i + 1} ({path}): file does not exist; put new files in new_files"
            )
            continue
        updated, err = _replace_once(current, e.get("search", ""), e.get("replace", ""))
        if updated is None:
            result.errors.append(f"edit {i + 1} ({path}): {err}")
            continue
        result.files[path] = updated

    return result


def _git(repo_path: str, args: list[str], env: dict | None = None, data: bytes | None = None) -> str:
    proc = subprocess.run(
        ["git", "-C", repo_path, "-c", "core.quotepath=off", *args],
        input=data,
        capture_output=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args[:2])} failed: {proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    return proc.stdout.decode("utf-8", "replace")


def make_patch(repo_path: str, base_commit: str, files: dict[str, str]) -> str:
    """Build a unified diff from ``base_commit`` to the given file contents.

    Uses a throwaway git index, so the working tree is never touched and the
    result applies cleanly with ``git apply`` inside the task container.
    """
    if not files:
        return ""
    try:
        return _make_patch_git(repo_path, base_commit, files)
    except Exception:
        return _make_patch_difflib(repo_path, files)


def _make_patch_git(repo_path: str, base_commit: str, files: dict[str, str]) -> str:
    fd, index_path = tempfile.mkstemp(prefix="ev-index-")
    os.close(fd)
    os.unlink(index_path)
    env = {**os.environ, "GIT_INDEX_FILE": index_path}
    try:
        _git(repo_path, ["read-tree", base_commit], env=env)
        for path, content in sorted(files.items()):
            sha = _git(
                repo_path,
                ["hash-object", "-w", "--no-filters", "--stdin"],
                data=content.encode("utf-8"),
            ).strip()
            listing = _git(repo_path, ["ls-tree", base_commit, "--", path]).strip()
            mode = listing.split()[0] if listing else "100644"
            _git(repo_path, ["update-index", "--add", "--cacheinfo", f"{mode},{sha},{path}"], env=env)
        return _git(
            repo_path,
            ["diff", "--cached", "--no-color", "--no-ext-diff", "--no-renames", base_commit],
            env=env,
        )
    finally:
        try:
            os.unlink(index_path)
        except OSError:
            pass


def _make_patch_difflib(repo_path: str, files: dict[str, str]) -> str:
    chunks: list[str] = []
    for path, content in sorted(files.items()):
        original = read_repo_file(repo_path, path)
        new_lines = content.splitlines(keepends=True)
        if original is None:
            chunks.append(f"diff --git a/{path} b/{path}\nnew file mode 100644\n")
            chunks.append("--- /dev/null\n")
            chunks.append(f"+++ b/{path}\n")
            chunks.append(f"@@ -0,0 +1,{len(new_lines)} @@\n")
            chunks.extend("+" + ln if ln.endswith("\n") else "+" + ln + "\n" for ln in new_lines)
            continue
        old_lines = original.splitlines(keepends=True)
        diff = list(difflib.unified_diff(old_lines, new_lines, f"a/{path}", f"b/{path}"))
        if diff:
            chunks.append(f"diff --git a/{path} b/{path}\n")
            chunks.extend(ln if ln.endswith("\n") else ln + "\n\\ No newline at end of file\n" for ln in diff)
    return "".join(chunks)


def patch_stats(patch: str) -> dict:
    files, added, removed = set(), 0, 0
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            files.add(line[6:])
        elif line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return {"files": sorted(files), "added": added, "removed": removed}
