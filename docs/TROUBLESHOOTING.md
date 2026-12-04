# Troubleshooting

Common errors when running EscapeVelocity, what causes them and how to fix them. Messages are quoted
as the CLI prints them, so you can search this page for the text you see.

- [Installation](#installation)
- [`ev generate`](#ev-generate)
- [Docker and Harbor](#docker-and-harbor)
- [Reading the generation report](#reading-the-generation-report)
- [Windows](#windows)
- [Web dashboard and `ev analyze --push`](#web-dashboard-and-ev-analyze---push)

---

## Installation

**`ev: command not found` / `'ev' is not recognized`**

The CLI is not installed in the active environment, or the environment's scripts folder is not on
`PATH`.

```bash
python -m pip install -e cli
python -m escapevelocity.cli --help   # works even when the script folder is not on PATH
```

**tree-sitter build or import errors**

The CLI needs Python **3.11 or newer** (`requires-python = ">=3.11"`); Harbor needs **3.12 or newer**
(see below). The `tree-sitter-*` grammar
packages ship prebuilt wheels for current Python versions. On an older interpreter pip falls back to
building from source and fails. Check with `python --version` and recreate the virtual environment
with a supported interpreter.

---

## `ev generate`

**`--repo is required to build and validate tasks.`**

Building and proving tasks needs a starter-repo configuration (Docker image, install and test
commands). Pass `--repo click`. To see only the specs, without Docker, use `--skip-validation`
(and no `--harbor`).

**`Unknown starter repo '<name>'. Choose from: click, zod, jsoncpp`**

`--repo` takes a configuration key, not a URL. Only `click` has been validated end to end; see
[Limitations](../TECHNICAL.md#8-limitations).

**`No API key found for provider '<provider>'.`**

The key is looked up in this order: `--api-key`, the provider's environment variable
(`ANTHROPIC_API_KEY` for `claude`), then `.env` files in and above the project. Values that start with
`your-` are treated as unset, so copying `.env.example` without editing it does not count. Full
details: [CLI reference → API key resolution](CLI_REFERENCE.md#api-key-resolution).

```bash
export ANTHROPIC_API_KEY=sk-ant-...        # bash / zsh
$env:ANTHROPIC_API_KEY = "sk-ant-..."      # PowerShell
```

To re-prove saved tasks without any key, use `--resume <run.json> --recheck`.

**`base commit <sha> is not checked out (HEAD is <sha>).`**

`--commit` must be the commit currently checked out. Run the `git checkout` command printed with
the error, or leave out `--commit` to use `HEAD`. For the submission:

```bash
git -C click checkout 8.5.1   # cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

**`the repository has uncommitted changes; tasks must start from a clean commit.`**

Tasks are defined relative to an exact commit, so tracked files must be unmodified. Untracked files
are ignored by this check. Inspect and reset the starter clone (this discards local edits in it):

```bash
git -C click status
git -C click checkout -- .
```

**`the saved run used a different base commit.`**

`--resume` only continues a run made at the same commit. Check out the commit recorded as
`base_commit` in the JSON file, or start a fresh run.

**`<stage>: skipped, it could cost up to $X and only $Y of the $Z cap is left`**

The budget guard refused a call whose worst-case cost no longer fits under `--budget`. This is
expected behaviour, not a crash: tasks already proven are kept and exported. To finish the remaining
tasks, resume the saved run with a top-up budget, which reuses everything already paid for:

```bash
ev generate ./click --repo click --harbor ./harbor_output \
    --resume run.json --output run2.json --budget 0.10
```

This only works if the first run was started with `--output run.json`. The resumed run records the
earlier spend, so `GENERATION_REPORT.md` shows the total cost across both runs.

**`Docker is not running; it is required to validate tasks`**

Start Docker Desktop (or the Docker daemon) and wait until `docker info` succeeds, then re-run.

---

## Docker and Harbor

**`docker build failed: …`**

The task image (`python:3.12-slim`, click cloned at the base commit) is built on the first run and
then cached. Build failures are almost always network related: the build pulls the base image,
clones click from GitHub and installs from PyPI. Retry on a stable connection, and check proxy
settings in Docker Desktop → Settings → Resources → Proxies.

Calibration containers themselves run with `--network none`; they never need the network.

**First run is slow**

Expected. The first `ev generate` builds the task image and the first `harbor run` builds Harbor's
environment for each task. Later runs reuse the cached images.

**`'harbor' is not installed.`**

```bash
pip install "harbor==0.25.*"
```

Install it into the same environment as `ev`, so it is on the same `PATH`.

**`pip install "harbor==0.25.*"`: `No matching distribution found`**

Harbor 0.25 requires Python **3.12 or newer**. pip says so in a line like
`Ignored the following versions that require a different python version`. The `ev` CLI itself runs
on 3.11, so `ev analyze` and `ev generate` (including `--recheck`) work there, but Harbor does not.
Create a 3.12+ environment and install both into it:

```bash
python3.12 -m venv .venv             # Windows: py -3.12 -m venv .venv
source .venv/bin/activate            # PowerShell: .venv\Scripts\Activate.ps1
pip install -e cli "harbor==0.25.*"
```

**`no task.toml found under '<dir>'.`**

`ev harbor-validate` expects either a single task package (a folder with `task.toml`) or a folder
whose direct subfolders are packages. Point it at `harbor_output/`, not at the repository root or a
file inside a task.

**`nop` scores above 0.0 or `oracle` scores below 1.0**

`ev harbor-validate` exits with code `1` and marks the task `FAIL` in `VALIDATION.md`. Things to
check:

1. Line endings. Shell scripts, patches and Dockerfiles in task packages must use LF. The repository's
   [`.gitattributes`](../.gitattributes) enforces this; if you copied packages by another route, convert
   them back with `git add --renormalize .` or `dos2unix`.
2. The base commit in `task.toml` matches the one the image was built at.
3. Re-prove the task locally: `ev generate ./click --repo click --harbor ./harbor_output
   --resume run.json --recheck`. This re-runs calibration and mutation testing and reports the exact
   failing tests.

Harbor's own job output, including verifier logs, is kept under `--jobs` (default `./harbor_jobs/`).

---

## Reading the generation report

`GENERATION_REPORT.md` lists every candidate, including those that were not exported, with the
reason. Common reasons:

| Reason | Meaning |
|---|---|
| `VALID` | Proven: feature tests fail at the base commit, pass with the patch, and no existing test regresses |
| `spare` | Not needed: enough tasks were proven before this candidate was built |
| `skipped (budget)` | The budget cap was reached before this candidate could be built |
| `rejected (spec)` | The feature already exists in the codebase or upstream |
| `implementation edits could not be applied` | The Implementer's search/replace edits did not match the source |
| `implementation produced an empty patch` | The edits changed nothing |
| `feature tests did not compile` | The Tester's module has a syntax or import error |
| `calibration failed` / pytest output | After repairs, the tests still did not separate base from patch, or the patch broke existing tests |

Pass `--work-dir ./ev_work` to keep every candidate package on disk and inspect what was generated.
`ev_work/` is already in `.gitignore`.

---

## Windows

- **Use LF for task files.** The repository's `.gitattributes` handles this on checkout; don't
  disable it with `core.autocrlf` overrides for `harbor_output/`.
- **Garbled symbols or `UnicodeEncodeError`.** Run in Windows Terminal, or set
  `$env:PYTHONIOENCODING = "utf-8"`. Harbor runs started by `ev harbor-validate` set it automatically.
- **Running `ev` inside the provided Docker image** mounts the host's Docker socket. Mount the working
  directory at the same path inside and outside the container, as shown at the top of the root
  [`Dockerfile`](../Dockerfile), so the paths Harbor passes to the host daemon exist on the host. A
  Windows path such as `E:\work` cannot be mounted at the same path inside a Linux container, so run
  those commands from a WSL 2 shell.

---

## Web dashboard and `ev analyze --push`

The dashboard is optional and not needed for the hackathon submission.

**`Not connected. Run 'ev login' first.`**

No dashboard credentials are stored. Run `ev login`. `ev status` shows the current configuration.

**`Cannot connect to dashboard at <url>. Is the server running?`**

The URL given to `ev login` must be the **backend API** (`http://localhost:8000` with the default
setup), not the Next.js frontend on port 3000. The CLI posts to `<url>/api/v1/cli/push`. Note that the
interactive `ev login` prompt defaults to port `8001`; type the port your backend actually uses.
Check the backend with `curl http://localhost:8000/health`.

**`Invalid API token. Run 'ev login' to update credentials.`**

The token must be one the backend accepts (`_VALID_TOKENS` in
[`backend/app/api/cli.py`](../backend/app/api/cli.py)). Re-run `ev login` with that token.

**Push returns `500` mentioning `cli_projects` or `cli_analyses`**

Those tables are created by a separate script, not by the main migration. Run
[`backend/sql/cli_tables.sql`](../backend/sql/cli_tables.sql) in the Supabase SQL editor.

**`Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_KEY in .env to use the web UI.`**

`SUPABASE_URL` and `SUPABASE_SERVICE_KEY` are missing in `backend/.env`. The server still
starts without them (only `/health`, `/api/v1/pipelines/providers` and `/api/v1/harbor/*` work), so
check the variables, then restart. See [`SETUP.md`](../SETUP.md).

**`<KEY> is not configured (required for provider '<p>')`**

The pipeline routes read provider keys from the backend's environment, not from the browser. Set the
key in `backend/.env` and restart the backend. `GET /api/v1/pipelines/providers` shows which providers
have a key configured.
