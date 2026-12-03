"""Data models for the code analysis engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal

import networkx as nx


# ── AST Node Representation ──────────────────────────────────────


@dataclass
class ASTNode:
    name: str
    qualified_name: str
    kind: str  # "class", "function", "method", "route_handler", "model", "event_handler"
    file_path: str
    start_line: int
    end_line: int
    docstring: str | None = None
    decorators: list[str] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    return_type: str | None = None
    parent_class: str | None = None
    is_async: bool = False
    body_text: str = ""


@dataclass
class ImportInfo:
    module: str
    names: list[str]
    is_relative: bool = False
    alias: str | None = None


@dataclass
class Module:
    file_path: str
    language: str
    imports: list[ImportInfo] = field(default_factory=list)
    classes: list[ASTNode] = field(default_factory=list)
    functions: list[ASTNode] = field(default_factory=list)
    all_nodes: list[ASTNode] = field(default_factory=list)
    loc: int = 0
    sloc: int = 0  # source lines (non-blank, non-comment)


# ── Extension Points ─────────────────────────────────────────────


class ExtensionType(str, Enum):
    NEW_API_ENDPOINT = "new_api_endpoint"
    BUSINESS_RULE = "business_rule"
    DATA_MODEL_EXTENSION = "data_model_extension"
    INTEGRATION = "integration"
    MIDDLEWARE = "middleware"
    EVENT_HANDLER = "event_handler"
    UTILITY_FUNCTION = "utility_function"
    CONFIGURATION = "configuration"
    LIBRARY_API = "library_api"
    DATA_STRUCTURE = "data_structure"
    ALGORITHM = "algorithm"
    CLI_COMMAND = "cli_command"
    TEST_ENTRY = "test_entry"


@dataclass
class ExtensionPoint:
    file_path: str
    node: ASTNode
    extension_type: ExtensionType

    afferent_coupling: int = 0
    efferent_coupling: int = 0
    betweenness: float = 0.0

    cyclomatic_complexity: int = 1
    cognitive_complexity: int = 0
    loc: int = 0

    has_tests: bool = False
    has_docstring: bool = False
    num_dependents: int = 0

    score: float = 0.0


# ── Complexity ───────────────────────────────────────────────────


@dataclass
class ComplexityScore:
    cyclomatic: int = 1
    cognitive: int = 0
    loc: int = 0
    sloc: int = 0
    max_nesting: int = 0


# ── Convention Fingerprint ───────────────────────────────────────


@dataclass
class ConventionFingerprint:
    naming: Literal["snake_case", "camelCase", "PascalCase", "mixed"] = "snake_case"
    import_style: Literal["absolute", "relative", "mixed"] = "absolute"
    string_style: Literal["single_quotes", "double_quotes", "mixed"] = "double_quotes"
    docstring_style: Literal["google", "numpy", "sphinx", "none"] = "none"
    test_framework: str = "unknown"
    test_style: Literal["fixtures", "setup_teardown", "inline", "unknown"] = "unknown"
    indent: Literal["spaces_2", "spaces_4", "tabs", "mixed"] = "spaces_4"
    max_line_length: int = 88
    type_annotations: bool = False
    trailing_commas: bool = False
    error_handling: Literal["exceptions", "result_types", "error_codes", "mixed"] = "exceptions"


# ── Test Infrastructure ──────────────────────────────────────────


@dataclass
class TestInfraInfo:
    framework: str = "unknown"
    test_dir: str | None = None
    test_files: list[str] = field(default_factory=list)
    config_file: str | None = None
    has_conftest: bool = False
    fixture_count: int = 0
    test_count: int = 0


# ── Top-Level Codemap ────────────────────────────────────────────


@dataclass
class CodebaseMap:
    language_breakdown: dict[str, float] = field(default_factory=dict)
    modules: list[Module] = field(default_factory=list)
    dependency_graph: nx.DiGraph = field(default_factory=nx.DiGraph)
    call_graph: nx.DiGraph = field(default_factory=nx.DiGraph)
    extension_points: list[ExtensionPoint] = field(default_factory=list)
    conventions: ConventionFingerprint = field(default_factory=ConventionFingerprint)
    complexity_map: dict[str, ComplexityScore] = field(default_factory=dict)
    test_infra: TestInfraInfo = field(default_factory=TestInfraInfo)
    total_files: int = 0
    total_loc: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-safe dictionary."""
        return {
            "language_breakdown": self.language_breakdown,
            "total_files": self.total_files,
            "total_loc": self.total_loc,
            "module_count": len(self.modules),
            "dependency_edges": self.dependency_graph.number_of_edges(),
            "call_graph_edges": self.call_graph.number_of_edges(),
            "extension_point_count": len(self.extension_points),
            "extension_points": [
                {
                    "file": ep.file_path,
                    "name": ep.node.qualified_name or ep.node.name,
                    "kind": ep.node.kind,
                    "type": ep.extension_type.value,
                    "score": round(ep.score, 4),
                    "cyclomatic_complexity": ep.cyclomatic_complexity,
                    "has_tests": ep.has_tests,
                    "loc": ep.loc,
                }
                for ep in self.extension_points[:50]
            ],
            "conventions": {
                "naming": self.conventions.naming,
                "import_style": self.conventions.import_style,
                "string_style": self.conventions.string_style,
                "docstring_style": self.conventions.docstring_style,
                "test_framework": self.conventions.test_framework,
                "indent": self.conventions.indent,
                "type_annotations": self.conventions.type_annotations,
            },
            "test_infra": {
                "framework": self.test_infra.framework,
                "test_dir": self.test_infra.test_dir,
                "test_file_count": len(self.test_infra.test_files),
                "test_count": self.test_infra.test_count,
            },
            "complexity_summary": {
                "avg_cyclomatic": (
                    round(
                        sum(c.cyclomatic for c in self.complexity_map.values())
                        / max(len(self.complexity_map), 1),
                        2,
                    )
                ),
                "max_cyclomatic": (
                    max((c.cyclomatic for c in self.complexity_map.values()), default=0)
                ),
                "files_analyzed": len(self.complexity_map),
            },
        }
