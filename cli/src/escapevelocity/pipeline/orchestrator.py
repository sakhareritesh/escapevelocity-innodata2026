"""Pipeline orchestrator -- coordinates Architect -> MMR -> Specifier -> Scorer."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from .architect import select_tasks
from .claude_client import ClaudeClient
from .mmr import mmr_select
from .scorer import score_task
from .specifier import generate_spec

logger = logging.getLogger(__name__)


@dataclass
class PipelineEvent:
    """Progress event emitted during pipeline execution."""
    stage: str
    status: str          # started | progress | completed | error
    message: str
    data: dict | None = None
    progress: float = 0.0  # 0-1 within stage


@dataclass
class PipelineConfig:
    num_tasks: int = 5
    mmr_lambda: float = 0.6
    quality_threshold: float = 0.6
    max_regenerations: int = 2
    model: str = "claude-sonnet-5-5"
    scorer_model: str = "claude-haiku-5-5"


@dataclass
class PipelineResult:
    tasks: list[dict] = field(default_factory=list)
    token_usage: dict = field(default_factory=dict)
    total_time: float = 0.0
    stages: dict = field(default_factory=dict)


def run_pipeline(
    analysis: dict,
    api_key: str,
    config: PipelineConfig | None = None,
    on_event: Callable[[PipelineEvent], None] | None = None,
) -> PipelineResult:
    """Run the full LLM pipeline and return validated task packages.

    ``on_event`` is called with progress updates (for Rich display or SSE).
    """
    if config is None:
        config = PipelineConfig()

    def emit(stage: str, status: str, message: str, **kw):
        if on_event:
            on_event(PipelineEvent(stage=stage, status=status, message=message, **kw))

    client = ClaudeClient(api_key=api_key, model=config.model)
    scorer_client = ClaudeClient(api_key=api_key, model=config.scorer_model)
    result = PipelineResult()
    t_start = time.time()

    ep_count = analysis.get("extension_point_count", 0)
    lang_count = len(analysis.get("language_breakdown", {}))

    # ── Stage 1: Architect ──────────────────────────────────────
    emit("architect", "started",
         f"Reading codebase analysis ({ep_count} extension points, {lang_count} languages)")
    t1 = time.time()

    try:
        request_count = min(config.num_tasks * 2, max(config.num_tasks, ep_count))
        candidates = select_tasks(analysis, client, num_tasks=request_count)
        emit("architect", "completed",
             f"Selected {len(candidates)} task candidates", progress=1.0)
    except Exception as exc:
        emit("architect", "error", f"Architect failed: {exc}")
        logger.exception("Architect agent failed")
        raise

    result.stages["architect"] = {
        "time": round(time.time() - t1, 1),
        "candidates": len(candidates),
    }

    if not candidates:
        emit("architect", "error", "No candidates returned -- analysis may be empty")
        result.total_time = round(time.time() - t_start, 1)
        return result

    # ── Stage 2: MMR Diversity ──────────────────────────────────
    emit("mmr", "started",
         f"Applying MMR diversity filter (lambda={config.mmr_lambda})")
    t2 = time.time()

    ep_scores = {
        (ep.get("file", "") + ":" + ep.get("name", "")): ep.get("score", 0.5)
        for ep in analysis.get("extension_points", [])
    }
    for c in candidates:
        key = c.get("target_file", "") + ":" + c.get("target_name", "")
        c["score"] = ep_scores.get(key, 0.5)

    diverse_tasks = mmr_select(candidates, k=config.num_tasks, lambda_=config.mmr_lambda)

    emit("mmr", "completed",
         f"Selected {len(diverse_tasks)} diverse tasks", progress=1.0)
    result.stages["mmr"] = {
        "time": round(time.time() - t2, 1),
        "selected": len(diverse_tasks),
    }

    # ── Stage 3: Specifier ──────────────────────────────────────
    total_specs = len(diverse_tasks)
    emit("specifier", "started",
         f"Generating requirements for {total_specs} tasks")
    t3 = time.time()

    task_specs: list[dict] = []
    for i, task in enumerate(diverse_tasks):
        progress = (i + 1) / total_specs
        emit("specifier", "progress",
             f"Writing spec {i + 1}/{total_specs}: {task.get('title', '?')}",
             progress=progress)
        try:
            spec = generate_spec(task, analysis, client)
            task_specs.append(spec)
        except Exception as exc:
            emit("specifier", "error",
                 f"Specifier failed for task {i + 1}: {exc}")
            logger.warning("Specifier failed for %s: %s", task.get("title"), exc)

    emit("specifier", "completed",
         f"Generated {len(task_specs)} specifications", progress=1.0)
    result.stages["specifier"] = {
        "time": round(time.time() - t3, 1),
        "specs": len(task_specs),
    }

    # ── Stage 4: Quality Scorer ─────────────────────────────────
    emit("scorer", "started",
         f"Validating {len(task_specs)} task specifications")
    t4 = time.time()

    validated: list[dict] = []
    for i, spec in enumerate(task_specs):
        progress = (i + 1) / len(task_specs) if task_specs else 1.0
        emit("scorer", "progress",
             f"Scoring task {i + 1}/{len(task_specs)}: {spec.get('title', '?')}",
             progress=progress)

        current_spec = spec
        passed = False
        for regen in range(config.max_regenerations + 1):
            try:
                score_result = score_task(current_spec, scorer_client)
                overall = score_result.get("overall_score", 0)
                passed = score_result.get("passed", overall >= config.quality_threshold)

                if passed:
                    current_spec["quality_score"] = score_result
                    validated.append(current_spec)
                    emit("scorer", "progress",
                         f"Task {i + 1}: PASSED ({overall:.2f})",
                         progress=progress)
                    break

                if regen < config.max_regenerations:
                    emit("scorer", "progress",
                         f"Task {i + 1}: FAILED ({overall:.2f}) -- regenerating "
                         f"({regen + 1}/{config.max_regenerations})",
                         progress=progress)
                    task_with_feedback = dict(diverse_tasks[i])
                    task_with_feedback["_regen_feedback"] = score_result.get("feedback", "")
                    task_with_feedback["_regen_suggestions"] = score_result.get("suggestions", [])
                    current_spec = generate_spec(task_with_feedback, analysis, client)
                else:
                    emit("scorer", "progress",
                         f"Task {i + 1}: FAILED after {config.max_regenerations} "
                         f"regenerations -- including with low score",
                         progress=progress)
                    current_spec["quality_score"] = score_result
                    validated.append(current_spec)

            except Exception as exc:
                emit("scorer", "error", f"Scorer failed for task {i + 1}: {exc}")
                logger.warning("Scorer error: %s", exc)
                current_spec["quality_score"] = {
                    "overall_score": 0,
                    "passed": False,
                    "error": str(exc),
                }
                validated.append(current_spec)
                break

    passed_count = sum(
        1 for t in validated
        if t.get("quality_score", {}).get("passed", False)
    )
    emit("scorer", "completed",
         f"Validated {len(validated)} tasks ({passed_count} passed quality gate)",
         progress=1.0)
    result.stages["scorer"] = {
        "time": round(time.time() - t4, 1),
        "validated": len(validated),
        "passed": passed_count,
    }

    # ── Finalize ────────────────────────────────────────────────
    result.tasks = validated
    result.total_time = round(time.time() - t_start, 1)
    result.token_usage = {
        "input_tokens": client.usage.input_tokens + scorer_client.usage.input_tokens,
        "output_tokens": client.usage.output_tokens + scorer_client.usage.output_tokens,
        "cache_read_tokens": client.usage.cache_read_tokens + scorer_client.usage.cache_read_tokens,
        "cache_creation_tokens": client.usage.cache_creation_tokens + scorer_client.usage.cache_creation_tokens,
        "estimated_cost_usd": round(client.usage.estimated_cost + scorer_client.usage.estimated_cost, 4),
        "models": {
            config.model: {
                "input_tokens": client.usage.input_tokens,
                "output_tokens": client.usage.output_tokens,
                "cost_usd": round(client.usage.estimated_cost, 4),
            },
            config.scorer_model: {
                "input_tokens": scorer_client.usage.input_tokens,
                "output_tokens": scorer_client.usage.output_tokens,
                "cost_usd": round(scorer_client.usage.estimated_cost, 4),
            },
        },
    }

    return result
