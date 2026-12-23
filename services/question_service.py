"""Dynamic interview question generation and adaptive follow-up orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from config import HR_TOPICS, INTERVIEW_TYPES, TECHNICAL_TOPICS, get_settings
from prompts.interviewer import (
    INTERVIEWER_SYSTEM_PROMPT,
    build_follow_up_prompt,
    build_question_prompt,
)
from services.ollama_service import OllamaService
from utils.helpers import clean_text, is_question_duplicate


@dataclass(frozen=True)
class GeneratedQuestion:
    """Structured output returned when generating a main or follow-up question."""

    question_text: str
    interviewer_intro: str
    category: str
    topic: str
    difficulty: str
    is_follow_up: bool = False


class QuestionService:
    """Plans topic coverage and generates non-repeating persona-aware interview questions."""

    def __init__(self, ollama_service: OllamaService) -> None:
        self.ollama = ollama_service

    @staticmethod
    def build_question_plan(
        *,
        interview_type: str,
        selected_topics: Sequence[str],
        question_count: int,
    ) -> list[tuple[str, str]]:
        """Create a validated ordered list of (category, topic) slots for the session."""
        valid_modes = {m.lower() for m in INTERVIEW_TYPES}
        mode = (interview_type or "").strip().lower()
        if mode not in valid_modes:
            raise ValueError(f"Unsupported interview type: {interview_type!r}. Choose from {INTERVIEW_TYPES}.")
        if int(question_count) <= 0:
            raise ValueError("question_count must be greater than zero.")

        hr_pool = list(HR_TOPICS)
        plan: list[tuple[str, str]] = []

        if mode == "hr":
            for idx in range(int(question_count)):
                plan.append(("hr", hr_pool[idx % len(hr_pool)]))
            return plan

        tech_pool = [t for t in selected_topics if t in TECHNICAL_TOPICS]
        if not tech_pool:
            raise ValueError("Please select at least one valid technical topic.")

        if mode == "mixed":
            tech_idx = 0
            hr_idx = 0
            for idx in range(int(question_count)):
                if idx % 5 in (0, 2, 4):
                    plan.append(("technical", tech_pool[tech_idx % len(tech_pool)]))
                    tech_idx += 1
                else:
                    plan.append(("hr", hr_pool[hr_idx % len(hr_pool)]))
                    hr_idx += 1
        else:
            for idx in range(int(question_count)):
                plan.append(("technical", tech_pool[idx % len(tech_pool)]))

        return plan

    def generate_question(
        self,
        *,
        category: str,
        topic: str,
        difficulty: str,
        question_number: int,
        total_questions: int,
        previous_questions: Sequence[str],
        resume_summary: str = "",
        job_description: str = "",
        interviewer_voice: str = "aiden",
        max_dedup_attempts: int = 2,
    ) -> GeneratedQuestion:
        """Generate a unique interview question tailored to context and interviewer persona."""
        cfg = get_settings()
        prompt = build_question_prompt(
            category=category,
            topic=topic,
            difficulty=difficulty,
            question_number=question_number,
            total_questions=total_questions,
            previous_questions=previous_questions,
            resume_summary=resume_summary,
            job_description=job_description,
            interviewer_voice=interviewer_voice,
        )

        last_question = ""
        last_intro = ""

        for attempt in range(max_dedup_attempts + 1):
            temperature = min(0.9, cfg.question_temperature + (attempt * 0.12))
            attempt_prompt = prompt
            if attempt > 0:
                attempt_prompt += (
                    "\n\nYour previous question was too similar to an earlier one. "
                    "Ask a completely different angle or subtopic."
                )

            data, _ = self.ollama.chat_json(
                system_prompt=INTERVIEWER_SYSTEM_PROMPT,
                user_prompt=attempt_prompt,
                temperature=temperature,
                num_predict=240,
            )

            question_text = clean_text(str(data.get("question") or ""), max_length=600)
            intro = clean_text(str(data.get("interviewer_intro") or ""), max_length=220)

            if not question_text:
                continue

            last_question = question_text
            last_intro = intro

            if not is_question_duplicate(question_text, previous_questions):
                return GeneratedQuestion(
                    question_text=question_text,
                    interviewer_intro=intro,
                    category=category.lower(),
                    topic=topic,
                    difficulty=difficulty,
                    is_follow_up=False,
                )

        if not last_question:
            raise ValueError("Ollama did not return a valid question text.")

        return GeneratedQuestion(
            question_text=last_question,
            interviewer_intro=last_intro,
            category=category.lower(),
            topic=topic,
            difficulty=difficulty,
            is_follow_up=False,
        )

    def should_ask_follow_up(
        self,
        *,
        follow_ups_enabled: bool,
        current_is_follow_up: bool,
        follow_ups_used_for_question: int,
        overall_score: float,
        missing_points: Sequence[str],
    ) -> bool:
        """Decide whether a concise probing follow-up is appropriate."""
        cfg = get_settings()
        if not follow_ups_enabled:
            return False
        if current_is_follow_up:
            return False
        if follow_ups_used_for_question >= cfg.max_follow_ups_per_question:
            return False
        return overall_score < cfg.follow_up_score_threshold and len(missing_points) > 0

    def generate_follow_up(
        self,
        *,
        category: str,
        topic: str,
        difficulty: str,
        original_question: str,
        candidate_answer: str,
        missing_points: Sequence[str],
        previous_questions: Sequence[str],
        interviewer_voice: str = "aiden",
    ) -> GeneratedQuestion:
        """Generate a polite, probing spoken follow-up question."""
        cfg = get_settings()
        prompt = build_follow_up_prompt(
            category=category,
            topic=topic,
            difficulty=difficulty,
            original_question=original_question,
            candidate_answer=candidate_answer,
            missing_points=missing_points,
            previous_questions=previous_questions,
            interviewer_voice=interviewer_voice,
        )
        data, _ = self.ollama.chat_json(
            system_prompt=INTERVIEWER_SYSTEM_PROMPT,
            user_prompt=prompt,
            temperature=min(0.75, cfg.question_temperature),
            num_predict=220,
        )
        question_text = clean_text(str(data.get("question") or ""), max_length=500)
        intro = clean_text(str(data.get("interviewer_intro") or ""), max_length=200)
        if not question_text:
            raise ValueError("Ollama did not return a valid follow-up question.")

        return GeneratedQuestion(
            question_text=question_text,
            interviewer_intro=intro,
            category=category.lower(),
            topic=topic,
            difficulty=difficulty,
            is_follow_up=True,
        )
