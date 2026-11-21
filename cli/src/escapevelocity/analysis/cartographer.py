"""Cartographer — Stage 1 of the pipeline.

Orchestrates the full code analysis: AST parsing → dependency graph →
call graph → complexity analysis → convention fingerprinting →
extension point detection → CodebaseMap.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from escapevelocity.analysis.complexity import compute_file_complexity
from escapevelocity.analysis.conventions import extract_conventions
from escapevelocity.analysis.extension_points import detect_extension_points
from escapevelocity.analysis.graphs import build_call_graph, build_dependency_graph
from escapevelocity.analysis.models import CodebaseMap, ComplexityScore, Module, TestInfraInfo
from escapevelocity.analysis.parser import parse_repository

_EXT_TO_LANG = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript",
    ".php": "php", ".rb": "ruby", ".go": "go", ".java": "java",
    ".rs": "rust", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp",
    ".cxx": "cpp", ".hpp": "cpp", ".cs": "csharp",
    ".html": "html", ".htm": "html", ".css": "css",
    ".scss": "scss", ".less": "less", ".json": "json",
    ".xml": "xml", ".yaml": "yaml", ".yml": "yaml",
    ".sql": "sql", ".sh": "shell", ".bash": "shell", ".zsh": "shell",
    ".md": "markdown", ".rst": "markdown",
    ".pl": "perl", ".pm": "perl",
    ".swift": "swift", ".kt": "kotlin", ".kts": "kotlin",
    ".scala": "scala", ".lua": "lua", ".r": "r", ".R": "r",
    ".dart": "dart", ".ex": "elixir", ".exs": "elixir",
    ".hs": "haskell", ".ml": "ocaml",
}

_FILENAME_TO_LANG = {
    "Makefile": "makefile", "makefile": "makefile", "GNUmakefile": "makefile",
    "CMakeLists.txt": "cmake",
    "Dockerfile": "dockerfile",
    "Vagrantfile": "ruby",
    "Rakefile": "ruby",
    "Gemfile": "ruby",
}

_NON_CODE_LANGS = {
    "markdown", "json", "xml", "yaml", "css", "scss", "less", "html",
}

_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".next", ".tox", "vendor", ".mypy_cache",
    ".pytest_cache", "egg-info",
}


def _count_total_files(repo_dir: str) -> int:
    count = 0
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        count += len(files)
    return count


def _detect_languages(repo_dir: str) -> dict[str, float]:
    """Detect language breakdown by LOC (lines of code), excluding non-code files.

    Matches GitHub Linguist behaviour: only programming/scripting languages
    count toward the percentage. Data/doc files (markdown, JSON, YAML, CSS,
    HTML, XML) are excluded from the breakdown.
    """
    from collections import Counter
    loc_counts: Counter[str] = Counter()
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for f in files:
            lang = _FILENAME_TO_LANG.get(f)
            if not lang:
                ext = os.path.splitext(f)[1].lower()
                lang = _EXT_TO_LANG.get(ext)
            if not lang or lang in _NON_CODE_LANGS:
                continue
            fpath = os.path.join(root, f)
            try:
                with open(fpath, "rb") as fh:
                    loc_counts[lang] += sum(1 for _ in fh)
            except OSError:
                pass
    total = sum(loc_counts.values())
    if total == 0:
        return {}
    return {lang: round(c / total, 3) for lang, c in loc_counts.most_common()}


def _build_test_infra(repo_dir: str, modules: list[Module]) -> TestInfraInfo:
    """Detect test infrastructure from directory structure and config files."""
    test_dirs = ["tests", "test", "spec", "__tests__"]
    test_dir = None
    for d in test_dirs:
        if os.path.isdir(os.path.join(repo_dir, d)):
            test_dir = d
            break

    test_files: list[str] = []
    test_count = 0
    fixture_count = 0

    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for f in files:
            if (f.startswith("test_") or f.endswith("_test.py") or
                    f.endswith(".test.js") or f.endswith(".test.ts") or
                    f.endswith(".spec.js") or f.endswith(".spec.ts")):
                rel = os.path.relpath(os.path.join(root, f), repo_dir)
                test_files.append(rel.replace("\\", "/"))

    for mod in modules:
        for node in mod.all_nodes:
            if node.kind in ("function", "method"):
                if node.name.startswith("test_") or node.name.startswith("test"):
                    test_count += 1

    framework = "unknown"
    config_checks = [
        ("conftest.py", "pytest"), ("pytest.ini", "pytest"),
        ("jest.config.js", "jest"), ("jest.config.ts", "jest"),
        ("vitest.config.ts", "vitest"),
    ]
    for cfg, fw in config_checks:
        if os.path.exists(os.path.join(repo_dir, cfg)):
            framework = fw
            break
    if framework == "unknown" and test_files:
        if any(f.endswith(".py") for f in test_files):
            framework = "pytest"
        elif any(f.endswith((".test.js", ".test.ts")) for f in test_files):
            framework = "jest"

    has_conftest = os.path.exists(os.path.join(repo_dir, "conftest.py"))
    if test_dir:
        has_conftest = has_conftest or os.path.exists(
            os.path.join(repo_dir, test_dir, "conftest.py")
        )

    for mod in modules:
        for node in mod.all_nodes:
            if node.kind == "function" and any("fixture" in d for d in node.decorators):
                fixture_count += 1

    return TestInfraInfo(
        framework=framework,
        test_dir=test_dir,
        test_files=test_files,
        has_conftest=has_conftest,
        fixture_count=fixture_count,
        test_count=test_count,
    )


def _build_complexity_map(repo_dir: str, modules: list[Module]) -> dict[str, ComplexityScore]:
    """Compute per-file complexity metrics."""
    result: dict[str, ComplexityScore] = {}

    for mod in modules:
        full_path = os.path.join(repo_dir, mod.file_path)
        try:
            with open(full_path, "rb") as f:
                source = f.read()
            score = compute_file_complexity(source, mod.language)
            result[mod.file_path.replace("\\", "/")] = score
        except (OSError, Exception):
            result[mod.file_path.replace("\\", "/")] = ComplexityScore(loc=mod.loc)

    return result


def analyze_repository(repo_dir: str) -> CodebaseMap:
    """Run full Cartographer analysis on a repository directory.

    Returns a CodebaseMap with all analysis results.
    """
    t0 = time.time()

    # 1. Parse all files into Modules
    modules = parse_repository(repo_dir)

    # 2. Build dependency graph (module → module)
    dep_graph = build_dependency_graph(modules)

    # 3. Build call graph (function → function)
    call_graph = build_call_graph(modules)

    # 4. Compute per-file complexity
    complexity_map = _build_complexity_map(repo_dir, modules)

    # 5. Detect test infrastructure
    test_infra = _build_test_infra(repo_dir, modules)

    # 6. Extract coding conventions
    conventions = extract_conventions(repo_dir, modules)

    # 7. Detect and score extension points
    extension_points = detect_extension_points(
        modules, dep_graph, call_graph, complexity_map, test_infra,
    )

    # 8. Assemble CodebaseMap
    language_breakdown = _detect_languages(repo_dir)
    total_files = _count_total_files(repo_dir)
    total_loc = sum(m.loc for m in modules)

    codemap = CodebaseMap(
        language_breakdown=language_breakdown,
        modules=modules,
        dependency_graph=dep_graph,
        call_graph=call_graph,
        extension_points=extension_points,
        conventions=conventions,
        complexity_map=complexity_map,
        test_infra=test_infra,
        total_files=total_files,
        total_loc=total_loc,
    )

    elapsed = time.time() - t0
    summary = codemap.to_dict()
    summary["analysis_time_seconds"] = round(elapsed, 2)

    return codemap
