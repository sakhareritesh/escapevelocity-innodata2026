"""Multi-language AST parser using tree-sitter.

Supports 12 languages: Python, JavaScript, TypeScript, TSX, PHP, Ruby,
Go, Java, Rust, C, C++, C#. Parses files into unified Module objects
with class/function extraction, import resolution, and decorator detection.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import tree_sitter

from escapevelocity.analysis.models import ASTNode, ImportInfo, Module

# ── Language Registry ────────────────────────────────────────────

_LANG_REGISTRY: dict[str, tuple[str, str]] = {
    "python":     ("tree_sitter_python",     "language"),
    "javascript": ("tree_sitter_javascript", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx":        ("tree_sitter_typescript", "language_tsx"),
    "php":        ("tree_sitter_php",        "language_php"),
    "ruby":       ("tree_sitter_ruby",       "language"),
    "go":         ("tree_sitter_go",         "language"),
    "java":       ("tree_sitter_java",       "language"),
    "rust":       ("tree_sitter_rust",       "language"),
    "c":          ("tree_sitter_c",          "language"),
    "cpp":        ("tree_sitter_cpp",        "language"),
    "csharp":     ("tree_sitter_c_sharp",    "language"),
}

_PARSERS: dict[str, tree_sitter.Parser] = {}

_EXT_TO_LANG = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".php": "php",
    ".rb": "ruby",
    ".go": "go",
    ".java": "java",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
}

_COMMENT_PREFIXES: dict[str, bytes] = {
    "python": b"#",
    "ruby": b"#",
    "php": b"//",
    "javascript": b"//",
    "typescript": b"//",
    "tsx": b"//",
    "go": b"//",
    "java": b"//",
    "rust": b"//",
    "c": b"//",
    "cpp": b"//",
    "csharp": b"//",
}


def _get_parser(lang: str) -> tree_sitter.Parser:
    if lang not in _PARSERS:
        entry = _LANG_REGISTRY.get(lang)
        if not entry:
            raise ValueError(f"Unsupported language: {lang}")
        mod = importlib.import_module(entry[0])
        lang_func = getattr(mod, entry[1])
        ts_lang = tree_sitter.Language(lang_func())
        _PARSERS[lang] = tree_sitter.Parser(ts_lang)
    return _PARSERS[lang]


# ── Skip Directories ─────────────────────────────────────────────

_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".next", ".tox", "vendor", ".mypy_cache",
    ".pytest_cache", "egg-info", ".eggs", "site-packages",
    ".cargo", "target", "coverage", ".coverage", "htmlcov",
    "bin", "obj", ".gradle", ".idea",
}


# ── Helpers ──────────────────────────────────────────────────────

def _node_text(node: tree_sitter.Node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _make_node(
    name: str, kind: str, file_path: str, node: tree_sitter.Node, source: bytes,
    parent_class: str | None = None, decorators: list[str] | None = None,
    parameters: list[str] | None = None, return_type: str | None = None,
    docstring: str | None = None, is_async: bool = False,
) -> ASTNode:
    qualified = f"{parent_class}.{name}" if parent_class else name
    body_node = node.child_by_field_name("body") or node.child_by_field_name("block")
    body_text = _node_text(body_node, source) if body_node else ""
    return ASTNode(
        name=name, qualified_name=qualified, kind=kind, file_path=file_path,
        start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
        docstring=docstring, decorators=decorators or [], parameters=parameters or [],
        return_type=return_type, parent_class=parent_class, is_async=is_async,
        body_text=body_text,
    )


def _count_sloc(source: bytes, lang: str) -> int:
    prefix = _COMMENT_PREFIXES.get(lang, b"//")
    return sum(1 for line in source.split(b"\n") if line.strip() and not line.strip().startswith(prefix))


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
                if text not in ("self", "cls"):
                    result.append(text)
    return result


def _extract_python_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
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

            nodes.append(_make_node(
                name, kind, file_path, target, source,
                parent_class=parent_class, decorators=decorators,
                parameters=_parse_python_params(params_node, source),
                return_type=return_type,
                docstring=_extract_python_docstring(body_node, source),
            ))

        elif target.type == "class_definition":
            name_node = target.child_by_field_name("name")
            class_name = _node_text(name_node, source) if name_node else "UnknownClass"
            body_node = target.child_by_field_name("body")
            nodes.append(ASTNode(
                name=class_name, qualified_name=class_name, kind="class",
                file_path=file_path,
                start_line=target.start_point[0] + 1, end_line=target.end_point[0] + 1,
                docstring=_extract_python_docstring(body_node, source),
                decorators=decorators,
            ))
            if body_node:
                nodes.extend(_extract_python_functions(body_node, source, file_path, class_name))

    return nodes


def _parse_python_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("python").parse(source)
    imports = _parse_python_imports(tree.root_node, source)
    all_nodes = _extract_python_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="python", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "python"),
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
            imports.append(ImportInfo(
                module=module, names=names or ["*"], is_relative=module.startswith(".")))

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
    root: tree_sitter.Node, source: bytes, file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = parent_class) -> None:
        if node.type in ("function_declaration", "generator_function_declaration"):
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            nodes.append(_make_node(name, "function", file_path, node, source, parent_class=parent_cls))

        elif node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(name_node, source) if name_node else "UnknownClass"
            nodes.append(ASTNode(
                name=cls_name, qualified_name=cls_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, cls_name)
            return

        elif node.type == "method_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            nodes.append(_make_node(name, "method", file_path, node, source, parent_class=parent_cls))

        elif node.type in ("arrow_function", "function"):
            if node.parent and node.parent.type == "variable_declarator":
                name_node = node.parent.child_by_field_name("name")
                if name_node:
                    name = _node_text(name_node, source)
                    nodes.append(_make_node(name, "function", file_path, node, source))

        elif node.type == "export_statement":
            for child in node.children:
                walk(child, parent_cls)
            return

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_js_module(source: bytes, file_path: str, lang: str) -> Module:
    tree = _get_parser(lang).parse(source)
    imports = _parse_js_imports(tree.root_node, source)
    all_nodes = _extract_js_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language=lang, imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, lang),
    )


# ── PHP Parsing ──────────────────────────────────────────────────

def _parse_php_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []

    def walk(node: tree_sitter.Node) -> None:
        if node.type == "namespace_use_declaration":
            for child in node.children:
                if child.type == "namespace_use_clause":
                    qn = child.child_by_field_name("name") or child
                    for sub in qn.children:
                        if sub.type == "qualified_name":
                            qn = sub
                            break
                    mod = _node_text(qn, source).replace("\\", "/")
                    name_parts = mod.rsplit("/", 1)
                    imports.append(ImportInfo(
                        module=mod, names=[name_parts[-1]] if len(name_parts) > 1 else ["*"]))
        elif node.type in ("include_expression", "require_expression",
                            "include_once_expression", "require_once_expression"):
            for child in node.children:
                if child.type in ("string", "encapsed_string"):
                    mod = _node_text(child, source).strip("'\"")
                    imports.append(ImportInfo(module=mod, names=["*"], is_relative=True))
        for child in node.children:
            walk(child)

    walk(root)
    return imports


def _extract_php_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = parent_class) -> None:
        if node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(name_node, source) if name_node else "UnknownClass"
            nodes.append(ASTNode(
                name=cls_name, qualified_name=cls_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, cls_name)
            return

        elif node.type == "function_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            params = _extract_params_generic(params_node, source)
            ret = node.child_by_field_name("return_type")
            nodes.append(_make_node(
                name, "function", file_path, node, source,
                parameters=params,
                return_type=_node_text(ret, source).lstrip(": ") if ret else None,
            ))

        elif node.type == "method_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            params = _extract_params_generic(params_node, source)
            ret = node.child_by_field_name("return_type")
            visibility = ""
            for child in node.children:
                if child.type == "visibility_modifier":
                    visibility = _node_text(child, source)
            nodes.append(_make_node(
                name, "method" if parent_cls else "function", file_path, node, source,
                parent_class=parent_cls, parameters=params,
                return_type=_node_text(ret, source).lstrip(": ") if ret else None,
            ))

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_php_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("php").parse(source)
    imports = _parse_php_imports(tree.root_node, source)
    all_nodes = _extract_php_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="php", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "php"),
    )


# ── Ruby Parsing ─────────────────────────────────────────────────

def _parse_ruby_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []

    def walk(node: tree_sitter.Node) -> None:
        if node.type == "call" and node.children:
            fn_name = _node_text(node.children[0], source)
            if fn_name in ("require", "require_relative"):
                for child in node.children:
                    if child.type == "argument_list":
                        for arg in child.children:
                            if arg.type == "string":
                                mod = _node_text(arg, source).strip("'\"")
                                imports.append(ImportInfo(
                                    module=mod, names=["*"],
                                    is_relative=(fn_name == "require_relative"),
                                ))
        for child in node.children:
            walk(child)

    walk(root)
    return imports


def _extract_ruby_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = parent_class) -> None:
        if node.type == "class":
            name_node = None
            for child in node.children:
                if child.type == "constant":
                    name_node = child
                    break
            cls_name = _node_text(name_node, source) if name_node else "UnknownClass"
            nodes.append(ASTNode(
                name=cls_name, qualified_name=cls_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            for child in node.children:
                if child.type == "body_statement":
                    for sub in child.children:
                        walk(sub, cls_name)
            return

        elif node.type == "module":
            mod_name = None
            for child in node.children:
                if child.type == "constant":
                    mod_name = child
                    break
            name = _node_text(mod_name, source) if mod_name else "UnknownModule"
            nodes.append(ASTNode(
                name=name, qualified_name=name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            for child in node.children:
                if child.type == "body_statement":
                    for sub in child.children:
                        walk(sub, name)
            return

        elif node.type == "method":
            name_node = None
            for child in node.children:
                if child.type == "identifier":
                    name_node = child
                    break
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            params = _extract_params_generic(params_node, source) if params_node else []
            nodes.append(_make_node(
                name, "method" if parent_cls else "function",
                file_path, node, source, parent_class=parent_cls, parameters=params,
            ))

        elif node.type == "singleton_method":
            name_node = None
            for child in node.children:
                if child.type == "identifier":
                    name_node = child
                    break
            name = _node_text(name_node, source) if name_node else "anonymous"
            nodes.append(_make_node(
                name, "function", file_path, node, source, parent_class=parent_cls,
            ))

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_ruby_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("ruby").parse(source)
    imports = _parse_ruby_imports(tree.root_node, source)
    all_nodes = _extract_ruby_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="ruby", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "ruby"),
    )


# ── Go Parsing ───────────────────────────────────────────────────

def _parse_go_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []
    for child in root.children:
        if child.type == "import_declaration":
            for sub in child.children:
                if sub.type == "import_spec":
                    path_node = None
                    for s in sub.children:
                        if s.type == "interpreted_string_literal":
                            path_node = s
                    if path_node:
                        mod = _node_text(path_node, source).strip('"')
                        imports.append(ImportInfo(module=mod, names=["*"]))
                elif sub.type == "import_spec_list":
                    for spec in sub.children:
                        if spec.type == "import_spec":
                            for s in spec.children:
                                if s.type == "interpreted_string_literal":
                                    mod = _node_text(s, source).strip('"')
                                    imports.append(ImportInfo(module=mod, names=["*"]))
    return imports


def _extract_go_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
) -> list[ASTNode]:
    nodes = []
    for child in root.children:
        if child.type == "function_declaration":
            name_node = child.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = child.child_by_field_name("parameters")
            ret = child.child_by_field_name("result")
            nodes.append(_make_node(
                name, "function", file_path, child, source,
                parameters=_extract_params_generic(params_node, source),
                return_type=_node_text(ret, source) if ret else None,
            ))

        elif child.type == "method_declaration":
            name_node = child.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            receiver = child.child_by_field_name("receiver")
            receiver_type = None
            if receiver:
                for sub in receiver.children:
                    if sub.type == "parameter_declaration":
                        for s in sub.children:
                            if s.type in ("type_identifier", "pointer_type"):
                                receiver_type = _node_text(s, source).lstrip("*")
            params_node = child.child_by_field_name("parameters")
            ret = child.child_by_field_name("result")
            nodes.append(_make_node(
                name, "method", file_path, child, source,
                parent_class=receiver_type,
                parameters=_extract_params_generic(params_node, source),
                return_type=_node_text(ret, source) if ret else None,
            ))

        elif child.type == "type_declaration":
            for spec in child.children:
                if spec.type == "type_spec":
                    name_node = spec.child_by_field_name("name")
                    type_val = spec.child_by_field_name("type")
                    if name_node and type_val and type_val.type in ("struct_type", "interface_type"):
                        cls_name = _node_text(name_node, source)
                        nodes.append(ASTNode(
                            name=cls_name, qualified_name=cls_name, kind="class",
                            file_path=file_path,
                            start_line=child.start_point[0] + 1,
                            end_line=child.end_point[0] + 1,
                        ))
    return nodes


def _parse_go_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("go").parse(source)
    imports = _parse_go_imports(tree.root_node, source)
    all_nodes = _extract_go_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="go", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "go"),
    )


# ── Java Parsing ─────────────────────────────────────────────────

def _parse_java_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []
    for child in root.children:
        if child.type == "import_declaration":
            for sub in child.children:
                if sub.type == "scoped_identifier":
                    mod = _node_text(sub, source)
                    parts = mod.rsplit(".", 1)
                    imports.append(ImportInfo(module=mod, names=[parts[-1]] if len(parts) > 1 else ["*"]))
    return imports


def _extract_java_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = parent_class) -> None:
        if node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(name_node, source) if name_node else "UnknownClass"
            nodes.append(ASTNode(
                name=cls_name, qualified_name=cls_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, cls_name)
            return

        elif node.type == "interface_declaration":
            name_node = node.child_by_field_name("name")
            iface_name = _node_text(name_node, source) if name_node else "UnknownInterface"
            nodes.append(ASTNode(
                name=iface_name, qualified_name=iface_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, iface_name)
            return

        elif node.type == "method_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            ret_type = node.child_by_field_name("type")
            decorators = []
            for child in node.children:
                if child.type == "modifiers":
                    for ann in child.children:
                        if ann.type == "marker_annotation":
                            decorators.append(_node_text(ann, source).lstrip("@"))
            nodes.append(_make_node(
                name, "method" if parent_cls else "function",
                file_path, node, source, parent_class=parent_cls,
                parameters=_extract_params_generic(params_node, source),
                return_type=_node_text(ret_type, source) if ret_type else None,
                decorators=decorators,
            ))

        elif node.type == "constructor_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "constructor"
            nodes.append(_make_node(
                name, "method", file_path, node, source, parent_class=parent_cls,
            ))

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_java_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("java").parse(source)
    imports = _parse_java_imports(tree.root_node, source)
    all_nodes = _extract_java_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="java", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "java"),
    )


# ── Rust Parsing ─────────────────────────────────────────────────

def _parse_rust_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []
    for child in root.children:
        if child.type == "use_declaration":
            for sub in child.children:
                if sub.type in ("scoped_identifier", "use_wildcard", "scoped_use_list", "identifier"):
                    mod = _node_text(sub, source).replace("::", "/")
                    imports.append(ImportInfo(module=mod, names=["*"]))
        elif child.type == "mod_item":
            name_node = None
            for sub in child.children:
                if sub.type == "identifier":
                    name_node = sub
                    break
            if name_node:
                imports.append(ImportInfo(module=_node_text(name_node, source), names=["*"], is_relative=True))
    return imports


def _extract_rust_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = None) -> None:
        if node.type == "function_item":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            ret = node.child_by_field_name("return_type")
            is_pub = any(c.type == "visibility_modifier" for c in node.children)
            nodes.append(_make_node(
                name, "method" if parent_cls else "function",
                file_path, node, source, parent_class=parent_cls,
                parameters=_extract_params_generic(params_node, source),
                return_type=_node_text(ret, source) if ret else None,
            ))

        elif node.type == "struct_item":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source)
                nodes.append(ASTNode(
                    name=cls_name, qualified_name=cls_name, kind="class",
                    file_path=file_path,
                    start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                ))

        elif node.type == "enum_item":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source)
                nodes.append(ASTNode(
                    name=cls_name, qualified_name=cls_name, kind="class",
                    file_path=file_path,
                    start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                ))

        elif node.type == "impl_item":
            type_node = node.child_by_field_name("type")
            impl_name = _node_text(type_node, source) if type_node else None
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, impl_name)
            return

        elif node.type == "trait_item":
            name_node = node.child_by_field_name("name")
            if name_node:
                trait_name = _node_text(name_node, source)
                nodes.append(ASTNode(
                    name=trait_name, qualified_name=trait_name, kind="class",
                    file_path=file_path,
                    start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                ))
                body = node.child_by_field_name("body")
                if body:
                    for child in body.children:
                        walk(child, trait_name)
                return

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_rust_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("rust").parse(source)
    imports = _parse_rust_imports(tree.root_node, source)
    all_nodes = _extract_rust_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="rust", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "rust"),
    )


# ── C/C++ Parsing ────────────────────────────────────────────────

def _parse_c_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []
    for child in root.children:
        if child.type == "preproc_include":
            for sub in child.children:
                if sub.type in ("string_literal", "system_lib_string"):
                    mod = _node_text(sub, source).strip('<>"')
                    imports.append(ImportInfo(module=mod, names=["*"]))
    return imports


def _extract_c_functions(
    root: tree_sitter.Node, source: bytes, file_path: str, lang: str,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = None) -> None:
        if node.type == "function_definition":
            declarator = node.child_by_field_name("declarator")
            name = "anonymous"
            if declarator:
                fn_decl = declarator
                if fn_decl.type == "function_declarator":
                    name_node = fn_decl.child_by_field_name("declarator")
                    if name_node:
                        name = _node_text(name_node, source)
                elif fn_decl.type == "pointer_declarator":
                    for sub in fn_decl.children:
                        if sub.type == "function_declarator":
                            name_node = sub.child_by_field_name("declarator")
                            if name_node:
                                name = _node_text(name_node, source)
            ret = node.child_by_field_name("type")
            nodes.append(_make_node(
                name, "method" if parent_cls else "function",
                file_path, node, source, parent_class=parent_cls,
                return_type=_node_text(ret, source) if ret else None,
            ))

        elif node.type == "struct_specifier" and lang == "c":
            name_node = node.child_by_field_name("name")
            if name_node:
                nodes.append(ASTNode(
                    name=_node_text(name_node, source),
                    qualified_name=_node_text(name_node, source), kind="class",
                    file_path=file_path,
                    start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                ))

        elif node.type == "class_specifier" and lang == "cpp":
            name_node = node.child_by_field_name("name")
            if name_node:
                cls_name = _node_text(name_node, source)
                nodes.append(ASTNode(
                    name=cls_name, qualified_name=cls_name, kind="class",
                    file_path=file_path,
                    start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                ))
                body = node.child_by_field_name("body")
                if body:
                    for child in body.children:
                        walk(child, cls_name)
                return

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_c_module(source: bytes, file_path: str, lang: str) -> Module:
    tree = _get_parser(lang).parse(source)
    imports = _parse_c_imports(tree.root_node, source)
    all_nodes = _extract_c_functions(tree.root_node, source, file_path, lang)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language=lang, imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, lang),
    )


# ── C# Parsing ───────────────────────────────────────────────────

def _parse_csharp_imports(root: tree_sitter.Node, source: bytes) -> list[ImportInfo]:
    imports = []
    for child in root.children:
        if child.type == "using_directive":
            for sub in child.children:
                if sub.type in ("identifier", "qualified_name"):
                    mod = _node_text(sub, source)
                    imports.append(ImportInfo(module=mod, names=["*"]))
    return imports


def _extract_csharp_functions(
    root: tree_sitter.Node, source: bytes, file_path: str,
    parent_class: str | None = None,
) -> list[ASTNode]:
    nodes = []

    def walk(node: tree_sitter.Node, parent_cls: str | None = parent_class) -> None:
        if node.type == "class_declaration":
            name_node = node.child_by_field_name("name")
            cls_name = _node_text(name_node, source) if name_node else "UnknownClass"
            nodes.append(ASTNode(
                name=cls_name, qualified_name=cls_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, cls_name)
            return

        elif node.type == "interface_declaration":
            name_node = node.child_by_field_name("name")
            iface_name = _node_text(name_node, source) if name_node else "UnknownInterface"
            nodes.append(ASTNode(
                name=iface_name, qualified_name=iface_name, kind="class",
                file_path=file_path,
                start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
            ))
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, iface_name)
            return

        elif node.type == "method_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "anonymous"
            params_node = node.child_by_field_name("parameters")
            ret = node.child_by_field_name("type")
            nodes.append(_make_node(
                name, "method" if parent_cls else "function",
                file_path, node, source, parent_class=parent_cls,
                parameters=_extract_params_generic(params_node, source),
                return_type=_node_text(ret, source) if ret else None,
            ))

        elif node.type == "constructor_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source) if name_node else "constructor"
            nodes.append(_make_node(
                name, "method", file_path, node, source, parent_class=parent_cls,
            ))

        elif node.type == "namespace_declaration":
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    walk(child, parent_cls)
            return

        for child in node.children:
            walk(child, parent_cls)

    walk(root)
    return nodes


def _parse_csharp_module(source: bytes, file_path: str) -> Module:
    tree = _get_parser("csharp").parse(source)
    imports = _parse_csharp_imports(tree.root_node, source)
    all_nodes = _extract_csharp_functions(tree.root_node, source, file_path)
    lines = source.split(b"\n")
    return Module(
        file_path=file_path, language="csharp", imports=imports,
        classes=[n for n in all_nodes if n.kind == "class"],
        functions=[n for n in all_nodes if n.kind != "class"],
        all_nodes=all_nodes, loc=len(lines), sloc=_count_sloc(source, "csharp"),
    )


# ── Generic Parameter Extraction ─────────────────────────────────

def _extract_params_generic(params_node: tree_sitter.Node | None, source: bytes) -> list[str]:
    """Extract parameter names from a generic parameter list node."""
    if params_node is None:
        return []
    result = []
    for child in params_node.children:
        if child.type == "identifier":
            result.append(_node_text(child, source))
        elif child.type in ("formal_parameter", "parameter_declaration",
                            "simple_parameter", "required_parameter",
                            "optional_parameter", "parameter"):
            name = child.child_by_field_name("name") or child.child_by_field_name("pattern")
            if name:
                result.append(_node_text(name, source))
            else:
                for sub in child.children:
                    if sub.type == "identifier":
                        result.append(_node_text(sub, source))
                        break
                    elif sub.type == "variable_name":
                        result.append(_node_text(sub, source).lstrip("$"))
                        break
    return result


# ── Public API ───────────────────────────────────────────────────

_LANG_PARSERS = {
    "python": lambda src, fp: _parse_python_module(src, fp),
    "javascript": lambda src, fp: _parse_js_module(src, fp, "javascript"),
    "typescript": lambda src, fp: _parse_js_module(src, fp, "typescript"),
    "tsx": lambda src, fp: _parse_js_module(src, fp, "tsx"),
    "php": lambda src, fp: _parse_php_module(src, fp),
    "ruby": lambda src, fp: _parse_ruby_module(src, fp),
    "go": lambda src, fp: _parse_go_module(src, fp),
    "java": lambda src, fp: _parse_java_module(src, fp),
    "rust": lambda src, fp: _parse_rust_module(src, fp),
    "c": lambda src, fp: _parse_c_module(src, fp, "c"),
    "cpp": lambda src, fp: _parse_c_module(src, fp, "cpp"),
    "csharp": lambda src, fp: _parse_csharp_module(src, fp),
}


def parse_file(file_path: str, source: bytes | None = None) -> Module | None:
    """Parse a single file into a Module. Returns None for unsupported languages."""
    ext = os.path.splitext(file_path)[1].lower()
    lang = _EXT_TO_LANG.get(ext)
    if not lang or lang not in _LANG_PARSERS:
        return None

    if source is None:
        with open(file_path, "rb") as f:
            source = f.read()

    return _LANG_PARSERS[lang](source, file_path)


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
