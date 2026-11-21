"""Convention fingerprinting — extracts coding style patterns from parsed AST.

Detects naming conventions, import style, string quoting, docstring format,
test framework, indentation, type annotations, and more.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from pathlib import Path

from escapevelocity.analysis.models import ConventionFingerprint, Module

_SNAKE = re.compile(r"^[a-z_][a-z0-9_]*$")
_CAMEL = re.compile(r"^[a-z][a-zA-Z0-9]*$")
_PASCAL = re.compile(r"^[A-Z][a-zA-Z0-9]*$")


def _classify_naming(name: str) -> str | None:
    if _PASCAL.match(name):
        return "PascalCase"
    if _SNAKE.match(name):
        return "snake_case"
    if _CAMEL.match(name):
        return "camelCase"
    return None


def _detect_naming(modules: list[Module]) -> str:
    counts: Counter[str] = Counter()
    for mod in modules:
        for node in mod.all_nodes:
            if node.kind in ("function", "method", "route_handler"):
                style = _classify_naming(node.name)
                if style:
                    counts[style] += 1

    if not counts:
        return "snake_case"
    top = counts.most_common(1)[0]
    if top[1] < 3:
        return "mixed"
    return top[0]


def _detect_import_style(modules: list[Module]) -> str:
    rel = 0
    abs_ = 0
    for mod in modules:
        for imp in mod.imports:
            if imp.is_relative:
                rel += 1
            else:
                abs_ += 1
    total = rel + abs_
    if total == 0:
        return "absolute"
    ratio = rel / total
    if ratio > 0.7:
        return "relative"
    if ratio < 0.3:
        return "absolute"
    return "mixed"


def _detect_string_style(repo_dir: str, modules: list[Module]) -> str:
    single = 0
    double = 0
    for mod in modules[:20]:
        fpath = os.path.join(repo_dir, mod.file_path)
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(10_000)
        except OSError:
            continue
        single += content.count("'") - content.count("\\'")
        double += content.count('"') - content.count('\\"')

    total = single + double
    if total == 0:
        return "double_quotes"
    ratio = single / total
    if ratio > 0.6:
        return "single_quotes"
    if ratio < 0.4:
        return "double_quotes"
    return "mixed"


def _detect_docstring_style(modules: list[Module]) -> str:
    google = 0
    numpy = 0
    sphinx = 0
    none_count = 0

    for mod in modules:
        for node in mod.all_nodes:
            if not node.docstring:
                none_count += 1
                continue
            doc = node.docstring
            if "Args:" in doc or "Returns:" in doc or "Raises:" in doc:
                google += 1
            elif "Parameters\n----------" in doc or "Returns\n-------" in doc:
                numpy += 1
            elif ":param " in doc or ":type " in doc or ":returns:" in doc:
                sphinx += 1
            else:
                none_count += 1

    counts = {"google": google, "numpy": numpy, "sphinx": sphinx, "none": none_count}
    best = max(counts, key=counts.get)  # type: ignore[arg-type]
    return best


def _detect_test_framework(repo_dir: str) -> tuple[str, str | None, list[str]]:
    """Detect test framework, test directory, and test files."""
    test_dirs = ["tests", "test", "spec", "__tests__"]
    test_dir = None
    test_files: list[str] = []

    for d in test_dirs:
        full = os.path.join(repo_dir, d)
        if os.path.isdir(full):
            test_dir = d
            break

    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in {
            ".git", "node_modules", "__pycache__", ".venv", "venv",
            "dist", "build", ".next", "vendor",
        }]
        for f in files:
            if (f.startswith("test_") or f.endswith("_test.py") or
                    f.endswith(".test.js") or f.endswith(".test.ts") or
                    f.endswith(".spec.js") or f.endswith(".spec.ts") or
                    f.endswith("_test.go")):
                rel = os.path.relpath(os.path.join(root, f), repo_dir)
                test_files.append(rel.replace("\\", "/"))

    framework = "unknown"
    config_candidates = [
        ("pytest.ini", "pytest"), ("setup.cfg", "pytest"), ("pyproject.toml", "pytest"),
        ("conftest.py", "pytest"), ("jest.config.js", "jest"), ("jest.config.ts", "jest"),
        ("vitest.config.ts", "vitest"), (".mocharc.yml", "mocha"),
        ("karma.conf.js", "karma"),
    ]
    for cfg_file, fw in config_candidates:
        if os.path.exists(os.path.join(repo_dir, cfg_file)):
            framework = fw
            break

    if framework == "unknown" and test_files:
        if any(f.endswith(".py") for f in test_files):
            framework = "pytest"
        elif any(f.endswith((".test.js", ".test.ts", ".spec.js", ".spec.ts")) for f in test_files):
            framework = "jest"

    return framework, test_dir, test_files


def _detect_indent(repo_dir: str, modules: list[Module]) -> str:
    spaces_2 = 0
    spaces_4 = 0
    tabs = 0

    for mod in modules[:15]:
        fpath = os.path.join(repo_dir, mod.file_path)
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("\t"):
                        tabs += 1
                    elif line.startswith("    "):
                        spaces_4 += 1
                    elif line.startswith("  ") and not line.startswith("   "):
                        spaces_2 += 1
        except OSError:
            continue

    counts = {"spaces_2": spaces_2, "spaces_4": spaces_4, "tabs": tabs}
    best = max(counts, key=counts.get)  # type: ignore[arg-type]
    total = sum(counts.values())
    if total == 0:
        return "spaces_4"
    if counts[best] / max(total, 1) < 0.5:
        return "mixed"
    return best


def _detect_type_annotations(modules: list[Module]) -> bool:
    annotated = 0
    total = 0
    for mod in modules:
        for node in mod.all_nodes:
            if node.kind in ("function", "method", "route_handler"):
                total += 1
                if node.return_type:
                    annotated += 1
    return annotated > total * 0.3 if total > 0 else False


def _detect_max_line_length(repo_dir: str, modules: list[Module]) -> int:
    for cfg in ("pyproject.toml", ".prettierrc", ".editorconfig"):
        path = os.path.join(repo_dir, cfg)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                match = re.search(r"(?:line.?length|max_line_length|printWidth)\s*[:=]\s*(\d+)", content)
                if match:
                    return int(match.group(1))
            except OSError:
                continue

    lengths: list[int] = []
    for mod in modules[:10]:
        fpath = os.path.join(repo_dir, mod.file_path)
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    lengths.append(len(line.rstrip()))
        except OSError:
            continue

    if lengths:
        lengths.sort()
        p95 = lengths[int(len(lengths) * 0.95)]
        for standard in (79, 80, 88, 100, 120):
            if abs(p95 - standard) < 5:
                return standard
        return p95

    return 88


def extract_conventions(repo_dir: str, modules: list[Module]) -> ConventionFingerprint:
    """Analyze a repository to extract coding convention fingerprint."""
    framework, test_dir, test_files = _detect_test_framework(repo_dir)

    has_conftest = os.path.exists(os.path.join(repo_dir, "conftest.py"))
    if test_dir:
        has_conftest = has_conftest or os.path.exists(
            os.path.join(repo_dir, test_dir, "conftest.py")
        )

    test_style = "unknown"
    if framework == "pytest":
        test_style = "fixtures" if has_conftest else "inline"
    elif framework in ("jest", "mocha", "vitest"):
        test_style = "inline"

    return ConventionFingerprint(
        naming=_detect_naming(modules),
        import_style=_detect_import_style(modules),
        string_style=_detect_string_style(repo_dir, modules),
        docstring_style=_detect_docstring_style(modules),
        test_framework=framework,
        test_style=test_style,
        indent=_detect_indent(repo_dir, modules),
        max_line_length=_detect_max_line_length(repo_dir, modules),
        type_annotations=_detect_type_annotations(modules),
    )
