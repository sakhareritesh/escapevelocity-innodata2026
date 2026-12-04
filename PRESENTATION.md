# EscapeVelocity: presentation content

Content for the hackathon slide template, one section per slide. Every number comes from the submitted
run (`harbor_output/GENERATION_REPORT.md`, `harbor_output/VALIDATION.md`). Ready-made 1920×1080 images
of the title, architecture, tech-stack, validation and results slides are in the video folder (`slides/`).

---

## Slide 1: Title

- **Project:** EscapeVelocity, an autonomous coding-task factory
- **Problem statement:** Track 1, Coding Task Factory
- **Team / team leader:** *(fill in)*

## Slide 2: The idea

AI coding agents need fresh, realistic, *verified* tasks, and writing them by hand is slow.
EscapeVelocity reads one repository at a fixed commit and produces **five feature-development tasks**.
Each comes with a specification, a reference solution, hidden tests, and proof in Docker that it all
works. Output is in Harbor 0.25 format.

**One command:** `ev generate ./click --repo click --harbor ./harbor_output`

## Slide 3: What makes it different

| Common approach | EscapeVelocity |
|---|---|
| Trust the generated tests | Every task is **run in Docker** at the base commit and with the patch; FAIL_TO_PASS / PASS_TO_PASS are measured, not guessed |
| Discard failures | A **Repair agent** fixes code or tests from the real pytest output; spare candidates replace the rest |
| Hope the tests are strong | **Mutation testing** breaks the oracle on purpose; the tests must catch it |
| Regenerate whole files | **Search/replace edits** on the real source → clean git patches, even for a 3,000-line `core.py` |
| Features might already exist | The Architect sees the public API with parameters **and upstream's unreleased changes**; the Specifier checks the real source for novelty |
| Unbounded API spend | A **hard budget guard** reserves each call's worst-case cost before calling |

## Slide 4: Features

1. **Cartographer:** tree-sitter ASTs, dependency and call graphs, complexity → 470 ranked extension points in click's library code
2. **Planning agents (Haiku 5.5):** Architect → MMR diversity (8 candidates) → Specifier → Quality Scorer
3. **Build & prove (Sonnet 5.5 + Docker):** Implementer → Tester → Docker calibration ⇄ Repair → Mutation testing, 3 tasks in parallel
4. **Harbor export + validation:** `ev harbor-validate` runs Harbor's `nop` and `oracle` agents and writes `VALIDATION.md`
5. **Resume and re-proof:** `--resume` continues a run; `--recheck` re-proves all tasks in Docker **without an API key**
6. **Evidence:** `GENERATION_REPORT.md` with every candidate (including rejected ones), calibration attempts, repairs, mutants and cost

## Slide 5: Process flow

Use `slides/02_architecture.png`. Three lanes:
1. Understand & plan: Cartographer → Architect → MMR → Specifier + Scorer
2. Build & prove: Implementer → Tester → Docker calibration ⇄ Repair → Mutation testing
3. Ship: Harbor packages → `harbor run` nop/oracle → evidence

## Slide 6: Screens

Frames from the demo clips: the pipeline log with live Docker containers (`03_generate_pipeline_run`),
a task's `instruction.md` (`04_task_package_tour`), and the Harbor 5/5 PASS table
(`05_harbor_validate_nop_oracle`).

## Slide 7: Validation (how a task is proven)

Use `slides/04_validation.png`.
- Run 1 (base commit): hidden feature tests fail, existing tests pass.
- Run 2 (base + reference patch): everything passes.
- Reward: any PASS_TO_PASS failure → 0.0; otherwise passed FAIL_TO_PASS / total.
- Harbor: nop = 0.0, oracle = 1.0. Mutation: a broken oracle must score below 1.0.

## Slide 8: Results (submitted run)

Use `slides/05_results.png`.

| Task | F2P | P2P | Mutants killed | nop | oracle |
|---|---|---|---|---|---|
| Unique-prefix matching in `Choice.convert` (opt-in) | 11 | 2433 | 6/6 | 0.0 | 1.0 |
| `max_lines` truncation for `echo_via_pager` | 14 | 2434 | 6/6 | 0.0 | 1.0 |
| `step` constraint for `IntRange` | 12 | 2433 | 6/6 | 0.0 | 1.0 |
| Quote-preserving mode for `split_arg_string` | 7 | 2434 | 6/6 | 0.0 | 1.0 |
| Result-count `summary` callable for `Group.result_callback` | 9 | 2434 | 5/5 | 0.0 | 1.0 |

**5/5 tasks pass Harbor's validation matrix, and every mutant is killed.** 53 FAIL_TO_PASS feature
tests in total; 3 automatic repairs; one hand-written test (task 05, see `TECHNICAL.md`).

## Slide 9: Technologies

Python · Typer · Rich · tree-sitter · NetworkX · Anthropic Claude API (Haiku 5.5, Sonnet 5.5;
tool-use structured output, prompt caching) · Docker · pytest 9.2 · git · Harbor 0.25.
Development used Claude Code as an AI coding assistant (declared in `TECHNICAL.md`).

## Slide 10: Cost

| Item | Cost |
|---|---|
| Planning (Haiku 5.5: Architect, Specifier, Scorer, Tester) | $0.034 |
| Building (Sonnet 5.5: Implementer, Repair) | $0.353 |
| **All five submitted tasks** | **$0.387** |
| Re-proof of all five in Docker (`--recheck`) | $0.000 |

A hard cap is enforced per run. In the submitted run, the guard stopped the 5th build when its worst case
didn't fit the cap. `--resume` then finished it for $0.033, reusing the specs already paid for.

## Slide 11: Deliverables

| Deliverable | Where |
|---|---|
| Runnable source | `cli/` (`pip install -e cli`), `Dockerfile` for a containerised run |
| Sample outputs | `harbor_output/task-01 … task-05` (Harbor 0.25, base commit `cf19179e…`) |
| Validation evidence | `harbor_output/VALIDATION.md`, `GENERATION_REPORT.md`, `evidence/` (failure cases) |
| Technical explanation | `TECHNICAL.md` |
| Walkthrough demo | video (about 5 min) |
