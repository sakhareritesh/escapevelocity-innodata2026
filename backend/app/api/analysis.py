"""REST endpoints for code analysis (Cartographer — Stage 1)."""

from __future__ import annotations

import json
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
        result = row["result"]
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

        import time
        summary["analysis_time_seconds"] = summary.get("analysis_time_seconds", 0)

        analysis_id = str(uuid.uuid4())
        row = {
            "id": analysis_id,
            "snapshot_id": body.snapshot_id,
            "status": "completed",
            "result": summary,
        }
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
            "result": {"error": str(exc)},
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

    return _build_response(data["id"], data["snapshot_id"], data["result"])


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
