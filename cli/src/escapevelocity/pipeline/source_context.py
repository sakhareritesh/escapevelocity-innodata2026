"""Ground the agents in real source code.

Builds compact, line-budgeted excerpts of the repository so the Specifier,
Implementer and Tester work from the actual code instead of a summary.
"""

from __future__ import annotations

import ast
import difflib
from pathlib import Path

from escapevelocity.patching import normalize_path, read_repo_file


def _outline(tree: ast.Module, lines: list[str]) -> list[str]:
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.append(f"L{node.lineno}: {lines[node.lineno - 1].strip()}")
            if isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        out.append(f"  L{sub.lineno}: {lines[sub.lineno - 1].strip()}")
    return out


def _find_symbol(tree: ast.Module, name: str) -> ast.AST | None:
    if not name:
        return None
    parts = [p for p in name.replace(":", ".").replace("(", ".").replace(")", "").split(".") if p]
    if not parts:
        return None
    wanted = parts[-1].lower()
    if len(parts) >= 2:   # Class.method: look inside the class first
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == parts[-2]:
                for sub in node.body:
                    if (isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                            and sub.name == parts[-1]):
                        return sub
    best = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == parts[-1]:
                return node
            if best is None and node.name.lower() == wanted:
                best = node
    return best


def _numbered(lines: list[str], start: int, end: int) -> str:
    return "\n".join(f"{i:>5}| {lines[i - 1]}" for i in range(start, end + 1))


def _symbol_block(lines: list[str], tree: ast.Module, symbol: str, budget: int) -> tuple[str, int]:
    node = _find_symbol(tree, symbol)
    if node is None or budget < 20:
        return "", 0
    start = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
    end = node.end_lineno or node.lineno
    if end - start + 1 <= budget:
        return f"# {symbol} (full source)\n{_numbered(lines, start, end)}", end - start + 1
    if isinstance(node, ast.ClassDef):
        body_start = node.body[0].lineno if node.body else end
        head_end = min(end, max(body_start + 25, start + 40), start + budget // 2)
        text = f"# class {node.name} header\n{_numbered(lines, start, head_end)}"
        used = head_end - start + 1
        init = next(
            (s for s in node.body if isinstance(s, ast.FunctionDef) and s.name == "__init__"),
            None,
        )
        if init is not None and init.lineno > head_end and used < budget:
            i_end = min(init.end_lineno or init.lineno, init.lineno + budget - used)
            text += f"\n\n# {node.name}.__init__\n{_numbered(lines, init.lineno, i_end)}"
            used += i_end - init.lineno + 1
        return text, used
    end = start + budget - 1
    return f"# {symbol} (first {budget} lines)\n{_numbered(lines, start, end)}", budget


def file_excerpt(
    repo_path: str,
    rel_path: str,
    symbol: str | list[str] = "",
    budget: int = 260,
) -> str:
    rel_path = normalize_path(rel_path)
    symbols = [s for s in ([symbol] if isinstance(symbol, str) else symbol) if s]
    source = read_repo_file(repo_path, rel_path)
    if source is None:
        return f"### {rel_path}\n(file does not exist yet)"
    lines = source.split("\n")
    total = len(lines)
    if total <= budget:
        return f"### {rel_path} (complete, {total} lines)\n{_numbered(lines, 1, total)}"

    if not rel_path.endswith(".py"):
        key = symbols[0] if symbols else ""
        hit = next((i for i, ln in enumerate(lines, 1) if key and key in ln), 1)
        start, end = max(1, hit - budget // 3), min(total, hit + 2 * budget // 3)
        return f"### {rel_path} (lines {start}-{end} of {total})\n{_numbered(lines, start, end)}"

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return f"### {rel_path} (lines 1-{budget} of {total})\n{_numbered(lines, 1, budget)}"

    first_def = next(
        (n.lineno for n in tree.body
         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))),
        min(total, 40),
    )
    header_end = min(first_def - 1, 45)
    parts = [f"### {rel_path} ({total} lines; excerpt)"]
    if header_end > 0:
        parts.append(f"# imports and module header\n{_numbered(lines, 1, header_end)}")

    remaining = budget - header_end - 30
    for i, sym in enumerate(symbols[:4]):
        share = remaining // max(1, len(symbols[:4]) - i)
        block, used = _symbol_block(lines, tree, sym, share)
        if block:
            parts.append(block)
            remaining -= used

    outline = _outline(tree, lines)
    if outline:
        parts.append("# outline of the rest of the file\n" + "\n".join(outline[:90]))
    return "\n\n".join(parts)


def test_conventions(repo_path: str, target_file: str, max_lines: int = 70) -> str:
    root = Path(repo_path)
    stem = Path(target_file).stem.lstrip("_")
    candidates = [f"tests/test_{stem}.py", f"tests/test_{stem}s.py", "tests/test_basic.py"]
    parts = []
    conftest = read_repo_file(repo_path, "tests/conftest.py")
    if conftest:
        parts.append(f"### tests/conftest.py\n{conftest.strip()}")
    for rel in candidates:
        if (root / rel).is_file():
            text = read_repo_file(repo_path, rel) or ""
            head = "\n".join(text.split("\n")[:max_lines])
            parts.append(f"### {rel} (first {max_lines} lines, for style)\n{head}")
            break
    return "\n\n".join(parts) or "(no existing tests found)"


