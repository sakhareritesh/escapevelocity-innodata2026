"""REST endpoints for code analysis (Cartographer — Stage 1)."""

from __future__ import annotations

import shutil
import tempfile
import uuid

from fastapi import APIRouter, HTTPException

from app.db import get_db
from app.schemas.analysis import AnalysisRequest, AnalysisResponse
from app.services.repo_service import download_snapshot

router = APIRouter()


@router.post("/analyses", response_model=AnalysisResponse, status_code=201)
def run_analysis(body: AnalysisRequest):
    """Run Cartographer analysis on a snapshot.

    Downloads the snapshot archive, extracts it, runs full AST analysis,
    and stores the results in the database.
    """
    db = get_db()

    snapshot = (
        db.table("repo_snapshots")
        .select("*")
        .eq("id", body.snapshot_id)
        .single()
        .execute()
    )
    if not snapshot.data:
        raise HTTPException(status_code=404, detail=f"Snapshot {body.snapshot_id} not found")

    existing = (
        db.table("code_analyses")
        .select("*")
        .eq("snapshot_id", body.snapshot_id)
        .eq("status", "completed")
        .execute()
    )
    if existing.data and not body.force:
        row = existing.data[0]
        result = _row_to_summary(row)
        return _build_response(row["id"], body.snapshot_id, result)

    if existing.data and body.force:
        for old in existing.data:
            db.table("code_analyses").delete().eq("id", old["id"]).execute()

    tmp_dir = tempfile.mkdtemp(prefix="ev_analysis_")
    try:
        repo_dir = download_snapshot(body.snapshot_id, tmp_dir)

        from app.analysis.cartographer import analyze_repository
        codemap = analyze_repository(repo_dir)
        summary = codemap.to_dict()

        analysis_id = str(uuid.uuid4())
        row = _summary_to_row(analysis_id, body.snapshot_id, summary)
        db.table("code_analyses").insert(row).execute()

        return _build_response(analysis_id, body.snapshot_id, summary)

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        analysis_id = str(uuid.uuid4())
        db.table("code_analyses").insert({
            "id": analysis_id,
            "snapshot_id": body.snapshot_id,
            "status": "failed",
            "error": str(exc),
        }).execute()
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@router.get("/analyses/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(analysis_id: str):
    """Get a completed analysis by ID."""
    db = get_db()
    row = (
        db.table("code_analyses")
        .select("*")
        .eq("id", analysis_id)
        .single()
        .execute()
    )
    if not row.data:
        raise HTTPException(status_code=404, detail=f"Analysis {analysis_id} not found")

    data = row.data
    if data["status"] != "completed":
        raise HTTPException(status_code=400, detail=f"Analysis status: {data['status']}")

    return _build_response(data["id"], data["snapshot_id"], _row_to_summary(data))


def _summary_to_row(analysis_id: str, snapshot_id: str, summary: dict) -> dict:
    """Map cartographer summary to code_analyses table columns."""
    complexity = summary.get("complexity_summary", {})
    return {
        "id": analysis_id,
        "snapshot_id": snapshot_id,
        "status": "completed",
        "language_breakdown": summary.get("language_breakdown", {}),
        "dependency_graph": {
            "edges": summary.get("dependency_edges", 0),
            "modules": summary.get("module_count", 0),
        },
        "call_graph": {
            "edges": summary.get("call_graph_edges", 0),
        },
        "extension_points": summary.get("extension_points", []),
        "conventions": summary.get("conventions", {}),
        "complexity_map": complexity,
        "test_infrastructure": summary.get("test_infra", {}),
        "duration_ms": int(summary.get("analysis_time_seconds", 0) * 1000),
    }


def _row_to_summary(row: dict) -> dict:
    """Reconstruct a cartographer-style summary from DB row columns."""
    dep_graph = row.get("dependency_graph") or {}
    call_graph = row.get("call_graph") or {}
    complexity = row.get("complexity_map") or {}
    ext_points = row.get("extension_points") or []
    return {
        "language_breakdown": row.get("language_breakdown") or {},
        "total_files": complexity.get("files_analyzed", 0),
        "total_loc": 0,
        "module_count": dep_graph.get("modules", 0),
        "dependency_edges": dep_graph.get("edges", 0),
        "call_graph_edges": call_graph.get("edges", 0),
        "extension_point_count": len(ext_points),
        "extension_points": ext_points,
        "conventions": row.get("conventions") or {},
        "test_infra": row.get("test_infrastructure") or {},
        "complexity_summary": complexity,
        "analysis_time_seconds": (row.get("duration_ms") or 0) / 1000,
    }


def _build_response(analysis_id: str, snapshot_id: str, result: dict) -> dict:
    """Build a standardized response from stored analysis results."""
    return {
        "id": analysis_id,
        "snapshot_id": snapshot_id,
        "status": "completed",
        "language_breakdown": result.get("language_breakdown", {}),
        "total_files": result.get("total_files", 0),
        "total_loc": result.get("total_loc", 0),
        "module_count": result.get("module_count", 0),
        "dependency_edges": result.get("dependency_edges", 0),
        "call_graph_edges": result.get("call_graph_edges", 0),
        "extension_point_count": result.get("extension_point_count", 0),
        "extension_points": result.get("extension_points", []),
        "conventions": result.get("conventions", {}),
        "test_infra": result.get("test_infra", {}),
        "complexity_summary": result.get("complexity_summary", {}),
        "analysis_time_seconds": result.get("analysis_time_seconds", 0),
    }
