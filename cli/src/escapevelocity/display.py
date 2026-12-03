"""Rich terminal display for EscapeVelocity analysis results."""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape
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
    "docker": "[bold blue]>[/bold blue]",
    "build": "[bold red]>[/bold red]",
    "budget": "[bold red]![/bold red]",
}

_STAGE_LABELS = {
    "architect": "Architect Agent",
    "mmr": "MMR Diversity",
    "specifier": "Specifier Agent",
    "scorer": "Quality Scorer",
    "docker": "Docker Environment",
    "build": "Build + Prove (Implementer, Tester, Docker, Repair, Mutation)",
    "budget": "Budget Guard",
    "resume": "Resume Saved Run",
}

_SHORT_LABELS = {
    "architect": "Architect",
    "mmr": "MMR diversity",
    "specifier": "Specifier",
    "scorer": "Quality scorer",
    "docker": "Docker image",
    "build": "Build + prove",
    "resume": "Resumed run",
    "recheck": "Re-proof",
}


def print_pipeline_banner() -> None:
    banner = Text()
    banner.append("  +-------------------------------------------+\n", style="bold cyan")
    banner.append("  |         ", style="bold cyan")
    banner.append("E S C A P E  V E L O C I T Y", style="bold white")
    banner.append("       |\n", style="bold cyan")
    banner.append("  |          ", style="bold cyan")
    banner.append("Coding Task Factory", style="dim white")
    banner.append("               |\n", style="bold cyan")
    banner.append("  +-------------------------------------------+", style="bold cyan")
    console.print(banner)
    console.print()


def _build_line(message: str) -> str:
    """Colour a builder log line such as 'T2 calibration: F2P 7/8 ...'."""
    message = escape(message)
    label, _, rest = message.partition(" ")
    if not (label.startswith("T") and label[1:].isdigit()):
        return f"     [dim]->[/dim] {message}"
    tag = f"[bold cyan]{label}[/bold cyan]"
    if rest.startswith("PASSED") or rest.startswith("VALID"):
        return f"     {tag} [bold green]{rest}[/bold green]"
    if rest.startswith("FAILED"):
        return f"     {tag} [bold yellow]{rest}[/bold yellow]"
    if rest.startswith("Repair"):
        return f"     {tag} [magenta]{rest}[/magenta]"
    if rest.startswith("calibration:"):
        color = "green" if rest.endswith("VALID") else "yellow"
        return f"     {tag} [{color}]{rest}[/{color}]"
    if rest.startswith(("Docker", "Mutation", "mutation")):
        return f"     {tag} [blue]{rest}[/blue]"
    return f"     {tag} [dim]{rest}[/dim]"


def print_pipeline_event(event) -> None:
    icon = _STAGE_ICONS.get(event.stage, "[dim]*[/dim]")
    label = _STAGE_LABELS.get(event.stage, event.stage)

    if event.status == "started":
        console.print(f"  {icon} [bold]{label}[/bold]")
        console.print(f"     [dim]-> {escape(event.message)}[/dim]")
    elif event.status == "progress":
        msg = event.message if event.stage == "build" else escape(event.message)
        if event.stage == "build":
            console.print(_build_line(msg))
        elif msg.startswith("PASSED"):
            console.print(f"     [green][OK][/green] {msg}")
        elif msg.startswith("FAILED"):
            console.print(f"     [yellow][X][/yellow] {msg}")
        else:
            console.print(f"     [dim]->[/dim] {msg}")
    elif event.status == "completed":
        console.print(f"     [bold green][OK][/bold green] {escape(event.message)}")
        console.print()
    elif event.status == "error":
        console.print(f"     [bold red][X][/bold red] {escape(event.message)}")


