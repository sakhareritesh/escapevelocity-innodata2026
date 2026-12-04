# `ev` CLI reference

Every command and option of the EscapeVelocity command-line tool, as defined in
[`cli/src/escapevelocity/cli.py`](../cli/src/escapevelocity/cli.py). For a guided first run, see the
[Quick start](../README.md#quick-start) in the README.

```bash
pip install -e cli      # installs the `ev` entry point
ev --help               # list commands
ev <command> --help     # options for one command
ev --version            # print the version and exit (short: -v)
```

| Command | Purpose | Needs an API key | Needs Docker |
|---|---|---|---|
| [`ev analyze`](#ev-analyze) | Static analysis (Cartographer) only | No | No |
| [`ev generate`](#ev-generate) | Full task-generation pipeline | Yes (except `--resume --recheck`) | Yes (unless `--skip-validation`) |
| [`ev harbor-validate`](#ev-harbor-validate) | Harbor `nop` / `oracle` validation matrix | No | Yes |
| [`ev harbor-export`](#ev-harbor-export) | Re-export Harbor packages from a saved run | No | No |
| [`ev login`](#ev-login) / [`logout`](#ev-logout) / [`status`](#ev-status) | Connect the CLI to the optional web dashboard | No | No |

---

## `ev analyze`

```text
ev analyze [PATH] [--push] [--json] [--top N] [--commits N] [--name NAME]
```

Runs the Cartographer on a project directory: tree-sitter AST parsing, dependency graph, call graph,
complexity metrics, convention fingerprinting and extension-point ranking. No model calls are made.

| Argument / option | Short | Default | Description |
|---|---|---|---|
| `PATH` | | `.` | Project directory to analyze. Must exist and be a directory. |
| `--push` | `-p` | off | After analysis, send the result to the web dashboard (requires [`ev login`](#ev-login)). |
| `--json` | `-j` | off | Print the raw JSON result instead of the formatted Rich display. |
| `--top` | `-t` | `15` | Number of top-ranked extension points to display (formatted mode only). |
| `--commits` | `-c` | `10` | Number of recent commits to include. `0` means all commits. |
| `--name` | `-n` | directory name | Project name used in the display and when pushing. |

Examples:

```bash
ev analyze ./click                    # formatted report
ev analyze ./click --top 30           # show more extension points
ev analyze ./click --json > map.json  # machine-readable output
ev analyze . --push --name my-service # analyze and push to the dashboard
```

The JSON output contains `language_breakdown`, `total_files`, `total_loc`, `module_count`,
`dependency_edges`, `call_graph_edges`, `extension_points[]` (`file`, `name`, `kind`, `type`, `score`,
`cyclomatic_complexity`, `has_tests`, `loc`), `conventions`, `test_infra`, `complexity_summary`,
`analysis_time_seconds` and, when `PATH` is a git repository, a `git` block (`head_sha`, `branch`,
`remote_url`, `total_commits`, `dirty`, `recent_commits[]`).

---

## `ev generate`

```text
ev generate [PATH] --repo REPO [options]
```

Runs the full pipeline:
Cartographer → Architect → MMR → Specifier → Scorer → Implementer → Tester → Docker calibration →
Repair → Mutation testing. Only tasks proven in Docker are kept. See [`TECHNICAL.md`](../TECHNICAL.md)
for what each stage does.

### Required inputs

- `PATH` must be a git checkout of the base commit with **no uncommitted changes to tracked files**.
  `ev generate` refuses to run otherwise (untracked files are ignored by this check).
- `--repo` is required unless you pass `--skip-validation` without `--harbor`.
- An API key for the chosen provider (see [API key resolution](#api-key-resolution)).

### Options

**Repository and output**

| Option | Short | Default | Description |
|---|---|---|---|
| `PATH` | | `.` | Local clone of the starter repository. |
| `--repo` | `-r` | none | Starter-repo configuration: `click` (validated), `zod`, `jsoncpp`. An `owner/name` value is accepted; only the part after `/` is used. |
| `--commit` | | `HEAD` | Base commit. Must equal the checked-out `HEAD`; it is resolved to the full 40-character SHA. |
| `--harbor` | | none | Export proven tasks as Harbor 0.25 packages to this directory, plus `GENERATION_REPORT.md` / `.json`. |
| `--output` | `-o` | none | Save the full pipeline result (specs, tasks, candidates, token usage, stages) to a JSON file. This file is what `--resume` and `ev harbor-export` read. |
| `--work-dir` | | temp dir | Keep candidate packages (including rejected ones) in this directory for inspection. |
| `--json` | `-j` | off | Print the result as JSON instead of the formatted display. |

**Pipeline size and cost**

| Option | Short | Default | Description |
|---|---|---|---|
| `--tasks` | `-t` | `5` | Number of validated tasks to produce. With `--harbor`, at least 5 are targeted. |
| `--oversample` | | `3` | Extra candidates kept as spares, built only when a candidate fails validation. |
| `--workers` | | `3` | Tasks built and validated in parallel. |
| `--budget` | | `0.45` | Hard API spending cap in USD for this run. Every call reserves its worst-case cost first and is refused if it cannot fit. |
| `--lambda` | `-l` | `0.6` | MMR trade-off: `0` = maximum diversity, `1` = maximum relevance (extension-point score). |
| `--skip-validation` | | off | Write specs only: no implementation, tests or Docker runs. |

**Models and providers**

| Option | Short | Default | Description |
|---|---|---|---|
| `--provider` | `-p` | `claude` | LLM provider: `claude`, `gemini`, `groq`, `deepseek`, `openrouter`. |
| `--model` | `-m` | per provider | Model for the planning agents (Architect, Specifier, Tester). |
| `--scorer-provider` | | `--provider` | A different provider for the Quality Scorer. Needs its own key. |
| `--api-key` | `-k` | none | API key for `--provider`. Prefer the environment variable so the key does not end up in shell history. |

Default models per provider:

| Provider | Planning | Scorer | Implementer + repair |
|---|---|---|---|
| `claude` | `claude-haiku-5-5` | `claude-haiku-5-5` | `claude-sonnet-5-5` |
| `gemini` | `gemini-2.5-flash` | `gemini-2.5-flash` | same as planning |
| `groq` | `openai/gpt-oss-120b` | `openai/gpt-oss-120b` | same as planning |
| `deepseek` | `deepseek-chat` | `deepseek-chat` | same as planning |
| `openrouter` | `auto` | `auto` | same as planning |

The submitted Harbor tasks were produced with the `claude` provider only.

**Resuming a run**

| Option | Default | Description |
|---|---|---|
| `--resume FILE` | none | Continue a run saved with `--output`. Reuses its specs and proven tasks and builds only what is missing. The saved run must use the same base commit. |
| `--recheck` | off | With `--resume`: re-prove every saved task in Docker under the current rules (calibration + mutation testing) before building anything new. With no API key available, no model call is made and nothing new is built. |

### API key resolution

Checked in this order; the first non-placeholder value wins:

1. `--api-key`
2. The provider's environment variable

   | Provider | Variable |
   |---|---|
   | `claude` / `anthropic` | `ANTHROPIC_API_KEY` |
   | `gemini` / `google` | `GEMINI_API_KEY` |
   | `groq` | `GROQ_API_KEY` |
   | `deepseek` | `DEEPSEEK_API_KEY` |
   | `openrouter` | `OPENROUTER_API_KEY` |

3. A `.env` file: in `PATH`, in `PATH/backend`, `PATH/server`, `PATH/api` or `PATH/src`, then in parent
   directories up to the nearest git root (at most 10 levels).

Values starting with `your-` and the literal `placeholder` are ignored, so the sample `.env.example`
never counts as a key.

### Examples

```bash
# Submission run: 5 Harbor tasks for click 8.5.1, capped at $0.45
ev generate ./click --repo click --harbor ./harbor_output --budget 0.45 --output run.json

# Specs only, no Docker: quick look at what the Architect proposes
ev generate ./click --skip-validation --tasks 3

# Continue an interrupted run, building only the missing tasks
ev generate ./click --repo click --harbor ./harbor_output --resume run.json

# Re-prove saved tasks with Docker only (no API key needed)
ev generate ./click --repo click --harbor ./harbor_output \
    --resume ./evidence/submitted_run.json --recheck

# Keep every candidate package for debugging
ev generate ./click --repo click --work-dir ./ev_work --workers 1
```

### Outputs

| Path | Written when |
|---|---|
| `<harbor>/task-NN-<slug>/` | `--harbor` is given and the task was proven |
| `<harbor>/GENERATION_REPORT.md` / `.json` | `--harbor` is given (also when no task was proven) |
| `<output>` JSON | `--output` is given |
| `<work-dir>/...` | `--work-dir` is given |

---

## `ev harbor-validate`

```text
ev harbor-validate TASKS_DIR [--jobs DIR] [--concurrency N] [--agents LIST]
```

Runs the official Harbor validation matrix on exported packages. `nop` (no changes) must score **0.0**
and `oracle` (reference patch) must score **1.0** on every task. Writes `VALIDATION.md` and
`VALIDATION.json` next to the tasks. The exit code is `1` if any task fails, so it can gate CI.

| Argument / option | Short | Default | Description |
|---|---|---|---|
| `TASKS_DIR` | | required | A directory of task packages, or a single package (a folder containing `task.toml`). |
| `--jobs` | | `./harbor_jobs` | Where Harbor writes job results, one subfolder per agent. |
| `--concurrency` | `-n` | `3` | Trials run concurrently. |
| `--agents` | | `nop,oracle` | Comma-separated Harbor agents to run. |
| `--evidence` | | `./evidence/harbor_validation` | Copy each agent's raw Harbor job here (absolute paths rewritten as relative) so it can be committed. Pass `""` to skip. |

Requires `harbor` on `PATH` (`pip install "harbor==0.25.*"`) and a running Docker daemon.

Under the hood, each agent runs:

```bash
harbor run -p TASKS_DIR -a AGENT -k 1 -n CONCURRENCY -o JOBS/AGENT --no-delete -y
```

---

## `ev harbor-export`

```text
ev harbor-export INPUT_FILE --repo REPO [--output DIR] [--commit SHA]
```

Converts a saved pipeline result (`ev generate --output run.json`) into Harbor task directories
without calling any model or running Docker.

| Argument / option | Short | Default | Description |
|---|---|---|---|
| `INPUT_FILE` | | required | JSON produced by `ev generate --output`. Must contain a non-empty `tasks` list. |
| `--repo` | `-r` | required | Starter repo: `click`, `zod` or `jsoncpp`. |
| `--output` | `-o` | `./harbor_tasks` | Output directory for the packages. |
| `--commit` | `-c` | from JSON | Base commit SHA. Falls back to `analysis.git.head_sha` in the JSON, then `HEAD`. |

Prefer `ev generate --harbor` for submissions: it also writes `GENERATION_REPORT.md` and exports only
tasks that passed calibration in that run.

---

## `ev login`

```text
ev login [--url URL] [--token TOKEN]
```

Stores dashboard credentials in `~/.config/escapevelocity/config.json` for use by `ev analyze --push`.
Prompts for any value not given as an option.

| Option | Short | Description |
|---|---|---|
| `--url` | `-u` | Base URL of the **backend API** (for a local setup, `http://localhost:8000`). The CLI posts to `<url>/api/v1/cli/push`. |
| `--token` | `-t` | API token accepted by the backend (see `_VALID_TOKENS` in [`backend/app/api/cli.py`](../backend/app/api/cli.py)). |

## `ev logout`

Removes the stored dashboard URL and token from the config file.

## `ev status`

Shows the CLI version, the configured dashboard URL, connection state and the first 8 characters of
the stored token.

---

## Environment variables read by the CLI

| Variable | Used by |
|---|---|
| `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY` | `ev generate` key resolution |
| `LITELLM_LOCAL_MODEL_COST_MAP` | Set to `True` for Harbor runs if unset (avoids a network fetch at startup) |
| `PYTHONIOENCODING` | Set to `utf-8` for Harbor runs if unset (Windows consoles) |
