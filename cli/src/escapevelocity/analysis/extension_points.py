"""Extension point detection and scoring.

Identifies code locations where new features can be naturally inserted,
using graph-based metrics (coupling, cohesion, betweenness centrality)
and code quality signals (testability, complexity budget).

Language-aware: handles web frameworks, systems/C libraries, CLI tools,
and general application code with appropriate classification.
"""

from __future__ import annotations

import math
from collections import defaultdict

import networkx as nx

from escapevelocity.analysis.models import (
    ASTNode,
    ComplexityScore,
    ExtensionPoint,
    ExtensionType,
    Module,
    TestInfraInfo,
)


# ── Extension Type Classification ────────────────────────────────

_ROUTE_DECORATORS = {
    "route", "get", "post", "put", "delete", "patch", "head", "options",
    "app.route", "app.get", "app.post", "app.put", "app.delete",
    "router.get", "router.post", "router.put", "router.delete",
    "api_view", "action",
}

_MODEL_INDICATORS = {
    "Model", "Base", "Schema", "Table", "Document", "Entity",
    "db.Model", "DeclarativeBase", "BaseModel",
}

_EVENT_INDICATORS = {
    "on_", "handle_", "listener", "subscriber", "emit",
    "signal", "event", "hook", "callback",
}

_STRUCT_INDICATORS = {
    "_s", "_t", "struct", "node", "list", "tree", "queue", "stack",
    "map", "set", "buffer", "pool", "arena", "vec", "array",
    "table", "entry", "record", "header", "context", "state",
}

_ALGO_INDICATORS = {
    "sort", "search", "find", "merge", "split", "parse", "traverse",
    "compute", "calculate", "solve", "transform", "convert", "encode",
    "decode", "compress", "decompress", "hash", "encrypt", "decrypt",
    "serialize", "deserialize", "validate", "optimize",
}

_LIFECYCLE_INDICATORS = {
    "init", "create", "new", "open", "alloc", "malloc",
    "destroy", "free", "close", "cleanup", "dispose", "release",
    "reset", "clear", "flush",
}

_CLI_INDICATORS = {
    "command", "cmd", "subcmd", "subcommand", "cli", "arg", "flag",
    "parse_args", "run_command",
}

_TEST_INDICATORS = {
    "test_", "_test", "spec_", "_spec", "bench_", "_bench",
    "assert", "expect", "should",
}

_SYSTEMS_LANGUAGES = {"c", "cpp", "rust", "go"}

_HEADER_EXTENSIONS = {".h", ".hpp"}


def _name_has_indicator(name_lower: str, indicators: set[str]) -> bool:
    """Check if a name contains an indicator as a word component, not a substring.

    Splits the name by ``_`` and checks if any resulting part matches an
    indicator token.  This prevents false positives such as
    ``"on_" in "compute_extension_score"`` matching because the substring
    ``on_`` appears inside the word "extension".
    """
    parts = name_lower.split("_")
    for ind in indicators:
        token = ind.strip("_")
        if token in parts:
            return True
    return False


def _is_header_file(file_path: str) -> bool:
    import os
    return os.path.splitext(file_path)[1].lower() in _HEADER_EXTENSIONS


def _detect_codebase_type(modules: list[Module]) -> str:
    """Detect the dominant paradigm: web, systems, cli, or general."""
    lang_counts: dict[str, int] = defaultdict(int)
    has_routes = False
    has_cli = False

    for mod in modules:
        lang_counts[mod.language] += 1
        for node in mod.all_nodes:
            if node.kind == "route_handler":
                has_routes = True
            name_lower = (node.name or "").lower()
            for dec in node.decorators:
                dl = dec.lower()
                if any(r in dl for r in _ROUTE_DECORATORS):
                    has_routes = True
                if "command" in dl or "click" in dl or "typer" in dl:
                    has_cli = True
            if _name_has_indicator(name_lower, _CLI_INDICATORS):
                has_cli = True

    systems_count = sum(lang_counts.get(l, 0) for l in _SYSTEMS_LANGUAGES)
    total = sum(lang_counts.values())

    if has_routes:
        return "web"
    if has_cli:
        return "cli"
    if total > 0 and systems_count / total > 0.5:
        return "systems"
    return "general"