def print_task_package(task: dict, index: int) -> None:
    title = task.get("title", "Untitled")
    difficulty = str(task.get("difficulty", "?"))
    target = task.get("target_file", "?")
    target_name = task.get("target_name", "")
    quality = task.get("quality_score", {}) or {}
    harbor = task.get("harbor", {}) or {}
    valid = bool(harbor.get("valid"))

    diff_color = {"easy": "green", "medium": "yellow", "hard": "red"}.get(difficulty, "white")

    t = Table(show_header=False, box=None, padding=(0, 2))
    t.add_column(style="bold cyan", width=14)
    t.add_column()

    t.add_row("Title", f"[bold white]{escape(str(title))}[/bold white]")
    t.add_row("Difficulty", f"[{diff_color}]{difficulty}[/{diff_color}]")
    t.add_row("Target", escape(f"{target}:{target_name}" if target_name else str(target)))
    t.add_row("Spec quality", f"{quality.get('overall_score', 0):.2f}")
    summary = task.get("summary", "")
    if summary:
        t.add_row("Feature", escape(summary[:160]))

    reqs = task.get("requirements", []) or []
    for req in reqs[:5]:
        if isinstance(req, dict):
            prio = req.get("priority", "must")
            color = {"must": "red", "should": "yellow"}.get(prio, "dim")
            t.add_row(f"  [{color}]{escape(str(req.get('id', '?')))}[/{color}]", escape(str(req.get("description", ""))[:110]))
    if len(reqs) > 5:
        t.add_row("", f"[dim]... {len(reqs) - 5} more requirements[/dim]")

    impl = task.get("implementation", {}) or {}
    stats = harbor.get("patch_stats") or {}
    if impl.get("files"):
        t.add_row("", "")
        files = ", ".join(f["path"] for f in impl["files"][:4])
        delta = f"  [green]+{stats.get('added', 0)}[/green] [red]-{stats.get('removed', 0)}[/red]" if stats else ""
        t.add_row("Solution", f"{files}{delta}")

    tests = task.get("tests", {}) or {}
    ft = tests.get("feature_tests", []) or []
    if ft:
        n = ft[0]["content"].count("\ndef test_") + ft[0]["content"].startswith("def test_")
        t.add_row("Hidden tests", f"{ft[0]['path']}  ({n} tests)")

    if harbor:
        t.add_row("", "")
        if valid:
            f2p = len(harbor.get("fail_to_pass", []))
            p2p = len(harbor.get("pass_to_pass", []))
            t.add_row("Docker proof",
                      f"[bold green]VALID[/bold green]  FAIL_TO_PASS [bold]{f2p}[/bold]  "
                      f"PASS_TO_PASS [bold]{p2p}[/bold]  repairs {harbor.get('repairs', 0)}")
            m = harbor.get("mutation") or {}
            if m.get("total"):
                t.add_row("Mutation", f"{m['killed']}/{m['total']} mutants killed  "
                                      f"(score {m.get('score', 0):.2f})")
        else:
            t.add_row("Docker proof", f"[bold yellow]REJECTED[/bold yellow]  {escape(harbor.get('reason', '')[:120])}")
    if task.get("harbor_dir"):
        t.add_row("Package", f"[dim]{task['harbor_dir']}[/dim]")

    console.print(Panel(
        t,
        title=f"[bold]Task {index + 1}",
        border_style="green" if valid else "yellow",
        padding=(0, 1),
    ))
    console.print()


