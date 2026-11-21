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
