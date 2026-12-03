"""Quality Scorer — validates task specifications against quality criteria."""

from __future__ import annotations

import json

from .claude_client import ClaudeClient
from .prompts import SCORER_OUTPUT_SCHEMA, SCORER_SYSTEM, SCORER_USER


def score_task(task_spec: dict, client: ClaudeClient) -> dict:
    """Score a task specification for clarity, testability, achievability.

    Returns a dict with scores, overall_score, passed (bool), feedback,
    and optional suggestions list.
    """

    spec_copy = {k: v for k, v in task_spec.items() if not k.startswith("_")}
    task_json = json.dumps(spec_copy, indent=2, default=str)

    result = client.complete_structured(
        system=SCORER_SYSTEM,
        user_message=SCORER_USER.format(task_json=task_json),
        output_schema=SCORER_OUTPUT_SCHEMA,
        tool_name="score_task",
        cache_system=False,
    )

    if isinstance(result, list):
        result = result[0] if result and isinstance(result[0], dict) else {}
    if not isinstance(result, dict):
        result = {"overall_score": 0, "passed": False, "feedback": str(result), "scores": {}}

    scores = result.get("scores", {})
    if isinstance(scores, dict) and scores:
        vals = [v for v in scores.values() if isinstance(v, (int, float))]
        if vals and result.get("overall_score", 0) == 0 and any(v > 0 for v in vals):
            result["overall_score"] = sum(vals) / len(vals)

    return result
