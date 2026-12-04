# EscapeVelocity

### An autonomous coding-task factory: Innodata AI Hackathon 2026, Track 1

EscapeVelocity reads a local clone of a repository at a fixed commit and produces **feature-development
tasks as Harbor 0.25 packages**. Each task is **proven in Docker** before it is exported.

Submitted configuration: **pallets/click 8.5.1**, base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.

| Deliverable | Where |
|---|---|
| Runnable source | `cli/` (the `ev` command) |
| Sample outputs (5 task packages) | `harbor_output/task-*` |
| Validation evidence | `harbor_output/VALIDATION.md` (Harbor nop/oracle), `evidence/harbor_validation/` (raw Harbor output: per-trial reward, grading and pytest log), `harbor_output/GENERATION_REPORT.md` (calibration, repairs, rejected candidates, mutation testing, cost) |
| Technical explanation | [`TECHNICAL.md`](TECHNICAL.md) |
| CLI / API references, troubleshooting | [`docs/`](docs/) (see [Documentation](#documentation)) |

---

## How it works

```
click @ 8.5.1 ─► Cartographer ─► Architect ─► MMR ─► Specifier + Scorer
                 (tree-sitter)    (Haiku 5.5)  (8 diverse)  (Haiku 5.5)
                                                              │
        ┌─────────────────────── per task, in parallel ───────┘
        ▼
   Implementer ─► Tester ─► Docker calibration ⇄ Repair ─► Mutation testing
   (Sonnet 5.5)   (Haiku)   base vs. patch:       (from real    (oracle must be
   search/replace           FAIL_TO_PASS /        pytest        caught when
   edits → git patch        PASS_TO_PASS          output)       broken)
        │
        ▼
   Harbor packages ─► harbor run -a nop (0.0) / -a oracle (1.0) ─► VALIDATION.md
```

- **Measured, not guessed.** `fail_to_pass.json` and `pass_to_pass.json` come from running the task's
  own verifier at the base commit and with the reference patch, inside the task's Docker image.
- **Hackathon reward rule.** Any regression fails → 0.0; otherwise the share of feature tests that pass.
- **Self-repairing.** Failed candidates are fixed from the real test output, or replaced by spares.
- **Novel features.** The Architect sees the existing public API *and* the upstream changes made after
  the base commit, so it doesn't propose features that already exist upstream.
- **Budget-safe.** A hard cap (default **$0.45** per run) is enforced before every model call.

Details: [`TECHNICAL.md`](TECHNICAL.md).

## Task package layout (Harbor 0.25)

```
task-01-<slug>/
  instruction.md            the only file the evaluated agent sees
  task.toml                 base_commit (40 chars), repository, license, F2P/P2P counts, mutation score, models
  environment/Dockerfile    python:3.12-slim, click cloned at base_commit, pip install -e . pytest
  solution/solve.sh         git apply /solution/patch.diff
  solution/patch.diff       reference implementation
  tests/test.sh             verifier entry point → /logs/verifier/reward.txt
  tests/grade.py            FAIL_TO_PASS / PASS_TO_PASS grading
  tests/fail_to_pass.json   feature tests (fail at base, pass with the solution)
  tests/pass_to_pass.json   existing click tests that must keep passing
  tests/feature/tests/...   hidden feature tests, copied into the repo only at verification time
```

## Quick start

Prerequisites: Git, Docker (running), Python (see below), and an Anthropic API key. The key is not
needed to re-verify the submitted tasks.

| What you run | Python version |
|---|---|
| `ev` CLI: `ev analyze`, `ev generate` (including the keyless `--recheck` below) | **3.11 or newer** |
| Harbor 0.25: `ev harbor-validate`, `harbor run` | **3.12 or newer** (Harbor's own requirement) |

Simplest: use **one Python 3.12+ environment** for everything. Tested with 3.11 (CLI) and 3.14 (CLI
and Harbor). On 3.11 you can generate and re-prove tasks in Docker, but `pip install "harbor==0.25.*"`
fails, so the Harbor nop/oracle check needs a 3.12+ environment.

```bash
# 1. Install the CLI and Harbor in a Python 3.12+ virtual environment
python3.12 -m venv .venv             # Windows: py -3.12 -m venv .venv
source .venv/bin/activate            # PowerShell: .venv\Scripts\Activate.ps1
pip install -e cli
pip install "harbor==0.25.*"         # needs Python 3.12+ (leave out on 3.11)

# 2. Starter repository at the base commit (clean working tree required)
git clone https://github.com/pallets/click
git -C click checkout 8.5.1          # cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

# 3. API key from the environment (never stored in the repo)
export ANTHROPIC_API_KEY=sk-ant-...  # PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-..."

# 4. Generate and prove 5 tasks (builds the Docker image on first run)
ev generate ./click --repo click --harbor ./harbor_output --budget 0.45

# 5. Official validation matrix: nop must score 0.0, oracle must score 1.0
ev harbor-validate ./harbor_output
```

Verify the submitted tasks **without an API key** (Docker only). This re-runs calibration and mutation
testing for every saved task, then runs Harbor's matrix:

```bash
ev generate ./click --repo click --harbor ./harbor_output --resume ./evidence/submitted_run.json --recheck
ev harbor-validate ./harbor_output
```

Single-task Harbor commands, as given in the participant guide:

```bash
harbor run -p harbor_output/task-01-<slug> -a nop    -k 1 -o ./nop_out    --no-delete -y
harbor run -p harbor_output/task-01-<slug> -a oracle -k 1 -o ./oracle_out --no-delete -y
```

`ev harbor-validate` also copies Harbor's raw output into `evidence/harbor_validation/{nop,oracle}/`,
with machine-specific absolute paths rewritten as relative ones. Each trial folder has
`verifier/reward.txt`, `verifier/grading.json` (FAIL_TO_PASS / PASS_TO_PASS breakdown),
`verifier/pytest.log` and `verifier/test_results.json` (the outcome of every test).

## Notes for reviewers

- **Two tasks ship an updated copy of an existing test file.** Tasks 01 and 03 add a key to the dict
  returned by `to_info_dict()`, so one expectation in click's `tests/test_info_dict.py` has to change.
  Their hidden tests include that file, which replaces the original at grading time. Each copy differs
  from click's original by exactly one added line (`"allow_prefix": False` in task 01, `"step": None`
  in task 03). The one test that needs the change becomes a FAIL_TO_PASS test; the other 37 tests in
  the file stay in PASS_TO_PASS, so regression coverage of that file is unchanged. The agent is told
  about this in `instruction.md`.
- **Building a task image needs internet access.** `environment/Dockerfile` clones click from GitHub
  at the pinned base commit and installs it with pip. Grading itself runs inside the built image and
  needs no network.
- **Five tasks were requested and five were produced.** The run proposes spare candidates; three were
  not built because the run's budget cap was reached. They are listed with the reason in
  `harbor_output/GENERATION_REPORT.md`. Use `--tasks` and `--budget` to make more.

## CLI reference

| Command | What it does |
|---|---|
| `ev analyze <path>` | Static analysis only: languages, modules, dependency/call graphs, ranked extension points |
| `ev generate <path> --repo click --harbor <dir>` | Full pipeline; exports only tasks proven in Docker, plus `GENERATION_REPORT.md` |
| `ev harbor-validate <dir>` | Runs `harbor run -a nop` and `-a oracle` on every task; writes `VALIDATION.md` |
| `ev harbor-export <run.json> --repo click` | Re-export packages from a saved run (`ev generate ... --output run.json`) |

Useful `ev generate` options: `--tasks 5`, `--budget 0.45` (USD cap), `--oversample 3` (spare candidates),
`--workers 3` (tasks built in parallel), `--work-dir <dir>` (keep candidate packages),
`--skip-validation` (specs only, no Docker).

Every command and option, with defaults: [`docs/CLI_REFERENCE.md`](docs/CLI_REFERENCE.md).

## Documentation

| Document | Contents |
|---|---|
| [`TECHNICAL.md`](TECHNICAL.md) | Design decisions, task-variation strategy, assumptions, models, run log |
| [`docs/CLI_REFERENCE.md`](docs/CLI_REFERENCE.md) | Every `ev` command and option, API key resolution, outputs |
| [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) | Common errors and fixes: API keys, base commit, budget stops, Docker, Harbor, Windows |
| [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md) | REST API of the optional dashboard backend |
| [`SETUP.md`](SETUP.md) | Setting up the optional web dashboard (Supabase, backend, frontend) |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Development setup, how to check a change, rules that keep the submission valid |

## Models and tools

Runtime models: `claude-haiku-5-5` (Architect, Specifier, Scorer, Tester, test repairs) and
`claude-sonnet-5-5` (Implementer, code repairs). Development tools, including the AI coding assistant
used to build the project, are declared in [`TECHNICAL.md`](TECHNICAL.md#6-models-and-tools-declaration).

## Repository layout

```
cli/src/escapevelocity/
  analysis/      Cartographer: tree-sitter parsing, graphs, complexity, extension points
  pipeline/      agents (architect, specifier, scorer, implementer, tester, repair), builder,
                 orchestrator, prompts, budget guard, source context
  harbor/        task format (formatter, harness), Docker calibration, mutation testing,
                 Harbor runner, starter-repo configs
  patching.py    search/replace edits and git patch generation
harbor_output/   submitted sample outputs and validation evidence
backend/, frontend/, supabase/   optional web dashboard (not needed for the submission)
```
