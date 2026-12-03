"""Pipeline API — generate coding tasks from a codebase analysis."""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, SimpleQueue

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.config import settings
from app.pipeline import PipelineConfig, PipelineEvent, run_pipeline

logger = logging.getLogger(__name__)
router = APIRouter()

_executor = ThreadPoolExecutor(max_workers=2)


_PROVIDER_KEY_MAP = {
    "claude": "ANTHROPIC_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}

_PROVIDER_DEFAULT_MODELS = {
    "claude": ("claude-sonnet-5-5", "claude-haiku-5-5"),
    "gemini": ("gemini-2.5-flash", "gemini-2.5-flash"),
    "groq": ("openai/gpt-oss-120b", "qwen/qwen3.8-27b"),
    "deepseek": ("deepseek-chat", "deepseek-chat"),
    "openrouter": ("auto", "auto"),
}


def _auto_detect_provider() -> str:
    """Pick the first provider that has a configured API key."""
    for provider, attr in _PROVIDER_KEY_MAP.items():
        if provider in ("anthropic", "google"):
            continue
        key = getattr(settings, attr, "")
        if key and not key.startswith("your-"):
            return provider
    return "gemini"


def _resolve_api_key(provider: str) -> str:
    attr = _PROVIDER_KEY_MAP.get(provider.lower(), "ANTHROPIC_API_KEY")
    key = getattr(settings, attr, "")
    if not key or key.startswith("your-"):
        raise HTTPException(
            status_code=500,
            detail=f"{attr} is not configured (required for provider '{provider}')",
        )
    return key


def _get_db():
    try:
        from app.db import get_db
        return get_db()
    except Exception:
        return None


def _load_checkpoint(snapshot_id: str) -> tuple[str | None, dict | None]:
    """Load the most recent incomplete pipeline run for a snapshot."""
    db = _get_db()
    if not db or not snapshot_id:
        return None, None
    try:
        resp = (
            db.table("pipeline_runs")
            .select("id, progress, current_stage, status")
            .eq("snapshot_id", snapshot_id)
            .in_("status", ["running", "failed"])
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if resp.data:
            row = resp.data[0]
            checkpoint = row.get("progress") or {}
            if isinstance(checkpoint, str):
                checkpoint = json.loads(checkpoint)
            if checkpoint.get("completed_stages"):
                return row["id"], checkpoint
    except Exception as exc:
        logger.warning("Could not load checkpoint: %s", exc)
    return None, None


def _create_pipeline_run(snapshot_id: str, config_dict: dict) -> str | None:
    """Create a new pipeline_runs row and return its ID."""
    db = _get_db()
    if not db or not snapshot_id:
        return None
    try:
        resp = (
            db.table("pipeline_runs")
            .insert({
                "snapshot_id": snapshot_id,
                "status": "running",
                "current_stage": "architect",
                "config": config_dict,
                "progress": {},
            })
            .execute()
        )
        if resp.data:
            return resp.data[0]["id"]
    except Exception as exc:
        logger.warning("Could not create pipeline run: %s", exc)
    return None


def _save_checkpoint(run_id: str | None, checkpoint: dict, current_stage: str):
    """Persist checkpoint to pipeline_runs."""
    db = _get_db()
    if not db or not run_id:
        return
    try:
        db.table("pipeline_runs").update({
            "progress": checkpoint,
            "current_stage": current_stage,
        }).eq("id", run_id).execute()
    except Exception as exc:
        logger.warning("Could not save checkpoint: %s", exc)


def _complete_pipeline_run(run_id: str | None, tasks_generated: int, tasks_certified: int):
    """Mark a pipeline run as completed."""
    db = _get_db()
    if not db or not run_id:
        return
    try:
        db.table("pipeline_runs").update({
            "status": "completed",
            "tasks_generated": tasks_generated,
            "tasks_certified": tasks_certified,
            "completed_at": "now()",
        }).eq("id", run_id).execute()
    except Exception as exc:
        logger.warning("Could not complete pipeline run: %s", exc)


def _fail_pipeline_run(run_id: str | None, error: str, current_stage: str):
    """Mark a pipeline run as failed (can be resumed later)."""
    db = _get_db()
    if not db or not run_id:
        return
    try:
        db.table("pipeline_runs").update({
            "status": "failed",
            "error": error,
            "current_stage": current_stage,
        }).eq("id", run_id).execute()
    except Exception as exc:
        logger.warning("Could not mark pipeline run as failed: %s", exc)


class GenerateRequest(BaseModel):
    analysis: dict
    num_tasks: int = 5
    model: str = ""
    mmr_lambda: float = 0.6
    snapshot_id: str = ""
    run_validation: bool = True
    provider: str = ""
    scorer_provider: str = ""
    force_restart: bool = False


@router.post("/pipelines/generate")
async def generate_tasks(req: GenerateRequest):
    """Generate validated coding tasks from a Cartographer analysis.

    Automatically resumes from the last checkpoint if a previous run
    for the same snapshot was interrupted. Pass force_restart=true to
    start fresh.

    Returns an SSE stream:
      - progress events  ``{stage, status, message, progress}``
      - final event      ``{stage: "complete", result: {tasks, token_usage, ...}}``
    """
    provider = req.provider or settings.LLM_PROVIDER or _auto_detect_provider()
    scorer_provider = req.scorer_provider or settings.LLM_SCORER_PROVIDER or provider
    api_key = _resolve_api_key(provider)
    scorer_key = _resolve_api_key(scorer_provider) if scorer_provider != provider else api_key

    defaults = _PROVIDER_DEFAULT_MODELS.get(provider, ("gemini-2.5-flash", "gemini-2.5-flash"))
    scorer_defaults = _PROVIDER_DEFAULT_MODELS.get(scorer_provider, defaults)

    # Try to resume from checkpoint
    run_id = None
    checkpoint = None
    if req.snapshot_id and not req.force_restart:
        run_id, checkpoint = _load_checkpoint(req.snapshot_id)
        if checkpoint:
            completed = checkpoint.get("completed_stages", [])
            logger.info("Resuming pipeline run %s from checkpoint (completed: %s)", run_id, completed)

    repo_path = ""
    tmp_dir = ""
    if req.run_validation and req.snapshot_id:
        try:
            from app.services.repo_service import download_snapshot
            tmp_dir = tempfile.mkdtemp(prefix="ev_validate_")
            repo_path = download_snapshot(req.snapshot_id, tmp_dir)
        except Exception as exc:
            logger.warning("Could not download snapshot for validation: %s", exc)
            repo_path = ""

    config = PipelineConfig(
        num_tasks=req.num_tasks,
        model=req.model or settings.LLM_MODEL or defaults[0],
        scorer_model=settings.LLM_SCORER_MODEL or scorer_defaults[1],
        mmr_lambda=req.mmr_lambda,
        provider=provider,
        scorer_provider=scorer_provider,
        scorer_api_key=scorer_key if scorer_provider != provider else None,
        repo_path=repo_path,
        validate=req.run_validation,
    )

    config_dict = {
        "num_tasks": config.num_tasks,
        "model": config.model,
        "scorer_model": config.scorer_model,
        "provider": config.provider,
        "scorer_provider": config.scorer_provider or config.provider,
        "mmr_lambda": config.mmr_lambda,
    }

    if not run_id:
        run_id = _create_pipeline_run(req.snapshot_id, config_dict)

    queue: SimpleQueue[PipelineEvent | None] = SimpleQueue()
    last_stage = ["architect"]

    def on_event(event: PipelineEvent):
        queue.put(event)
        last_stage[0] = event.stage

    def on_checkpoint(cp: dict):
        _save_checkpoint(run_id, cp, last_stage[0])

    def _run():
        try:
            result = run_pipeline(
                analysis=req.analysis,
                api_key=api_key,
                config=config,
                on_event=on_event,
                checkpoint=checkpoint,
                on_checkpoint=on_checkpoint,
            )
            return result
        except Exception as exc:
            _fail_pipeline_run(run_id, str(exc), last_stage[0])
            raise
        finally:
            queue.put(None)
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    async def event_stream():
        loop = asyncio.get_event_loop()
        future = loop.run_in_executor(_executor, _run)

        # Tell the frontend if we're resuming
        if checkpoint and checkpoint.get("completed_stages"):
            cached = checkpoint["completed_stages"]
            yield f"data: {json.dumps({'stage': 'resume', 'status': 'info', 'message': f'Resuming from checkpoint — skipping {len(cached)} cached stages: {', '.join(cached)}', 'progress': 0})}\n\n"

        while True:
            try:
                event = queue.get(timeout=0.05)
            except Empty:
                if future.done():
                    break
                await asyncio.sleep(0.05)
                continue

            if event is None:
                break

            payload = {
                "stage": event.stage,
                "status": event.status,
                "message": event.message,
                "progress": event.progress,
            }
            yield f"data: {json.dumps(payload)}\n\n"

        try:
            result = await future
        except Exception as exc:
            yield f"data: {json.dumps({'stage': 'error', 'status': 'error', 'message': str(exc)})}\n\n"
            return

        tasks_certified = sum(
            1 for t in result.tasks
            if t.get("validation", {}).get("certified", False)
        )
        _complete_pipeline_run(run_id, len(result.tasks), tasks_certified)

        yield f"data: {json.dumps({'stage': 'complete', 'status': 'completed', 'result': {'tasks': result.tasks, 'token_usage': result.token_usage, 'total_time': result.total_time, 'stages': result.stages}}, default=str)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/pipelines/generate-sync")
async def generate_tasks_sync(req: GenerateRequest):
    """Non-streaming version — returns JSON directly (for simpler clients)."""
    provider = req.provider or settings.LLM_PROVIDER or _auto_detect_provider()
    scorer_provider = req.scorer_provider or settings.LLM_SCORER_PROVIDER or provider
    api_key = _resolve_api_key(provider)
    scorer_key = _resolve_api_key(scorer_provider) if scorer_provider != provider else api_key

    defaults = _PROVIDER_DEFAULT_MODELS.get(provider, ("gemini-2.5-flash", "gemini-2.5-flash"))
    scorer_defaults = _PROVIDER_DEFAULT_MODELS.get(scorer_provider, defaults)

    # Try to resume from checkpoint
    checkpoint = None
    if req.snapshot_id and not req.force_restart:
        _, checkpoint = _load_checkpoint(req.snapshot_id)

    repo_path = ""
    tmp_dir = ""
    if req.run_validation and req.snapshot_id:
        try:
            from app.services.repo_service import download_snapshot
            tmp_dir = tempfile.mkdtemp(prefix="ev_validate_")
            repo_path = download_snapshot(req.snapshot_id, tmp_dir)
        except Exception as exc:
            logger.warning("Could not download snapshot for validation: %s", exc)
            repo_path = ""

    config = PipelineConfig(
        num_tasks=req.num_tasks,
        model=req.model or settings.LLM_MODEL or defaults[0],
        scorer_model=settings.LLM_SCORER_MODEL or scorer_defaults[1],
        mmr_lambda=req.mmr_lambda,
        provider=provider,
        scorer_provider=scorer_provider,
        scorer_api_key=scorer_key if scorer_provider != provider else None,
        repo_path=repo_path,
        validate=req.run_validation,
    )

    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            _executor,
            lambda: run_pipeline(
                analysis=req.analysis,
                api_key=api_key,
                config=config,
                checkpoint=checkpoint,
            ),
        )
    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return {
        "tasks": result.tasks,
        "token_usage": result.token_usage,
        "total_time": result.total_time,
        "stages": result.stages,
    }


