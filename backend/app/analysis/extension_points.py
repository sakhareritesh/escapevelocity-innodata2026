"""Extension point detection and scoring.

Identifies code locations where new features can be naturally inserted,
using graph-based metrics (coupling, cohesion, betweenness centrality)
and code quality signals (testability, complexity budget).
"""

from __future__ import annotations

import math
from collections import defaultdict

import networkx as nx

from app.analysis.models import (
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


def _classify_extension_type(node: ASTNode) -> ExtensionType:
    """Classify what type of extension this node supports."""
    if node.kind == "route_handler":
        return ExtensionType.NEW_API_ENDPOINT

    for dec in node.decorators:
        dec_lower = dec.lower()
        if any(r in dec_lower for r in _ROUTE_DECORATORS):
            return ExtensionType.NEW_API_ENDPOINT
        if "middleware" in dec_lower:
            return ExtensionType.MIDDLEWARE

    if node.kind == "class":
        if any(ind in (node.name or "") for ind in _MODEL_INDICATORS):
            return ExtensionType.DATA_MODEL_EXTENSION
        return ExtensionType.BUSINESS_RULE

    name_lower = (node.name or "").lower()
    if any(ind in name_lower for ind in _EVENT_INDICATORS):
        return ExtensionType.EVENT_HANDLER

    if "config" in name_lower or "setting" in name_lower or "register" in name_lower:
        return ExtensionType.CONFIGURATION

    if "util" in node.file_path.lower() or "helper" in node.file_path.lower():
        return ExtensionType.UTILITY_FUNCTION

    return ExtensionType.BUSINESS_RULE


# ── Scoring ──────────────────────────────────────────────────────

def _sigmoid(x: float, midpoint: float = 50, steepness: float = 0.1) -> float:
    return 1.0 / (1.0 + math.exp(-steepness * (midpoint - x)))


def _normalize(value: float, min_val: float, max_val: float) -> float:
    if max_val <= min_val:
        return 0.0
    return max(0.0, min(1.0, (value - min_val) / (max_val - min_val)))


def _pattern_bonus(ext_type: ExtensionType) -> float:
    bonuses = {
        ExtensionType.NEW_API_ENDPOINT: 0.30,
        ExtensionType.DATA_MODEL_EXTENSION: 0.20,
        ExtensionType.EVENT_HANDLER: 0.15,
        ExtensionType.MIDDLEWARE: 0.10,
        ExtensionType.BUSINESS_RULE: 0.05,
    }
    return bonuses.get(ext_type, 0.0)


def compute_extension_score(ep: ExtensionPoint, max_coupling: int = 1) -> float:
    """Compute composite extension point score.

    score = w1*isolation + w2*testability + w3*complexity_budget + w4*pattern_bonus

    Weights: w1=0.30, w2=0.25, w3=0.25, w4=0.20
    """
    total_coupling = ep.afferent_coupling + ep.efferent_coupling
    isolation = 1.0 - _normalize(total_coupling, 0, max(max_coupling * 2, 1))

    testability = 1.0 if ep.has_tests else 0.4

    complexity_budget = _sigmoid(ep.cyclomatic_complexity)

    bonus = _pattern_bonus(ep.extension_type)

    return 0.30 * isolation + 0.25 * testability + 0.25 * complexity_budget + 0.20 * bonus


# ── Detection ────────────────────────────────────────────────────

def _is_extensible(node: ASTNode) -> bool:
    """Check if a node is a valid extension point candidate."""
    if node.name.startswith("_") and node.kind != "route_handler":
        return False
    if node.kind == "class":
        return True
    if node.kind in ("function", "method", "route_handler"):
        return True
    return False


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
    test_files = set(test_infra.test_files)

    betweenness = {}
    if dep_graph.number_of_nodes() > 0:
        betweenness = nx.betweenness_centrality(dep_graph)

    cohesion = _build_module_cohesion(modules, dep_graph)

    max_coupling = 1
    for node in dep_graph.nodes:
        c = dep_graph.in_degree(node) + dep_graph.out_degree(node)
        max_coupling = max(max_coupling, c)

    candidates: list[ExtensionPoint] = []

    for mod in modules:
        mod_path = mod.file_path.replace("\\", "/")
        has_tests = _check_test_exists(mod_path, test_files)

        for node in mod.all_nodes:
            if not _is_extensible(node):
                continue

            ext_type = _classify_extension_type(node)

            cc = 1
            file_complexity = complexity_map.get(mod_path)
            if file_complexity:
                cc = max(1, file_complexity.cyclomatic // max(len(mod.functions), 1))

            ep = ExtensionPoint(
                file_path=mod_path,
                node=node,
                extension_type=ext_type,
                afferent_coupling=dep_graph.in_degree(mod_path) if mod_path in dep_graph else 0,
                efferent_coupling=dep_graph.out_degree(mod_path) if mod_path in dep_graph else 0,
                betweenness=betweenness.get(mod_path, 0.0),
                cyclomatic_complexity=cc,
                loc=node.end_line - node.start_line + 1,
                has_tests=has_tests,
                has_docstring=node.docstring is not None,
                num_dependents=call_graph.in_degree(node.qualified_name) if node.qualified_name in call_graph else 0,
            )
            ep.score = compute_extension_score(ep, max_coupling)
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
