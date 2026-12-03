"""REST endpoint for Harbor task package export."""

from __future__ import annotations

import tempfile
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

router = APIRouter()


class HarborExportRequest(BaseModel):
    tasks: list[dict]
    repo: str
    base_commit: str


@router.post("/harbor/export")
def export_harbor(body: HarborExportRequest):
    """Export pipeline tasks as Harbor task package directories.

    Returns a JSON summary of created task directories.
    """
    from app.harbor import export_harbor_tasks, get_repo_config

    try:
        repo_config = get_repo_config(body.repo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    tmp_dir = tempfile.mkdtemp(prefix="ev_harbor_")
    try:
        created = export_harbor_tasks(
            tasks=body.tasks,
            repo_config=repo_config,
            base_commit=body.base_commit,
            output_dir=tmp_dir,
        )

        task_summaries = []
        for task_dir in created:
            td = Path(task_dir)
            files = []
            for f in td.rglob("*"):
                if f.is_file():
                    files.append(str(f.relative_to(td)))
            task_summaries.append({
                "directory": td.name,
                "files": files,
            })

        return {
            "exported": len(created),
            "output_dir": tmp_dir,
            "tasks": task_summaries,
            "harbor_commands": {
                "nop": f"harbor run -p {created[0] if created else '<task_dir>'} -a nop -k 1 -o ./nop_out --no-delete -y",
                "oracle": f"harbor run -p {created[0] if created else '<task_dir>'} -a oracle -k 1 -o ./oracle_out --no-delete -y",
            },
        }
    except Exception as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Harbor export failed: {exc}")


@router.get("/harbor/repos")
def list_harbor_repos():
    """List the available starter repositories for Harbor export."""
    from app.harbor import STARTER_REPOS

    return {
        "repos": [
            {
                "key": key,
                "name": cfg.name,
                "url": cfg.url,
                "language": cfg.language,
                "test_runner": cfg.test_runner,
            }
            for key, cfg in STARTER_REPOS.items()
        ]
    }