def _classify_extension_type(node: ASTNode, codebase_type: str) -> ExtensionType:
    """Classify what type of extension this node supports."""
    if node.kind == "route_handler":
        return ExtensionType.NEW_API_ENDPOINT

    for dec in node.decorators:
        dec_lower = dec.lower()
        if any(r in dec_lower for r in _ROUTE_DECORATORS):
            return ExtensionType.NEW_API_ENDPOINT
        if "middleware" in dec_lower:
            return ExtensionType.MIDDLEWARE
        if "command" in dec_lower or "click" in dec_lower or "typer" in dec_lower:
            return ExtensionType.CLI_COMMAND

    name_lower = (node.name or "").lower()

    if _name_has_indicator(name_lower, _TEST_INDICATORS):
        return ExtensionType.TEST_ENTRY

    if node.kind == "class":
        if any(ind in (node.name or "") for ind in _MODEL_INDICATORS):
            return ExtensionType.DATA_MODEL_EXTENSION
        if _name_has_indicator(name_lower, _STRUCT_INDICATORS):
            return ExtensionType.DATA_STRUCTURE
        if codebase_type == "systems":
            return ExtensionType.DATA_STRUCTURE
        return ExtensionType.BUSINESS_RULE

    if _name_has_indicator(name_lower, _ALGO_INDICATORS):
        return ExtensionType.ALGORITHM

    if _name_has_indicator(name_lower, _EVENT_INDICATORS):
        return ExtensionType.EVENT_HANDLER

    if _name_has_indicator(name_lower, {"config", "setting", "register"}):
        return ExtensionType.CONFIGURATION

    if _name_has_indicator(name_lower, _CLI_INDICATORS):
        return ExtensionType.CLI_COMMAND

    if codebase_type == "systems":
        if _name_has_indicator(name_lower, _LIFECYCLE_INDICATORS):
            return ExtensionType.LIBRARY_API
        if _name_has_indicator(name_lower, _ALGO_INDICATORS):
            return ExtensionType.ALGORITHM
        if _is_header_file(node.file_path):
            return ExtensionType.LIBRARY_API
        return ExtensionType.LIBRARY_API

    if _name_has_indicator(name_lower, _ALGO_INDICATORS):
        return ExtensionType.ALGORITHM

    if "util" in node.file_path.lower() or "helper" in node.file_path.lower():
        return ExtensionType.UTILITY_FUNCTION

    return ExtensionType.BUSINESS_RULE


# ── Scoring ──────────────────────────────────────────────────────

def _normalize(value: float, min_val: float, max_val: float) -> float:
    if max_val <= min_val:
        return 0.0
    return max(0.0, min(1.0, (value - min_val) / (max_val - min_val)))


def _loc_signal(loc: int) -> float:
    """Favor functions with meaningful size (10-100 LOC). Tiny or huge score lower."""
    if loc <= 2:
        return 0.1
    if loc <= 5:
        return 0.3
    if loc <= 15:
        return 0.6
    if loc <= 50:
        return 1.0
    if loc <= 100:
        return 0.8
    return 0.5


def _complexity_signal(cc: int) -> float:
    """Moderate complexity = best task candidate. Trivial or spaghetti = worse."""
    if cc <= 1:
        return 0.2
    if cc <= 3:
        return 0.5
    if cc <= 10:
        return 1.0
    if cc <= 20:
        return 0.7
    return 0.3


def _pattern_bonus(ext_type: ExtensionType) -> float:
    bonuses = {
        ExtensionType.NEW_API_ENDPOINT: 1.0,
        ExtensionType.LIBRARY_API: 0.9,
        ExtensionType.ALGORITHM: 0.85,
        ExtensionType.DATA_MODEL_EXTENSION: 0.8,
        ExtensionType.EVENT_HANDLER: 0.75,
        ExtensionType.MIDDLEWARE: 0.7,
        ExtensionType.CLI_COMMAND: 0.7,
        ExtensionType.DATA_STRUCTURE: 0.65,
        ExtensionType.BUSINESS_RULE: 0.5,
        ExtensionType.INTEGRATION: 0.5,
        ExtensionType.UTILITY_FUNCTION: 0.4,
        ExtensionType.CONFIGURATION: 0.3,
        ExtensionType.TEST_ENTRY: 0.1,
    }
    return bonuses.get(ext_type, 0.3)


