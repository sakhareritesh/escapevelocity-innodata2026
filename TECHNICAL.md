# EscapeVelocity: technical explanation

Innodata AI Hackathon 2026, Track 1: Coding Task Factory.

EscapeVelocity is a pipeline that reads a local clone of **pallets/click**, checked out at release
**8.5.1** (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`). It produces five feature-development tasks as
Harbor 0.25 task packages, each proven in Docker before it is exported. This document covers the
design decisions, assumptions, reused components, model choices and the task-variation strategy.
The measured results of the submitted run are in `harbor_output/GENERATION_REPORT.md` and
`harbor_output/VALIDATION.md`.

---

## 1. Pipeline overview

```
local clone @ base commit
  │
  ├─ Cartographer (static)   tree-sitter ASTs, dependency + call graphs, complexity
  │                          → ranked extension points
  ├─ Architect   (Haiku)     12 feature ideas; sees the public API and upstream work after the base
  ├─ MMR                     8 behaviourally diverse candidates (5 + 3 spares)
  ├─ Specifier   (Haiku)     source-grounded spec: requirements, public interface, edge cases
  ├─ Scorer      (Haiku)     clarity / testability / achievability / completeness, gate ≥ 0.60
  │
  ├─ per task, 3 in parallel:
  │    Implementer (Sonnet)  search/replace edits on the real files → git patch (the oracle)
  │    Tester      (Haiku)   one hidden pytest module that tests only the spec
  │    Calibration (Docker)  verifier at base and with the patch → FAIL_TO_PASS / PASS_TO_PASS
  │    Repair  (Haiku→Sonnet) fixes code or tests from the real pytest output, ≤ 2 rounds
  │    Mutation    (Docker)  up to 6 operator mutants of the oracle; feature tests must catch them
  │
  ├─ spares replace candidates that fail, until 5 tasks are proven or the budget is used
  ├─ Harbor export           instruction.md, task.toml, environment/, solution/, tests/
  └─ ev harbor-validate      harbor run -a nop (expect 0.0) and -a oracle (expect 1.0)
```

Commands:

```bash
pip install -e cli
pip install "harbor==0.25.*"
export ANTHROPIC_API_KEY=...            # read from the environment, never stored in files
git clone https://github.com/pallets/click && git -C click checkout 8.5.1
ev generate ./click --repo click --harbor ./harbor_output --budget 0.45
ev harbor-validate ./harbor_output
```

## 2. Design decisions

**Prove tasks; don't trust the generator.** A task is exported only after its own verifier has run in
the task's Docker image twice: once at the base commit and once with the reference patch.
`FAIL_TO_PASS` holds the feature tests that fail before and pass after. `PASS_TO_PASS` holds the
existing tests that pass in both runs. Both lists are measured, not predicted (the SWE-bench
methodology). A candidate is rejected if the patch breaks any existing test, or if fewer than 3
feature tests fail before and pass after.

**The verifier implements the hackathon reward rule exactly.** `tests/grade.py`: if any
`PASS_TO_PASS` test fails, reward = 0.0; otherwise reward = passed `FAIL_TO_PASS` / total. It writes
`/logs/verifier/reward.txt`. The hidden feature tests are copied into the repository only at
verification time, so the agent being evaluated never sees them.

**Edits, not whole files.** click's `core.py` is over 3,000 lines, so regenerating whole files is slow,
expensive and error-prone. The Implementer receives line-numbered excerpts of the real source (the
symbols named in the spec's `code_locations`, a module header and an outline). It returns exact
search/replace edits. Edits are applied in memory, and the patch is built with a throwaway git index
(`git diff --cached` against the base commit), so it applies cleanly with `git apply` in the container.

**Repair from real evidence.** When calibration fails, the Repair agent receives the specification,
the changed regions of the patched files, the test module and the actual pytest failure output. It
decides whether the implementation or the tests are wrong. It may not weaken tests or change the
spec, and fixed tests must still fail on the original code. Only the tests look wrong → Haiku tries
first. Existing tests break, collection fails, or it is a second round → Sonnet.

**Mutation testing as test-quality evidence.** Operator mutants (negated conditions, flipped
comparisons, `and`↔`or`, `True`↔`False`, `+`↔`-`, `return None`, `raise`→`pass`) are applied
only to lines the solution added. Each must still compile. Each mutant is run through the task's own
grader. A mutant is "killed" if the feature reward drops below 1.0.

**A hard budget, enforced per call.** Every LLM call first reserves its worst-case cost (estimated
input tokens × input price + `max_tokens` × output price). A call that cannot fit under the cap is
refused, and concurrent calls wait for open reservations, so parallel agents cannot overshoot the
cap together. Default cap: $0.45 per run. Prices are from Anthropic's public pricing page.

**Novelty against upstream.** "Generated features must not exist upstream." The Architect receives
the package's public API at the base commit. It also receives the changelog entries and commit
subjects that upstream (`origin/main`) added *after* the base commit, and is told not to propose that
work or anything equivalent. The upstream reference checked is recorded in `GENERATION_REPORT.md`.

**Reproducible environment.** `environment/Dockerfile`: `python:3.12-slim` + git, ca-certificates and
`less` (needed by click's pager tests). It clones click and checks out the full base SHA, then runs
`pip install -e . pytest==9.2.0`. Calibration containers run with `--network none`, which shows the
tests need no network access.

**Existing tests that a feature changes belong to the hidden tests.** A behaviour change can alter an
expected value in click's own test suite. For example, adding `allow_prefix` to `Choice.to_info_dict()`
changes an expected dict in `tests/test_info_dict.py`. Such edits are never put in the solution patch.
As with SWE-bench's test patch, the updated file ships in `tests/feature/` and replaces the agent's copy
at verification time. Calibration classifies its tests one by one: fail → pass becomes FAIL_TO_PASS,
pass → pass becomes PASS_TO_PASS. `instruction.md` tells the agent which file's expectations change.
The oracle patch therefore only touches library source.

**Defensive spec handling.** Models occasionally return a list field as a JSON *string*, sometimes with
broken quoting, or fold several fields into one string. `specnorm.py` recovers real lists, never
iterates a string character by character, and drops fragments. Every spec is normalized after the
Specifier and again before `instruction.md` is rendered.

**Resume and re-proof.** `ev generate --resume run.json` continues a saved run, reusing the paid-for
specs and proven tasks and building only what is missing. Adding `--recheck` re-proves every saved task
in Docker under the current rules: calibration and mutation testing, no model calls, and no API key
needed. Judges can therefore verify all five tasks with Docker alone.

## 3. Task-variation strategy

1. **Ranked extension points.** The Cartographer scores functions and classes by complexity, call-graph
   position and existing test coverage, so ideas start from realistic places to extend.
2. **Architect rules.** New features or deliberate behaviour changes only (no bug fixes). Each task
   must differ in behaviour, rules or interactions, not naming. Tasks should span different modules
   and difficulties. No network, TTY, timing or security exploits.
3. **MMR (maximal marginal relevance)** selects 8 of the ideas, trading extension-point score against
   similarity to the ideas already chosen (λ = 0.6).
4. **File spread.** At most two of the first-built candidates share a target file.
5. **Spares.** If a candidate fails in Docker, the next diverse spare is built instead of a near copy.

## 4. Assumptions

- The local clone is checked out at the base commit with a clean working tree. `ev generate`
  refuses otherwise, so tasks never start from a modified repository.
- All existing tests pass at the base commit in the task image (measured: 2434 passed, 0 failed).
- Tests that pass at base and with the patch form `PASS_TO_PASS`. Tests that are flaky in either
  run are excluded automatically, because they must pass in both.
- Hidden tests exercise only the public behaviour stated in `instruction.md`, which includes the
  exact public interface (names, signatures, messages) the tests rely on.

## 5. Reused components

| Component | Use |
|---|---|
| Harbor 0.25 | task format, `nop` and `oracle` agents, the official validation runs |
| Docker | task environments, calibration and mutation runs |
| pytest 9.2 | click's own test runner; a small plugin records each test outcome |
| git | base-commit checkout, patch creation (`diff --cached`), `git apply` in solve.sh |
| tree-sitter, NetworkX | parsing and graph analysis in the Cartographer |
| Anthropic Python SDK | Claude API calls with tool-use structured output and prompt caching |
| Typer, Rich | command-line interface and terminal output |

## 6. Models and tools (declaration)

**Models used by the pipeline at run time**

| Model | Used for |
|---|---|
| `claude-haiku-5-5` | Architect, Specifier, Quality Scorer, Tester, first-round test repairs |
| `claude-sonnet-5-5` | Implementer (reference solutions), code repairs and second-round repairs |

Each task's `task.toml` records the models in `[metadata].models`. The submitted run's token usage
and cost per model are listed in `harbor_output/GENERATION_REPORT.md`.

**Tools used to build the project**

| Tool | Use |
|---|---|
| Claude Code (Anthropic) | AI coding assistant used during development of the pipeline code, documentation and demo tooling |
| VS Code, Git, Docker Desktop, Harbor CLI | development, version control, validation |
| ffmpeg, Windows Terminal | recording the walkthrough demo |

## 7. Validation evidence produced on every run

| File | Contents |
|---|---|
| `harbor_output/GENERATION_REPORT.md/.json` | every candidate (including rejected ones and why), calibration attempts, repairs, F2P/P2P counts, mutation results, models, cost |
| `harbor_output/VALIDATION.md/.json` | Harbor `nop` and `oracle` rewards for every task, plus the commands used |
| `harbor_output/task-*/task.toml` | base commit, license, F2P/P2P counts, mutation score, models |

Manual fixes to generated outputs: **one test**. In run 5, a single feature test was added by hand to
task 05 (`test_summary_only_keeps_default_chaining_with_previous_callback`), because no generated test
covered the default of `replace`. Every other change to a task was made by the pipeline: the Repair
agent during calibration, or the corrected packaging and mutation code during `--recheck`. All of it
is listed in `GENERATION_REPORT.md`.

### Run log of the submitted output (failure cases included)

| Run | What happened | API cost |
|---|---|---|
| 1 | Planning stages fine (8 specs). Every Implementer call was rejected with HTTP 400: Sonnet 5.5 does not accept a *forced* `tool_choice`. No task built. **Fix:** the client now falls back to `tool_choice: auto` with an explicit instruction when a model rejects forcing. Evidence: `evidence/run1_failed_tool_choice/` | $0.0285 |
| 2 | Fresh run: 8 specs, 4 tasks proven in Docker (3 needed one automatic repair each). The budget guard then refused the 5th Implementer call, because its worst case ($0.073) exceeded what was left of the $0.41 cap ($0.056). Evidence: `evidence/run2_four_tasks_budget_stop/` | $0.3537 |
| 3 | `--resume` of run 2: reused its specs, built the next spare, and proved task 5 | $0.0334 |
| 4 | `--resume --recheck`, no API key: re-proved all 5 tasks after two packaging fixes found by reviewing run 2's output. (a) Two oracle patches had also edited the existing `tests/test_info_dict.py`; those edits now ship with the hidden tests. (b) Three specs had list fields returned as malformed JSON strings, so two `instruction.md` files listed requirements one character per line. All 5 tasks passed again. | $0.0000 |
| 5 | `--resume --recheck`, no API key, after reviewing the mutants that survived run 4 (tasks 02, 03 and 05 scored 5/6, 5/6 and 4/6). Three of the four survivors only changed docstring text (e.g. "if set" → "if not set"), which no test can detect. **Fix:** mutation testing now skips lines inside docstrings and other bare string statements. The fourth survivor was real: task 05's tests always passed `replace` explicitly, so flipping its default went unnoticed; one feature test was added for it. All 5 tasks re-proven with every mutant killed (6/6, 6/6, 6/6, 6/6, 5/5), and Harbor nop = 0.0 / oracle = 1.0 again. | $0.0000 |

Total model spend for the submitted outputs: **$0.387** (runs 2–5). Including the failed run 1 and a
one-call compatibility check ($0.0018): **about $0.418**.

## 8. Limitations

- The Harbor verifier is implemented for pytest repositories. The zod (vitest) and jsoncpp (ctest)
  configurations exist, but only click was used and validated.
- LLM output varies between runs, so a different run produces different tasks. Validity does not
  vary: nothing is exported without passing calibration.
- Mutation testing uses a small operator set on added code lines only (docstrings are skipped; up to
  6 mutants per task). It is evidence of test strength, not a proof.
