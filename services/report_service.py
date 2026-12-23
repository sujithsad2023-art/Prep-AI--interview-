"""Final interview performance report generation and export formatters."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from config import get_settings
from prompts.evaluator import EVALUATOR_SYSTEM_PROMPT, build_report_recommendations_prompt
from services.ollama_service import OllamaError, OllamaService
from utils.helpers import clean_text, sanitize_string_list
from utils.scoring import calculate_session_scores, get_labels_for_category


class ReportService:
    """Builds comprehensive interview performance reports from evaluated questions."""

    def __init__(self, ollama_service: OllamaService | None = None) -> None:
        self.ollama = ollama_service

    def build_report(
        self,
        session: dict[str, Any],
        use_llm_summary: bool = True,
    ) -> dict[str, Any]:
        """Aggregate scores, clarity/confidence proxies, strengths, weak areas, and recs."""
        evaluated_questions = [
            q for q in session.get("questions", []) if q.get("evaluation") is not None
        ]

        score_inputs = [
            {
                "category": q["category"],
                "scores": q["evaluation"]["scores"],
            }
            for q in evaluated_questions
        ]
        aggregates = calculate_session_scores(score_inputs)

        topic_scores: dict[str, list[float]] = {}
        strength_counter: Counter[str] = Counter()
        gap_counter: Counter[str] = Counter()
        tip_counter: Counter[str] = Counter()
        topic_summaries: list[str] = []

        for q in evaluated_questions:
            ev = q["evaluation"]
            topic = q["topic"]
            q_score = float(ev["overall_score"])
            topic_scores.setdefault(topic, []).append(q_score)

            for s in ev.get("strengths", []):
                strength_counter[s] += 1
            for m in ev.get("missing_points", []):
                gap_counter[m] += 1
            for t in ev.get("improvement_tips", []):
                tip_counter[t] += 1

            topic_summaries.append(f"{topic} ({q['category'].upper()}): {q_score:.1f}/100")

        topic_breakdown = {
            topic: round(sum(vals) / len(vals), 1)
            for topic, vals in topic_scores.items()
        }

        fallback_strong, fallback_weak = self._derive_strengths_and_weaknesses(
            criteria_averages=aggregates["criteria_averages"],
            topic_breakdown=topic_breakdown,
            interview_type=session.get("interview_type", "Technical"),
        )
        fallback_tips = [tip for tip, _ in tip_counter.most_common(4)] or [
            "Practice structuring answers clearly with core idea, rationale, and a short example."
        ]
        fallback_recs = self._derive_learning_recommendations(
            topic_breakdown=topic_breakdown,
            gaps=[g for g, _ in gap_counter.most_common(5)],
        )
        fallback_summary = (
            f"Completed {len(evaluated_questions)} evaluated question(s) in this "
            f"{session.get('difficulty', '')} {session.get('interview_type', '')} interview "
            f"with an overall score of {aggregates['overall_score']:.1f}/100."
        )

        executive_summary = fallback_summary
        strong_areas = fallback_strong
        weak_areas = fallback_weak
        suggested_improvements = fallback_tips
        learning_recommendations = fallback_recs
        ai_summary_generated = False

        if use_llm_summary and self.ollama is not None and evaluated_questions:
            try:
                cfg = get_settings()
                prompt = build_report_recommendations_prompt(
                    interview_type=session.get("interview_type", "Technical"),
                    difficulty=session.get("difficulty", "Intermediate"),
                    topics=session.get("topics", []),
                    overall_score=aggregates["overall_score"],
                    technical_score=aggregates["technical_score"],
                    communication_score=aggregates["communication_score"],
                    topic_summaries=topic_summaries,
                    common_gaps=[g for g, _ in gap_counter.most_common(8)],
                )
                ai_data, _ = self.ollama.chat_json(
                    system_prompt=EVALUATOR_SYSTEM_PROMPT,
                    user_prompt=prompt,
                    temperature=cfg.report_temperature,
                    num_predict=650,
                )
                executive_summary = clean_text(
                    str(ai_data.get("executive_summary") or fallback_summary),
                    max_length=700,
                )
                strong_areas = sanitize_string_list(ai_data.get("strong_areas"), 4) or fallback_strong
                weak_areas = sanitize_string_list(ai_data.get("weak_areas"), 4) or fallback_weak
                suggested_improvements = (
                    sanitize_string_list(ai_data.get("suggested_improvements"), 4) or fallback_tips
                )
                learning_recommendations = (
                    sanitize_string_list(ai_data.get("learning_recommendations"), 5)
                    or fallback_recs
                )
                ai_summary_generated = True
            except OllamaError:
                ai_summary_generated = False

        return {
            "overall_score": aggregates["overall_score"],
            "technical_score": aggregates["technical_score"],
            "communication_score": aggregates["communication_score"],
            "clarity_score": aggregates["clarity_score"],
            "confidence_score": aggregates["confidence_score"],
            "criteria_averages": aggregates["criteria_averages"],
            "topic_breakdown": topic_breakdown,
            "questions_evaluated": len(evaluated_questions),
            "executive_summary": executive_summary,
            "strong_areas": strong_areas,
            "weak_areas": weak_areas,
            "suggested_improvements": suggested_improvements,
            "learning_recommendations": learning_recommendations,
            "ai_summary_generated": ai_summary_generated,
            "common_strengths": [s for s, _ in strength_counter.most_common(5)],
            "common_missing_points": [g for g, _ in gap_counter.most_common(5)],
        }

    @staticmethod
    def _derive_strengths_and_weaknesses(
        *,
        criteria_averages: dict[str, float],
        topic_breakdown: dict[str, float],
        interview_type: str,
    ) -> tuple[list[str], list[str]]:
        category = "hr" if interview_type.lower() == "hr" else "technical"
        labels = get_labels_for_category(category)

        sorted_criteria = sorted(criteria_averages.items(), key=lambda kv: kv[1], reverse=True)
        strong: list[str] = []
        weak: list[str] = []

        for key, val in sorted_criteria:
            label = labels.get(key, key.replace("_", " ").title())
            if val >= 7.0 and len(strong) < 3:
                strong.append(f"{label} ({val:.1f}/10)")
            elif val < 6.0 and len(weak) < 3:
                weak.append(f"{label} ({val:.1f}/10)")

        for topic, score in sorted(topic_breakdown.items(), key=lambda kv: kv[1], reverse=True):
            if score >= 75 and len(strong) < 4:
                strong.append(f"{topic} ({score:.0f}/100)")
        for topic, score in sorted(topic_breakdown.items(), key=lambda kv: kv[1]):
            if score < 60 and len(weak) < 4:
                weak.append(f"{topic} ({score:.0f}/100)")

        if not strong:
            top_k, top_v = sorted_criteria[0]
            strong.append(f"Best area so far: {labels.get(top_k, top_k)} ({top_v:.1f}/10)")
        if not weak:
            low_k, low_v = sorted_criteria[-1]
            weak.append(f"Polish opportunity: {labels.get(low_k, low_k)} ({low_v:.1f}/10)")

        return strong, weak

    @staticmethod
    def _derive_learning_recommendations(
        *,
        topic_breakdown: dict[str, float],
        gaps: list[str],
    ) -> list[str]:
        recs: list[str] = []
        for topic, score in sorted(topic_breakdown.items(), key=lambda kv: kv[1]):
            if score < 70:
                recs.append(f"Review core fundamentals and practice 3 timed questions on {topic}.")
        for gap in gaps[:3]:
            recs.append(f"Close gap: {gap}")
        if not recs:
            recs.append("Attempt the next difficulty level to stretch your depth and trade-off reasoning.")
        return recs[:5]

    @staticmethod
    def export_markdown(session: dict[str, Any]) -> str:
        """Render a complete session transcript and report as Markdown."""
        report = session.get("report") or {}
        lines: list[str] = [
            f"# Interview Performance Report — Session #{session['id']}",
            "",
            f"- **Type:** {session['interview_type']}",
            f"- **Difficulty:** {session['difficulty']}",
            f"- **Interviewer:** {session.get('interviewer_voice', 'aiden').title()}",
            f"- **Topics:** {', '.join(session.get('topics', [])) or 'General'}",
            f"- **Overall Score:** {report.get('overall_score', session.get('overall_score', 0)):.1f} / 100",
            f"- **Technical / Depth Score:** {report.get('technical_score', session.get('technical_score', 0)):.1f} / 100",
            f"- **Communication Score:** {report.get('communication_score', session.get('communication_score', 0)):.1f} / 100",
            "",
            "## Executive Summary",
            report.get("executive_summary", "No summary available."),
            "",
            "## Strong Areas",
        ]
        for item in report.get("strong_areas", []):
            lines.append(f"- {item}")

        lines.extend(["", "## Weak Areas"])
        for item in report.get("weak_areas", []):
            lines.append(f"- {item}")

        lines.extend(["", "## Suggested Improvements"])
        for item in report.get("suggested_improvements", []):
            lines.append(f"- {item}")

        lines.extend(["", "## Personalized Learning Recommendations"])
        for item in report.get("learning_recommendations", []):
            lines.append(f"- {item}")

        lines.extend(["", "## Question-by-Question Evaluation", ""])
        for idx, q in enumerate(session.get("questions", []), start=1):
            label = "Follow-up" if q.get("is_follow_up") else f"Question {q.get('question_index', idx)}"
            lines.append(f"### {label} — {q['topic']} ({q['category'].upper()})")
            lines.append(f"**Q:** {q['question_text']}")
            lines.append("")
            if q.get("is_skipped"):
                lines.append("**Status:** _Skipped_")
            else:
                lines.append(f"**Your Answer:** {q.get('candidate_answer') or '_Not answered_'}")
            ev = q.get("evaluation")
            if ev:
                lines.append("")
                lines.append(f"**Score:** {ev['overall_score']:.1f} / 100")
                if ev.get("missing_points"):
                    lines.append("**Missing Points:** " + "; ".join(ev["missing_points"]))
                if ev.get("correct_explanation"):
                    lines.append(f"**Correct Explanation:** {ev['correct_explanation']}")
                if ev.get("improved_answer"):
                    lines.append(f"**Improved Answer:** {ev['improved_answer']}")
            lines.extend(["", "---", ""])

        return "\n".join(lines)

    @staticmethod
    def export_json(session: dict[str, Any]) -> str:
        """Render the full session and report as formatted JSON."""
        return json.dumps(session, indent=2, ensure_ascii=False)
