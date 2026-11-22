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
Select exactly {num_tasks} coding tasks from the extension points above.

For each task:
1. A specific, actionable title (e.g. "Add batch allocation API with configurable alignment")
2. A 2-3 sentence description of what to build
3. The target extension point (file + function/class name)
4. Difficulty: easy (< 1 hr), medium (1-2 hr), hard (2-4 hr)
5. Why this makes a good task (1 sentence)
6. What skills it tests (e.g. "API design, error handling, memory management")

IMPORTANT:
- Select DIVERSE tasks — different files, different extension types, different difficulty levels
- Prefer extension points with higher scores (they are better task candidates)
- Avoid tasks that require understanding the entire codebase
- Each task must be independently completable
- Frame tasks as feature additions, not bug fixes"""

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
    },
    "required": [
        "title", "summary", "requirements", "acceptance_criteria",
        "edge_cases", "constraints", "estimated_loc",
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


# -- Implementer Agent -----------------------------------------------------

IMPLEMENTER_SYSTEM = """\
You are the Implementer Agent for EscapeVelocity, an autonomous coding task factory.

Your role: given a detailed task specification and the target codebase's conventions, \
produce a complete, correct reference implementation that satisfies every requirement.

Rules:
- Follow the codebase's naming convention, import style, and patterns EXACTLY
- Implement ALL requirements marked "must" -- skip nothing
- Handle EVERY edge case listed in the specification
- Write clean, production-quality code with appropriate error handling
- Do NOT add features beyond what the spec requires
- Do NOT write tests -- the Tester Agent handles that

{codebase_context}"""

IMPLEMENTER_USER = """\
Implement this coding task:

Title: {title}
Summary: {summary}
Target file: {target_file}
Target function/class: {target_name}
Difficulty: {difficulty}
Extension type: {extension_type}

Requirements:
{requirements_text}

Acceptance criteria:
{acceptance_text}

Edge cases to handle:
{edge_cases_text}

Constraints:
{constraints_text}

Conventions to follow:
{conventions_text}

Produce the complete implementation. For each file you modify or create, provide \
the full file path and the complete code content."""

IMPLEMENTER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "action": {
                        "type": "string",
                        "enum": ["create", "modify"],
                    },
                    "description": {"type": "string"},
                },
                "required": ["path", "content", "action", "description"],
            },
            "minItems": 1,
        },
        "implementation_notes": {"type": "string"},
        "requirements_addressed": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["files", "implementation_notes", "requirements_addressed"],
}


# -- Tester Agent ----------------------------------------------------------

TESTER_SYSTEM = """\
You are the Tester Agent for EscapeVelocity, an autonomous coding task factory.

Your role: given a task specification and its reference implementation, write \
comprehensive tests that PROVE the implementation is correct.

You write TWO kinds of tests:

1. FEATURE TESTS -- verify the new behavior satisfies every requirement
   - One or more test per acceptance criterion
   - Cover ALL edge cases from the specification
   - Test error handling and boundary conditions
   - These tests must PASS with the implementation and FAIL without it

2. REGRESSION TESTS -- verify existing functionality is preserved
   - Test that pre-existing behavior still works after the change
   - Cover the main code paths of functions the implementation touches
   - These tests must PASS both with and without the implementation

Use the codebase's test framework and conventions. Write tests that are:
- Deterministic (no randomness, no timing dependencies)
- Independent (each test runs in isolation)
- Descriptive (test names explain what they verify)
- Minimal (test one thing per test function)

{codebase_context}"""

TESTER_USER = """\
Write comprehensive tests for this implementation:

Task: {title}
Summary: {summary}
Target file: {target_file}
Difficulty: {difficulty}

Requirements:
{requirements_text}

Acceptance criteria:
{acceptance_text}

Edge cases:
{edge_cases_text}

Implementation files:
{implementation_summary}

Test framework: {test_framework}
Test conventions: {test_conventions}

Generate BOTH feature tests and regression tests. Feature tests must FAIL \
without the implementation (this is verified by the Validator).{regen_suffix}"""

TESTER_REGEN_SUFFIX = """

--- PREVIOUS TEST SUITE FAILED SUFFICIENCY CHECK ---
Quality feedback: {feedback}

Missing tests that must be added:
{missing_tests}

Weak tests that need strengthening:
{weak_tests}

Fix ALL of these issues. Add the missing tests and improve the weak ones."""

TESTER_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "feature_tests": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "description": {"type": "string"},
                    "tests_requirement": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["path", "content", "description"],
            },
            "minItems": 1,
        },
        "regression_tests": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "description": {"type": "string"},
                },
                "required": ["path", "content", "description"],
            },
        },
        "test_notes": {"type": "string"},
        "coverage_summary": {
            "type": "object",
            "properties": {
                "requirements_covered": {"type": "integer"},
                "edge_cases_covered": {"type": "integer"},
                "feature_test_count": {"type": "integer"},
                "regression_test_count": {"type": "integer"},
            },
        },
    },
    "required": ["feature_tests", "test_notes", "coverage_summary"],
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