def compute_extension_score(
    ep: ExtensionPoint,
    max_coupling: int = 1,
    max_dependents: int = 1,
) -> float:
    """Compute composite extension point score.

    Multi-signal scoring:
      - pattern_bonus (0.25): how valuable is this type of extension
      - loc_signal    (0.20): right-sized functions make better tasks
      - complexity    (0.15): moderate complexity = interesting task
      - dependents    (0.15): more callers = more impactful change point
      - isolation     (0.10): loosely coupled = easier to extend
      - testability   (0.10): tested code = safer to modify
      - docstring     (0.05): documented = more discoverable
    """
    pattern = _pattern_bonus(ep.extension_type)
    loc = _loc_signal(ep.loc)
    complexity = _complexity_signal(ep.cyclomatic_complexity)

    dependents = _normalize(ep.num_dependents, 0, max(max_dependents, 1))

    total_coupling = ep.afferent_coupling + ep.efferent_coupling
    isolation = 1.0 - _normalize(total_coupling, 0, max(max_coupling * 2, 1))

    testability = 1.0 if ep.has_tests else 0.3
    docstring = 1.0 if ep.has_docstring else 0.2

    return (
        0.25 * pattern
        + 0.20 * loc
        + 0.15 * complexity
        + 0.15 * dependents
        + 0.10 * isolation
        + 0.10 * testability
        + 0.05 * docstring
    )


# ── Detection ────────────────────────────────────────────────────

def _is_extensible(node: ASTNode, codebase_type: str) -> bool:
    """Check if a node is a valid extension point candidate."""
    name = node.name or ""
    name_lower = name.lower()

    if node.kind == "route_handler":
        return True

    if name.startswith("_") and not name.startswith("__"):
        if codebase_type != "systems":
            return False

    if name_lower == "main" and node.kind == "function":
        if codebase_type == "systems":
            return False
        return True

    if any(ti in name_lower for ti in {"test_", "_test", "spec_"}):
        return False

    if node.kind == "class":
        return True
    if node.kind in ("function", "method", "route_handler"):
        return True
    return False


_NON_LIBRARY_DIRS = {
    "tests", "test", "testing", "spec", "specs", "__tests__", "examples", "example",
    "docs", "doc", "benchmarks", "benchmark", "bench", "scripts", "tools", "samples",
}


def _is_library_path(path: str) -> bool:
    """True for library source; False for tests, examples, docs and similar."""
    parts = path.replace("\\", "/").lower().split("/")
    if any(p in _NON_LIBRARY_DIRS for p in parts[:-1]):
        return False
    name = parts[-1]
    stem = name.rsplit(".", 1)[0]
    return not (
        stem.startswith("test_") or stem.endswith(("_test", ".test", ".spec", "_spec"))
        or stem in ("conftest", "setup", "noxfile")
    )


def _check_test_exists(
    module_path: str,
    test_files: set[str],
) -> bool:
    """Check if a module has corresponding test files."""
    base = module_path.replace("\\", "/")
    name = base.rsplit("/", 1)[-1].rsplit(".", 1)[0]

    test_patterns = [
        f"test_{name}",
        f"{name}_test",
        f"{name}.test",
        f"{name}.spec",
    ]

    for tf in test_files:
        tf_lower = tf.lower()
        for pattern in test_patterns:
            if pattern in tf_lower:
                return True

    return False


