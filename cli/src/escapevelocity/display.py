"""Rich terminal display for EscapeVelocity analysis results."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.columns import Columns
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

console = Console()


def print_banner() -> None:
    banner = Text()
    banner.append("  +-------------------------------------------+\n", style="bold cyan")
    banner.append("  |         ", style="bold cyan")
    banner.append("E S C A P E  V E L O C I T Y", style="bold white")
    banner.append("       |\n", style="bold cyan")
    banner.append("  |       ", style="bold cyan")
    banner.append("Autonomous Coding Task Factory", style="dim white")
    banner.append("       |\n", style="bold cyan")
    banner.append("  +-------------------------------------------+", style="bold cyan")
    console.print(banner)
    console.print()


def print_project_info(project_name: str, project_path: str, total_files: int) -> None:
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold cyan", width=12)
    table.add_column()
    table.add_row("Project", project_name)
    table.add_row("Path", project_path)
    table.add_row("Total Files", str(total_files))
    console.print(Panel(table, title="[bold]Project Info", border_style="cyan", padding=(0, 1)))
    console.print()


def print_git_info(git_info) -> None:
    """Display git repository info panel with commit history."""
    if not git_info.is_git_repo:
        return

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold cyan", width=14)
    table.add_column()

    table.add_row("Branch", f"[bold]{git_info.branch}[/bold]")
    table.add_row("HEAD", f"[bold yellow]{git_info.head_sha_short}[/bold yellow]  [dim]{git_info.head_sha}[/dim]")

    if git_info.remote_url:
        table.add_row("Remote", f"[dim]{git_info.remote_url}[/dim]")

    status_parts = []
    if git_info.total_commits:
        status_parts.append(f"[bold]{git_info.total_commits}[/bold] commits")
    if git_info.dirty:
        status_parts.append("[bold yellow]dirty[/bold yellow] (uncommitted changes)")
    else:
        status_parts.append("[bold green]clean[/bold green]")
    table.add_row("Status", "  ".join(status_parts))

    console.print(Panel(table, title="[bold]Git Repository", border_style="bright_blue", padding=(0, 1)))

    if git_info.recent_commits:
        commit_table = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
        commit_table.add_column("#", style="dim", width=4, justify="right")
        commit_table.add_column("SHA", width=10)
        commit_table.add_column("Message", min_width=35)
        commit_table.add_column("Author", style="dim", min_width=12)
        commit_table.add_column("Date", style="dim", width=12)

        for i, c in enumerate(git_info.recent_commits):
            sha_style = "bold yellow" if i == 0 else "yellow"
            head_marker = " [bold green]<- HEAD[/bold green]" if i == 0 else ""
            date_short = c.date[:10] if len(c.date) >= 10 else c.date
            commit_table.add_row(
                str(i + 1),
                f"[{sha_style}]{c.sha_short}[/{sha_style}]",
                c.message[:60] + ("..." if len(c.message) > 60 else "") + head_marker,
                c.author,
                date_short,
            )

        console.print(Panel(
            commit_table,
            title=f"[bold]Recent Commits ({len(git_info.recent_commits)} shown)",
            border_style="bright_blue",
            padding=(0, 1),
        ))

    console.print()


def print_languages(language_breakdown: dict[str, float]) -> None:
    if not language_breakdown:
        console.print("[dim]  No supported languages detected.[/dim]")
        return

    table = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
    table.add_column("Language", style="bold white", min_width=15)
    table.add_column("Share", justify="right", min_width=8)
    table.add_column("", min_width=30)

    colors = [
        "cyan", "green", "yellow", "magenta", "blue",
        "red", "bright_cyan", "bright_green", "bright_yellow", "bright_magenta",
    ]

    sorted_langs = sorted(language_breakdown.items(), key=lambda x: x[1], reverse=True)
    for i, (lang, pct) in enumerate(sorted_langs):
        color = colors[i % len(colors)]
        bar_width = int(pct * 30)
        bar = "#" * bar_width + "-" * (30 - bar_width)
        table.add_row(
            f"[{color}]{lang}[/{color}]",
            f"{pct * 100:.1f}%",
            f"[{color}]{bar}[/{color}]",
        )

    console.print(Panel(table, title="[bold]Languages", border_style="green", padding=(0, 1)))
    console.print()


def print_stats(
    total_files: int,
    modules_parsed: int,
    total_loc: int,
    dependency_edges: int,
    call_graph_edges: int,
    extension_points: int,
    test_count: int,
    analysis_time: float,
) -> None:
    grid = Table(show_header=False, box=None, padding=(0, 3), expand=True)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)

    def stat(label: str, value: str | int, color: str = "white") -> Text:
        t = Text()
        t.append(f"{value}\n", style=f"bold {color}")
        t.append(label, style="dim")
        return t

    grid.add_row(
        stat("Total Files", total_files, "cyan"),
        stat("Modules Parsed", modules_parsed, "green"),
        stat("Total LOC", f"{total_loc:,}", "yellow"),
        stat("Analysis Time", f"{analysis_time:.2f}s", "magenta"),
    )
    grid.add_row(
        stat("Dependency Edges", f"{dependency_edges:,}", "blue"),
        stat("Call Graph Edges", f"{call_graph_edges:,}", "cyan"),
        stat("Extension Points", extension_points, "green"),
        stat("Tests Found", test_count, "yellow"),
    )

    console.print(Panel(grid, title="[bold]Analysis Stats", border_style="yellow", padding=(0, 1)))
    console.print()


def print_conventions(conventions: dict) -> None:
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="dim", width=20)
    table.add_column(style="bold white")

    fields = [
        ("Naming Style", "naming"),
        ("Import Style", "import_style"),
        ("String Style", "string_style"),
        ("Docstring Style", "docstring_style"),
        ("Test Framework", "test_framework"),
        ("Indent Style", "indent"),
        ("Type Annotations", "type_annotations"),
        ("Error Handling", "error_handling"),
    ]

    for label, key in fields:
        val = conventions.get(key, "unknown")
        if isinstance(val, bool):
            val = "Yes" if val else "No"
        table.add_row(label, str(val))

    console.print(Panel(table, title="[bold]Convention Fingerprint", border_style="magenta", padding=(0, 1)))
    console.print()


def print_complexity(complexity: dict) -> None:
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="dim", width=20)
    table.add_column(style="bold white")

    table.add_row("Avg Cyclomatic", str(complexity.get("avg_cyclomatic", 0)))
    table.add_row("Max Cyclomatic", str(complexity.get("max_cyclomatic", 0)))
    table.add_row("Files Analyzed", str(complexity.get("files_analyzed", 0)))

    console.print(Panel(table, title="[bold]Complexity Summary", border_style="blue", padding=(0, 1)))
    console.print()


def print_extension_points(extension_points: list[dict], limit: int = 15) -> None:
    if not extension_points:
        console.print("[dim]  No extension points detected.[/dim]")
        return

    table = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Score", justify="center", width=7)
    table.add_column("Type", width=18)
    table.add_column("Name", style="bold white", min_width=20)
    table.add_column("File", style="dim", min_width=25)
    table.add_column("LOC", justify="right", width=5)
    table.add_column("CC", justify="right", width=4)

    for i, ep in enumerate(extension_points[:limit]):
        score = ep.get("score", 0)
        if score >= 0.8:
            score_style = "bold green"
        elif score >= 0.6:
            score_style = "yellow"
        else:
            score_style = "dim"

        table.add_row(
            str(i + 1),
            f"[{score_style}]{score:.3f}[/{score_style}]",
            ep.get("type", "").replace("_", " "),
            ep.get("name", ""),
            ep.get("file", ""),
            str(ep.get("loc", 0)),
            str(ep.get("cyclomatic_complexity", 0)),
        )

    total = len(extension_points)
    title = f"[bold]Top Extension Points -- Task Candidates ({total} total)"
    console.print(Panel(table, title=title, border_style="green", padding=(0, 1)))
    console.print()


def print_push_success(url: str, project_id: str) -> None:
    console.print()
    console.print(Panel(
        f"[bold green][OK][/bold green] Results pushed to dashboard\n"
        f"  [dim]Project ID:[/dim] {project_id}\n"
        f"  [dim]View at:[/dim]   [bold cyan]{url}[/bold cyan]",
        border_style="green",
        padding=(0, 1),
    ))


def print_push_error(message: str) -> None:
    console.print()
    console.print(Panel(
        f"[bold red][FAIL][/bold red] Push failed: {message}\n"
        f"  [dim]Run [bold]ev login[/bold] to configure dashboard connection.[/dim]",
        border_style="red",
        padding=(0, 1),
    ))


def print_summary(result: dict) -> None:
    ep_count = result.get("extension_point_count", 0)
    module_count = result.get("module_count", 0)
    langs = len(result.get("language_breakdown", {}))

    console.print()
    if ep_count > 0:
        console.print(
            f"  [bold green][OK][/bold green] Analysis complete -- "
            f"[bold]{module_count}[/bold] modules across [bold]{langs}[/bold] languages, "
            f"[bold]{ep_count}[/bold] task candidates identified."
        )
    else:
        console.print(
            f"  [bold yellow][!][/bold yellow] Analysis complete -- "
            f"[bold]{module_count}[/bold] modules found but no extension points detected. "
            f"The project may be too small or use unsupported languages."
        )
    console.print()


def get_progress() -> Progress:
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=30),
        TimeElapsedColumn(),
        console=console,
    )


# ── Pipeline Display Functions ──────────────────────────────────


_STAGE_ICONS = {
    "architect": "[bold cyan]>[/bold cyan]",
    "mmr": "[bold magenta]>[/bold magenta]",
    "specifier": "[bold green]>[/bold green]",
    "scorer": "[bold yellow]>[/bold yellow]",
    "implementer": "[bold blue]>[/bold blue]",
    "tester": "[bold green]>[/bold green]",
}

_STAGE_LABELS = {
    "architect": "Architect Agent",
    "mmr": "MMR Diversity",
    "specifier": "Specifier Agent",
    "scorer": "Quality Scorer",
    "implementer": "Implementer Agent",
    "tester": "Tester Agent",
}


def print_pipeline_banner() -> None:
    banner = Text()
    banner.append("  +-------------------------------------------+\n", style="bold cyan")
    banner.append("  |         ", style="bold cyan")
    banner.append("E S C A P E  V E L O C I T Y", style="bold white")
    banner.append("       |\n", style="bold cyan")
    banner.append("  |          ", style="bold cyan")
    banner.append("Task Generation Pipeline", style="dim white")
    banner.append("          |\n", style="bold cyan")
    banner.append("  +-------------------------------------------+", style="bold cyan")
    console.print(banner)
    console.print()


def print_pipeline_event(event) -> None:
    icon = _STAGE_ICONS.get(event.stage, "[dim]*[/dim]")
    label = _STAGE_LABELS.get(event.stage, event.stage)

    if event.status == "started":
        console.print(f"  {icon} [bold]{label}[/bold]")
        console.print(f"     [dim]-> {event.message}[/dim]")
    elif event.status == "progress":
        if "PASSED" in event.message:
            console.print(f"     [green][OK][/green] {event.message}")
        elif "FAILED" in event.message:
            console.print(f"     [yellow][X][/yellow] {event.message}")
        else:
            console.print(f"     [dim]-> {event.message}[/dim]")
    elif event.status == "completed":
        console.print(f"     [bold green][OK][/bold green] {event.message}")
        console.print()
    elif event.status == "error":
        console.print(f"     [bold red][X][/bold red] {event.message}")


def print_task_package(task: dict, index: int) -> None:
    title = task.get("title", "Untitled")
    difficulty = task.get("difficulty", "?")
    target = task.get("target_file", "?")
    target_name = task.get("target_name", "")
    ext_type = task.get("extension_type", "").replace("_", " ")
    summary = task.get("summary", "")
    est_loc = task.get("estimated_loc", 0)
    quality = task.get("quality_score", {})
    overall = quality.get("overall_score", 0)
    passed = quality.get("passed", False)

    diff_colors = {"easy": "green", "medium": "yellow", "hard": "red"}
    diff_color = diff_colors.get(difficulty, "white")
    pass_badge = "[bold green]PASSED[/bold green]" if passed else "[bold yellow]LOW SCORE[/bold yellow]"

    header = Table(show_header=False, box=None, padding=(0, 2))
    header.add_column(style="bold cyan", width=14)
    header.add_column()

    header.add_row("Title", f"[bold white]{title}[/bold white]")
    header.add_row("Difficulty", f"[{diff_color}]{difficulty}[/{diff_color}]")
    header.add_row("Type", ext_type)
    header.add_row("Target", f"{target}:{target_name}" if target_name else target)
    header.add_row("Est. LOC", str(est_loc))
    header.add_row("Quality", f"{overall:.2f}  {pass_badge}")
    if summary:
        header.add_row("Summary", summary[:120])

    reqs = task.get("requirements", [])
    if reqs:
        header.add_row("", "")
        header.add_row("[dim]Requirements[/dim]", "")
        for req in reqs[:6]:
            priority = req.get("priority", "must")
            p_style = {"must": "red", "should": "yellow", "could": "dim"}.get(priority, "white")
            header.add_row(
                f"  [{p_style}]{req.get('id', '?')}[/{p_style}]",
                req.get("description", "")[:100],
            )

    ac = task.get("acceptance_criteria", [])
    if ac:
        header.add_row("", "")
        header.add_row("[dim]Acceptance[/dim]", "")
        for criterion in ac[:5]:
            header.add_row("", f"  [green][OK][/green] {criterion[:100]}")

    skills = task.get("skills_tested", [])
    if skills:
        header.add_row("Skills", ", ".join(skills))

    impl = task.get("implementation", {})
    impl_files = impl.get("files", [])
    if impl_files:
        header.add_row("", "")
        header.add_row("[dim]Implementation[/dim]", f"{len(impl_files)} file(s)")
        for f in impl_files[:5]:
            action = f.get("action", "modify").upper()
            fpath = f.get("path", "?")
            fdesc = f.get("description", "")[:60]
            loc = f.get("content", "").count("\n") + 1
            a_color = "green" if action == "CREATE" else "yellow"
            header.add_row(
                "",
                f"  [{a_color}][{action}][/{a_color}] {fpath} ({loc} LOC) -- {fdesc}",
            )

    tests = task.get("tests", {})
    ft = tests.get("feature_tests", [])
    rt = tests.get("regression_tests", [])
    if ft or rt:
        header.add_row("", "")
        header.add_row("[dim]Tests[/dim]", f"{len(ft)} feature, {len(rt)} regression")
        for t in ft[:3]:
            header.add_row("", f"  [green][OK][/green] {t.get('path', '?')} -- {t.get('description', '')[:60]}")
        for t in rt[:2]:
            header.add_row("", f"  [blue][OK][/blue] {t.get('path', '?')} -- {t.get('description', '')[:60]}")

    cov = tests.get("coverage_summary", {})
    if cov:
        header.add_row(
            "Coverage",
            f"Reqs: {cov.get('requirements_covered', 0)}, "
            f"Edge cases: {cov.get('edge_cases_covered', 0)}, "
            f"Tests: {cov.get('feature_test_count', 0)}+{cov.get('regression_test_count', 0)}",
        )

    tqs = tests.get("test_quality_score", {})
    if tqs:
        tq_score = tqs.get("overall_score", 0)
        tq_passed = tqs.get("passed", False)
        tq_badge = "[bold green]PASSED[/bold green]" if tq_passed else "[bold yellow]LOW[/bold yellow]"
        header.add_row("Test Quality", f"{tq_score:.2f}  {tq_badge}")

    console.print(Panel(
        header,
        title=f"[bold]Task {index + 1}",
        border_style="green" if passed else "yellow",
        padding=(0, 1),
    ))
    console.print()


def print_pipeline_summary(result) -> None:
    tasks = result.tasks
    usage = result.token_usage
    stages = result.stages
    passed = sum(1 for t in tasks if t.get("quality_score", {}).get("passed", False))

    grid = Table(show_header=False, box=None, padding=(0, 3), expand=True)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)

    def stat(label: str, value, color: str = "white") -> Text:
        t = Text()
        t.append(f"{value}\n", style=f"bold {color}")
        t.append(label, style="dim")
        return t

    grid.add_row(
        stat("Tasks Generated", len(tasks), "cyan"),
        stat("Quality Passed", f"{passed}/{len(tasks)}", "green"),
        stat("Total Time", f"{result.total_time:.1f}s", "yellow"),
        stat("Est. Cost", f"${usage.get('estimated_cost_usd', 0):.4f}", "magenta"),
    )
    grid.add_row(
        stat("Input Tokens", f"{usage.get('input_tokens', 0):,}", "blue"),
        stat("Output Tokens", f"{usage.get('output_tokens', 0):,}", "cyan"),
        stat("Cache Reads", f"{usage.get('cache_read_tokens', 0):,}", "green"),
        stat("Cache Writes", f"{usage.get('cache_creation_tokens', 0):,}", "yellow"),
    )

    console.print(Panel(grid, title="[bold]Pipeline Summary", border_style="cyan", padding=(0, 1)))
    console.print()

    stage_table = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
    stage_table.add_column("Stage", min_width=16)
    stage_table.add_column("Time", justify="right", width=8)
    stage_table.add_column("Result", min_width=20)

    for sname, sdata in stages.items():
        label = _STAGE_LABELS.get(sname, sname)
        t = f"{sdata.get('time', 0):.1f}s"
        if sname == "architect":
            detail = f"{sdata.get('candidates', 0)} candidates"
        elif sname == "mmr":
            detail = f"{sdata.get('selected', 0)} selected"
        elif sname == "specifier":
            detail = f"{sdata.get('specs', 0)} specifications"
        elif sname == "scorer":
            detail = f"{sdata.get('validated', 0)} validated, {sdata.get('passed', 0)} passed"
        elif sname == "implementer":
            detail = f"{sdata.get('implemented', 0)} implementations"
        elif sname == "tester":
            detail = (f"{sdata.get('tested', 0)} test suites, "
                      f"{sdata.get('passed_sufficiency', 0)} passed, "
                      f"{sdata.get('refinements', 0)} refinements")
        else:
            detail = ""
        stage_table.add_row(label, t, detail)

    console.print(Panel(stage_table, title="[bold]Stage Breakdown", border_style="dim", padding=(0, 1)))

    models = usage.get("models", {})
    if models:
        model_table = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
        model_table.add_column("Model", min_width=30)
        model_table.add_column("Role", min_width=20)
        model_table.add_column("Tokens", justify="right", width=12)
        model_table.add_column("Cost", justify="right", width=10)

        roles = {"sonnet": "Architect + Specifier + Implementer + Tester", "haiku": "Scorer", "opus": "All"}
        for model_name, mdata in models.items():
            role = "All"
            for key, label in roles.items():
                if key in model_name.lower():
                    role = label
                    break
            total_tok = mdata.get("input_tokens", 0) + mdata.get("output_tokens", 0)
            model_table.add_row(
                f"[dim]{model_name}[/dim]",
                role,
                f"{total_tok:,}",
                f"${mdata.get('cost_usd', 0):.4f}",
            )

        console.print(Panel(model_table, title="[bold]Model Cost Breakdown", border_style="dim", padding=(0, 1)))

    console.print()