def print_pipeline_summary(result) -> None:
    tasks = result.tasks
    usage = result.token_usage
    stages = result.stages
    built = stages.get("build", {}).get("built", 0)
    limit = usage.get("cost_limit_usd", 0)

    grid = Table(show_header=False, box=None, padding=(0, 3), expand=True)
    for _ in range(4):
        grid.add_column(ratio=1)

    def stat(label: str, value, color: str = "white") -> Text:
        txt = Text()
        txt.append(f"{value}\n", style=f"bold {color}")
        txt.append(label, style="dim")
        return txt

    grid.add_row(
        stat("Tasks proven in Docker", len(tasks), "green"),
        stat("Candidates built", built or len(result.candidates), "cyan"),
        stat("Total time", f"{result.total_time / 60:.1f} min", "yellow"),
        stat(f"API cost (cap ${limit:.2f})" if limit else "API cost",
             f"${usage.get('estimated_cost_usd', 0):.4f}", "magenta"),
    )
    grid.add_row(
        stat("Input tokens", f"{usage.get('input_tokens', 0):,}", "blue"),
        stat("Output tokens", f"{usage.get('output_tokens', 0):,}", "cyan"),
        stat("Cache reads", f"{usage.get('cache_read_tokens', 0):,}", "green"),
        stat("Repairs", stages.get("build", {}).get("repairs", 0), "yellow"),
    )
    console.print(Panel(grid, title="[bold]Pipeline Summary", border_style="cyan", padding=(0, 1)))
    console.print()

    st = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
    st.add_column("Stage", min_width=16)
    st.add_column("Time", justify="right", width=8)
    st.add_column("Result", min_width=20)
    for name, data in stages.items():
        if name == "architect":
            detail = f"{data.get('candidates', 0)} feature ideas"
        elif name == "mmr":
            detail = f"{data.get('selected', 0)} diverse candidates"
        elif name == "specifier":
            detail = f"{data.get('specs', 0)} specifications"
        elif name == "scorer":
            detail = f"{data.get('passed', 0)}/{data.get('validated', 0)} passed quality gate"
        elif name == "docker":
            detail = data.get("image", "")
        elif name == "recheck":
            detail = f"{data.get('still_valid', 0)}/{data.get('rechecked', 0)} saved tasks re-proven in Docker"
        elif name == "resume":
            detail = (f"{data.get('candidates', 0)} specs reused, {data.get('already_valid', 0)} already proven, "
                      f"earlier spend ${data.get('prior_cost_usd', 0):.4f}")
        elif name == "build":
            detail = f"{data.get('valid', 0)} valid of {data.get('built', 0)} built, {data.get('repairs', 0)} repairs"
        else:
            detail = ""
        time_s = f"{data['time']:.1f}s" if "time" in data else ""
        st.add_row(_SHORT_LABELS.get(name, name), time_s, detail)
    console.print(Panel(st, title="[bold]Stage Breakdown", border_style="dim", padding=(0, 1)))

    models = usage.get("models", {})
    if models:
        mt = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
        mt.add_column("Model", min_width=22)
        mt.add_column("Role", min_width=20)
        mt.add_column("Calls", justify="right", width=6)
        mt.add_column("Tokens", justify="right", width=10)
        mt.add_column("Cost", justify="right", width=9)
        for name, m in models.items():
            mt.add_row(
                f"[dim]{name}[/dim]", m.get("role", ""), str(m.get("calls", "")),
                f"{m.get('input_tokens', 0) + m.get('output_tokens', 0):,}",
                f"${m.get('cost_usd', 0):.4f}",
            )
        console.print(Panel(mt, title="[bold]Model Cost Breakdown", border_style="dim", padding=(0, 1)))
    prior = float(getattr(result, "prior_cost_usd", 0.0) or 0.0)
    if prior:
        total = prior + usage.get("estimated_cost_usd", 0)
        console.print(f"  [magenta]Cost incl. the resumed earlier run:[/magenta] ${prior:.4f} + "
                      f"${usage.get('estimated_cost_usd', 0):.4f} = [bold]${total:.4f}[/bold]")
    if getattr(result, "stopped_reason", ""):
        console.print(f"  [yellow]Note:[/yellow] {result.stopped_reason}")
    console.print()


def print_validation_summary(tasks: list[dict]) -> None:
    """Compact Docker-proof table for the exported tasks."""
    if not tasks:
        return
    table = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
    table.add_column("#", width=3)
    table.add_column("Task", min_width=40)
    table.add_column("F2P", justify="right")
    table.add_column("P2P", justify="right")
    table.add_column("Mutants", justify="right")
    table.add_column("Status")
    for i, task in enumerate(tasks, 1):
        h = task.get("harbor", {}) or {}
        m = h.get("mutation") or {}
        table.add_row(
            str(i),
            escape(str(task.get("title", "?"))[:60]),
            str(len(h.get("fail_to_pass", []))),
            str(len(h.get("pass_to_pass", []))),
            f"{m.get('killed', 0)}/{m.get('total', 0)}" if m.get("total") else "-",
            "[bold green]VALID[/bold green]" if h.get("valid") else "[yellow]rejected[/yellow]",
        )
    console.print(Panel(table, title="[bold]Docker Validation (FAIL_TO_PASS / PASS_TO_PASS)",
                        border_style="green", padding=(0, 1)))
    console.print()
