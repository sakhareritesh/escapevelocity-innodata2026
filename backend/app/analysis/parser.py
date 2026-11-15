"""Multi-language AST parser using tree-sitter.

Parses Python, JavaScript, and TypeScript files into structured Module objects
with class/function extraction, import resolution, and decorator detection.
"""

from __future__ import annotations

import os
from pathlib import Path

import tree_sitter
import tree_sitter_python as tspython
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts

from app.analysis.models import ASTNode, ImportInfo, Module

# ── Language Registry ────────────────────────────────────────────

_LANGUAGES: dict[str, tree_sitter.Language] = {}
_PARSERS: dict[str, tree_sitter.Parser] = {}

_LANG_MODULES = {
    "python": tspython,
    "javascript": tsjs,
    "typescript": tsts,
}

_EXT_TO_LANG = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
}


def _get_parser(lang: str) -> tree_sitter.Parser:
    if lang not in _PARSERS:
        mod = _LANG_MODULES.get(lang)
        if not mod:
            raise ValueError(f"Unsupported language: {lang}")
        ts_lang = tree_sitter.Language(mod.language())
        _LANGUAGES[lang] = ts_lang
        _PARSERS[lang] = tree_sitter.Parser(ts_lang)
    return _PARSERS[lang]


# ── Skip Directories ─────────────────────────────────────────────

_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".next", ".tox", "vendor", ".mypy_cache",
    ".pytest_cache", "egg-info", ".eggs", "site-packages",
    ".cargo", "target", "coverage", ".coverage", "htmlcov",
}


# ── Node Text Helper ─────────────────────────────────────────────

