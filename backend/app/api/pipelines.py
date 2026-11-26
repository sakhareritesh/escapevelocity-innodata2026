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
    "groq": ("llama-3.3-70b-versatile", "llama-3.3-70b-versatile"),
    "deepseek": ("deepseek-chat", "deepseek-chat"),
    "openrouter": ("auto", "auto"),
}


def _resolve_api_key(provider: str) -> str:
    attr = _PROVIDER_KEY_MAP.get(provider.lower(), "ANTHROPIC_API_KEY")
    key = getattr(settings, attr, "")
    if not key or key.startswith("your-"):
        raise HTTPException(
            status_code=500,
            detail=f"{attr} is not configured (required for provider '{provider}')",
        )
    return key


class GenerateRequest(BaseModel):
    analysis: dict
    num_tasks: int = 5
    model: str = ""
    mmr_lambda: float = 0.6


@router.post("/pipelines/generate")
async def generate_tasks(req: GenerateRequest):
    """Generate validated coding tasks from a Cartographer analysis.

    Returns an SSE stream:
      - progress events  ``{stage, status, message, progress}``
      - final event      ``{stage: "complete", result: {tasks, token_usage, ...}}``
    """
    provider = settings.LLM_PROVIDER or "claude"
    scorer_provider = settings.LLM_SCORER_PROVIDER or provider
    api_key = _resolve_api_key(provider)
    scorer_key = _resolve_api_key(scorer_provider) if scorer_provider != provider else api_key

    defaults = _PROVIDER_DEFAULT_MODELS.get(provider, ("claude-sonnet-5-5", "claude-haiku-5-5"))
    scorer_defaults = _PROVIDER_DEFAULT_MODELS.get(scorer_provider, defaults)

    config = PipelineConfig(
        num_tasks=req.num_tasks,
        model=req.model or settings.LLM_MODEL or defaults[0],
        scorer_model=settings.LLM_SCORER_MODEL or scorer_defaults[1],
        mmr_lambda=req.mmr_lambda,
        provider=provider,
        scorer_provider=scorer_provider,
        scorer_api_key=scorer_key if scorer_provider != provider else None,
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
    provider = settings.LLM_PROVIDER or "claude"
    scorer_provider = settings.LLM_SCORER_PROVIDER or provider
    api_key = _resolve_api_key(provider)
    scorer_key = _resolve_api_key(scorer_provider) if scorer_provider != provider else api_key

    defaults = _PROVIDER_DEFAULT_MODELS.get(provider, ("claude-sonnet-5-5", "claude-haiku-5-5"))
    scorer_defaults = _PROVIDER_DEFAULT_MODELS.get(scorer_provider, defaults)

    config = PipelineConfig(
        num_tasks=req.num_tasks,
        model=req.model or settings.LLM_MODEL or defaults[0],
        scorer_model=settings.LLM_SCORER_MODEL or scorer_defaults[1],
        mmr_lambda=req.mmr_lambda,
        provider=provider,
        scorer_provider=scorer_provider,
        scorer_api_key=scorer_key if scorer_provider != provider else None,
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
