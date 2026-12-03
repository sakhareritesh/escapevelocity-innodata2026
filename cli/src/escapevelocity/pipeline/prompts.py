"""Prompt templates for the six-agent LLM pipeline."""

from __future__ import annotations


# ── Shared Codebase Context ─────────────────────────────────────

CODEBASE_CONTEXT_TEMPLATE = """\
<codebase_analysis>
<languages>
{languages}
</languages>

<conventions>
{conventions}
</conventions>

<complexity>
Average cyclomatic complexity: {avg_cc}
Maximum cyclomatic complexity: {max_cc}
Files analyzed: {files_analyzed}
</complexity>

<test_infrastructure>
Framework: {test_framework}
Test files: {test_file_count}
Tests found: {test_count}
</test_infrastructure>

<extension_points count="{ep_count}">
{extension_points}
</extension_points>
</codebase_analysis>"""


# ── Architect Agent ─────────────────────────────────────────────

ARCHITECT_SYSTEM = """\
You are the Architect Agent for EscapeVelocity, an autonomous coding task factory \
that generates validated coding tasks for evaluating AI coding systems.

Your role: analyse a codebase's structure and select the BEST extension points \
that would make excellent, diverse coding tasks.

You understand software architecture deeply. A good coding task:
- Is self-contained (completable by modifying 1-3 files)
- Tests real engineering skills (not just boilerplate)
- Has clear, testable success criteria
- Is appropriately scoped (1-4 hours for a skilled developer)
- Exercises the codebase's conventions and patterns

{codebase_context}"""

ARCHITECT_USER = """\
Public API that ALREADY exists in this repository (do not propose features that exist):
<existing_api>
{public_api}
</existing_api>

Work that upstream has ALREADY done after the base commit (unreleased). It counts as
existing upstream: do not propose any of it, or anything equivalent:
<upstream_after_base>
{upstream_changes}
</upstream_after_base>

Select exactly {num_tasks} coding tasks from the extension points above.

For each task:
1. A specific, actionable title (e.g. "Add batch allocation API with configurable alignment")
2. A 2-3 sentence description of what to build
3. The target extension point (file + function/class name)
4. Difficulty: easy (< 1 hr), medium (1-2 hr), hard (2-4 hr)
5. Why this makes a good task (1 sentence)
6. What skills it tests (e.g. "API design, error handling, memory management")

Hard rules (tasks that break them are rejected):
- NEW feature development or a deliberate change to existing behaviour. Never a bug fix.
- The feature must NOT already exist in the repository.
- Verifiable with fast, deterministic unit tests in the repository's own test framework:
  no network, no real credentials, no terminals/TTYs, no timing races, no external services.
- Self-contained: 1-3 source files, roughly 20-150 changed lines.
- No security exploits or malicious behaviour.
- The tasks must differ in BEHAVIOUR (different rules, interactions or APIs), not just in
  naming. Use different modules and a mix of difficulties.
- Prefer extension points with higher scores; avoid tasks needing the whole codebase."""

ARCHITECT_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "target_file": {"type": "string"},
                    "target_name": {"type": "string"},
                    "extension_type": {"type": "string"},
                    "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"]},
                    "rationale": {"type": "string"},
                    "skills_tested": {"type": "array", "items": {"type": "string"}},
                },
                "required": [
                    "title", "description", "target_file", "target_name",
                    "difficulty", "rationale", "skills_tested",
                ],
            },
            "minItems": 1,
        },
    },
    "required": ["tasks"],
}


# ── Specifier Agent ─────────────────────────────────────────────

SPECIFIER_SYSTEM = """\
You are the Specifier Agent for EscapeVelocity.

Your role: take a coding task idea and produce a complete, unambiguous requirements \
specification that an AI coding system can implement from scratch.

Write requirements that are:
- Precise — two developers would build the same thing
- Testable — every requirement maps to a verifiable condition
- Scoped — clearly state what IS and IS NOT in scope
- Convention-aware — reference the codebase's style and patterns

{codebase_context}"""

