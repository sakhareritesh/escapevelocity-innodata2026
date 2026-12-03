"""Pipeline orchestrator.

    Architect -> MMR diversity -> Specifier -> Quality Scorer      (spec stage, cheap model)
    -> Builder per task: Implementer -> Tester -> Docker calibration
       -> Repair (from real pytest output) -> Mutation testing     (build stage)

The run oversamples candidates and builds them in waves until ``harbor_target``
tasks are proven valid in Docker, the candidates run out, or the budget cap
would be passed.
"""

from __future__ import annotations

import logging
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from escapevelocity.specnorm import normalize_spec

from .architect import select_tasks
from .budget import BudgetExceeded, CostGuard
from .claude_client import ClaudeClient
from .llm_client import create_client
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
    progress: float = 0.0


@dataclass
class PipelineConfig:
    num_tasks: int = 5
    harbor_target: int = 5
    oversample: int = 3              # extra candidates kept as spares
    mmr_lambda: float = 0.6
    quality_threshold: float = 0.6
    max_regenerations: int = 1
    model: str = "claude-haiku-5-5"
    scorer_model: str = "claude-haiku-5-5"
    implementer_model: str | None = "claude-sonnet-5-5"
    provider: str = "claude"
    scorer_provider: str | None = None
    scorer_api_key: str | None = None
    repo_path: str = ""
    validate: bool = True            # build + prove tasks in Docker
    repo_key: str = ""               # starter repo config (click / zod / jsoncpp)
    base_commit: str = ""            # full 40-char SHA
    work_dir: str = ""               # staging area for candidate packages
    build_workers: int = 3
    max_repairs: int = 2
    min_fail_to_pass: int = 3
    max_mutants: int = 6
    cost_limit_usd: float = 0.45
    resume: dict | None = None       # saved `ev generate --output` payload to continue from
    recheck: bool = False            # with resume: re-prove saved tasks in Docker (no model calls)
    use_docker: bool = True          # kept for CLI compatibility


@dataclass
class PipelineResult:
    tasks: list[dict] = field(default_factory=list)        # proven tasks, best first
    candidates: list[dict] = field(default_factory=list)   # everything that was specified
    token_usage: dict = field(default_factory=dict)
    total_time: float = 0.0
    stages: dict = field(default_factory=dict)
    stopped_reason: str = ""
    prior_cost_usd: float = 0.0                              # spend of a resumed earlier run
    prior_models: dict = field(default_factory=dict)         # model usage of that earlier run


def _make_client(provider: str, api_key: str, model: str):
    if provider == "claude":
        return ClaudeClient(api_key=api_key, model=model)
    return create_client(provider, api_key, model=model)