def _node_text(node: tree_sitter.Node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


# ── Python Parsing ───────────────────────────────────────────────

def _parse_python_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []
    for node in root.children:
        if node.type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    imports.append(ImportInfo(module=_node_text(child, source), names=["*"]))
        elif node.type == "import_from_statement":
            module_name = ""
            names = []
            is_relative = False
            for child in node.children:
                if child.type == "relative_import":
                    is_relative = True
                    dot_child = child.child_by_field_name("module")
                    module_name = _node_text(dot_child, source) if dot_child else ""
                elif child.type == "dotted_name" and not module_name:
                    module_name = _node_text(child, source)
                elif child.type == "import_prefix":
                    is_relative = True
                elif child.type in ("dotted_name", "identifier") and module_name:
                    names.append(_node_text(child, source))
                elif child.type == "aliased_import":
                    name_node = child.child_by_field_name("name")
                    if name_node:
                        names.append(_node_text(name_node, source))
            if not names:
                names = ["*"]
            imports.append(ImportInfo(module=module_name, names=names, is_relative=is_relative))
    return imports


def _extract_python_decorators(node: tree_sitter.Node, source: bytes) -> list[str]:
    decorators = []
    if node.type == "decorated_definition":
        for child in node.children:
            if child.type == "decorator":
                decorators.append(_node_text(child, source).lstrip("@").strip())
    return decorators


def _extract_python_docstring(body_node: tree_sitter.Node | None, source: bytes) -> str | None:
    if body_node is None:
        return None
    for child in body_node.children:
        if child.type == "expression_statement":
            for sub in child.children:
                if sub.type == "string":
                    text = _node_text(sub, source)
                    return text.strip("'\"").strip()
        break
    return None


def _parse_python_params(params_node: tree_sitter.Node | None, source: bytes) -> list[str]:
    if params_node is None:
        return []
    result = []
    for child in params_node.children:
        if child.type in ("identifier", "typed_parameter", "default_parameter",
                          "typed_default_parameter", "list_splat_pattern",
                          "dictionary_splat_pattern"):
            name = child.child_by_field_name("name")
            if name:
                result.append(_node_text(name, source))
            elif child.type == "identifier":
                text = _node_text(child, source)
                if text != "self" and text != "cls":
                    result.append(text)
    return result


def _extract_python_functions(
    root: tree_sitter.Node,
    source: bytes,
    file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    for child in root.children:
        decorators = []
        target = child

        if child.type == "decorated_definition":
            decorators = _extract_python_decorators(child, source)
            for sub in child.children:
                if sub.type in ("function_definition", "class_definition"):
                    target = sub
                    break

        if target.type == "function_definition":
            name_node = target.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = target.child_by_field_name("parameters")
            body_node = target.child_by_field_name("body")

            return_node = target.child_by_field_name("return_type")
            return_type = _node_text(return_node, source) if return_node else None

            kind = "method" if parent_class else "function"
            if any("route" in d or "get" in d.lower() or "post" in d.lower()
                    or "put" in d.lower() or "delete" in d.lower() or "app." in d
                    for d in decorators):
                kind = "route_handler"

            qualified = f"{parent_class}.{name}" if parent_class else name

            nodes.append(ASTNode(
                name=name,
                qualified_name=qualified,
                kind=kind,
                file_path=file_path,
                start_line=target.start_point[0] + 1,
                end_line=target.end_point[0] + 1,
                docstring=_extract_python_docstring(body_node, source),
                decorators=decorators,
                parameters=_parse_python_params(params_node, source),
                return_type=return_type,
                parent_class=parent_class,
                is_async=any(
                    c.type == "async" or _node_text(c, source) == "async"
                    for c in (target.prev_sibling,) if c
                ) or target.parent and target.parent.type == "decorated_definition"
                and any(_node_text(c, source).startswith("async") for c in target.parent.children if c.type == "async"),
                body_text=_node_text(body_node, source) if body_node else "",
            ))

        elif target.type == "class_definition":
            name_node = target.child_by_field_name("name")
            class_name = _node_text(name_node, source) if name_node else "UnknownClass"
            body_node = target.child_by_field_name("body")

            nodes.append(ASTNode(
                name=class_name,
                qualified_name=class_name,
                kind="class",
                file_path=file_path,
                start_line=target.start_point[0] + 1,
                end_line=target.end_point[0] + 1,
                docstring=_extract_python_docstring(body_node, source),
                decorators=decorators,
            ))

            if body_node:
                methods = _extract_python_functions(body_node, source, file_path, class_name)
                nodes.extend(methods)

    return nodes


def _parse_python_module(source: bytes, file_path: str) -> Module:
    parser = _get_parser("python")
    tree = parser.parse(source)
    root = tree.root_node

    imports = _parse_python_imports(root, source)
    all_nodes = _extract_python_functions(root, source, file_path)

    classes = [n for n in all_nodes if n.kind == "class"]
    functions = [n for n in all_nodes if n.kind != "class"]

    lines = source.split(b"\n")
    sloc = sum(1 for line in lines if line.strip() and not line.strip().startswith(b"#"))

    return Module(
        file_path=file_path,
        language="python",
        imports=imports,
        classes=classes,
        functions=functions,
        all_nodes=all_nodes,
        loc=len(lines),
        sloc=sloc,
    )


# ── JavaScript/TypeScript Parsing ────────────────────────────────

def _parse_js_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []

    def walk(node: tree_sitter.Node) -> None:
        if node.type == "import_statement":
            source_node = node.child_by_field_name("source")
            module = _node_text(source_node, source).strip("'\"") if source_node else ""
            names = []
            for child in node.children:
                if child.type == "import_clause":
                    for sub in child.children:
                        if sub.type == "identifier":
                            names.append(_node_text(sub, source))
                        elif sub.type == "named_imports":
                            for spec in sub.children:
                                if spec.type == "import_specifier":
                                    name_node = spec.child_by_field_name("name")
                                    if name_node:
                                        names.append(_node_text(name_node, source))
            is_relative = module.startswith(".")
            imports.append(ImportInfo(module=module, names=names or ["*"], is_relative=is_relative))

        elif node.type == "call_expression":
            fn_node = node.child_by_field_name("function")
            if fn_node and _node_text(fn_node, source) == "require":
                args = node.child_by_field_name("arguments")
                if args:
                    for arg in args.children:
                        if arg.type == "string":
                            mod = _node_text(arg, source).strip("'\"")
                            imports.append(ImportInfo(module=mod, names=["*"], is_relative=mod.startswith(".")))
                            break

        for child in node.children:
            walk(child)

    walk(root)
    return imports


def _extract_js_functions(
    root: tree_sitter.Node,
    source: bytes,
    file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = parent_class) -> None:
        if node.type in ("function_declaration", "generator_function_declaration"):
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            params = []
            if params_node:
                for p in params_node.children:
                    if p.type in ("identifier", "required_parameter", "optional_parameter"):
                        pname = p.child_by_field_name("pattern") or p
                        if pname.type == "identifier":
                            params.append(_node_text(pname, source))

            nodes.append(ASTNode(
                name=name,
                qualified_name=f"{parent_cls}.{name}" if parent_cls else name,
                kind="function",
                file_path=file_path,
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
                parameters=params,
                parent_class=parent_cls,
                is_async=any(_node_text(c, source) == "async" for c in node.children),
            ))

        elif node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(name_node, source) if name_node else "UnknownClass"
            nodes.append(ASTNode(
                name=cls_name,
                qualified_name=cls_name,
                kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, cls_name)
            return

        elif node.type == "method_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            nodes.append(ASTNode(
                name=name,
                qualified_name=f"{parent_cls}.{name}" if parent_cls else name,
                kind="method",
                file_path=file_path,
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
                parent_class=parent_cls,
            ))

        elif node.type in ("arrow_function", "function"):
            if node.parent and node.parent.type == "variable_declarator":
                name_node = node.parent.child_by_field_name("name")
                if name_node:
                    name = _node_text(name_node, source)
                    nodes.append(ASTNode(
                        name=name,
                        qualified_name=name,
                        kind="function",
                        file_path=file_path,
                        start_line=node.start_point[0] + 1,
                        end_line=node.end_point[0] + 1,
                    ))

        elif node.type == "export_statement":
            for child in node.children:
                walk(child, parent_cls)
            return

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_js_module(source: bytes, file_path: str, lang: str) -> Module:
    parser = _get_parser(lang)
    tree = parser.parse(source)
    root = tree.root_node

    imports = _parse_js_imports(root, source)
    all_nodes = _extract_js_functions(root, source, file_path)

    classes = [n for n in all_nodes if n.kind == "class"]
    functions = [n for n in all_nodes if n.kind != "class"]

    lines = source.split(b"\n")
    sloc = sum(1 for line in lines if line.strip() and not line.strip().startswith(b"//"))

    return Module(
        file_path=file_path,
        language=lang,
        imports=imports,
        classes=classes,
        functions=functions,
        all_nodes=all_nodes,
        loc=len(lines),
        sloc=sloc,
    )


# ── Public API ───────────────────────────────────────────────────


def parse_file(file_path: str, source: bytes | None = None) -> Module | None:
    """Parse a single file into a Module. Returns None for unsupported languages."""
    ext = os.path.splitext(file_path)[1].lower()
    lang = _EXT_TO_LANG.get(ext)
    if not lang:
        return None

    if source is None:
        with open(file_path, "rb") as f:
            source = f.read()

    if lang == "python":
        return _parse_python_module(source, file_path)
    else:
        return _parse_js_module(source, file_path, lang)


def parse_repository(repo_dir: str) -> list[Module]:
    """Parse all supported files in a repository directory."""
    modules = []
    repo_path = Path(repo_dir)

    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]

        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in _EXT_TO_LANG:
                continue

            full_path = os.path.join(root, fname)
            rel_path = str(Path(full_path).relative_to(repo_path))

            try:
                with open(full_path, "rb") as f:
                    source = f.read()
                module = parse_file(rel_path, source)
                if module:
                    modules.append(module)
            except (OSError, UnicodeDecodeError):
                continue

    return modules