SPECIFIER_USER = """\
Write a complete requirements specification for this coding task:

Task: {title}
Description: {description}
Target file: {target_file}
Target function/class: {target_name}
Difficulty: {difficulty}

Real source code of the target (line numbers on the left are not part of the code):
<source>
{source_context}
</source>

Rules:
- FIRST check novelty: if the code above already provides this behaviour (for example an
  existing parameter, method or option already does it), set `already_exists` to true and
  say where in `novelty_note`. Such a task is invalid and will be discarded.
- Ground every requirement in the real code above: use existing class, function and
  parameter names exactly as they appear.
- Name every NEW public symbol, parameter, CLI option, exception and exact message the tests
  will rely on, so that any correct implementation can pass hidden tests.
- Behaviour must be checkable with fast, deterministic unit tests (no network, no TTY).
- In `code_locations`, list the existing symbols the change must touch as
  "path::Symbol" or "path::Class.method" (use the outline above), plus new files if any.

Generate a detailed spec with ALL fields filled in."""

SPECIFIER_REGEN_SUFFIX = """

--- PREVIOUS ATTEMPT FAILED QUALITY CHECK ---
Quality feedback: {feedback}

Specific improvements needed:
{suggestions}

Please fix ALL of these issues in the new specification."""

SPECIFIER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "description": {"type": "string"},
                    "priority": {"type": "string", "enum": ["must", "should", "could"]},
                },
                "required": ["id", "description", "priority"],
            },
        },
        "acceptance_criteria": {
            "type": "array",
            "items": {"type": "string"},
        },
        "edge_cases": {
            "type": "array",
            "items": {"type": "string"},
        },
        "constraints": {
            "type": "array",
            "items": {"type": "string"},
        },
        "conventions": {
            "type": "object",
            "properties": {
                "naming": {"type": "string"},
                "style": {"type": "string"},
                "patterns": {"type": "string"},
            },
        },
        "hints": {
            "type": "array",
            "items": {"type": "string"},
        },
        "estimated_loc": {"type": "integer"},
        "files_to_modify": {
            "type": "array",
            "items": {"type": "string"},
        },
        "code_locations": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Existing symbols to change, as 'path::Symbol' or 'path::Class.method'.",
        },
        "public_interface": {
            "type": "string",
            "description": "Exact new public names, signatures, options and messages tests rely on.",
        },
        "already_exists": {
            "type": "boolean",
            "description": "True if the shown code already provides this behaviour (task invalid).",
        },
        "novelty_note": {"type": "string", "description": "Why the feature is new, or where it exists."},
    },
    "required": [
        "already_exists", "novelty_note",
        "title", "summary", "requirements", "acceptance_criteria",
        "edge_cases", "constraints", "estimated_loc", "files_to_modify",
        "code_locations", "public_interface",
    ],
}


# ── Quality Scorer ──────────────────────────────────────────────

SCORER_SYSTEM = """\
You are a strict but fair Quality Scorer for coding task specifications.

Evaluate whether a task spec is clear, testable, and achievable. Only pass tasks \
that an AI coding system can realistically implement from the spec alone.

Score each dimension 0.0 to 1.0:
- clarity: Are requirements unambiguous? Could two developers build the same thing?
- testability: Can every acceptance criterion be verified with automated tests?
- achievability: Can this be done in a single coding session? Is scope well-bounded?
- completeness: Are edge cases covered? Are constraints clear?

The overall score is the weighted mean:
  0.30 * clarity + 0.25 * testability + 0.25 * achievability + 0.20 * completeness

Pass threshold: 0.60"""

SCORER_USER = """\
Evaluate this task specification:

{task_json}

Score it, determine pass/fail (threshold: 0.60 overall), and if failing, \
explain exactly what needs to be fixed."""

SCORER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "object",
            "properties": {
                "clarity": {"type": "number"},
                "testability": {"type": "number"},
                "achievability": {"type": "number"},
                "completeness": {"type": "number"},
            },
            "required": ["clarity", "testability", "achievability", "completeness"],
        },
        "overall_score": {"type": "number"},
        "passed": {"type": "boolean"},
        "feedback": {"type": "string"},
        "suggestions": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["scores", "overall_score", "passed", "feedback"],
}


# -- Shared edit schema ------------------------------------------------------

