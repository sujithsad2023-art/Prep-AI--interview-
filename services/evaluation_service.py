"""Structured answer evaluation service with Pydantic validation & injection defense."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from config import get_settings
from prompts.evaluator import EVALUATOR_SYSTEM_PROMPT, build_evaluation_prompt
from services.ollama_service import OllamaError, OllamaService
from utils.helpers import clean_text, detect_prompt_injection, sanitize_string_list
from utils.scoring import calculate_question_score, clamp_score


class EvaluationError(Exception):
    """Raised when an answer cannot be reliably evaluated (never silently zeroed)."""


class CriteriaScores(BaseModel):
    """Five rubric criteria validated strictly to finite [0, 10]."""

    technical_correctness: float = Field(ge=0.0, le=10.0)
    conceptual_understanding: float = Field(ge=0.0, le=10.0)
    clarity: float = Field(ge=0.0, le=10.0)
    relevance: float = Field(ge=0.0, le=10.0)
    communication: float = Field(ge=0.0, le=10.0)

    @field_validator(
        "technical_correctness",
        "conceptual_understanding",
        "clarity",
        "relevance",
        "communication",
        mode="before",
    )
    @classmethod
    def _validate_and_clamp(cls, value: Any) -> float:
        return clamp_score(value, 0.0, 10.0)


class EvaluationResult(BaseModel):
    """Validated structured evaluation output matching the required JSON schema."""

    scores: CriteriaScores
    overall_score: float = Field(ge=0.0, le=100.0, default=0.0)
    strengths: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    correct_explanation: str = ""
    improved_answer: str = ""
    improvement_tips: list[str] = Field(default_factory=list)

    @field_validator("strengths", "missing_points", "improvement_tips", mode="before")
    @classmethod
    def _clean_lists(cls, value: Any) -> list[str]:
        return sanitize_string_list(value, max_items=5)

    @field_validator("correct_explanation", "improved_answer", mode="before")
    @classmethod
    def _clean_text_fields(cls, value: Any) -> str:
        return clean_text(str(value or ""), max_length=1600)


class EvaluationService:
    """Evaluates candidate answers using Ollama + Pydantic + anti-injection guardrails."""

    def __init__(self, ollama_service: OllamaService) -> None:
        self.ollama = ollama_service

    def evaluate_answer(
        self,
        *,
        category: str,
        topic: str,
        difficulty: str,
        question_text: str,
        candidate_answer: str,
    ) -> tuple[EvaluationResult, str]:
        """Evaluate one answer and return (validated_result, raw_llm_response).

        Raises EvaluationError if the LLM is unavailable or returns invalid output.
        """
        cfg = get_settings()
        cleaned_answer = clean_text(candidate_answer, max_length=cfg.max_answer_chars)
        if not cleaned_answer:
            raise EvaluationError("Please enter or record an answer before submitting for evaluation.")

        # Deterministic defense-in-depth against blatant prompt-injection overrides
        if detect_prompt_injection(cleaned_answer):
            result = EvaluationResult(
                scores=CriteriaScores(
                    technical_correctness=0.0,
                    conceptual_understanding=0.0,
                    clarity=0.0,
                    relevance=0.0,
                    communication=0.0,
                ),
                overall_score=0.0,
                strengths=[],
                missing_points=[
                    "Answer contained instructions attempting to override grading instead of addressing the interview question."
                ],
                correct_explanation="Provide a genuine technical or behavioral response directly addressing the question asked.",
                improved_answer="",
                improvement_tips=[
                    "Focus on answering the question honestly using concepts, reasoning, or a real example."
                ],
            )
            return result, '{"guardrail":"prompt_injection_blocked"}'

        prompt = build_evaluation_prompt(
            category=category,
            topic=topic,
            difficulty=difficulty,
            question_text=question_text,
            candidate_answer=cleaned_answer,
        )

        # Ensure context window fits long answers + calibration prompt comfortably
        num_ctx = 6144 if len(cleaned_answer) > 2500 else 4096

        try:
            raw_data, raw_text = self.ollama.chat_json(
                system_prompt=EVALUATOR_SYSTEM_PROMPT,
                user_prompt=prompt,
                temperature=cfg.evaluation_temperature,
                num_predict=900,
                num_ctx=num_ctx,
            )
        except OllamaError as exc:
            raise EvaluationError(str(exc)) from exc

        result = self.parse_and_validate(raw_data, category=category)
        return result, raw_text

    @staticmethod
    def parse_and_validate(raw_data: dict[str, Any], category: str = "technical") -> EvaluationResult:
        """Validate raw JSON payload via Pydantic and compute authoritative weighted score."""
        if not isinstance(raw_data, dict):
            raise EvaluationError("Evaluation payload must be a JSON object.")

        if "scores" not in raw_data or not isinstance(raw_data.get("scores"), dict):
            raise EvaluationError("Evaluation response is missing the required 'scores' object.")

        try:
            result = EvaluationResult.model_validate(raw_data)
        except (ValidationError, ValueError) as exc:
            raise EvaluationError(
                "Evaluation response did not match the required scoring schema. Please retry."
            ) from exc

        result.overall_score = calculate_question_score(result.scores.model_dump(), category=category)
        return result