def _build_module_cohesion(modules: list[Module], dep_graph: nx.DiGraph) -> dict[str, float]:
    """Compute cohesion for each module: internal_edges / total_edges."""
    cohesion = {}
    module_set = {m.file_path.replace("\\", "/") for m in modules}

    for path in module_set:
        if path not in dep_graph:
            cohesion[path] = 0.5
            continue

        neighbors = set(dep_graph.successors(path)) | set(dep_graph.predecessors(path))
        total = len(neighbors)
        if total == 0:
            cohesion[path] = 1.0
            continue

        pkg = path.rsplit("/", 1)[0] if "/" in path else ""
        internal = sum(1 for n in neighbors if n.startswith(pkg + "/") if n in module_set)
        cohesion[path] = internal / total

    return cohesion


def detect_extension_points(
    modules: list[Module],
    dep_graph: nx.DiGraph,
    call_graph: nx.DiGraph,
    complexity_map: dict[str, ComplexityScore],
    test_infra: TestInfraInfo,
) -> list[ExtensionPoint]:
    """Detect and score extension points across the codebase."""
    codebase_type = _detect_codebase_type(modules)
    test_files = set(test_infra.test_files)

    betweenness = {}
    if dep_graph.number_of_nodes() > 0:
        betweenness = nx.betweenness_centrality(dep_graph)

    cohesion = _build_module_cohesion(modules, dep_graph)

    max_coupling = 1
    for node in dep_graph.nodes:
        c = dep_graph.in_degree(node) + dep_graph.out_degree(node)
        max_coupling = max(max_coupling, c)

    max_dependents = 1
    for node in call_graph.nodes:
        d = call_graph.in_degree(node)
        max_dependents = max(max_dependents, d)

    candidates: list[ExtensionPoint] = []
    # Features are added to library code, not to tests, examples or docs. Only fall
    # back to everything when a project has no library code outside those folders.
    library_only = any(_is_library_path(m.file_path) for m in modules)

    for mod in modules:
        mod_path = mod.file_path.replace("\\", "/")
        if library_only and not _is_library_path(mod_path):
            continue
        has_tests = _check_test_exists(mod_path, test_files)

        for node in mod.all_nodes:
            if not _is_extensible(node, codebase_type):
                continue

            ext_type = _classify_extension_type(node, codebase_type)

            cc = 1
            file_complexity = complexity_map.get(mod_path)
            if file_complexity:
                cc = max(1, file_complexity.cyclomatic // max(len(mod.functions), 1))

            node_loc = node.end_line - node.start_line + 1

            num_deps = 0
            if node.qualified_name in call_graph:
                num_deps = call_graph.in_degree(node.qualified_name)

            ep = ExtensionPoint(
                file_path=mod_path,
                node=node,
                extension_type=ext_type,
                afferent_coupling=dep_graph.in_degree(mod_path) if mod_path in dep_graph else 0,
                efferent_coupling=dep_graph.out_degree(mod_path) if mod_path in dep_graph else 0,
                betweenness=betweenness.get(mod_path, 0.0),
                cyclomatic_complexity=cc,
                loc=node_loc,
                has_tests=has_tests,
                has_docstring=node.docstring is not None,
                num_dependents=num_deps,
            )
            ep.score = compute_extension_score(ep, max_coupling, max_dependents)
            candidates.append(ep)

    candidates.sort(key=lambda ep: ep.score, reverse=True)
    return _diversify_by_type(candidates)


def _diversify_by_type(
    candidates: list[ExtensionPoint],
    min_per_type: int = 1,
) -> list[ExtensionPoint]:
    """Ensure at least min_per_type candidates of each detected type."""
    by_type: dict[ExtensionType, list[ExtensionPoint]] = defaultdict(list)
    for ep in candidates:
        by_type[ep.extension_type].append(ep)

    result: list[ExtensionPoint] = []
    seen: set[str] = set()

    for etype, eps in by_type.items():
        for ep in eps[:min_per_type]:
            key = f"{ep.file_path}:{ep.node.qualified_name}"
            if key not in seen:
                result.append(ep)
                seen.add(key)

    for ep in candidates:
        key = f"{ep.file_path}:{ep.node.qualified_name}"
        if key not in seen:
            result.append(ep)
            seen.add(key)

    result.sort(key=lambda ep: ep.score, reverse=True)
    return result
