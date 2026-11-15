"""REST endpoints for repository and snapshot management."""

from fastapi import APIRouter, HTTPException

from app.schemas.repository import (
    RepoCreate,
    RepoDetailResponse,
    RepoResponse,
    SnapshotCreate,
    SnapshotResponse,
)
from app.services import repo_service

router = APIRouter()


# ── Repositories ──────────────────────────────────────────────────


@router.post("/repositories", response_model=RepoResponse, status_code=201)
def create_repository(body: RepoCreate):
    """Register a new Git repository for task generation."""
    try:
        return repo_service.create_repository(body.url, body.name, body.branch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/repositories", response_model=list[RepoResponse])
def list_repositories():
    """List all registered repositories."""
    return repo_service.list_repositories()


@router.get("/repositories/{repo_id}", response_model=RepoDetailResponse)
def get_repository(repo_id: str):
    """Get a repository with its snapshots."""
    try:
        return repo_service.get_repository(repo_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# ── Snapshots ─────────────────────────────────────────────────────


@router.post(
    "/repositories/{repo_id}/snapshots",
    response_model=SnapshotResponse,
    status_code=201,
)
def create_snapshot(repo_id: str, body: SnapshotCreate):
    """Create a snapshot of the repository at a specific commit.

    Clones the repo, archives it, detects languages, and uploads to storage.
    This can take 30–120 seconds depending on repo size.
    """
    try:
        return repo_service.create_snapshot(repo_id, body.commit_sha)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotResponse)
def get_snapshot(snapshot_id: str):
    """Get a single snapshot by ID."""
    try:
        return repo_service.get_snapshot(snapshot_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/repositories/{repo_id}/commits")
def list_commits(repo_id: str, limit: int = 20):
    """List recent commits for a repository from its remote."""
    try:
        return repo_service.list_commits(repo_id, limit)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.delete("/repositories/{repo_id}", status_code=204)
def delete_repository(repo_id: str):
    """Delete a repository and all its snapshots."""
    try:
        repo_service.delete_repository(repo_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
