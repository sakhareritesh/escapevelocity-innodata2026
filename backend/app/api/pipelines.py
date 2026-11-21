"""Pipeline API — generate coding tasks from a codebase analysis."""

from __future__ import annotations

import asyncio
import json
import logging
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


class GenerateRequest(BaseModel):
    analysis: dict
    num_tasks: int = 5
    model: str = "claude-sonnet-5-5"
    mmr_lambda: float = 0.6


@router.post("/pipelines/generate")
async def generate_tasks(req: GenerateRequest):
    """Generate validated coding tasks from a Cartographer analysis.

    Returns an SSE stream:
      - progress events  ``{stage, status, message, progress}``
      - final event      ``{stage: "complete", result: {tasks, token_usage, ...}}``
    """
    api_key = settings.ANTHROPIC_API_KEY
    if not api_key or api_key == "placeholder":
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY is not configured")

    config = PipelineConfig(
        num_tasks=req.num_tasks,
        model=req.model,
        mmr_lambda=req.mmr_lambda,
    )

    queue: SimpleQueue[PipelineEvent | None] = SimpleQueue()

    def on_event(event: PipelineEvent):
        queue.put(event)

    def _run():
        try:
            result = run_pipeline(
                analysis=req.analysis,
                api_key=api_key,
                config=config,
                on_event=on_event,
            )
            return result
        finally:
            queue.put(None)

    async def event_stream():
        loop = asyncio.get_event_loop()
        future = loop.run_in_executor(_executor, _run)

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
            result = future.result()
        except Exception as exc:
            yield f"data: {json.dumps({'stage': 'error', 'status': 'error', 'message': str(exc)})}\n\n"
            return

        yield f"data: {json.dumps({'stage': 'complete', 'status': 'completed', 'result': {'tasks': result.tasks, 'token_usage': result.token_usage, 'total_time': result.total_time, 'stages': result.stages}}, default=str)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/pipelines/generate-sync")
async def generate_tasks_sync(req: GenerateRequest):
    """Non-streaming version — returns JSON directly (for simpler clients)."""
    api_key = settings.ANTHROPIC_API_KEY
    if not api_key or api_key == "placeholder":
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY is not configured")

    config = PipelineConfig(
        num_tasks=req.num_tasks,
        model=req.model,
        mmr_lambda=req.mmr_lambda,
    )

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        _executor,
        lambda: run_pipeline(analysis=req.analysis, api_key=api_key, config=config),
    )

    return {
        "tasks": result.tasks,
        "token_usage": result.token_usage,
        "total_time": result.total_time,
        "stages": result.stages,
    }
