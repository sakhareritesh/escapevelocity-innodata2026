## What and why

<!-- What does this change, and why is it needed? Link an issue if there is one. -->

## Area

- [ ] `cli/` pipeline or analysis
- [ ] Harbor packaging / validation
- [ ] `backend/` or `frontend/` (dashboard)
- [ ] Documentation only

## Checks run

<!-- See CONTRIBUTING.md → "Checking a change". Tick what you ran. -->

- [ ] `ev analyze ./click` output compared before and after
- [ ] `ev generate ./click --skip-validation` (specs only)
- [ ] `--resume ./evidence/submitted_run.json --recheck` re-proved the submitted tasks
- [ ] `ev harbor-validate`: every task `nop = 0.0`, `oracle = 1.0`
- [ ] `npm run build` in `frontend/` (frontend changes)

<details>
<summary>ev harbor-validate summary</summary>

```text
paste here
```

</details>

## Submission safety

- [ ] No hand edits under `harbor_output/`
- [ ] No API keys, tokens or `.env` files committed
- [ ] Docs updated for new options, routes or error messages (`docs/`)