def run_pipeline(
    analysis: dict,
    api_key: str,
    config: PipelineConfig | None = None,
    on_event: Callable[[PipelineEvent], None] | None = None,
) -> PipelineResult:
    config = config or PipelineConfig()

    def emit(stage: str, status: str, message: str, **kw):
        if on_event:
            on_event(PipelineEvent(stage=stage, status=status, message=message, **kw))

    # ── Clients and budget ──────────────────────────────────────
    client = _make_client(config.provider, api_key, config.model)
    scorer_provider = config.scorer_provider or config.provider
    if scorer_provider == config.provider and config.scorer_model == config.model:
        scorer_client = client
    else:
        scorer_client = _make_client(scorer_provider, config.scorer_api_key or api_key, config.scorer_model)
    impl_model = config.implementer_model or config.model
    impl_client = client if impl_model == config.model else _make_client(config.provider, api_key, impl_model)

    clients: list = []
    for c in (client, scorer_client, impl_client):
        if all(c is not x for x in clients):
            clients.append(c)
    guard = CostGuard(config.cost_limit_usd, clients)

    roles: dict[int, list[str]] = {}
    def add_role(c, role):
        roles.setdefault(id(c), [])
        if role not in roles[id(c)]:
            roles[id(c)].append(role)

    result = PipelineResult()
    t_start = time.time()
    target = max(1, config.harbor_target)
    n_candidates = target + max(0, config.oversample)
    models_used = {
        "architect": config.model, "specifier": config.model, "scorer": config.scorer_model,
        "implementer": impl_model, "tester": config.model,
        "repair": impl_model if impl_model == config.model else f"{config.model} (tests) / {impl_model} (code)",
    }

    try:
        if not config.resume:
            # ── Stage 1: Architect ──────────────────────────────────
            ep_count = analysis.get("extension_point_count", 0)
            emit("architect", "started",
                 f"Reading {ep_count} ranked extension points and the public API")
            t1 = time.time()
            add_role(client, "Architect")
            candidates = select_tasks(
                analysis, client, num_tasks=min(n_candidates + 4, max(n_candidates, ep_count)),
                repo_path=config.repo_path, guard=guard,
            )
            emit("architect", "completed", f"Proposed {len(candidates)} feature ideas", progress=1.0)
            result.stages["architect"] = {"time": round(time.time() - t1, 1), "candidates": len(candidates),
                                          "upstream_check": analysis.get("_upstream", {})}
            up = analysis.get("_upstream") or {}
            if up.get("checked"):
                emit("architect", "progress",
                     f"Novelty: excluded {up.get('commits_after_base', 0)} upstream commits after the base "
                     f"({up.get('ref')} @ {str(up.get('ref_sha', ''))[:8]})")
            if not candidates:
                result.stopped_reason = "architect returned no candidates"
                return result

            # ── Stage 2: MMR diversity ──────────────────────────────
            emit("mmr", "started", f"Picking {n_candidates} diverse candidates (lambda={config.mmr_lambda})")
            t2 = time.time()
            ep_scores = {
                f"{ep.get('file', '')}:{ep.get('name', '')}": ep.get("score", 0.5)
                for ep in analysis.get("extension_points", [])
            }
            for c in candidates:
                c["score"] = ep_scores.get(f"{c.get('target_file', '')}:{c.get('target_name', '')}", 0.5)
            diverse = mmr_select(candidates, k=n_candidates, lambda_=config.mmr_lambda)
            for c in diverse:
                emit("mmr", "progress", f"{c.get('title', '?')}  [{c.get('difficulty', '?')}]")
            emit("mmr", "completed", f"Selected {len(diverse)} diverse candidates", progress=1.0)
            result.stages["mmr"] = {"time": round(time.time() - t2, 1), "selected": len(diverse)}

            # ── Stage 3+4: Specifier and Scorer (parallel per task) ─
            emit("specifier", "started",
                 f"Writing source-grounded specs for {len(diverse)} candidates (in parallel)")
            t3 = time.time()
            add_role(client, "Specifier")
            add_role(scorer_client, "Scorer")

            def spec_and_score(i_task):
                i, task = i_task
                spec = generate_spec(task, analysis, client, config.repo_path, guard, f"C{i + 1} specifier")
                if spec.get("already_exists"):
                    spec["rejected_reason"] = "feature already exists: " + str(spec.get("novelty_note", ""))[:200]
                    spec["quality_score"] = {"overall_score": 0.0, "passed": False,
                                             "feedback": spec["rejected_reason"]}
                    return spec
                score = score_task(spec, scorer_client, guard, f"C{i + 1} scorer", config.quality_threshold)
                for _ in range(config.max_regenerations):
                    if score.get("passed"):
                        break
                    retry = dict(task, _regen_feedback=score.get("feedback", ""),
                                 _regen_suggestions=score.get("suggestions", []))
                    spec = generate_spec(retry, analysis, client, config.repo_path, guard, f"C{i + 1} specifier")
                    score = score_task(spec, scorer_client, guard, f"C{i + 1} scorer", config.quality_threshold)
                spec["quality_score"] = score
                return spec

            specs: list[dict] = []
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [pool.submit(spec_and_score, it) for it in enumerate(diverse)]
                for fut in futures:
                    try:
                        spec = fut.result()
                    except BudgetExceeded as exc:
                        emit("specifier", "error", str(exc))
                        continue
                    except Exception as exc:
                        emit("specifier", "error", f"spec failed: {exc}")
                        logger.warning("spec failed: %s", exc)
                        continue
                    q = spec["quality_score"]
                    if spec.get("rejected_reason"):
                        emit("scorer", "progress", f"FAILED  novelty: already in click  {spec.get('title', '?')}")
                    else:
                        mark = "PASSED" if q.get("passed") else "FAILED"
                        emit("scorer", "progress",
                             f"{mark} {q.get('overall_score', 0):.2f}  {spec.get('title', '?')}")
                    specs.append(spec)

            specs.sort(key=lambda s: (bool(s["quality_score"].get("passed")),
                                      s["quality_score"].get("overall_score", 0)), reverse=True)
            passed = [s for s in specs if s["quality_score"].get("passed")]
            emit("scorer", "completed",
                 f"{len(passed)}/{len(specs)} specs passed the quality gate", progress=1.0)
            result.stages["specifier"] = {"time": round(time.time() - t3, 1), "specs": len(specs)}
            result.stages["scorer"] = {"validated": len(specs), "passed": len(passed)}
            for s in specs:
                s["_models"] = models_used
            result.candidates = specs
        else:
            # Resume a saved run: reuse its specified candidates and proven tasks,
            # and only build what is still missing (no new planning calls).
            specs = [normalize_spec(s) for s in (config.resume.get("candidates") or [])]
            passed = [s for s in specs if (s.get("quality_score") or {}).get("passed")]
            prior = float((config.resume.get("token_usage") or {}).get("estimated_cost_usd") or 0)
            result.prior_cost_usd = round(prior + float(config.resume.get("prior_cost_usd") or 0), 4)
            result.prior_models = _merge_models(
                (config.resume.get("token_usage") or {}).get("models") or {},
                config.resume.get("prior_models") or {},
            )
            result.candidates = specs
            done = sum(1 for s in specs if (s.get("harbor") or {}).get("valid"))
            emit("resume", "started",
                 f"Resuming a saved run: {len(specs)} specified candidates, {done} already proven in Docker "
                 f"(earlier spend ${result.prior_cost_usd:.4f})")
            emit("resume", "completed", "Planning stages skipped; their results are reused", progress=1.0)
            result.stages["resume"] = {
                "candidates": len(specs), "already_valid": done, "prior_cost_usd": result.prior_cost_usd,
                "upstream_check": ((config.resume.get("stages") or {}).get("architect") or {}).get("upstream_check")
                or ((config.resume.get("stages") or {}).get("resume") or {}).get("upstream_check") or {},
            }

        if not config.validate:
            result.tasks = passed[:target]
            return result

        # ── Stage 5: Build and prove in Docker ──────────────────
        from escapevelocity.harbor.docker_validator import DockerValidator, docker_available
        from escapevelocity.harbor.repos import get_repo_config

        from .builder import BuildSettings, build_task

        if not docker_available():
            raise RuntimeError("Docker is not running; it is required to validate tasks")
        repo = get_repo_config(config.repo_key)
        validator = DockerValidator(repo, config.base_commit)
        emit("docker", "started", f"Task environment image {validator.image}")
        t_img = time.time()
        built = validator.ensure_image()
        emit("docker", "completed",
             f"Image ready ({'built in %.0fs' % built if built else 'cached'})", progress=1.0)
        result.stages["docker"] = {"time": round(time.time() - t_img, 1), "image": validator.image}

        work_dir = Path(config.work_dir or tempfile.mkdtemp(prefix="ev-stage-"))
        work_dir.mkdir(parents=True, exist_ok=True)
        add_role(impl_client, "Implementer + Repair")
        add_role(client, "Tester")
        settings = BuildSettings(
            repo_path=config.repo_path, repo=repo, base_commit=config.base_commit,
            validator=validator, impl_client=impl_client, test_client=client,
            guard=guard, work_dir=work_dir, max_repairs=config.max_repairs,
            min_fail_to_pass=config.min_fail_to_pass, max_mutants=config.max_mutants,
            log=lambda msg: emit("build", "progress", msg),
        )

        valid: list[dict] = [s for s in specs if (s.get("harbor") or {}).get("valid")]
        label_base = sum(1 for s in specs if s.get("harbor") and not _skipped_for_budget(s))
        novel = [s for s in specs if not s.get("rejected_reason") and _buildable(s)]
        pool_specs = _spread_targets([s for s in novel if s["quality_score"].get("passed")] or novel)
        emit("build", "started",
             f"Building and proving up to {target} tasks in Docker "
             f"({len(pool_specs)} candidates, budget cap ${config.cost_limit_usd:.2f})")
        t5 = time.time()
        if config.recheck and valid:
            emit("build", "progress",
                 f"Recheck: re-proving {len(valid)} saved tasks in Docker with the current rules (no model calls)")
            rs = settings.for_recheck()
            labels = [f"T{i + 1}" for i in range(len(valid))]
            with ThreadPoolExecutor(max_workers=max(1, config.build_workers)) as pool:
                outcomes = list(pool.map(lambda lt: build_task(lt[1], lt[0], rs, reuse=True), zip(labels, valid)))
            still: list[dict] = []
            for lb, task, h in zip(labels, valid, outcomes):
                if h.get("valid"):
                    still.append(task)
                    emit("build", "progress", f"{lb} PASSED  re-proven: {task.get('title', '?')}")
                else:
                    emit("build", "progress", f"{lb} FAILED  recheck: {h.get('reason', '?')[:140]}")
            valid = still
            result.stages["recheck"] = {"rechecked": len(labels), "still_valid": len(still)}
        tried = 0
        wave = 0
        while len(valid) < target and tried < len(pool_specs):
            need = target - len(valid)
            batch = pool_specs[tried: tried + need]
            if not guard.can_afford(0.03):
                result.stopped_reason = "budget cap reached before all tasks were built"
                emit("build", "error", result.stopped_reason)
                break
            wave += 1
            labels = [f"T{label_base + tried + i + 1}" for i in range(len(batch))]
            emit("build", "progress",
                 f"Wave {wave}: " + ", ".join(f"{lb} {t.get('title', '?')}" for lb, t in zip(labels, batch)))
            tried += len(batch)
            with ThreadPoolExecutor(max_workers=max(1, config.build_workers)) as pool:
                outcomes = list(pool.map(lambda lt: build_task(lt[1], lt[0], settings), zip(labels, batch)))
            for lb, task, h in zip(labels, batch, outcomes):
                if h.get("valid"):
                    valid.append(task)
                    emit("build", "progress", f"{lb} PASSED  {task.get('title', '?')}")
                else:
                    emit("build", "progress", f"{lb} FAILED  {h.get('reason', '?')[:140]}")

        emit("build", "completed",
             f"{len(valid)}/{target} tasks proven in Docker ({tried} candidates built)", progress=1.0)
        result.stages["build"] = {
            "time": round(time.time() - t5, 1),
            "built": tried,
            "valid": len(valid),
            "repairs": sum(t.get("harbor", {}).get("repairs", 0) for t in pool_specs[:tried]),
            "work_dir": str(work_dir),
        }
        result.tasks = valid[:target]

    except BudgetExceeded as exc:
        result.stopped_reason = str(exc)
        emit("budget", "error", f"Stopped by the budget cap: {exc}")
    finally:
        result.total_time = round(time.time() - t_start, 1)
        result.token_usage = _usage(clients, roles, guard)
    return result


