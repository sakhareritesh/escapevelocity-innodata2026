"""Pydantic schemas for code analysis endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class AnalysisRequest(BaseModel):
    snapshot_id: str
    force: bool = False


class ExtensionPointResponse(BaseModel):
    file: str
    name: str
    kind: str
    type: str
    score: float
    cyclomatic_complexity: int
    has_tests: bool
    loc: int


class ConventionsResponse(BaseModel):
    naming: str
    import_style: str
    string_style: str
    docstring_style: str
    test_framework: str
    indent: str
    type_annotations: bool


class TestInfraResponse(BaseModel):
    framework: str
    test_dir: str | None
    test_file_count: int
    test_count: int


class ComplexitySummaryResponse(BaseModel):
    avg_cyclomatic: float
    max_cyclomatic: int
    files_analyzed: int


class CliPushRequest(BaseModel):
    project_name: str
    project_path: str
    api_token: str
    result: dict


class CliPushResponse(BaseModel):
    project_id: str
    analysis_id: str
    view_url: str


class AnalysisResponse(BaseModel):
    id: str
    snapshot_id: str
    status: str
    language_breakdown: dict[str, float]
    total_files: int
    total_loc: int
    module_count: int
    dependency_edges: int
    call_graph_edges: int
    extension_point_count: int
    extension_points: list[ExtensionPointResponse]
    conventions: ConventionsResponse
    test_infra: TestInfraResponse
    complexity_summary: ComplexitySummaryResponse
    analysis_time_seconds: float
