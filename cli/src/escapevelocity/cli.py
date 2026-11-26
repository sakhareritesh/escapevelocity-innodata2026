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
    num_tasks: int = typer.Option(5, "--tasks", "-t", help="Number of coding tasks to generate."),
    output_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON instead of formatted display."),
    provider: str = typer.Option(
        "claude", "--provider", "-p",
        help="LLM provider: claude, gemini, groq, deepseek, openrouter.",
    ),
    model: str = typer.Option(
        "", "--model", "-m",
        help="Model to use (defaults per provider).",
    ),
    scorer_provider: str = typer.Option(
        "", "--scorer-provider",
        help="Provider for scoring agents (defaults to main provider).",
    ),
    api_key: str = typer.Option(None, "--api-key", "-k", help="API key (or set via env var)."),
    mmr_lambda: float = typer.Option(0.6, "--lambda", "-l", help="MMR diversity weight (0=max diversity, 1=max relevance)."),
    output_file: str = typer.Option(None, "--output", "-o", help="Save task packages to a JSON file."),
) -> None:
    """Generate validated coding tasks from a codebase.

    Runs the full pipeline: Cartographer -> Architect -> MMR -> Specifier -> Scorer -> Implementer -> Tester.

    Supported providers: claude, gemini, groq, deepseek, openrouter.
    API key priority: --api-key flag > <PROVIDER>_API_KEY env var > .env file.
    """
    project_path = Path(path).resolve()

    if not project_path.is_dir():
        console.print(f"[bold red]Error:[/bold red] '{path}' is not a directory.")
        raise typer.Exit(1)

    resolved_key = _resolve_api_key(api_key, str(project_path), provider)
    env_var = _PROVIDER_ENV_KEYS.get(provider.lower(), "ANTHROPIC_API_KEY")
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

    gen_opts = {
        "provider": provider,
        "scorer_provider": actual_scorer_provider,
        "scorer_key": scorer_key if actual_scorer_provider != provider else None,
    }

    if output_json:
        _run_generate_json(str(project_path), resolved_key, num_tasks, model, mmr_lambda, **gen_opts)
    else:
        _run_generate_rich(str(project_path), resolved_key, num_tasks, model, mmr_lambda, output_file, **gen_opts)