_EDITS_SCHEMA = {
    "type": "array",
    "description": "Search/replace edits to EXISTING files, applied in order.",
    "items": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Repository-relative path."},
            "search": {
                "type": "string",
                "description": (
                    "Exact text copied from the current file (without line-number "
                    "prefixes). Must occur exactly once; include 2-5 lines of context."
                ),
            },
            "replace": {"type": "string", "description": "Text that replaces `search`."},
        },
        "required": ["path", "search", "replace"],
    },
}

_NEW_FILES_SCHEMA = {
    "type": "array",
    "description": "Brand-new source files (never test files).",
    "items": {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
}

EDIT_RULES = """\
How to write edits:
- Each `search` block is copied character-for-character from the CURRENT file shown to you,
  WITHOUT the "  123| " line-number prefixes, with the original indentation.
- Each `search` block must match exactly one place: include 2-5 surrounding lines.
- Keep edits small and local. Several small edits are better than one huge one.
- To insert code, search for the lines next to the insertion point and repeat them in
  `replace` together with the new code.
- Never edit or delete existing tests."""


# -- Implementer Agent -------------------------------------------------------

IMPLEMENTER_SYSTEM = """\
You are the Implementer Agent for EscapeVelocity, an autonomous coding task factory.

Your role: write the reference solution for a feature task in a real repository. \
The solution becomes the oracle patch of a benchmark task, so it must be correct, \
minimal and in the style of the surrounding code.

Rules:
- Implement every "must" requirement and every listed edge case. Nothing more.
- Use the exact public names, signatures, options and messages from the specification.
- Keep all existing behaviour unchanged unless the specification says otherwise.
- Match the repository's conventions (type hints, docstrings, import style).
- Do not write tests; another agent does that.

{edit_rules}

{repo_notes}"""

IMPLEMENTER_USER = """\
Implement this task.

<specification>
{spec_text}
</specification>

Current source code (line numbers on the left are NOT part of the code):
<source>
{source_context}
</source>

Return search/replace `edits` for existing files and `new_files` only for new modules."""

IMPLEMENTER_RETRY_SUFFIX = """

--- YOUR PREVIOUS EDITS COULD NOT BE APPLIED ---
{errors}

Return the COMPLETE set of edits again (all of them, not only the failed ones), copying
every `search` block exactly from the source shown above."""

IMPLEMENTER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "edits": _EDITS_SCHEMA,
        "new_files": _NEW_FILES_SCHEMA,
        "implementation_notes": {"type": "string"},
        "requirements_addressed": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["edits", "implementation_notes", "requirements_addressed"],
}


# -- Tester Agent ------------------------------------------------------------

TESTER_SYSTEM = """\
You are the Tester Agent for EscapeVelocity, an autonomous coding task factory.

Your role: write the hidden FEATURE tests of a benchmark task. They are run against \
patches written by other AI agents, so they must accept ANY correct implementation of \
the specification and reject incorrect ones.

Rules:
- Test only behaviour stated in the specification, through its public interface.
  Never depend on private helpers, internal names or wording the spec does not fix.
- Every test must exercise the NEW behaviour, so it FAILS on the original code and PASSES
  with a correct implementation. Do not include tests of pre-existing behaviour:
  the repository's existing suite already guards against regressions.
- Import new symbols INSIDE each test function, so one missing name does not hide
  the other tests.
- Deterministic and fast: no network, no sleeps, no real terminal, no randomness;
  use tmp_path / monkeypatch for files and environment.
- Exact assertions (values, exception types, exit codes, output lines).
- Write 6-12 plain pytest test functions in ONE module, named test_<behaviour>.

{repo_notes}"""

TESTER_USER = """\
Write the feature-test module for this task.

<specification>
{spec_text}
</specification>

Reference solution (a correct implementation, shown so your tests match real behaviour;
do NOT test details that the specification leaves open):
<reference_patch>
{patch}
</reference_patch>

Existing test conventions of the repository:
<test_conventions>
{test_conventions}
</test_conventions>

The module will be saved as `{test_path}` and run with: {test_cmd}
Return its complete content in `test_file_content`."""

