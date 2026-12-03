"""Quality Scorer: grades a task specification before any code is written."""

from __future__ import annotations

import json

from .budget import structured_call
from .prompts import SCORER_OUTPUT_SCHEMA, SCORER_SYSTEM, SCORER_USER

MAX_OUTPUT_TOKENS = 2048
WEIGHTS = {"clarity": 0.30, "testability": 0.25, "achievability": 0.25, "completeness": 0.20}


def score_task(task_spec: dict, client, guard=None, label: str = "scorer",
               threshold: float = 0.6) -> dict:
    """Score clarity, testability, achievability and completeness (0-1 each).

    The overall score is recomputed from the dimension scores with fixed
    weights, so the pass/fail decision does not depend on the model's arithmetic.
    """
    spec_copy = {k: v for k, v in task_spec.items() if not k.startswith("_")}
    result = structured_call(
        client,
        system=SCORER_SYSTEM,
        user=SCORER_USER.format(task_json=json.dumps(spec_copy, indent=2, default=str)),
        schema=SCORER_OUTPUT_SCHEMA,
        tool_name="score_task",
        max_tokens=MAX_OUTPUT_TOKENS,
        guard=guard,
        label=label,
        cache_system=False,
    )
    scores = result.get("scores") or {}
    try:
        overall = sum(float(scores.get(k, 0)) * w for k, w in WEIGHTS.items())
        result["overall_score"] = round(overall, 3)
    except (TypeError, ValueError):
        result["overall_score"] = float(result.get("overall_score") or 0)
    result["passed"] = result["overall_score"] >= threshold
    return result