def task_source_context(repo_path: str, task: dict, budget: int = 420) -> str:
    """Source excerpts for the files a task touches."""
    if not repo_path:
        return "(source not available)"
    by_file: dict[str, list[str]] = {}

    def add(path: str, symbol: str = "") -> None:
        path = normalize_path(path.strip().strip("`"))
        if not path or Path(path).name.startswith("test_") or "/tests/" in f"/{path}":
            return
        syms = by_file.setdefault(path, [])
        symbol = symbol.strip().strip("`")
        if symbol and symbol not in syms:
            syms.append(symbol)

    add(task.get("target_file", ""), task.get("target_name", ""))
    for loc in task.get("code_locations") or []:
        path, _, symbol = str(loc).partition("::")
        add(path, symbol)
    for f in task.get("files_to_modify") or []:
        add(str(f))

    files = list(by_file.items())[:3]
    if not files:
        return "(no target files)"
    per_file = max(120, budget // len(files))
    first = max(per_file, budget - per_file * (len(files) - 1))
    excerpts = [
        file_excerpt(repo_path, path, syms, first if i == 0 else per_file)
        for i, (path, syms) in enumerate(files)
    ]
    return "\n\n".join(excerpts)


def _params(fn: ast.AST) -> str:
    args = getattr(fn, "args", None)
    if args is None:
        return ""
    names = [a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs) if a.arg not in ("self", "cls")]
    if args.vararg:
        names.append("*" + args.vararg.arg)
    if args.kwarg:
        names.append("**" + args.kwarg.arg)
    return ", ".join(names)


def _signature(node: ast.AST) -> str:
    """'name(params)' for functions, 'class Name(init params)' for classes."""
    if isinstance(node, ast.ClassDef):
        init = next((s for s in node.body if isinstance(s, ast.FunctionDef) and s.name == "__init__"), None)
        return f"class {node.name}({_params(init)})" if init else f"class {node.name}"
    return f"{node.name}({_params(node)})"


def public_api(repo_path: str, analysis: dict, max_lines: int = 120) -> str:
    """Names a Python package already exports, so new features are really new."""
    root = Path(repo_path)
    out: list[str] = []
    for init in sorted(root.glob("src/*/__init__.py")) + sorted(root.glob("*/__init__.py")):
        if "test" in init.parts[-2]:
            continue
        try:
            tree = ast.parse(init.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        names = sorted({
            (a.asname or a.name)
            for n in tree.body if isinstance(n, ast.ImportFrom)
            for a in n.names if not (a.asname or a.name).startswith("_")
        })
        if names:
            out.append(f"{init.parent.name} exports: " + ", ".join(names))
        break

    seen = set()
    for ep in analysis.get("extension_points", [])[:40]:
        f = ep.get("file", "")
        if not f.endswith(".py") or f in seen or "test" in f:
            continue
        seen.add(f)
        src = read_repo_file(repo_path, f)
        if not src:
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        top = [
            n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not n.name.startswith("_")
        ]
        if top:
            desc = "; ".join(_signature(n) for n in top)
            out.append(f"{f}: {desc[:1400]}")
        if len(out) >= 10:
            break
    return "\n".join(out[:max_lines]) or "(not available)"


def upstream_changes(repo_path: str, base_commit: str = "HEAD", max_chars: int = 4000) -> tuple[str, dict]:
    """What upstream added AFTER the base commit (unreleased changelog + commit subjects).

    The hackathon rule is that generated features must not exist upstream, so
    newer upstream work counts as existing even though the base commit lacks it.
    Returns (prompt text, metadata for the evidence report).
    """
    import subprocess

    def git(*args: str) -> str:
        proc = subprocess.run(["git", "-C", repo_path, *args], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        return proc.stdout.strip() if proc.returncode == 0 else ""

    ref = next((r for r in ("origin/main", "origin/master", "origin/HEAD")
                if git("rev-parse", "--verify", "--quiet", r)), "")
    if not ref:
        return "", {"checked": False, "reason": "no upstream branch in the local clone"}
    count = int(git("rev-list", "--count", f"{base_commit}..{ref}") or 0)
    meta = {"checked": True, "ref": ref, "ref_sha": git("rev-parse", ref),
            "ref_date": git("log", "-1", "--format=%cI", ref), "commits_after_base": count}
    if count == 0:
        return "", meta

    parts = []
    for name in ("CHANGES.md", "CHANGES.rst", "CHANGELOG.md", "CHANGELOG.rst", "HISTORY.md"):
        diff = git("diff", base_commit, ref, "--", name)
        added = [ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
        if added:
            parts.append(f"{name} entries added upstream after the base commit:\n" + "\n".join(added))
            break
    subjects = git("log", "--no-merges", "--format=- %s", f"{base_commit}..{ref}").splitlines()[:60]
    if subjects:
        parts.append("Upstream commit subjects after the base commit:\n" + "\n".join(subjects))
    text = "\n\n".join(parts)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n..."
    return text, meta


def changed_regions(repo_path: str, files: dict[str, str], context: int = 20, budget: int = 400) -> str:
    """Post-patch excerpts around every change, for search/replace repairs."""
    parts = []
    used = 0
    for path, new in sorted(files.items()):
        original = read_repo_file(repo_path, path)
        new_lines = new.split("\n")
        if original is None:
            chunk = new_lines[: max(40, budget - used)]
            parts.append(f"### {path} (new file, current content)\n{_numbered(chunk, 1, len(chunk))}")
            used += len(chunk)
            continue
        sm = difflib.SequenceMatcher(a=original.split("\n"), b=new_lines, autojunk=False)
        windows: list[list[int]] = []
        for tag, _, _, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            s, e = max(1, j1 + 1 - context), min(len(new_lines), j2 + context)
            if windows and s <= windows[-1][1] + 1:
                windows[-1][1] = max(windows[-1][1], e)
            else:
                windows.append([s, e])
        for s, e in windows:
            if used >= budget:
                break
            e = min(e, s + budget - used)
            parts.append(f"### {path} (current content, lines {s}-{e})\n{_numbered(new_lines, s, e)}")
            used += e - s + 1
    return "\n\n".join(parts) or "(no changes)"
