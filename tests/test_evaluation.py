"""Unit tests for Pydantic evaluation validation and error handling."""

from __future__ import annotations

import pytest

from services.evaluation_service import EvaluationError, EvaluationService
from services.ollama_service import OllamaConnectionError


class _FailingOllama:
    def chat_json(self, **kwargs):
        raise OllamaConnectionError("Ollama offline")


def test_parse_and_validate_recomputes_weighted_score() -> None:
    payload = {
        "scores": {
            "technical_correctness": 8,
            "conceptual_understanding": 7,
            "clarity": 6,
            "relevance": 9,
            "communication": 8,
        },
        "overall_score": 99,  # Wrong model arithmetic must be overridden
        "strengths": ["Clear answer", "Clear answer"],  # Duplicates removed
        "missing_points": ["Time complexity"],
        "correct_explanation": "Accurate explanation.",
        "improved_answer": "Better answer.",
        "improvement_tips": ["Mention Big-O"],
    }
    result = EvaluationService.parse_and_validate(payload, category="technical")
    assert result.overall_score == 76.5
    assert result.strengths == ["Clear answer"]


def test_parse_and_validate_clamps_out_of_range_scores() -> None:
    payload = {
        "scores": {
            "technical_correctness": 12,
            "conceptual_understanding": -3,
            "clarity": 5,
            "relevance": 5,
            "communication": 5,
        }
    }
    result = EvaluationService.parse_and_validate(payload, category="technical")
    assert result.scores.technical_correctness == 10.0
    assert result.scores.conceptual_understanding == 0.0


def test_parse_and_validate_missing_scores_raises() -> None:
    with pytest.raises(EvaluationError):
        EvaluationService.parse_and_validate({"strengths": ["good"]})


def test_evaluate_answer_never_returns_silent_zero_on_failure() -> None:
    service = EvaluationService(_FailingOllama())  # type: ignore[arg-type]
    with pytest.raises(EvaluationError, match="Ollama offline"):
        service.evaluate_answer(
            category="technical",
            topic="Python",
            difficulty="Beginner",
            question_text="What is a decorator?",
            candidate_answer="A function that wraps another function.",
        )


def test_evaluate_answer_rejects_blank_input() -> None:
    service = EvaluationService(_FailingOllama())  # type: ignore[arg-type]
    with pytest.raises(EvaluationError, match="enter or record an answer"):
        service.evaluate_answer(
            category="technical",
            topic="Python",
            difficulty="Beginner",
            question_text="What is a decorator?",
            candidate_answer="   ",
        )