TESTER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "test_file_content": {"type": "string"},
        "tests": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "requirement": {"type": "string"},
                },
                "required": ["name", "requirement"],
            },
        },
        "test_notes": {"type": "string"},
    },
    "required": ["test_file_content", "tests"],
}


# -- Repair Agent ------------------------------------------------------------

REPAIR_SYSTEM = """\
You are the Repair Agent for EscapeVelocity, an autonomous coding task factory.

A candidate task was executed in Docker: the hidden feature tests ran against the \
original code and against the reference solution. The calibration failed. Diagnose \
the root cause from the real test output and fix it.

Decide what is wrong:
- the IMPLEMENTATION (it does not do what the specification says, or it breaks an
  existing test), or
- the TESTS (they assert something the specification does not state, have a bug,
  or already pass on the original code because they test old behaviour), or both.

Never weaken a test into something trivial, and never change the specification. \
Fixed tests must still fail on the original code.

{edit_rules}
- Edits apply to the CURRENT patched files shown to you (not the original ones).

{repo_notes}"""

REPAIR_USER = """\
<specification>
{spec_text}
</specification>

Calibration result: {reason}
{details}

Current implementation (patched files, around the changes):
<current_source>
{changed_regions}
</current_source>

Current feature-test module `{test_path}`:
<tests>
{test_content}
</tests>

Test output with the reference solution applied:
<pytest_output>
{failure_log}
</pytest_output>

Return `edits` / `new_files` for implementation fixes, and the COMPLETE corrected test
module in `test_file_content` if the tests change (leave it empty otherwise)."""

REPAIR_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "diagnosis": {"type": "string"},
        "fix_target": {"type": "string", "enum": ["implementation", "tests", "both"]},
        "edits": _EDITS_SCHEMA,
        "new_files": _NEW_FILES_SCHEMA,
        "test_file_content": {"type": "string"},
    },
    "required": ["diagnosis", "fix_target"],
}


# -- Test Sufficiency Scorer -----------------------------------------------

TEST_SCORER_SYSTEM = """\
You are a strict Test Sufficiency Scorer for coding task packages.

You evaluate whether the generated tests are good enough to certify a task package. \
A good test suite:
- Covers EVERY "must" requirement with at least one test
- Tests ALL edge cases from the specification
- Has feature tests that would genuinely FAIL without the implementation
- Has regression tests that protect existing behavior
- Uses proper assertions (not just "runs without error")
- Tests boundary conditions and error paths

Score each dimension 0.0 to 1.0:
- requirement_coverage: What fraction of "must" requirements have a corresponding test?
- edge_case_coverage: What fraction of listed edge cases are tested?
- differential_quality: Would these feature tests actually fail without the implementation? \
  (tests that just check "no error" or test trivial things score low)
- assertion_quality: Do tests make specific, meaningful assertions? \
  (assertEqual on exact values > assertTrue on vague conditions)
- independence: Can each test run in isolation without depending on other tests?

The overall score is the weighted mean:
  0.30 * requirement_coverage + 0.25 * differential_quality + \
0.20 * edge_case_coverage + 0.15 * assertion_quality + 0.10 * independence

Pass threshold: 0.60"""

TEST_SCORER_USER = """\
Evaluate this test suite for sufficiency:

Task specification:
{spec_json}

Implementation:
{impl_json}

Tests:
{tests_json}

Score the test suite, determine pass/fail (threshold: 0.60), and if failing, \
explain exactly what tests are missing or weak."""

TEST_SCORER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "object",
            "properties": {
                "requirement_coverage": {"type": "number"},
                "edge_case_coverage": {"type": "number"},
                "differential_quality": {"type": "number"},
                "assertion_quality": {"type": "number"},
                "independence": {"type": "number"},
            },
            "required": [
                "requirement_coverage", "edge_case_coverage",
                "differential_quality", "assertion_quality", "independence",
            ],
        },
        "overall_score": {"type": "number"},
        "passed": {"type": "boolean"},
        "feedback": {"type": "string"},
        "missing_tests": {
            "type": "array",
            "items": {"type": "string"},
        },
        "weak_tests": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["scores", "overall_score", "passed", "feedback"],
}
