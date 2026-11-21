"""REST endpoint for CLI push — receives analysis JSON from `ev analyze --push`."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException

from app.db import get_db
from app.schemas.analysis import CliPushRequest, CliPushResponse

router = APIRouter()

_VALID_TOKENS = {"ev-hackathon-2026"}


def _validate_token(token: str) -> None:
    if token not in _VALID_TOKENS:
        raise HTTPException(status_code=401, detail="Invalid API token")


@router.post("/cli/push", response_model=CliPushResponse, status_code=201)
def cli_push(body: CliPushRequest):
    """Receive analysis results pushed from the EscapeVelocity CLI.

    Creates a cli_projects row (or reuses an existing one) and stores
    the analysis result in cli_analyses.
    """
    _validate_token(body.api_token)

    db = get_db()

    existing = (
        db.table("cli_projects")
        .select("*")
        .eq("name", body.project_name)
        .execute()
    )

    if existing.data:
        project_id = existing.data[0]["id"]
        db.table("cli_projects").update({
            "project_path": body.project_path,
            "last_analysis": body.result,
        }).eq("id", project_id).execute()
    else:
        project_id = str(uuid.uuid4())
        db.table("cli_projects").insert({
            "id": project_id,
            "name": body.project_name,
            "project_path": body.project_path,
            "last_analysis": body.result,
        }).execute()

    analysis_id = str(uuid.uuid4())
    db.table("cli_analyses").insert({
        "id": analysis_id,
        "project_id": project_id,
        "result": body.result,
        "status": "completed",
    }).execute()

    return CliPushResponse(
        project_id=project_id,
        analysis_id=analysis_id,
        view_url=f"/cli/projects/{project_id}",
    )


@router.get("/cli/projects")
def list_cli_projects():
    """List all CLI-analyzed projects."""
    db = get_db()
    rows = db.table("cli_projects").select("id, name, project_path, created_at").order("created_at", desc=True).execute()
    return rows.data or []


@router.get("/cli/projects/{project_id}")
def get_cli_project(project_id: str):
    """Get a CLI project with its latest analysis."""
    db = get_db()
    row = db.table("cli_projects").select("*").eq("id", project_id).single().execute()
    if not row.data:
        raise HTTPException(status_code=404, detail=f"CLI project {project_id} not found")
    return row.data


@router.get("/cli/projects/{project_id}/analyses")
def list_cli_analyses(project_id: str, limit: int = 10):
    """List analyses for a CLI project."""
    db = get_db()
    rows = (
        db.table("cli_analyses")
        .select("id, project_id, status, created_at")
        .eq("project_id", project_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return rows.data or []


@router.get("/cli/analyses/{analysis_id}")
def get_cli_analysis(analysis_id: str):
    """Get a single CLI analysis with full results."""
    db = get_db()
    row = db.table("cli_analyses").select("*").eq("id", analysis_id).single().execute()
    if not row.data:
        raise HTTPException(status_code=404, detail=f"CLI analysis {analysis_id} not found")
    return row.data
