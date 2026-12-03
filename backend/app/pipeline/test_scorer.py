"""Test Sufficiency Scorer -- validates that generated tests are comprehensive."""

from __future__ import annotations

import json

from .claude_client import ClaudeClient
from .prompts import TEST_SCORER_OUTPUT_SCHEMA, TEST_SCORER_SYSTEM, TEST_SCORER_USER


def score_tests(
    spec: dict,
    implementation: dict,
    tests: dict,
    client: ClaudeClient,
) -> dict:
    """Score a test suite for sufficiency against the task spec.

    Returns a dict with scores, overall_score, passed (bool), feedback,
    missing_tests, and weak_tests.
    """

    spec_copy = {k: v for k, v in spec.items()
                 if k in ("title", "summary", "requirements", "acceptance_criteria",
                          "edge_cases", "constraints", "difficulty")}
    spec_json = json.dumps(spec_copy, indent=2, default=str)

    impl_summary = []
    for f in implementation.get("files", []):
        impl_summary.append({
            "path": f.get("path", ""),
            "action": f.get("action", ""),
            "description": f.get("description", ""),
            "content": f.get("content", "")[:1000],
        })
    impl_json = json.dumps(impl_summary, indent=2, default=str)

    tests_summary = {
        "feature_tests": [
            {"path": t.get("path", ""), "content": t.get("content", ""), "description": t.get("description", "")}
            for t in tests.get("feature_tests", [])
        ],
        "regression_tests": [
            {"path": t.get("path", ""), "content": t.get("content", ""), "description": t.get("description", "")}
            for t in tests.get("regression_tests", [])
        ],
    }
    tests_json = json.dumps(tests_summary, indent=2, default=str)

    result = client.complete_structured(
        system=TEST_SCORER_SYSTEM,
        user_message=TEST_SCORER_USER.format(
            spec_json=spec_json,
            impl_json=impl_json,
            tests_json=tests_json,
        ),
        output_schema=TEST_SCORER_OUTPUT_SCHEMA,
        tool_name="score_tests",
        cache_system=False,
    )

    if isinstance(result, list):
        result = result[0] if result and isinstance(result[0], dict) else {}
    if not isinstance(result, dict):
        result = {"overall_score": 0, "passed": False, "feedback": str(result), "scores": {}}
    return result
