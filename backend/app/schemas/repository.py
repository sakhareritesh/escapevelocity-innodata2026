from __future__ import annotations

from pydantic import BaseModel, Field


# ── Requests ──────────────────────────────────────────────────────

class RepoCreate(BaseModel):
    url: str = Field(..., examples=["https://github.com/pallets/flask"])
    name: str | None = Field(
        None, description="Display name. Derived from URL when omitted."
    )
    branch: str = Field("main", description="Default branch to track.")


class SnapshotCreate(BaseModel):
    commit_sha: str | None = Field(
        None,
        description="Commit to snapshot. Uses HEAD of default branch when omitted.",
    )


# ── Responses ─────────────────────────────────────────────────────

class RepoResponse(BaseModel):
    id: str
    url: str
    name: str
    default_branch: str
    languages: dict
    created_at: str
    snapshot_count: int = 0


class SnapshotResponse(BaseModel):
    id: str
    repository_id: str
    commit_sha: str
    branch: str | None
    snapshot_path: str
    metadata: dict
    created_at: str


class RepoDetailResponse(RepoResponse):
    snapshots: list[SnapshotResponse] = []