def _merge_models(*tables: dict) -> dict:
    """Sum per-model usage across the runs of a resume chain."""
    out: dict[str, dict] = {}
    for table in tables:
        for name, m in (table or {}).items():
            e = out.setdefault(name, {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "calls": 0, "role": ""})
            e["input_tokens"] += int(m.get("input_tokens") or 0)
            e["output_tokens"] += int(m.get("output_tokens") or 0)
            e["cost_usd"] = round(e["cost_usd"] + float(m.get("cost_usd") or 0), 4)
            e["calls"] += int(m.get("calls") or 0)
            roles = [r for r in (e["role"].split(" + ") + str(m.get("role", "")).split(" + ")) if r]
            e["role"] = " + ".join(dict.fromkeys(roles))
    return out


def _skipped_for_budget(spec: dict) -> bool:
    return str((spec.get("harbor") or {}).get("reason", "")).startswith("budget")


def _buildable(spec: dict) -> bool:
    """Not built yet, or skipped earlier only because the budget ran out."""
    h = spec.get("harbor") or {}
    return not h or (not h.get("valid") and _skipped_for_budget(spec))


def _spread_targets(specs: list[dict], per_file: int = 2) -> list[dict]:
    """Best-first order, but no more than ``per_file`` tasks on the same target file
    ahead of candidates from other files, so the built tasks cover different code."""
    first, later, counts = [], [], {}
    for s in specs:
        f = s.get("target_file", "")
        if counts.get(f, 0) < per_file:
            counts[f] = counts.get(f, 0) + 1
            first.append(s)
        else:
            later.append(s)
    return first + later


