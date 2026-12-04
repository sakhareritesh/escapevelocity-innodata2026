# Contributing to EscapeVelocity

Thanks for helping improve EscapeVelocity. This guide covers the development setup, where code lives,
and what a change needs before it is merged.

## Where things live

| Path | What it is | Used by the submission |
|---|---|---|
| `cli/src/escapevelocity/` | The `ev` CLI: Cartographer, agent pipeline, Docker calibration, Harbor export | **Yes**: this is the source of truth |
| `harbor_output/` | Submitted task packages and validation evidence | **Yes** |
| `evidence/` | Saved runs and logs referenced by `TECHNICAL.md` | **Yes** |
| `backend/` | FastAPI server for the optional web dashboard | No |
| `frontend/` | Next.js 14 dashboard | No |
| `supabase/`, `backend/sql/` | Database schema for the dashboard | No |
| `docs/` | CLI and API references, troubleshooting | n/a |

### The `cli/` and `backend/` copies

`backend/app/analysis`, `pipeline`, `harbor` and `sandbox` started as copies of the CLI modules.

- `analysis/` differs only in import paths (`app.` vs `escapevelocity.`). A fix to one usually applies
  to the other.
- `pipeline/` and `harbor/` have **diverged**: the CLI gained Docker calibration, repair, mutation
  testing, the budget guard and resume support. Make pipeline changes in `cli/` first; port them to
  the backend only when the dashboard needs them.

## Development setup

Prerequisites: Python 3.12+ (the `ev` CLI alone runs on 3.11+, but Harbor 0.25 needs 3.12+), Git,
Docker. For the dashboard also Node.js 20+ and a Supabase project.

```bash
git clone https://github.com/sakhareritesh/escapevelocity-innodata2026
cd escapevelocity-innodata2026

python -m venv .venv
source .venv/bin/activate            # PowerShell: .venv\Scripts\Activate.ps1
pip install -e cli "harbor==0.25.*"

# Starter repository used for all end-to-end checks
git clone https://github.com/pallets/click
git -C click checkout 8.5.1
```

`click/` is a separate repository with its own `.git`; don't commit it here.

Dashboard: follow [`SETUP.md`](SETUP.md).

## Checking a change

There is no unit-test suite yet. Use the checks below, from cheapest to most complete.

| Change touches | Check |
|---|---|
| Cartographer (`analysis/`) | `ev analyze ./click --json > /tmp/after.json` and compare with the output before your change |
| Prompts or planning agents | `ev generate ./click --skip-validation --tasks 3` (specs only, a few cents) |
| Calibration, mutation, grading, Harbor formatting | Re-prove the submitted tasks with **no API key**: `ev generate ./click --repo click --harbor ./ev_work/check --resume ./evidence/submitted_run.json --recheck`, then `ev harbor-validate ./ev_work/check` |
| Anything in the pipeline | A full run with a small cap: `ev generate ./click --repo click --harbor ./ev_work/check --budget 0.45 --output run.json` |

The `--recheck` path is the most valuable regression check: it needs only Docker, and every
submitted task must still pass `nop = 0.0`, `oracle = 1.0`.

Write throwaway output under `ev_work/` or `harbor_jobs/` (both in `.gitignore`), never into
`harbor_output/`.

## Rules that protect the submission

- **Don't hand-edit anything in `harbor_output/`.** `TECHNICAL.md` states that no generated file was
  edited by hand. Packages may only change by re-running the pipeline, and the change must show up in
  `GENERATION_REPORT.md`.
- **Keep LF line endings** for `*.sh`, `*.diff`, `*.patch`, `*.toml`, `Dockerfile` and everything in
  `harbor_output/`. [`.gitattributes`](.gitattributes) enforces this; a CRLF `test.sh` or
  `patch.diff` breaks inside the Linux task container.
- **Never commit API keys or `.env` files.** Keys are read from the environment or a local `.env`,
  both ignored by git. Use `.env.example` for new settings, with a `your-…` placeholder value (the CLI
  treats those as unset).
- **Keep the budget guard in the call path.** Every model call must go through `structured_call` in
  `pipeline/budget.py`, so it reserves its worst-case cost before it runs.
- **Update the docs with the behaviour.** A new or changed `ev` option belongs in
  [`docs/CLI_REFERENCE.md`](docs/CLI_REFERENCE.md); a new backend route in
  [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md); a new error message users can hit in
  [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md).

## Code style

Follow the style of the surrounding code:

- Python: 4-space indent, double quotes, type hints on public functions, `from __future__ import
  annotations` at the top of modules, docstrings on public functions.
- Imports of heavy modules (tree-sitter, Docker helpers) stay inside the command functions in
  `cli.py`, so `ev --help` starts fast.
- Terminal output goes through `display.py` / the shared Rich `console`, not bare `print`, except for
  `--json` output.
- TypeScript: the existing Next.js / Tailwind setup; run `npm run build` in `frontend/` to type-check.

## Commits and pull requests

- Branch from `main`; keep one topic per pull request.
- Commit messages: a short imperative summary, optionally with a prefix such as `feat:`, `fix:` or
  `docs:`, then a body explaining *why* when it isn't obvious.
- In the pull request, say which checks from the table above you ran and paste the
  `ev harbor-validate` summary when the pipeline or Harbor code changed. The pull request template
  lists these.
