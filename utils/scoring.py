"""Weighted scoring calculations and normalization helpers."""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from config import (
    EVALUATION_CRITERIA,
    HR_CRITERIA_LABELS,
    HR_WEIGHTS,
    TECHNICAL_CRITERIA_LABELS,
    TECHNICAL_WEIGHTS,
)


def clamp_score(value: Any, min_val: float = 0.0, max_val: float = 10.0) -> float:
    """Convert a raw numeric value to a finite float clamped within [min_val, max_val].

    Rejects booleans, NaN, infinity, and non-numeric strings.
    """
    if isinstance(value, bool):
        raise ValueError(f"Boolean is not a valid numeric score: {value!r}")

    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric score: {value!r}") from exc

    if not math.isfinite(numeric):
        raise ValueError(f"Score must be a finite number: {value!r}")

    return round(max(min_val, min(max_val, numeric)), 2)


def get_weights_for_category(category: str) -> dict[str, float]:
    """Return rubric weights for a question category ('technical' or 'hr')."""
    normalized = (category or "technical").strip().lower()
    if normalized == "hr":
        return dict(HR_WEIGHTS)
    return dict(TECHNICAL_WEIGHTS)


def get_labels_for_category(category: str) -> dict[str, str]:
    """Return human-readable criterion labels tailored to the question category."""
    normalized = (category or "technical").strip().lower()
    if normalized == "hr":
        return dict(HR_CRITERIA_LABELS)
    return dict(TECHNICAL_CRITERIA_LABELS)


def calculate_question_score(
    scores: Mapping[str, float],
    category: str = "technical",
) -> float:
    """Calculate a weighted question score normalized to 0-100.

    Technical weights:
        technical_correctness: 30%
        conceptual_understanding: 25%
        clarity: 15%
        relevance: 20%
        communication: 10%

    HR weights adapt to emphasize STAR clarity, relevance, and communication.
    """
    weights = get_weights_for_category(category)
    weighted_sum = 0.0
    for criterion in EVALUATION_CRITERIA:
        score = clamp_score(scores.get(criterion, 0.0), 0.0, 10.0)
        weighted_sum += score * weights[criterion]
    return round(clamp_score(weighted_sum * 10.0, 0.0, 100.0), 1)


def calculate_session_scores(
    evaluations: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate question evaluations into overall, technical, communication, and confidence scores (0-100)."""
    if not evaluations:
        return {
            "overall_score": 0.0,
            "technical_score": 0.0,
            "communication_score": 0.0,
            "clarity_score": 0.0,
            "confidence_score": 0.0,
            "criteria_averages": {c: 0.0 for c in EVALUATION_CRITERIA},
        }

    overall_values: list[float] = []
    tech_values: list[float] = []
    comm_values: list[float] = []
    clarity_values: list[float] = []
    confidence_values: list[float] = []
    criteria_buckets: dict[str, list[float]] = {c: [] for c in EVALUATION_CRITERIA}

    for item in evaluations:
        category = str(item.get("category") or "technical").lower()
        scores = item.get("scores", item)

        q_scores = {
            c: clamp_score(scores.get(c, 0.0), 0.0, 10.0)
            for c in EVALUATION_CRITERIA
        }
        for c, val in q_scores.items():
            criteria_buckets[c].append(val)

        # Recompute deterministically from weights so stale/bad model arithmetic never leaks in
        overall_values.append(calculate_question_score(q_scores, category=category))

        if category == "technical":
            tech_component = (
                q_scores["technical_correctness"] * 0.55
                + q_scores["conceptual_understanding"] * 0.45
            ) * 10.0
            tech_values.append(tech_component)

        comm_component = (
            q_scores["communication"] * 0.55
            + q_scores["clarity"] * 0.45
        ) * 10.0
        comm_values.append(comm_component)
        clarity_values.append(q_scores["clarity"] * 10.0)

        # Confidence proxy derived from articulation clarity, communication, and relevance
        confidence_component = (
            q_scores["communication"] * 0.40
            + q_scores["clarity"] * 0.35
            + q_scores["relevance"] * 0.25
        ) * 10.0
        confidence_values.append(confidence_component)

    if not tech_values:
        for item in evaluations:
            scores = item.get("scores", item)
            t_score = clamp_score(scores.get("technical_correctness", 0.0), 0.0, 10.0)
            c_score = clamp_score(scores.get("conceptual_understanding", 0.0), 0.0, 10.0)
            tech_values.append((t_score * 0.4 + c_score * 0.6) * 10.0)

    criteria_averages = {
        c: round(sum(vals) / len(vals), 2) if vals else 0.0
        for c, vals in criteria_buckets.items()
    }

    return {
        "overall_score": round(sum(overall_values) / len(overall_values), 1),
        "technical_score": round(sum(tech_values) / len(tech_values), 1),
        "communication_score": round(sum(comm_values) / len(comm_values), 1),
        "clarity_score": round(sum(clarity_values) / len(clarity_values), 1),
        "confidence_score": round(sum(confidence_values) / len(confidence_values), 1),
        "criteria_averages": criteria_averages,
    }


def get_performance_band(score_100: float) -> tuple[str, str]:
    """Return a (label, hex_color) pair for a normalized 0-100 score."""
    score = clamp_score(score_100, 0.0, 100.0)
    if score >= 90:
        return "Exceptional", "#10B981"
    if score >= 75:
        return "Strong", "#60A5FA"
    if score >= 60:
        return "Proficient", "#8B88FF"
    if score >= 40:
        return "Developing", "#F59E0B"
    return "Needs Work", "#EF4444"


def get_criterion_color(score_10: float) -> str:
    """Return a semantic color for a 0-10 criterion score."""
    score = clamp_score(score_10, 0.0, 10.0)
    if score >= 8.0:
        return "#10B981"
    if score >= 6.0:
        return "#60A5FA"
    if score >= 4.0:
        return "#F59E0B"
    return "#EF4444"