@router.get("/pipelines/providers")
async def list_providers():
    """Return available LLM providers (ones with API keys configured)."""
    available = []
    seen = set()
    for provider, attr in _PROVIDER_KEY_MAP.items():
        if provider in ("anthropic", "google"):
            continue
        if provider in seen:
            continue
        seen.add(provider)
        key = getattr(settings, attr, "")
        configured = bool(key and not key.startswith("your-"))
        defaults = _PROVIDER_DEFAULT_MODELS.get(provider, ("", ""))
        available.append({
            "id": provider,
            "name": provider.capitalize(),
            "configured": configured,
            "default_model": defaults[0],
        })
    active = settings.LLM_PROVIDER or _auto_detect_provider()
    return {"providers": available, "active_provider": active}


@router.get("/pipelines/runs/{snapshot_id}")
async def get_pipeline_run(snapshot_id: str):
    """Get the latest pipeline run for a snapshot, including checkpoint status."""
    db = _get_db()
    if not db:
        raise HTTPException(status_code=500, detail="Database not available")
    try:
        resp = (
            db.table("pipeline_runs")
            .select("id, status, current_stage, progress, error, tasks_generated, tasks_certified, created_at, completed_at")
            .eq("snapshot_id", snapshot_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if not resp.data:
            return {"run": None}
        row = resp.data[0]
        progress = row.get("progress") or {}
        if isinstance(progress, str):
            progress = json.loads(progress)
        return {
            "run": {
                "id": row["id"],
                "status": row["status"],
                "current_stage": row["current_stage"],
                "completed_stages": progress.get("completed_stages", []),
                "error": row.get("error"),
                "tasks_generated": row.get("tasks_generated", 0),
                "tasks_certified": row.get("tasks_certified", 0),
                "created_at": row["created_at"],
                "completed_at": row.get("completed_at"),
            }
        }
    except Exception as exc:
        logger.warning("Could not fetch pipeline run: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))
