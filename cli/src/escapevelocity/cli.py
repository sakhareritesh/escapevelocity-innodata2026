"""EscapeVelocity CLI -- analyze any codebase from the terminal."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import typer
from rich.prompt import Prompt


_PROVIDER_ENV_KEYS = {
    "claude": "ANTHROPIC_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def _resolve_api_key(explicit_key: str | None, project_path: str, provider: str = "claude") -> str:
    """Resolve API key with priority: flag > env var > .env file.

    Returns the key string, or empty string if not found anywhere.
    """
    if explicit_key:
        return explicit_key

    env_var = _PROVIDER_ENV_KEYS.get(provider.lower(), "ANTHROPIC_API_KEY")
    env_key = os.environ.get(env_var, "")
    if env_key and not env_key.startswith("your-") and env_key != "placeholder":
        return env_key

    for candidate in _find_env_files(project_path):
        key = _read_key_from_env_file(candidate, env_var)
        if key:
            return key

    return ""


def _find_env_files(project_path: str) -> list[Path]:
    """Look for .env files in the project, common subdirs, and parent dirs."""
    candidates: list[Path] = []
    p = Path(project_path).resolve()

    env_in_project = p / ".env"
    if env_in_project.is_file():
        candidates.append(env_in_project)

    for subdir in ("backend", "server", "api", "src"):
        env = p / subdir / ".env"
        if env.is_file() and env not in candidates:
            candidates.append(env)

    current = p.parent
    for _ in range(10):
        env = current / ".env"
        if env.is_file() and env not in candidates:
            candidates.append(env)
        if (current / ".git").exists():
            break
        parent = current.parent
        if parent == current:
            break
        current = parent

    return candidates


def _read_key_from_env_file(env_path: Path, env_var: str = "ANTHROPIC_API_KEY") -> str:
    """Read an API key from a .env file without loading it globally."""
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() == env_var:
                value = value.strip().strip("'\"")
                if value and not value.startswith("your-") and value != "placeholder":
                    return value
    except OSError:
        pass
    return ""

from escapevelocity import __version__
from escapevelocity.display import (
    console,
    get_progress,
    print_banner,
    print_complexity,
    print_conventions,
    print_extension_points,
    print_git_info,
    print_languages,
    print_pipeline_banner,
    print_pipeline_event,
    print_pipeline_summary,
    print_project_info,
    print_push_error,
    print_push_success,
    print_stats,
    print_summary,
    print_task_package,
    print_validation_summary,
)

app = typer.Typer(
    name="ev",
    help="EscapeVelocity -- Autonomous Coding Task Factory. Analyze any codebase and generate validated coding tasks.",
    add_completion=False,
    no_args_is_help=True,
)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"[bold cyan]ev[/bold cyan] version {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", "-v", help="Show version and exit.", callback=_version_callback, is_eager=True,
    ),
) -> None:
    """EscapeVelocity CLI."""


@app.command()
def analyze(
    path: str = typer.Argument(".", help="Path to the project directory to analyze."),
    push: bool = typer.Option(False, "--push", "-p", help="Push results to the web dashboard after analysis."),
    output_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON instead of formatted display."),
    top: int = typer.Option(15, "--top", "-t", help="Number of top extension points to show."),
    commits: int = typer.Option(10, "--commits", "-c", help="Number of recent commits to show. Use 0 for all commits."),
    name: str = typer.Option(None, "--name", "-n", help="Project name. Defaults to directory name."),
) -> None:
    """Analyze a project directory.

    Runs the full Cartographer pipeline: AST parsing, dependency graph,
    call graph, complexity analysis, convention fingerprinting, and
    extension point detection across 12 languages.
    """
    project_path = Path(path).resolve()

    if not project_path.is_dir():
        console.print(f"[bold red]Error:[/bold red] '{path}' is not a directory.")
        raise typer.Exit(1)

    project_name = name or project_path.name

    if output_json:
        _run_analysis_json(str(project_path), project_name, push, commits)
    else:
        _run_analysis_rich(str(project_path), project_name, push, top, commits)


def _run_analysis_rich(project_path: str, project_name: str, push: bool, top: int, commits: int = 10) -> None:
    print_banner()

    with get_progress() as progress:
        task = progress.add_task("[cyan]Scanning project files...", total=6)

        progress.update(task, description="[cyan]Parsing source files (tree-sitter AST)...")
        from escapevelocity.analysis.parser import parse_repository
        t0 = time.time()
        modules = parse_repository(project_path)
        progress.advance(task)

        progress.update(task, description="[cyan]Building dependency graph...")
        from escapevelocity.analysis.graphs import build_dependency_graph, build_call_graph
        dep_graph = build_dependency_graph(modules)
        progress.advance(task)

        progress.update(task, description="[cyan]Building call graph...")
        call_graph = build_call_graph(modules)
        progress.advance(task)

        progress.update(task, description="[cyan]Computing complexity metrics...")
        from escapevelocity.analysis.complexity import compute_file_complexity
        from escapevelocity.analysis.models import ComplexityScore
        complexity_map = {}
        for mod in modules:
            full_path = os.path.join(project_path, mod.file_path)
            try:
                with open(full_path, "rb") as f:
                    source = f.read()
                complexity_map[mod.file_path.replace("\\", "/")] = compute_file_complexity(source, mod.language)
            except (OSError, Exception):
                complexity_map[mod.file_path.replace("\\", "/")] = ComplexityScore(loc=mod.loc)
        progress.advance(task)

        progress.update(task, description="[cyan]Detecting conventions...")
        from escapevelocity.analysis.conventions import extract_conventions
        from escapevelocity.analysis.cartographer import _build_test_infra, _detect_languages, _count_total_files
        conventions = extract_conventions(project_path, modules)
        test_infra = _build_test_infra(project_path, modules)
        progress.advance(task)

        progress.update(task, description="[cyan]Scoring extension points...")
        from escapevelocity.analysis.extension_points import detect_extension_points
        extension_points = detect_extension_points(modules, dep_graph, call_graph, complexity_map, test_infra)
        progress.advance(task)

    elapsed = time.time() - t0
    language_breakdown = _detect_languages(project_path)
    total_files = _count_total_files(project_path)
    total_loc = sum(m.loc for m in modules)

    from escapevelocity.git_info import detect_git_info
    commit_limit = commits if commits > 0 else 999999
    git_info = detect_git_info(project_path, commit_limit=commit_limit)

    result = _build_result_dict(
        language_breakdown, modules, dep_graph, call_graph,
        extension_points, conventions, complexity_map, test_infra,
        total_files, total_loc, elapsed, git_info,
    )

    console.print()
    print_project_info(project_name, project_path, total_files)
    print_git_info(git_info)
    print_languages(language_breakdown)
    print_stats(
        total_files=total_files,
        modules_parsed=len(modules),
        total_loc=total_loc,
        dependency_edges=dep_graph.number_of_edges(),
        call_graph_edges=call_graph.number_of_edges(),
        extension_points=len(extension_points),
        test_count=test_infra.test_count,
        analysis_time=elapsed,
    )
    print_conventions(result.get("conventions", {}))
    print_complexity(result.get("complexity_summary", {}))
    print_extension_points(result.get("extension_points", []), limit=top)
    print_summary(result)

    if push:
        _do_push(project_name, project_path, result)


def _run_analysis_json(project_path: str, project_name: str, push: bool, commits: int = 10) -> None:
    from escapevelocity.analysis.cartographer import analyze_repository
    from escapevelocity.git_info import detect_git_info
    import time

    t0 = time.time()
    codemap = analyze_repository(project_path)
    elapsed = time.time() - t0

    result = codemap.to_dict()
    result["analysis_time_seconds"] = round(elapsed, 2)
    result["project_name"] = project_name
    result["project_path"] = project_path

    commit_limit = commits if commits > 0 else 999999
    git_info = detect_git_info(project_path, commit_limit=commit_limit)
    if git_info.is_git_repo:
        result["git"] = {
            "head_sha": git_info.head_sha,
            "branch": git_info.branch,
            "remote_url": git_info.remote_url,
            "total_commits": git_info.total_commits,
            "dirty": git_info.dirty,
            "recent_commits": [
                {"sha": c.sha, "sha_short": c.sha_short, "message": c.message, "author": c.author, "date": c.date}
                for c in git_info.recent_commits
            ],
        }

    print(json.dumps(result, indent=2, default=str))

    if push:
        _do_push(project_name, project_path, result)


@app.command()
def generate(
    path: str = typer.Argument(".", help="Path to the project directory."),
    num_tasks: int = typer.Option(5, "--tasks", "-t", help="Number of validated tasks to produce."),
    output_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON instead of formatted display."),
    provider: str = typer.Option(
        "claude", "--provider", "-p",
        help="LLM provider: claude, gemini, groq, deepseek, openrouter.",
    ),
    model: str = typer.Option("", "--model", "-m", help="Model for the planning agents (defaults per provider)."),
    scorer_provider: str = typer.Option("", "--scorer-provider", help="Provider for the scorer (defaults to main provider)."),
    api_key: str = typer.Option(None, "--api-key", "-k", help="API key (or set via env var)."),
    mmr_lambda: float = typer.Option(0.6, "--lambda", "-l", help="MMR diversity weight (0=max diversity, 1=max relevance)."),
    output_file: str = typer.Option(None, "--output", "-o", help="Save the full pipeline result to a JSON file."),
    skip_validation: bool = typer.Option(False, "--skip-validation", help="Only write specs; do not build or prove tasks in Docker."),
    docker: bool = typer.Option(True, "--docker/--no-docker", hidden=True),
    harbor: str = typer.Option(None, "--harbor", help="Export proven tasks as Harbor packages to this directory."),
    repo: str = typer.Option(None, "--repo", "-r", help="Starter repo: click (also zod, jsoncpp configs)."),
    commit: str = typer.Option(None, "--commit", help="Base commit (default: HEAD of the repository)."),
    budget: float = typer.Option(0.45, "--budget", help="Hard API spending cap in USD for this run."),
    oversample: int = typer.Option(3, "--oversample", help="Extra candidates kept as spares if a task fails validation."),
    workers: int = typer.Option(3, "--workers", help="Tasks built and validated in parallel."),
    work_dir: str = typer.Option(None, "--work-dir", help="Keep candidate packages here (default: temp dir)."),
    recheck: bool = typer.Option(False, "--recheck", help="With --resume: re-prove the saved tasks in Docker under the current rules before building more (no model calls)."),
    resume: str = typer.Option(None, "--resume", help="Continue a saved run (--output JSON): reuse its specs and proven tasks, build only what is missing."),
) -> None:
    """Generate feature-development tasks from a repository and prove them in Docker.

    Pipeline: Cartographer -> Architect -> MMR -> Specifier -> Scorer ->
    Implementer -> Tester -> Docker calibration -> Repair -> Mutation testing.

    For the Innodata hackathon (Harbor task packages):

        ev generate ./click --repo click --harbor ./harbor_output

    API key priority: --api-key flag > <PROVIDER>_API_KEY env var > .env file.
    """
    project_path = Path(path).resolve()

    if not project_path.is_dir():
        console.print(f"[bold red]Error:[/bold red] '{path}' is not a directory.")
        raise typer.Exit(1)

    if (harbor or not skip_validation) and not repo:
        console.print(
            "[bold red]Error:[/bold red] --repo is required to build and validate tasks.\n"
            "  Use [bold]--repo click[/bold], or [bold]--skip-validation[/bold] for specs only."
        )
        raise typer.Exit(1)

    resolved_key = _resolve_api_key(api_key, str(project_path), provider)
    env_var = _PROVIDER_ENV_KEYS.get(provider.lower(), "ANTHROPIC_API_KEY")
    if not resolved_key and resume and recheck:
        # Re-proving a saved run needs Docker only. Without a key no model call is
        # possible, so the budget is closed and nothing new is built.
        resolved_key = "no-api-key"
        budget = 1e-9
        console.print("  [dim]No API key: re-proving the saved tasks only (no model calls).[/dim]")
    if not resolved_key:
        console.print(
            f"[bold red]Error:[/bold red] No API key found for provider '{provider}'.\n\n"
            f"  Provide it in any of these ways (checked in order):\n"
            f"  [bold]1.[/bold] Pass [bold]--api-key YOUR_KEY[/bold] flag\n"
            f"  [bold]2.[/bold] Set [bold]{env_var}[/bold] environment variable\n"
            f"  [bold]3.[/bold] Add [bold]{env_var}=...[/bold] to a .env file in your project\n"
        )
        raise typer.Exit(1)

    actual_scorer_provider = scorer_provider or provider
    scorer_key = resolved_key
    if actual_scorer_provider != provider:
        scorer_key = _resolve_api_key(None, str(project_path), actual_scorer_provider)
        if not scorer_key:
            scorer_env = _PROVIDER_ENV_KEYS.get(actual_scorer_provider.lower(), "")
            console.print(
                f"[bold red]Error:[/bold red] No API key for scorer provider '{actual_scorer_provider}'.\n"
                f"  Set [bold]{scorer_env}[/bold] env var or in .env file."
            )
            raise typer.Exit(1)

    base_commit = ""
    if repo:
        try:
            base_commit = _resolve_base_commit(str(project_path), commit)
        except RuntimeError as exc:
            console.print(f"[bold red]Error:[/bold red] {exc}")
            raise typer.Exit(1)

    resume_data = None
    if resume:
        try:
            resume_data = json.loads(Path(resume).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            console.print(f"[bold red]Error:[/bold red] cannot read --resume file: {exc}")
            raise typer.Exit(1)
        if base_commit and resume_data.get("base_commit") != base_commit:
            console.print("[bold red]Error:[/bold red] the saved run used a different base commit.")
            raise typer.Exit(1)

    opts = {
        "resume": resume_data,
        "recheck": recheck,
        "provider": provider,
        "scorer_provider": actual_scorer_provider,
        "scorer_key": scorer_key if actual_scorer_provider != provider else None,
        "validate": not skip_validation,
        "harbor_dir": harbor,
        "harbor_repo": repo,
        "base_commit": base_commit,
        "budget": budget,
        "oversample": oversample,
        "workers": workers,
        "work_dir": work_dir,
    }

    if output_json:
        _run_generate_json(str(project_path), resolved_key, num_tasks, model, mmr_lambda, **opts)
    else:
        _run_generate_rich(str(project_path), resolved_key, num_tasks, model, mmr_lambda, output_file, **opts)


def _resolve_base_commit(project_path: str, commit: str | None) -> str:
    """Full 40-character SHA of the base commit; the working tree must match it."""
    import subprocess

    def git(*args: str) -> str:
        proc = subprocess.run(["git", "-C", project_path, *args], capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout.strip()

    sha = git("rev-parse", "--verify", f"{commit or 'HEAD'}^{{commit}}")
    head = git("rev-parse", "HEAD")
    if sha != head:
        raise RuntimeError(
            f"base commit {sha[:12]} is not checked out (HEAD is {head[:12]}). "
            f"Run: git -C {project_path} checkout {sha}"
        )
    dirty = git("status", "--porcelain", "--untracked-files=no")
    if dirty:
        raise RuntimeError(
            "the repository has uncommitted changes; tasks must start from a clean commit.\n"
            + dirty[:500]
        )
    return sha


_PROVIDER_DEFAULTS = {
    # (planning model, scorer model, implementer/repair model)
    "claude": ("claude-haiku-5-5", "claude-haiku-5-5", "claude-sonnet-5-5"),
    "gemini": ("gemini-2.5-flash", "gemini-2.5-flash", None),
    "groq": ("openai/gpt-oss-120b", "openai/gpt-oss-120b", None),
    "deepseek": ("deepseek-chat", "deepseek-chat", None),
    "openrouter": ("auto", "auto", None),
}


def _pipeline_config(project_path: str, num_tasks: int, model: str, mmr_lambda: float, **opts):
    from escapevelocity.pipeline import PipelineConfig

    provider = opts["provider"]
    defaults = _PROVIDER_DEFAULTS.get(provider, _PROVIDER_DEFAULTS["claude"])
    scorer_defaults = _PROVIDER_DEFAULTS.get(opts["scorer_provider"], defaults)
    return PipelineConfig(
        num_tasks=num_tasks,
        harbor_target=max(num_tasks, 5) if opts.get("harbor_dir") else num_tasks,
        oversample=opts.get("oversample", 3),
        mmr_lambda=mmr_lambda,
        model=model or defaults[0],
        scorer_model=scorer_defaults[1],
        implementer_model=defaults[2],
        provider=provider,
        scorer_provider=opts["scorer_provider"],
        scorer_api_key=opts.get("scorer_key"),
        repo_path=project_path,
        validate=opts.get("validate", True),
        repo_key=opts.get("harbor_repo") or "",
        base_commit=opts.get("base_commit", ""),
        work_dir=opts.get("work_dir") or "",
        build_workers=opts.get("workers", 3),
        cost_limit_usd=opts.get("budget", 0.45),
        resume=opts.get("resume"),
        recheck=bool(opts.get("recheck")),
    )


def _analyze_for_pipeline(project_path: str) -> dict:
    """Phase 1: Cartographer analysis with a progress bar."""
    with get_progress() as progress:
        task = progress.add_task("[cyan]Scanning project files...", total=6)

        progress.update(task, description="[cyan]Parsing source files (tree-sitter AST)...")
        from escapevelocity.analysis.parser import parse_repository
        t0 = time.time()
        modules = parse_repository(project_path)
        progress.advance(task)

        progress.update(task, description="[cyan]Building dependency graph...")
        from escapevelocity.analysis.graphs import build_dependency_graph, build_call_graph
        dep_graph = build_dependency_graph(modules)
        progress.advance(task)

        progress.update(task, description="[cyan]Building call graph...")
        call_graph = build_call_graph(modules)
        progress.advance(task)

        progress.update(task, description="[cyan]Computing complexity metrics...")
        from escapevelocity.analysis.complexity import compute_file_complexity
        from escapevelocity.analysis.models import ComplexityScore
        complexity_map = {}
        for mod in modules:
            full_path = os.path.join(project_path, mod.file_path)
            try:
                with open(full_path, "rb") as f:
                    source = f.read()
                complexity_map[mod.file_path.replace("\\", "/")] = compute_file_complexity(source, mod.language)
            except (OSError, Exception):
                complexity_map[mod.file_path.replace("\\", "/")] = ComplexityScore(loc=mod.loc)
        progress.advance(task)

        progress.update(task, description="[cyan]Detecting conventions...")
        from escapevelocity.analysis.conventions import extract_conventions
        from escapevelocity.analysis.cartographer import _build_test_infra, _detect_languages, _count_total_files
        conventions = extract_conventions(project_path, modules)
        test_infra = _build_test_infra(project_path, modules)
        progress.advance(task)

        progress.update(task, description="[cyan]Scoring extension points...")
        from escapevelocity.analysis.extension_points import detect_extension_points
        extension_points = detect_extension_points(modules, dep_graph, call_graph, complexity_map, test_infra)
        progress.advance(task)

    elapsed = time.time() - t0
    analysis = _build_result_dict(
        _detect_languages(project_path), modules, dep_graph, call_graph,
        extension_points, conventions, complexity_map, test_infra,
        _count_total_files(project_path), sum(m.loc for m in modules), elapsed,
    )
    console.print(
        f"  [bold green][OK][/bold green] Analysis complete -- "
        f"[bold]{len(modules)}[/bold] modules, "
        f"[bold]{analysis.get('extension_point_count', 0)}[/bold] extension points "
        f"in [bold]{elapsed:.1f}s[/bold]"
    )
    console.print()
    return analysis


def _run_generate_rich(
    project_path: str,
    api_key: str,
    num_tasks: int,
    model: str,
    mmr_lambda: float,
    output_file: str | None = None,
    **opts,
) -> None:
    from escapevelocity.pipeline import run_pipeline

    print_pipeline_banner()
    console.print("  [bold cyan]Phase 1/3[/bold cyan]  Cartographer analysis")
    console.print()
    analysis = _analyze_for_pipeline(project_path)

    config = _pipeline_config(project_path, num_tasks, model, mmr_lambda, **opts)
    console.print("  [bold cyan]Phase 2/3[/bold cyan]  Agent pipeline + Docker validation")
    console.print(
        f"  [dim]Planning: {config.model}  |  Implementer + repair: {config.implementer_model}  |  "
        f"Scorer: {config.scorer_model}[/dim]"
    )
    if config.validate:
        console.print(
            f"  [dim]Repo: {config.repo_key} @ {config.base_commit}  |  Target: {config.harbor_target} tasks "
            f"(+{config.oversample} spares)  |  Budget cap: ${config.cost_limit_usd:.2f}[/dim]"
        )
    console.print()

    result = run_pipeline(analysis=analysis, api_key=api_key, config=config, on_event=print_pipeline_event)

    console.print()
    console.rule("[bold]Proven Task Packages", style="cyan")
    console.print()
    shown = result.tasks if config.validate else result.tasks or result.candidates
    for i, task_pkg in enumerate(shown):
        print_task_package(task_pkg, i)

    print_pipeline_summary(result)
    if config.validate:
        print_validation_summary(result.tasks)

    if opts.get("harbor_dir"):   # export first: it records each task's package folder
        _export_harbor(result, project_path, opts["harbor_dir"], opts["harbor_repo"], config.base_commit, config)

    if output_file:
        out_path = Path(output_file)
        out_path.write_text(json.dumps(_result_payload(project_path, result, config), indent=2, default=str),
                            encoding="utf-8")
        console.print(f"  [bold green][OK][/bold green] Full result saved to [bold]{_rel(out_path)}[/bold]")
        console.print()


def _result_payload(project_path: str, result, config) -> dict:
    return {
        "project_name": Path(project_path).name,
        "repository": config.repo_key,
        "base_commit": config.base_commit,
        "tasks": result.tasks,
        "candidates": result.candidates,
        "token_usage": result.token_usage,
        "total_time": result.total_time,
        "stages": result.stages,
        "stopped_reason": result.stopped_reason,
        "prior_cost_usd": getattr(result, "prior_cost_usd", 0.0),
        "prior_models": getattr(result, "prior_models", {}),
    }


def _generation_report(result, config) -> tuple[dict, str]:
    """Per-candidate evidence: calibration attempts, repairs, mutation results."""
    rows = []
    for c in result.candidates:
        h = c.get("harbor") or {}
        budget_skip = str(h.get("reason", "")).startswith("budget")
        rows.append({
            "title": c.get("title"),
            "difficulty": c.get("difficulty"),
            "target": f"{c.get('target_file', '')}:{c.get('target_name', '')}",
            "spec_quality": (c.get("quality_score") or {}).get("overall_score"),
            "built": bool(h) and not budget_skip,
            "valid": bool(h.get("valid")),
            "reason": h.get("reason") or c.get("rejected_reason")
                      or ("not built (enough tasks were already proven)" if not h else ""),
            "repairs": h.get("repairs", 0),
            "calibration_attempts": h.get("attempts", []),
            "fail_to_pass": len(h.get("fail_to_pass", [])),
            "pass_to_pass": len(h.get("pass_to_pass", [])),
            "mutation": {k: v for k, v in (h.get("mutation") or {}).items() if k != "mutants"} or None,
            "mutants": (h.get("mutation") or {}).get("mutants", []),
            "harbor_dir": c.get("harbor_dir"),
        })
    usage = result.token_usage
    prior = float(getattr(result, "prior_cost_usd", 0.0) or 0.0)
    report = {
        "repository": config.repo_key,
        "base_commit": config.base_commit,
        "models": {k: v for k, v in usage.get("models", {}).items()},
        "cost_usd": usage.get("estimated_cost_usd"),
        "prior_cost_usd": prior,
        "prior_models": getattr(result, "prior_models", {}),
        "total_cost_usd": round(prior + (usage.get("estimated_cost_usd") or 0), 4),
        "cost_limit_usd": usage.get("cost_limit_usd"),
        "total_time_seconds": result.total_time,
        "stages": result.stages,
        "candidates": rows,
    }

    md = [
        "# EscapeVelocity generation report",
        "",
        f"Repository `{config.repo_key}` at `{config.base_commit}`. "
        f"API cost ${usage.get('estimated_cost_usd', 0):.4f} (cap ${usage.get('cost_limit_usd', 0):.2f}), "
        f"run time {result.total_time / 60:.1f} min."
        + (f" This run resumed an earlier run that cost ${prior:.4f}; total ${prior + usage.get('estimated_cost_usd', 0):.4f}."
           if prior else ""),
        "",
        _upstream_line(result.stages.get("architect", {}).get("upstream_check")
                       or result.stages.get("resume", {}).get("upstream_check") or {}),
        "",
        "| Candidate | Spec quality | Result | F2P | P2P | Repairs | Mutants killed | Note |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        m = r["mutation"] or {}
        killed = f"{m.get('killed')}/{m.get('total')}" if m.get("total") else ""
        reason = r["reason"] or ""
        status = ("VALID" if r["valid"] else "rejected" if r["built"]
                  else "rejected (spec)" if "already exists" in reason
                  else "skipped (budget)" if reason.startswith("budget") else "spare")
        quality = "" if r["spec_quality"] is None else r["spec_quality"]
        note = "" if r["valid"] else (r["reason"] or "")[:120].replace("|", "/")
        md.append(
            f"| {r['title']} | {quality} | {status} | {r['fail_to_pass'] or ''} | "
            f"{r['pass_to_pass'] or ''} | {r['repairs']} | {killed} | {note} |"
        )
    prior_models = getattr(result, "prior_models", {}) or {}
    md += ["", "Models (this run):" if prior_models else "Models:", ""]
    for name, m in usage.get("models", {}).items():
        md.append(f"- `{name}`: {m.get('role', '')} ({m.get('calls', 0)} calls, ${m.get('cost_usd', 0):.4f})")
    if prior_models:
        md += ["", "Models (earlier runs this one resumed):", ""]
        for name, m in prior_models.items():
            md.append(f"- `{name}`: {m.get('role', '')} ({m.get('calls', 0)} calls, ${m.get('cost_usd', 0):.4f})")
    return report, "\n".join(md) + "\n"


def _rel(path) -> str:
    """Path relative to the current directory when it is inside it (shorter output)."""
    try:
        rel = os.path.relpath(path)
        return rel if not rel.startswith("..") else str(path)
    except ValueError:   # different drive on Windows
        return str(path)


def _upstream_line(up: dict) -> str:
    if not up.get("checked"):
        return "Upstream novelty check: not run (no upstream branch in the local clone)."
    return (f"Upstream novelty check: the Architect was given the {up.get('commits_after_base', 0)} upstream "
            f"commits after the base commit ({up.get('ref')} @ `{str(up.get('ref_sha', ''))[:12]}`, "
            f"{up.get('ref_date', '')}) and told not to propose that work.")


def _export_harbor(result, project_path: str, harbor_dir: str, harbor_repo: str, base_commit: str, config) -> None:
    from escapevelocity.harbor import export_harbor_tasks, get_repo_config

    repo_config = get_repo_config(harbor_repo)
    console.print()
    console.rule("[bold]Harbor Export", style="magenta")
    console.print(f"  [dim]Repo: {repo_config.name}  |  base_commit: {base_commit}[/dim]")
    console.print(f"  [dim]Output: {_rel(harbor_dir)}[/dim]")
    console.print()

    created = export_harbor_tasks(
        tasks=result.tasks,
        repo_config=repo_config,
        base_commit=base_commit,
        output_dir=harbor_dir,
        repo_path=project_path,
    )
    report, md = _generation_report(result, config)
    out = Path(harbor_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "GENERATION_REPORT.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (out / "GENERATION_REPORT.md").write_text(md, encoding="utf-8")

    for task_dir in created:
        console.print(f"  [bold green][OK][/bold green] {_rel(task_dir)}")
    console.print(f"  [bold green][OK][/bold green] {_rel(out / 'GENERATION_REPORT.md')}")
    console.print()
    if created:
        console.print(f"  [bold green]Exported {len(created)} Harbor task packages.[/bold green]")
        console.print("  [bold cyan]Next:[/bold cyan] run the official validation matrix (nop + oracle):")
        console.print(f"    ev harbor-validate {_rel(harbor_dir)}")
    else:
        console.print("  [bold yellow]No task was proven in Docker, so nothing was exported.[/bold yellow]")
    console.print()


def _run_generate_json(
    project_path: str,
    api_key: str,
    num_tasks: int,
    model: str,
    mmr_lambda: float,
    **opts,
) -> None:
    from escapevelocity.analysis.cartographer import analyze_repository
    from escapevelocity.pipeline import run_pipeline

    codemap = analyze_repository(project_path)
    analysis = codemap.to_dict()
    analysis["project_path"] = project_path
    analysis["project_name"] = Path(project_path).name

    config = _pipeline_config(project_path, num_tasks, model, mmr_lambda, **opts)
    result = run_pipeline(analysis=analysis, api_key=api_key, config=config)
    print(json.dumps(_result_payload(project_path, result, config), indent=2, default=str))

    if opts.get("harbor_dir"):
        _export_harbor(result, project_path, opts["harbor_dir"], opts["harbor_repo"], config.base_commit, config)


@app.command(name="harbor-validate")
def harbor_validate(
    tasks_dir: str = typer.Argument(..., help="Directory of Harbor task packages (or a single task)."),
    jobs_dir: str = typer.Option("./harbor_jobs", "--jobs", help="Where Harbor writes job results."),
    concurrency: int = typer.Option(3, "--concurrency", "-n", help="Trials run concurrently."),
    agents: str = typer.Option("nop,oracle", "--agents", help="Comma-separated agents to run."),
    evidence_dir: str = typer.Option(
        "./evidence/harbor_validation", "--evidence",
        help="Copy the raw Harbor jobs here (absolute paths made relative) so they can be committed. Empty to skip.",
    ),
) -> None:
    """Run the official Harbor validation matrix on exported tasks.

    nop (no changes) must score 0.0 and oracle (reference patch) must score 1.0.
    Writes VALIDATION.md / VALIDATION.json next to the tasks and keeps the raw
    Harbor output (reward, grading, pytest log per trial) under --evidence.
    """
    import shutil
    from rich.panel import Panel
    from rich.table import Table

    from escapevelocity.harbor.runner import (
        archive_jobs, build_evidence, find_task_dirs, run_agent, write_evidence,
    )

    tasks = find_task_dirs(tasks_dir)
    if not tasks:
        console.print(f"[bold red]Error:[/bold red] no task.toml found under '{tasks_dir}'.")
        raise typer.Exit(1)
    if not shutil.which("harbor"):
        console.print("[bold red]Error:[/bold red] 'harbor' is not installed. Run: pip install \"harbor==0.25.*\"")
        raise typer.Exit(1)

    console.print()
    console.rule("[bold]Harbor validation matrix", style="magenta")
    console.print(f"  [dim]{len(tasks)} task(s) in {tasks_dir}  |  agents: {agents}[/dim]")
    console.print()

    runs = {}
    for agent in [a.strip() for a in agents.split(",") if a.strip()]:
        console.print(f"  [bold cyan]> harbor run -p {tasks_dir} -a {agent} -k 1 -n {concurrency}[/bold cyan]")
        runs[agent] = run_agent(tasks_dir, agent, jobs_dir, concurrency, stream=True)
        console.print(f"  [dim]{agent}: finished in {runs[agent].seconds:.0f}s -> {runs[agent].job_dir}[/dim]")
        console.print()

    archived = archive_jobs(runs, evidence_dir) if evidence_dir else {}
    evidence = build_evidence(tasks_dir, runs, archived)
    json_path, md_path = write_evidence(tasks_dir, evidence)

    table = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
    table.add_column("Task", min_width=40)
    table.add_column("F2P", justify="right")
    table.add_column("P2P", justify="right")
    table.add_column("nop", justify="right")
    table.add_column("oracle", justify="right")
    table.add_column("Result")
    for r in evidence["tasks"]:
        table.add_row(
            r["task"], str(r.get("f2p", "")), str(r.get("p2p", "")),
            str(r["nop_reward"]), str(r["oracle_reward"]),
            "[bold green]PASS[/bold green]" if r["pass"] else "[bold red]FAIL[/bold red]",
        )
    s = evidence["summary"]
    console.print(Panel(table, title=f"[bold]{s['passed']}/{s['tasks']} tasks pass (nop = 0.0, oracle = 1.0)",
                        border_style="green" if s["passed"] == s["tasks"] else "red", padding=(0, 1)))
    console.print(f"  [bold green][OK][/bold green] Evidence written to {md_path} and {json_path.name}")
    if archived:
        console.print(f"  [bold green][OK][/bold green] Raw Harbor output kept in {evidence_dir}")
    console.print()
    if s["passed"] != s["tasks"]:
        raise typer.Exit(1)


def _do_push(project_name: str, project_path: str, result: dict) -> None:
    from escapevelocity.config import is_connected
    from escapevelocity.push import push_results, PushError

    if not is_connected():
        print_push_error("Not connected. Run 'ev login' first.")
        return

    try:
        response = push_results(project_name, project_path, result)
        dashboard_url = response.get("view_url", "")
        project_id = response.get("project_id", "unknown")
        print_push_success(dashboard_url, project_id)
    except PushError as exc:
        print_push_error(str(exc))


def _build_result_dict(
    language_breakdown, modules, dep_graph, call_graph,
    extension_points, conventions, complexity_map, test_infra,
    total_files, total_loc, elapsed, git_info=None,
) -> dict:
    ep_list = []
    for ep in extension_points:
        ep_list.append({
            "file": ep.node.file_path.replace("\\", "/"),
            "name": ep.node.qualified_name or ep.node.name,
            "kind": ep.node.kind,
            "type": ep.extension_type.value,
            "score": round(ep.score, 4),
            "cyclomatic_complexity": ep.cyclomatic_complexity,
            "has_tests": ep.has_tests,
            "loc": ep.loc or (ep.node.end_line - ep.node.start_line + 1),
        })

    cc_values = [s.cyclomatic for s in complexity_map.values() if s.cyclomatic > 0]

    conv_dict = {
        "naming": conventions.naming,
        "import_style": conventions.import_style,
        "string_style": conventions.string_style,
        "docstring_style": conventions.docstring_style,
        "test_framework": conventions.test_framework,
        "indent": conventions.indent,
        "type_annotations": conventions.type_annotations,
        "error_handling": conventions.error_handling,
    }

    result = {
        "language_breakdown": language_breakdown,
        "total_files": total_files,
        "total_loc": total_loc,
        "module_count": len(modules),
        "dependency_edges": dep_graph.number_of_edges(),
        "call_graph_edges": call_graph.number_of_edges(),
        "extension_point_count": len(extension_points),
        "extension_points": ep_list,
        "conventions": conv_dict,
        "test_infra": {
            "framework": test_infra.framework,
            "test_dir": test_infra.test_dir,
            "test_file_count": len(test_infra.test_files),
            "test_count": test_infra.test_count,
        },
        "complexity_summary": {
            "avg_cyclomatic": round(sum(cc_values) / len(cc_values), 1) if cc_values else 0,
            "max_cyclomatic": max(cc_values) if cc_values else 0,
            "files_analyzed": len(complexity_map),
        },
        "analysis_time_seconds": round(elapsed, 2),
    }

    if git_info and git_info.is_git_repo:
        result["git"] = {
            "head_sha": git_info.head_sha,
            "branch": git_info.branch,
            "remote_url": git_info.remote_url,
            "total_commits": git_info.total_commits,
            "dirty": git_info.dirty,
            "recent_commits": [
                {
                    "sha": c.sha,
                    "sha_short": c.sha_short,
                    "message": c.message,
                    "author": c.author,
                    "date": c.date,
                }
                for c in git_info.recent_commits
            ],
        }

    return result


@app.command(name="harbor-export")
def harbor_export(
    input_file: str = typer.Argument(..., help="Pipeline output JSON file (from ev generate --output)."),
    repo: str = typer.Option(..., "--repo", "-r", help="Starter repo: click, zod, or jsoncpp."),
    output: str = typer.Option("./harbor_tasks", "--output", "-o", help="Output directory for Harbor task packages."),
    commit: str = typer.Option(None, "--commit", "-c", help="Base commit SHA (reads from JSON git info if not given)."),
) -> None:
    """Export existing pipeline output as Harbor task packages.

    Takes a JSON file produced by 'ev generate --output tasks.json' and
    converts it to Harbor-compatible task directories.

    Example:
        ev harbor-export tasks.json --repo click -o ./harbor_tasks
    """
    input_path = Path(input_file)
    if not input_path.is_file():
        console.print(f"[bold red]Error:[/bold red] File '{input_file}' not found.")
        raise typer.Exit(1)

    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        console.print(f"[bold red]Error:[/bold red] Invalid JSON: {exc}")
        raise typer.Exit(1)

    tasks = data.get("tasks", [])
    if not tasks:
        console.print("[bold red]Error:[/bold red] No tasks found in the JSON file.")
        raise typer.Exit(1)

    from escapevelocity.harbor import export_harbor_tasks, get_repo_config
    repo_config = get_repo_config(repo)

    base_commit = commit
    if not base_commit:
        git_data = data.get("analysis", {}).get("git", {})
        base_commit = git_data.get("head_sha", "HEAD")

    console.print()
    console.rule("[bold]Harbor Export", style="magenta")
    console.print(f"  [dim]Input: {input_file} ({len(tasks)} tasks)[/dim]")
    console.print(f"  [dim]Repo: {repo_config.name}  |  Commit: {base_commit[:12]}[/dim]")
    console.print(f"  [dim]Output: {output}[/dim]")
    console.print()

    created = export_harbor_tasks(
        tasks=tasks,
        repo_config=repo_config,
        base_commit=base_commit,
        output_dir=output,
    )

    if created:
        for td in created:
            console.print(f"  [bold green][OK][/bold green] {td}")
        console.print()
        console.print(f"  [bold green]Exported {len(created)} Harbor task packages![/bold green]")
        console.print()
        console.print("  [bold cyan]Validate with Harbor:[/bold cyan]")
        console.print(f"    harbor run -p {created[0]} -a nop -k 1 -o ./nop_out --no-delete -y")
        console.print(f"    harbor run -p {created[0]} -a oracle -k 1 -o ./oracle_out --no-delete -y")
    else:
        console.print("  [bold yellow]No tasks had implementations to export.[/bold yellow]")
    console.print()


@app.command()
def login(
    url: str = typer.Option(None, "--url", "-u", help="Dashboard URL (e.g., http://localhost:3000)"),
    token: str = typer.Option(None, "--token", "-t", help="API token for authentication."),
) -> None:
    """Connect to an EscapeVelocity web dashboard.

    Stores credentials in ~/.config/escapevelocity/config.json
    """
    from escapevelocity.config import set_credentials, CONFIG_FILE

    print_banner()

    if not url:
        url = Prompt.ask(
            "[bold cyan]Dashboard URL[/bold cyan]",
            default="http://localhost:8001",
        )

    if not token:
        token = Prompt.ask("[bold cyan]API Token[/bold cyan]")

    if not token.strip():
        console.print("[bold red]Error:[/bold red] API token cannot be empty.")
        raise typer.Exit(1)

    set_credentials(url.strip(), token.strip())

    console.print()
    console.print(f"  [bold green][OK][/bold green] Credentials saved to [dim]{CONFIG_FILE}[/dim]")
    console.print(f"  [dim]Dashboard:[/dim] {url.strip()}")
    console.print()
    console.print("  Run [bold cyan]ev analyze . --push[/bold cyan] to analyze and push results.")
    console.print()


@app.command()
def logout() -> None:
    """Disconnect from the web dashboard."""
    from escapevelocity.config import clear_credentials

    clear_credentials()
    console.print("[bold green][OK][/bold green] Credentials removed.")


@app.command()
def status() -> None:
    """Show connection status and configuration."""
    from escapevelocity.config import load_config, is_connected

    print_banner()

    config = load_config()
    connected = is_connected()

    table = __import__("rich.table", fromlist=["Table"]).Table(
        show_header=False, box=None, padding=(0, 2)
    )
    table.add_column(style="dim", width=15)
    table.add_column()

    table.add_row("Version", __version__)
    table.add_row(
        "Dashboard",
        f"[green]{config.get('dashboard_url', 'Not configured')}[/green]"
        if connected else "[dim]Not configured[/dim]",
    )
    table.add_row(
        "Status",
        "[bold green]Connected[/bold green]" if connected else "[bold yellow]Not connected[/bold yellow]",
    )
    table.add_row(
        "Token",
        f"[dim]{config.get('api_token', '')[:8]}...[/dim]" if config.get("api_token") else "[dim]Not set[/dim]",
    )

    from rich.panel import Panel
    console.print(Panel(table, title="[bold]EscapeVelocity Status", border_style="cyan", padding=(0, 1)))
    console.print()


if __name__ == "__main__":
    app()