def _usage(clients: list, roles: dict, guard: CostGuard) -> dict:
    models: dict[str, dict] = {}
    for c in clients:
        name = getattr(c, "model", "model")
        entry = models.setdefault(name, {
            "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "calls": 0, "role": "",
        })
        entry["input_tokens"] += c.usage.input_tokens + getattr(c.usage, "cache_read_tokens", 0) \
            + getattr(c.usage, "cache_creation_tokens", 0)
        entry["output_tokens"] += c.usage.output_tokens
        entry["cost_usd"] = round(entry["cost_usd"] + c.usage.estimated_cost, 4)
        entry["calls"] += getattr(c, "calls", 0)
        role = " + ".join(roles.get(id(c), []))
        entry["role"] = " + ".join(x for x in (entry["role"], role) if x)
    return {
        "input_tokens": sum(c.usage.input_tokens for c in clients),
        "output_tokens": sum(c.usage.output_tokens for c in clients),
        "cache_read_tokens": sum(getattr(c.usage, "cache_read_tokens", 0) for c in clients),
        "cache_creation_tokens": sum(getattr(c.usage, "cache_creation_tokens", 0) for c in clients),
        "estimated_cost_usd": round(sum(c.usage.estimated_cost for c in clients), 4),
        "cost_limit_usd": guard.limit,
        "models": models,
    }
