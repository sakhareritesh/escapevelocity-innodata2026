"""Maximal Marginal Relevance — greedy diversity selection for task candidates."""

from __future__ import annotations


def _feature_vector(task: dict) -> set[str]:
    """Extract categorical features for similarity comparison."""
    features: set[str] = set()

    file_path = task.get("target_file", "")
    if "/" in file_path:
        features.add(f"dir:{file_path.rsplit('/', 1)[0]}")
    if "." in file_path:
        features.add(f"ext:{file_path.rsplit('.', 1)[-1]}")

    ext_type = task.get("extension_type", "")
    if ext_type:
        features.add(f"type:{ext_type}")

    difficulty = task.get("difficulty", "")
    if difficulty:
        features.add(f"diff:{difficulty}")

    for skill in task.get("skills_tested", []):
        features.add(f"skill:{skill.lower().strip()}")

    return features


def _jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def mmr_select(
    candidates: list[dict],
    k: int = 5,
    lambda_: float = 0.6,
) -> list[dict]:
    """Select *k* diverse items using MMR.

    MMR(i) = λ · relevance(i)  −  (1-λ) · max_sim(i, selected)

    Higher λ → more relevance-focused.
    Lower  λ → more diversity-focused.

    Each candidate must have a ``"score"`` key (0-1 relevance).
    """
    if len(candidates) <= k:
        return list(candidates)

    scores = [float(c.get("score", 0.5)) for c in candidates]
    max_score = max(scores) if scores else 1.0
    if max_score > 0:
        scores = [s / max_score for s in scores]

    features = [_feature_vector(c) for c in candidates]

    selected: list[int] = []
    remaining = set(range(len(candidates)))

    best = max(remaining, key=lambda i: scores[i])
    selected.append(best)
    remaining.discard(best)

    while len(selected) < k and remaining:
        best_mmr = -float("inf")
        best_idx = -1

        for i in remaining:
            max_sim = max(_jaccard(features[i], features[j]) for j in selected)
            mmr = lambda_ * scores[i] - (1 - lambda_) * max_sim
            if mmr > best_mmr:
                best_mmr = mmr
                best_idx = i

        if best_idx < 0:
            break
        selected.append(best_idx)
        remaining.discard(best_idx)

    return [candidates[i] for i in selected]
