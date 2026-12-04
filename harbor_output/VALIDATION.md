# Harbor validation evidence

Generated: 2026-12-04T16:21:48

| Task | Difficulty | FAIL_TO_PASS | PASS_TO_PASS | Mutation score | nop reward | oracle reward | Result |
|---|---|---|---|---|---|---|---|
| `task-01-allow-unique-prefix-matching-in-choice-c` | medium | 11 | 2433 | 100% | 0.0 | 1.0 | PASS |
| `task-02-add-max-lines-truncation-option-to-echo` | medium | 14 | 2434 | 100% | 0.0 | 1.0 | PASS |
| `task-03-add-optional-step-constraint-to-intrange` | medium | 12 | 2433 | 100% | 0.0 | 1.0 | PASS |
| `task-04-add-opt-in-quote-preserving-mode-to-spli` | hard | 7 | 2434 | 100% | 0.0 | 1.0 | PASS |
| `task-05-add-optional-result-count-summary-callab` | medium | 9 | 2434 | 100% | 0.0 | 1.0 | PASS |

**5/5 tasks** meet the validation matrix (nop = 0.0, oracle = 1.0).

Commands:

    harbor run -p harbor_output -a nop -k 1 -o <out_dir> --no-delete -y
    harbor run -p harbor_output -a oracle -k 1 -o <out_dir> --no-delete -y

Raw Harbor output (paths relative to the repository root). Each trial folder holds
`verifier/reward.txt`, `verifier/grading.json` (FAIL_TO_PASS / PASS_TO_PASS breakdown),
`verifier/pytest.log` and `verifier/test_results.json` (outcome of every test):

- nop: `evidence/harbor_validation/nop/`
- oracle: `evidence/harbor_validation/oracle/`
