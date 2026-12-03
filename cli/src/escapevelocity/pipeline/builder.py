"""Build one task end to end and prove it in Docker.

    implement (search/replace edits)  ->  git patch of the SOURCE changes
    write hidden feature tests
    calibrate in Docker: run the verifier at the base commit and with the patch
        FAIL_TO_PASS = feature tests failing before and passing after
        PASS_TO_PASS = existing tests passing before and after
    repair from the real pytest output (at most N rounds)
    mutation-test the reference solution against the feature tests

Changes to EXISTING test files (a behaviour change can alter an expected value
in click's own tests) never go into the solution patch. Like the test patch in
SWE-bench, they ship with the hidden tests, and calibration classifies each of
their tests: fail -> pass is a feature test, pass -> pass a regression test.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from escapevelocity.harbor.docker_validator import DockerValidator, calibrate
from escapevelocity.harbor.formatter import slugify, write_task_package
from escapevelocity.harbor.mutation import generate_mutants, run_mutation_tests
from escapevelocity.harbor.repos import RepoConfig
from escapevelocity.patching import make_patch, normalize_path, patch_stats

from .budget import BudgetExceeded, CostGuard
from .implementer import generate_implementation
from .repair import repair_task
from .specs import test_module_path
from .tester import generate_tests


@dataclass
class BuildSettings:
    repo_path: str
    repo: RepoConfig
    base_commit: str
    validator: DockerValidator
    impl_client: object
    test_client: object
    guard: CostGuard
    work_dir: Path
    max_repairs: int = 2
    min_fail_to_pass: int = 3
    max_mutants: int = 6
    mutation_workers: int = 3
    log: Callable[[str], None] = field(default=lambda msg: None)

    def for_recheck(self) -> "BuildSettings":
        """Same settings without repairs: re-proving must not call any model."""
        return replace(self, max_repairs=0)


def is_test_path(path: str) -> bool:
    p = normalize_path(path)
    name = p.rsplit("/", 1)[-1]
    return p.startswith("tests/") or "/tests/" in f"/{p}" or name.startswith("test_") or name == "conftest.py"


def _split(files: dict[str, str], test_path: str) -> tuple[dict[str, str], dict[str, str]]:
    """(source changes for the solution patch, updated existing tests for the hidden tests)."""
    src = {p: c for p, c in files.items() if not is_test_path(p)}
    updated = {p: c for p, c in files.items() if is_test_path(p) and p != test_path}
    return src, updated


def _impl_files(files: dict[str, str], created: set[str]) -> list[dict]:
    return [
        {"path": p, "content": c, "action": "create" if p in created else "modify"}
        for p, c in sorted(files.items())
    ]


def _calibration_summary(report: dict) -> dict:
    return {
        "reason": report["reason"],
        "fail_to_pass": len(report["fail_to_pass"]),
        "pass_to_pass": len(report["pass_to_pass"]),
        "feature_total": report["feature_total"],
        "feature_failing_with_solution": len(report["feature_failing_with_solution"]),
        "feature_passing_at_base": len(report["feature_passing_at_base"]),
        "broken_existing": len(report["broken_existing"]),
        "base_seconds": report["base_seconds"],
        "solution_seconds": report["solution_seconds"],
    }


def build_task(task: dict, label: str, s: BuildSettings, reuse: bool = False) -> dict:
    """Build, calibrate, repair and mutation-test one task.

    With ``reuse`` the saved solution and tests of an earlier run are re-proven
    in Docker instead of being generated (use ``s.for_recheck()``: no model calls).
    Sets and returns ``task["harbor"]``; ``valid`` is True only when the task
    was proven in Docker.
    """
    notes = s.repo.agent_notes
    prev = dict(task.get("harbor") or {}) if reuse else {}
    test_path = prev.get("test_path") or test_module_path(task)
    h: dict = {"valid": False, "reason": "", "repairs": 0, "test_path": test_path, "attempts": []}
    task["harbor"] = h
    log = lambda msg: s.log(f"{label} {msg}")

    try:
        impl_out: dict = {}
        if reuse:
            impl = task.get("implementation") or {}
            files = {normalize_path(f["path"]): f["content"] for f in impl.get("files", [])}
            created = {normalize_path(f["path"]) for f in impl.get("files", []) if f.get("action") == "create"}
            saved_tests = (task.get("tests") or {}).get("feature_tests") or []
            test_content = next((f["content"] for f in saved_tests if f["path"] == test_path), "")
            for f in saved_tests:                       # updated existing tests from a previous split
                if f["path"] != test_path:
                    files.setdefault(normalize_path(f["path"]), f["content"])
            tests = {"tests": (task.get("tests") or {}).get("tests", [])}
            impl_out = {"implementation_notes": impl.get("notes", "")}
            if not files or not test_content:
                h["reason"] = "saved run has no solution or tests to re-prove"
                return h
            log("Recheck: re-proving the saved solution and tests in Docker (no model calls)")
        else:
            # 1. Reference solution
            log("Implementer: writing the reference solution (search/replace edits)")
            errors: list[str] | None = None
            res = None
            for attempt in range(2):
                try:
                    impl_out, res = generate_implementation(
                        task, s.repo_path, s.impl_client, notes, errors,
                        guard=s.guard, label=f"{label} implementer",
                    )
                except ValueError as exc:            # malformed / truncated model reply
                    errors = [f"previous reply was unusable: {exc}"[:300]]
                    log(f"implementer reply unusable ({str(exc)[:80]}); asking again")
                    continue
                if res.files and not res.errors:
                    break
                errors = res.errors or ["no edits were returned"]
                log(f"edits did not apply ({errors[0][:90]}); asking again")
            else:
                h["reason"] = "implementation edits could not be applied: " + "; ".join((errors or [])[:2])
                return h

            files, created = res.files, set(res.created)
            src, _ = _split(files, test_path)
            patch = make_patch(s.repo_path, s.base_commit, src)
            stats = patch_stats(patch)
            if not stats["added"] and not stats["removed"]:
                h["reason"] = "implementation produced an empty patch"
                return h
            log(f"patch: {len(stats['files'])} file(s), +{stats['added']} -{stats['removed']} lines")

            # 2. Hidden feature tests
            log("Tester: writing hidden feature tests")
            tests = None
            for attempt in range(2):
                try:
                    tests = generate_tests(
                        task, patch, s.repo_path, s.test_client, test_path,
                        s.repo.test_cmd, notes, guard=s.guard, label=f"{label} tester",
                    )
                    break
                except SyntaxError as exc:
                    log(f"test module did not compile ({exc.msg}); asking again")
            if tests is None:
                h["reason"] = "feature tests did not compile"
                return h
            test_content = tests["content"]
            log(f"{len(tests['tests']) or test_content.count('def test_')} feature tests -> {test_path}")

        # 3. Calibrate in Docker, repair from real output
        stage = s.work_dir / slugify(f"{label}-{task.get('title', 'task')}", 60)
        report: dict = {}
        for attempt in range(s.max_repairs + 1):
            src, updated = _split(files, test_path)
            patch = make_patch(s.repo_path, s.base_commit, src)
            task["implementation"] = {
                "files": _impl_files(src, created),
                "notes": impl_out.get("implementation_notes", ""),
            }
            task["tests"] = {
                "feature_tests": [{"path": test_path, "content": test_content}]
                + [{"path": p, "content": c} for p, c in sorted(updated.items())],
                "tests": tests["tests"],
                "updated_existing_tests": sorted(updated),
            }
            if updated:
                log(f"{len(updated)} existing test file(s) changed by the feature -> shipped with the hidden tests, "
                    f"not the solution: {', '.join(sorted(updated))}")
            write_task_package(stage, task, s.repo, s.base_commit, patch, [], [])
            log("Docker: running the verifier at base and with the reference patch")
            report = calibrate(s.validator, stage, [test_path], s.min_fail_to_pass, updated_paths=sorted(updated))
            h["attempts"].append(_calibration_summary(report))
            n_upd = len(report.get("updated_existing_f2p") or [])
            n_f2p = len(report["fail_to_pass"])
            f2p_text = (f"F2P {n_f2p} ({n_f2p - n_upd}/{report['feature_total']} new + {n_upd} updated)"
                        if n_upd else f"F2P {n_f2p}/{report['feature_total']}")
            log(
                f"calibration: {f2p_text}"
                f"  P2P {len(report['pass_to_pass'])}"
                f"  broken {len(report['broken_existing'])}"
                f"  -> {'VALID' if report['valid'] else report['reason']}"
            )
            clean = report["valid"] and not report["feature_failing_with_solution"]
            if clean or attempt == s.max_repairs:
                break

            # Cheap model first when only the feature tests look wrong; the
            # stronger model for broken code, collection errors or a second round.
            code_problem = (
                bool(report["broken_existing"]) or not report["patch_applies"]
                or not report["feature_total"] or h["repairs"] >= 1
            )
            order = [s.impl_client, s.test_client] if code_problem else [s.test_client, s.impl_client]
            out = None
            for i, client in enumerate(order):
                try:
                    out, rres, new_tests = repair_task(
                        task, report, s.repo_path, files, test_path, test_content,
                        client, notes, guard=s.guard, label=f"{label} repair",
                    )
                    break
                except BudgetExceeded:
                    if i == len(order) - 1:
                        raise
            h["repairs"] += 1
            log(f"Repair {h['repairs']} ({getattr(client, 'model', '?')}): "
                f"[{out.get('fix_target', '?')}] {' '.join((out.get('diagnosis') or '').split())[:110]}")
            changed = False
            if rres.errors:
                log(f"repair edits rejected ({rres.errors[0][:80]})")
            elif rres.files != files:
                files, created = rres.files, created | set(rres.created)
                changed = True
            if new_tests != test_content:
                test_content = new_tests
                changed = True
            if not changed:
                log("repair changed nothing; stopping")
                break

        if reuse:
            h["repairs"] += int(prev.get("repairs") or 0)
            h["attempts"] = list(prev.get("attempts") or []) + h["attempts"]
            h["rechecked"] = True

        if not report.get("valid"):
            h["reason"] = report.get("reason") or "calibration failed"
            return h

        # 4. Final package contents + mutation testing (mutants of source changes only)
        f2p, p2p = report["fail_to_pass"], report["pass_to_pass"]
        write_task_package(stage, task, s.repo, s.base_commit, patch, f2p, p2p)
        mutants = generate_mutants(s.repo_path, src, s.max_mutants)
        mutation = {"total": 0, "killed": 0, "score": None, "mutants": []}
        if mutants:
            log(f"Mutation testing: {len(mutants)} mutants of the reference solution")
            mutation = run_mutation_tests(
                s.validator, s.repo_path, s.base_commit, stage / "tests", mutants,
                workers=s.mutation_workers,
            )
            log(f"mutation score {mutation['killed']}/{mutation['total']} killed")

        h.update({
            "valid": True,
            "reason": "ok",
            "patch": patch,
            "fail_to_pass": f2p,
            "pass_to_pass": p2p,
            "updated_existing_tests": sorted(updated),
            "mutation_score": mutation["score"],
            "mutation": mutation,
            "patch_stats": patch_stats(patch),
            "stage_dir": str(stage),
        })
        log(f"VALID  F2P {len(f2p)}  P2P {len(p2p)}  repairs {h['repairs']}")
        return h

    except BudgetExceeded as exc:
        h["reason"] = f"budget: {exc}"
        log(f"stopped, {exc}")
        return h
    except Exception as exc:  # one bad candidate must not stop the run
        h["reason"] = f"error: {type(exc).__name__}: {exc}"
        log(f"failed, {type(exc).__name__}: {str(exc)[:150]}")
        return h
