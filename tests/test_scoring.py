"""Unit tests for weighted scoring, normalization, and performance bands."""

from __future__ import annotations

import pytest

from utils.scoring import (
    calculate_question_score,
    calculate_session_scores,
    clamp_score,
    get_performance_band,
)


def test_clamp_score_bounds() -> None:
    assert clamp_score(-5) == 0.0
    assert clamp_score(15) == 10.0
    assert clamp_score(7.456) == 7.46
    assert clamp_score("8.5") == 8.5


def test_clamp_score_invalid_raises() -> None:
    with pytest.raises(ValueError):
        clamp_score("not-a-number")
    with pytest.raises(ValueError):
        clamp_score(float("nan"))


def test_technical_weighted_scoring() -> None:
    # Weights: tech 0.30, conceptual 0.25, clarity 0.15, relevance 0.20, communication 0.10
    scores = {
        "technical_correctness": 8,
        "conceptual_understanding": 7,
        "clarity": 6,
        "relevance": 9,
        "communication": 8,
    }
    expected = (8 * 0.30 + 7 * 0.25 + 6 * 0.15 + 9 * 0.20 + 8 * 0.10) * 10.0
    assert calculate_question_score(scores, category="technical") == round(expected, 1)


def test_hr_weighted_scoring_differs_from_technical() -> None:
    scores = {
        "technical_correctness": 4,
        "conceptual_understanding": 6,
        "clarity": 9,
        "relevance": 9,
        "communication": 9,
    }
    tech = calculate_question_score(scores, category="technical")
    hr = calculate_question_score(scores, category="hr")
    # HR weights favor clarity/relevance/communication over technical_correctness
    assert hr > tech


def test_session_scores_empty() -> None:
    result = calculate_session_scores([])
    assert result["overall_score"] == 0.0
    assert result["technical_score"] == 0.0
    assert result["communication_score"] == 0.0


def test_session_scores_mixed_aggregates() -> None:
    evals = [
        {
            "category": "technical",
            "scores": {
                "technical_correctness": 10,
                "conceptual_understanding": 10,
                "clarity": 10,
                "relevance": 10,
                "communication": 10,
            },
        },
        {
            "category": "hr",
            "scores": {
                "technical_correctness": 6,
                "conceptual_understanding": 6,
                "clarity": 6,
                "relevance": 6,
                "communication": 6,
            },
        },
    ]
    agg = calculate_session_scores(evals)
    assert agg["overall_score"] == 80.0
    assert agg["technical_score"] == 100.0
    assert agg["communication_score"] == 80.0


def test_performance_bands() -> None:
    assert get_performance_band(95)[0] == "Exceptional"
    assert get_performance_band(80)[0] == "Strong"
    assert get_performance_band(65)[0] == "Proficient"
    assert get_performance_band(45)[0] == "Developing"
    assert get_performance_band(20)[0] == "Needs Work"