def _run_generate_rich(
    project_path: str,
    api_key: str,
    num_tasks: int,
    model: str,
    mmr_lambda: float,
    output_file: str | None = None,
    provider: str = "claude",
    scorer_provider: str = "claude",
    scorer_key: str | None = None,
) -> None:
    print_pipeline_banner()
    project_name = Path(project_path).name

    # ── Phase 1: Cartographer analysis ────────────────────────
    console.print("  [bold cyan]Phase 1/2[/bold cyan]  Cartographer Analysis")
    console.print()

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

    analysis = _build_result_dict(
        language_breakdown, modules, dep_graph, call_graph,
        extension_points, conventions, complexity_map, test_infra,
        total_files, total_loc, elapsed,
    )

    console.print(
        f"  [bold green][OK][/bold green] Analysis complete -- "
        f"[bold]{len(modules)}[/bold] modules, "
        f"[bold]{analysis.get('extension_point_count', 0)}[/bold] extension points "
        f"in [bold]{elapsed:.1f}s[/bold]"
    )
    console.print()

    # ── Phase 2: LLM Pipeline ────────────────────────────────
    from escapevelocity.pipeline import run_pipeline, PipelineConfig

    _PROVIDER_DEFAULTS = {
        "claude": ("claude-sonnet-5-5", "claude-haiku-5-5"),
        "gemini": ("gemini-2.5-flash", "gemini-2.5-flash"),
        "groq": ("llama-3.3-70b-versatile", "llama-3.3-70b-versatile"),
        "deepseek": ("deepseek-chat", "deepseek-chat"),
        "openrouter": ("auto", "auto"),
    }
    defaults = _PROVIDER_DEFAULTS.get(provider, ("claude-sonnet-5-5", "claude-haiku-5-5"))
    scorer_defaults = _PROVIDER_DEFAULTS.get(scorer_provider, defaults)

    config = PipelineConfig(
        num_tasks=num_tasks,
        mmr_lambda=mmr_lambda,
        model=model or defaults[0],
        scorer_model=scorer_defaults[1],
        provider=provider,
        scorer_provider=scorer_provider,
        scorer_api_key=scorer_key,
    )

    console.print("  [bold cyan]Phase 2/2[/bold cyan]  LLM Task Generation Pipeline")
    console.print(
        f"  [dim]Provider: {provider}  |  Model: {config.model}[/dim]\n"
        f"  [dim]Scorer: {scorer_provider}/{config.scorer_model}  |  Tasks: {num_tasks}  |  MMR l={mmr_lambda}[/dim]"
    )
    console.print()

    pipeline_result = run_pipeline(
        analysis=analysis,
        api_key=api_key,
        config=config,
        on_event=print_pipeline_event,
    )

    # ── Display results ──────────────────────────────────────
    console.print()
    console.rule("[bold]Generated Task Packages", style="cyan")
    console.print()

    for i, task_pkg in enumerate(pipeline_result.tasks):
        print_task_package(task_pkg, i)

    print_pipeline_summary(pipeline_result)

    passed = sum(1 for t in pipeline_result.tasks if t.get("quality_score", {}).get("passed", False))
    console.print(
        f"  [bold green][OK][/bold green] Pipeline complete -- "
        f"[bold]{len(pipeline_result.tasks)}[/bold] task packages generated, "
        f"[bold]{passed}[/bold] passed quality gate "
        f"in [bold]{pipeline_result.total_time:.1f}s[/bold]"
    )
    console.print()

    if output_file:
        output = {
            "project_name": Path(project_path).name,
            "tasks": pipeline_result.tasks,
            "token_usage": pipeline_result.token_usage,
            "total_time": pipeline_result.total_time,
            "stages": pipeline_result.stages,
        }
        out_path = Path(output_file)
        out_path.write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
        console.print(f"  [bold green][OK][/bold green] Task packages saved to [bold]{out_path}[/bold]")
        console.print()


def _run_generate_json(
    project_path: str,
    api_key: str,
    num_tasks: int,
    model: str,
    mmr_lambda: float,
    provider: str = "claude",
    scorer_provider: str = "claude",
    scorer_key: str | None = None,
) -> None:
    from escapevelocity.analysis.cartographer import analyze_repository
    from escapevelocity.pipeline import run_pipeline, PipelineConfig

    t0 = time.time()
    codemap = analyze_repository(project_path)
    analysis = codemap.to_dict()
    analysis["project_path"] = project_path
    analysis["project_name"] = Path(project_path).name

    _PROVIDER_DEFAULTS = {
        "claude": ("claude-sonnet-5-5", "claude-haiku-5-5"),
        "gemini": ("gemini-2.5-flash", "gemini-2.5-flash"),
        "groq": ("llama-3.3-70b-versatile", "llama-3.3-70b-versatile"),
        "deepseek": ("deepseek-chat", "deepseek-chat"),
        "openrouter": ("auto", "auto"),
    }
    defaults = _PROVIDER_DEFAULTS.get(provider, ("claude-sonnet-5-5", "claude-haiku-5-5"))
    scorer_defaults = _PROVIDER_DEFAULTS.get(scorer_provider, defaults)

    config = PipelineConfig(
        num_tasks=num_tasks,
        mmr_lambda=mmr_lambda,
        model=model or defaults[0],
        scorer_model=scorer_defaults[1],
        provider=provider,
        scorer_provider=scorer_provider,
        scorer_api_key=scorer_key,
    )
    pipeline_result = run_pipeline(analysis=analysis, api_key=api_key, config=config)

    output = {
        "analysis": analysis,
        "tasks": pipeline_result.tasks,
        "token_usage": pipeline_result.token_usage,
        "total_time": round(time.time() - t0, 2),
        "stages": pipeline_result.stages,
    }
    print(json.dumps(output, indent=2, default=str))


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
            "name": ep.node.name,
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
