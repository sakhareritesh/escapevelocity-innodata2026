"""Dependency graph and call graph construction using NetworkX.

Builds two directed graphs from parsed modules:
1. Dependency graph: module → module (import edges)
2. Call graph: function → function (call edges)
"""

from __future__ import annotations

import re

import networkx as nx

from escapevelocity.analysis.models import Module


def _resolve_import_target(
    module_path: str,
    import_module: str,
    is_relative: bool,
    module_paths: set[str],
) -> str | None:
    """Resolve an import to a module file path in the repository."""
    if is_relative:
        parts = module_path.replace("\\", "/").rsplit("/", 1)
        base_dir = parts[0] if len(parts) > 1 else ""
        dots = 0
        clean = import_module
        while clean.startswith("."):
            dots += 1
            clean = clean[1:]

        for _ in range(dots - 1):
            base_dir = base_dir.rsplit("/", 1)[0] if "/" in base_dir else ""

        candidate = f"{base_dir}/{clean.replace('.', '/')}" if clean else base_dir
    else:
        candidate = import_module.replace(".", "/")

    for ext in ("", ".py", ".js", ".ts", ".jsx", ".tsx", "/index.py", "/index.js",
                "/index.ts", "/__init__.py"):
        full = candidate + ext
        if full in module_paths:
            return full

    # Try with common source prefixes (src/, lib/)
    for prefix in ("src/", "lib/"):
        for ext in ("", ".py", ".js", ".ts", "/__init__.py"):
            full = prefix + candidate + ext
            if full in module_paths:
                return full

    return None


def build_dependency_graph(modules: list[Module]) -> nx.DiGraph:
    """Build a module-level dependency graph from import statements."""
    G = nx.DiGraph()
    module_paths = {m.file_path.replace("\\", "/") for m in modules}

    for mod in modules:
        path = mod.file_path.replace("\\", "/")
        G.add_node(path, language=mod.language, loc=mod.loc, sloc=mod.sloc)

    for mod in modules:
        src = mod.file_path.replace("\\", "/")
        for imp in mod.imports:
            target = _resolve_import_target(src, imp.module, imp.is_relative, module_paths)
            if target and target != src:
                G.add_edge(src, target, names=imp.names)

    return G


def build_call_graph(modules: list[Module]) -> nx.DiGraph:
    """Build a function-level call graph by scanning function bodies for references."""
    CG = nx.DiGraph()

    all_functions: dict[str, str] = {}
    short_to_qualified: dict[str, list[str]] = {}

    for mod in modules:
        for node in mod.all_nodes:
            if node.kind in ("function", "method", "route_handler"):
                CG.add_node(
                    node.qualified_name,
                    file=mod.file_path,
                    kind=node.kind,
                    loc=node.end_line - node.start_line + 1,
                )
                all_functions[node.qualified_name] = mod.file_path
                short_to_qualified.setdefault(node.name, []).append(node.qualified_name)

    identifier_pattern = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\b")

    for mod in modules:
        for node in mod.all_nodes:
            if node.kind not in ("function", "method", "route_handler"):
                continue
            if not node.body_text:
                continue

            caller = node.qualified_name
            identifiers = set(identifier_pattern.findall(node.body_text))

            for ident in identifiers:
                if ident == node.name:
                    continue
                candidates = short_to_qualified.get(ident, [])
                for callee in candidates:
                    if callee != caller:
                        CG.add_edge(caller, callee)

    return CG
