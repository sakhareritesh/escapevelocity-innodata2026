"""Pipeline orchestrator -- coordinates Architect -> MMR -> Specifier -> Scorer -> Implementer -> Tester -> Validator."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from .architect import select_tasks
from .claude_client import ClaudeClient
from .implementer import generate_implementation
from .llm_client import create_client
from .mmr import mmr_select
from .scorer import score_task
from .specifier import generate_spec
from .test_scorer import score_tests
from .tester import generate_tests

logger = logging.getLogger(__name__)

STAGE_ORDER = ["architect", "mmr", "specifier", "scorer", "implementer", "tester", "validator"]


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
    max_test_refinements: int = 3
    test_quality_threshold: float = 0.6
    model: str = "openai/gpt-oss-120b"
    scorer_model: str = "qwen/qwen3.8-27b"
    provider: str = "groq"
    scorer_provider: str | None = None
    scorer_api_key: str | None = None
    repo_path: str = ""
    validate: bool = True
    use_docker: bool = False
    validator_timeout: int = 30


@dataclass
class PipelineResult:
    tasks: list[dict] = field(default_factory=list)
    token_usage: dict = field(default_factory=dict)
    total_time: float = 0.0
    stages: dict = field(default_factory=dict)


def _stage_done(checkpoint: dict, stage: str) -> bool:
    return stage in checkpoint.get("completed_stages", [])


def run_pipeline(
    analysis: dict,
    api_key: str,
    config: PipelineConfig | None = None,
    on_event: Callable[[PipelineEvent], None] | None = None,
    checkpoint: dict | None = None,
    on_checkpoint: Callable[[dict], None] | None = None,
) -> PipelineResult:
    """Run the full LLM pipeline and return validated task packages.

    ``on_event`` is called with progress updates (for Rich display or SSE).
    ``checkpoint`` is a dict of previously completed stage outputs to resume from.
    ``on_checkpoint`` is called after each stage with the updated checkpoint dict.
    """
    if config is None:
        config = PipelineConfig()
    if checkpoint is None:
        checkpoint = {"completed_stages": [], "stage_data": {}, "stage_times": {}}

    def emit(stage: str, status: str, message: str, **kw):
        if on_event:
            on_event(PipelineEvent(stage=stage, status=status, message=message, **kw))

    def save_checkpoint(stage: str, data: dict, stage_time: float):
        if stage not in checkpoint["completed_stages"]:
            checkpoint["completed_stages"].append(stage)
        checkpoint["stage_data"][stage] = data
        checkpoint["stage_times"][stage] = round(stage_time, 1)
        if on_checkpoint:
            on_checkpoint(checkpoint)

    if config.provider == "claude":
        client = ClaudeClient(api_key=api_key, model=config.model)
    else:
        client = create_client(config.provider, api_key, model=config.model)

    scorer_provider = config.scorer_provider or config.provider
    scorer_key = config.scorer_api_key or api_key
    if scorer_provider == "claude":
        scorer_client = ClaudeClient(api_key=scorer_key, model=config.scorer_model)
    else:
        scorer_client = create_client(scorer_provider, scorer_key, model=config.scorer_model)
    result = PipelineResult()
    t_start = time.time()

    ep_count = analysis.get("extension_point_count", 0)
    lang_count = len(analysis.get("language_breakdown", {}))

    # ── Stage 1: Architect ──────────────────────────────────────
    if _stage_done(checkpoint, "architect"):
        candidates = checkpoint["stage_data"]["architect"]["candidates"]
        result.stages["architect"] = {"time": checkpoint["stage_times"]["architect"], "candidates": len(candidates), "cached": True}
        emit("architect", "completed", f"Resumed: {len(candidates)} task candidates (cached)", progress=1.0)
    else:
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

        stage_time = time.time() - t1
        result.stages["architect"] = {"time": round(stage_time, 1), "candidates": len(candidates)}
        save_checkpoint("architect", {"candidates": candidates}, stage_time)

    if not candidates:
        emit("architect", "error", "No candidates returned -- analysis may be empty")
        result.total_time = round(time.time() - t_start, 1)
        return result

    # ── Stage 2: MMR Diversity ──────────────────────────────────
    if _stage_done(checkpoint, "mmr"):
        diverse_tasks = checkpoint["stage_data"]["mmr"]["diverse_tasks"]
        result.stages["mmr"] = {"time": checkpoint["stage_times"]["mmr"], "selected": len(diverse_tasks), "cached": True}
        emit("mmr", "completed", f"Resumed: {len(diverse_tasks)} diverse tasks (cached)", progress=1.0)
    else:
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
        stage_time = time.time() - t2
        result.stages["mmr"] = {"time": round(stage_time, 1), "selected": len(diverse_tasks)}
        save_checkpoint("mmr", {"diverse_tasks": diverse_tasks}, stage_time)

    # ── Stage 3: Specifier ──────────────────────────────────────
    if _stage_done(checkpoint, "specifier"):
        task_specs = checkpoint["stage_data"]["specifier"]["task_specs"]
        result.stages["specifier"] = {"time": checkpoint["stage_times"]["specifier"], "specs": len(task_specs), "cached": True}
        emit("specifier", "completed", f"Resumed: {len(task_specs)} specifications (cached)", progress=1.0)
    else:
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
        stage_time = time.time() - t3
        result.stages["specifier"] = {"time": round(stage_time, 1), "specs": len(task_specs)}
        save_checkpoint("specifier", {"task_specs": task_specs}, stage_time)

    # ── Stage 4: Quality Scorer ─────────────────────────────────
    if _stage_done(checkpoint, "scorer"):
        validated = checkpoint["stage_data"]["scorer"]["validated"]
        result.stages["scorer"] = {"time": checkpoint["stage_times"]["scorer"], "validated": len(validated), "cached": True}
        emit("scorer", "completed", f"Resumed: {len(validated)} validated tasks (cached)", progress=1.0)
    else:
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
        stage_time = time.time() - t4
        result.stages["scorer"] = {
            "time": round(stage_time, 1),
            "validated": len(validated),
            "passed": passed_count,
        }
        save_checkpoint("scorer", {"validated": validated}, stage_time)

    # ── Stage 5: Implementer ───────────────────────────────────
    if _stage_done(checkpoint, "implementer"):
        implemented = checkpoint["stage_data"]["implementer"]["implemented"]
        result.stages["implementer"] = {"time": checkpoint["stage_times"]["implementer"], "implemented": len(implemented), "cached": True}
        emit("implementer", "completed", f"Resumed: {len(implemented)} implementations (cached)", progress=1.0)
    else:
        emit("implementer", "started",
             f"Generating reference implementations for {len(validated)} tasks")
        t5 = time.time()

        implemented: list[dict] = []
        for i, spec in enumerate(validated):
            progress = (i + 1) / len(validated) if validated else 1.0
            emit("implementer", "progress",
                 f"Implementing task {i + 1}/{len(validated)}: {spec.get('title', '?')}",
                 progress=progress)
            try:
                impl = generate_implementation(spec, analysis, client)
                spec["implementation"] = impl
                implemented.append(spec)
                file_count = len(impl.get("files", []))
                emit("implementer", "progress",
                     f"Task {i + 1}: generated {file_count} file(s)",
                     progress=progress)
            except Exception as exc:
                emit("implementer", "error",
                     f"Implementer failed for task {i + 1}: {exc}")
                logger.warning("Implementer failed for %s: %s", spec.get("title"), exc)
                spec["implementation"] = {"files": [], "implementation_notes": f"Error: {exc}", "requirements_addressed": []}
                implemented.append(spec)

        emit("implementer", "completed",
             f"Generated implementations for {len(implemented)} tasks", progress=1.0)
        stage_time = time.time() - t5
        result.stages["implementer"] = {"time": round(stage_time, 1), "implemented": len(implemented)}
        save_checkpoint("implementer", {"implemented": implemented}, stage_time)

    # ── Stage 6: Tester + Test Sufficiency Loop ─────────────────
    if _stage_done(checkpoint, "tester"):
        tested = checkpoint["stage_data"]["tester"]["tested"]
        result.stages["tester"] = {"time": checkpoint["stage_times"]["tester"], "tested": len(tested), "cached": True}
        emit("tester", "completed", f"Resumed: {len(tested)} tested tasks (cached)", progress=1.0)
    else:
        emit("tester", "started",
             f"Generating and validating tests for {len(implemented)} tasks")
        t6 = time.time()
        total_refinements = 0

        tested: list[dict] = []
        for i, spec in enumerate(implemented):
            progress = (i + 1) / len(implemented) if implemented else 1.0
            impl = spec.get("implementation", {})
            if not impl.get("files"):
                emit("tester", "progress",
                     f"Task {i + 1}: skipped (no implementation)",
                     progress=progress)
                tested.append(spec)
                continue

            emit("tester", "progress",
                 f"Writing tests {i + 1}/{len(implemented)}: {spec.get('title', '?')}",
                 progress=progress)

            current_tests = None
            test_passed = False

            for refinement in range(config.max_test_refinements + 1):
                try:
                    if refinement == 0:
                        current_tests = generate_tests(spec, impl, analysis, client)
                    else:
                        feedback_spec = dict(spec)
                        feedback_spec["_test_feedback"] = test_score_result.get("feedback", "")
                        feedback_spec["_missing_tests"] = test_score_result.get("missing_tests", [])
                        feedback_spec["_weak_tests"] = test_score_result.get("weak_tests", [])
                        current_tests = generate_tests(feedback_spec, impl, analysis, client)
                        total_refinements += 1

                    ft_count = len(current_tests.get("feature_tests", []))
                    rt_count = len(current_tests.get("regression_tests", []))

                    try:
                        test_score_result = score_tests(spec, impl, current_tests, scorer_client)
                        test_overall = test_score_result.get("overall_score", 0)
                        test_passed = test_score_result.get("passed",
                                                            test_overall >= config.test_quality_threshold)

                        if test_passed:
                            current_tests["test_quality_score"] = test_score_result
                            emit("tester", "progress",
                                 f"Task {i + 1}: PASSED test sufficiency ({test_overall:.2f}) "
                                 f"-- {ft_count} feature, {rt_count} regression",
                                 progress=progress)
                            break

                        if refinement < config.max_test_refinements:
                            emit("tester", "progress",
                                 f"Task {i + 1}: FAILED test sufficiency ({test_overall:.2f}) "
                                 f"-- refining ({refinement + 1}/{config.max_test_refinements})",
                                 progress=progress)
                        else:
                            current_tests["test_quality_score"] = test_score_result
                            emit("tester", "progress",
                                 f"Task {i + 1}: test score {test_overall:.2f} after "
                                 f"{config.max_test_refinements} refinements "
                                 f"-- {ft_count} feature, {rt_count} regression",
                                 progress=progress)

                    except Exception as score_exc:
                        logger.warning("Test scorer error for task %d: %s", i + 1, score_exc)
                        current_tests["test_quality_score"] = {
                            "overall_score": 0, "passed": False,
                            "error": str(score_exc),
                        }
                        break

                except Exception as exc:
                    emit("tester", "error",
                         f"Tester failed for task {i + 1}: {exc}")
                    logger.warning("Tester failed for %s: %s", spec.get("title"), exc)
                    current_tests = {
                        "feature_tests": [], "regression_tests": [],
                        "test_notes": f"Error: {exc}", "coverage_summary": {},
                    }
                    break

            spec["tests"] = current_tests
            tested.append(spec)

        test_passed_count = sum(
            1 for t in tested
            if t.get("tests", {}).get("test_quality_score", {}).get("passed", False)
        )
        emit("tester", "completed",
             f"Generated tests for {len(tested)} tasks "
             f"({test_passed_count} passed sufficiency, {total_refinements} refinements)",
             progress=1.0)
        stage_time = time.time() - t6
        result.stages["tester"] = {
            "time": round(stage_time, 1),
            "tested": len(tested),
            "passed_sufficiency": test_passed_count,
            "refinements": total_refinements,
        }
        save_checkpoint("tester", {"tested": tested}, stage_time)

    # ── Stage 7: Validator (4-gate sandbox execution) ─────────
    if config.validate and config.repo_path and tested:
        validatable = [
            t for t in tested
            if t.get("implementation", {}).get("files")
            and t.get("tests", {}).get("feature_tests")
        ]

        if validatable:
            emit("validator", "started",
                 f"Validating {len(validatable)} task packages (4-gate sandbox)")
            t7 = time.time()

            try:
                from app.sandbox import create_executor, TaskValidator, ValidationEvent

                executor = create_executor(
                    use_docker=config.use_docker,
                    language=_detect_primary_language(analysis),
                    timeout=config.validator_timeout,
                )
                validator = TaskValidator(executor=executor, analysis=analysis)

                certified_count = 0
                for i, task_pkg in enumerate(tested):
                    if task_pkg not in validatable:
                        task_pkg["validation"] = {
                            "certified": False,
                            "skipped": True,
                            "skip_reason": "Missing implementation or tests",
                            "gates": [],
                        }
                        continue

                    progress = (i + 1) / len(tested)
                    emit("validator", "progress",
                         f"Validating task {i + 1}/{len(tested)}: "
                         f"{task_pkg.get('title', '?')}",
                         progress=progress)

                    def _on_validation_event(evt: ValidationEvent):
                        gate_label = evt.gate.replace("_", " ").title()
                        emit("validator", "progress",
                             f"Task {evt.task_index + 1} Gate [{gate_label}]: {evt.message}",
                             progress=progress)

                    vr = validator.validate_task(
                        repo_path=config.repo_path,
                        task=task_pkg,
                        task_index=i,
                        on_event=_on_validation_event,
                    )

                    task_pkg["validation"] = {
                        "certified": vr.certified,
                        "skipped": vr.skipped,
                        "skip_reason": vr.skip_reason,
                        "total_duration_ms": vr.total_duration_ms,
                        "gates": [
                            {
                                "gate": g.gate,
                                "gate_number": g.gate_number,
                                "passed": g.passed,
                                "duration_ms": g.duration_ms,
                                "output": g.output[:2000],
                                "details": g.details,
                            }
                            for g in vr.gates
                        ],
                    }
                    if vr.certified:
                        certified_count += 1

                    status = "CERTIFIED" if vr.certified else "FAILED"
                    emit("validator", "progress",
                         f"Task {i + 1}: {status} "
                         f"({len(vr.gates)}/4 gates passed)",
                         progress=progress)

                emit("validator", "completed",
                     f"Validation complete: {certified_count}/{len(tested)} "
                     f"tasks certified",
                     progress=1.0)
                result.stages["validator"] = {
                    "time": round(time.time() - t7, 1),
                    "validated": len(validatable),
                    "certified": certified_count,
                }

            except Exception as exc:
                emit("validator", "error", f"Validator failed: {exc}")
                logger.exception("Validator stage failed")
                result.stages["validator"] = {
                    "time": round(time.time() - t7, 1),
                    "error": str(exc),
                }
        else:
            emit("validator", "completed",
                 "No tasks have both implementation and tests — skipping validation",
                 progress=1.0)
            result.stages["validator"] = {"time": 0, "skipped": True}
    elif not config.validate:
        for t in tested:
            t["validation"] = {
                "certified": False, "skipped": True,
                "skip_reason": "Validation disabled", "gates": [],
            }
        result.stages["validator"] = {"time": 0, "skipped": True}
    elif not config.repo_path:
        for t in tested:
            t["validation"] = {
                "certified": False, "skipped": True,
                "skip_reason": "No repository path provided", "gates": [],
            }
        result.stages["validator"] = {"time": 0, "skipped": True,
                                       "reason": "no_repo_path"}

    # ── Finalize ────────────────────────────────────────────────
    result.tasks = tested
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


def _detect_primary_language(analysis: dict) -> str:
    """Return the primary language from the analysis breakdown."""
    breakdown = analysis.get("language_breakdown", {})
    if not breakdown:
        return "python"
    return max(breakdown, key=lambda k: breakdown[k]).lower()
