# EscapeVelocity: demo notes

The full walkthrough-video script (narration, timings, clip list, edit notes) lives with the video
assets in `VIDEO_SCRIPT.md`. This file keeps the live-demo commands and short answers for judges'
questions (finalist presentation).

## Live demo commands

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."          # never typed on screen during recording
ev analyze D:\pallet-testing\click --top 10
ev generate D:\pallet-testing\click --repo click --harbor .\harbor_output
ev harbor-validate .\harbor_output
```

Single task, exactly as in the participant guide:

```powershell
harbor run -p .\harbor_output\task-01-<slug> -a nop    -k 1 -o .\nop_out    --no-delete -y
harbor run -p .\harbor_output\task-01-<slug> -a oracle -k 1 -o .\oracle_out --no-delete -y
```

## Short answers for judges

- **Which repository?** pallets/click only, release 8.5.1, base commit
  `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. The zod and jsoncpp configurations exist, but they
  were not used or validated.
- **How do you know a task is valid?** Every candidate runs in its own Docker image at the base
  commit and with the reference patch. FAIL_TO_PASS and PASS_TO_PASS are measured from those runs.
  Nothing is exported without passing. Harbor nop and oracle then confirm 0.0 and 1.0.
- **What if the generated code or tests are wrong?** The Repair agent reads the real pytest
  output and fixes the code or the tests (at most 2 rounds). If it still fails, a spare candidate
  replaces it. Rejected candidates and the reasons are in `GENERATION_REPORT.md`.
- **Are the tests strong?** Mutation testing breaks the reference solution on purpose. The feature
  tests must catch each mutant. Scores are in every `task.toml`.
- **Are the features new?** The Architect sees the existing public API and the upstream changes made
  after the base commit (click's unreleased 8.6.0 work), and must not propose either.
- **Are the tasks different?** MMR diversity over 8 candidates, rules requiring different behaviour
  (not renaming), and at most two tasks per source file.
- **Cost?** Hard cap enforced before every model call (default $0.45 per run). Haiku 5.5 handles
  planning and tests; Sonnet 5.5 handles code. The real cost of the submitted run is in
  `GENERATION_REPORT.md`.
- **Manual fixes?** None. Every fix was made by the pipeline's Repair agent and is logged.
- **Models and tools?** Declared in `TECHNICAL.md`, including the AI coding assistant used during
  development.
