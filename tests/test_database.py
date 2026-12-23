"""Unit tests for SQLite persistence, foreign-key cascades, and analytics queries."""

from __future__ import annotations

from pathlib import Path

from database.db import InterviewDatabase


def _make_db(tmp_path: Path) -> InterviewDatabase:
    return InterviewDatabase(db_path=tmp_path / "test_interview.db")


def test_create_and_retrieve_session_workflow(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    sid = db.create_session(
        interview_type="Technical",
        difficulty="Intermediate",
        topics=["Python", "SQL"],
        question_count=5,
        follow_ups_enabled=True,
        resume_summary="Python backend developer",
        job_description="ML Engineer role",
    )

    qid = db.add_question(
        session_id=sid,
        question_index=1,
        category="technical",
        topic="Python",
        difficulty="Intermediate",
        question_text="What is the difference between a list and a tuple in Python?",
    )
    db.save_candidate_answer(qid, "Lists are mutable and tuples are immutable.")
    db.save_evaluation(
        question_id=qid,
        session_id=sid,
        scores={
            "technical_correctness": 9.0,
            "conceptual_understanding": 8.0,
            "clarity": 8.5,
            "relevance": 9.0,
            "communication": 8.0,
        },
        overall_score=85.8,
        strengths=["Accurately distinguished mutability"],
        missing_points=["Mention hashability / dict keys"],
        correct_explanation="Lists are mutable; tuples are immutable and can be hashable.",
        improved_answer="Lists are mutable ordered sequences, while tuples are immutable...",
        improvement_tips=["Include memory/performance nuance"],
        raw_response="{}",
    )

    db.complete_session(
        session_id=sid,
        overall_score=85.8,
        technical_score=85.5,
        communication_score=82.3,
        report={"overall_score": 85.8, "executive_summary": "Solid answer."},
    )

    details = db.get_session_details(sid)
    assert details is not None
    assert details["status"] == "completed"
    assert details["overall_score"] == 85.8
    assert len(details["questions"]) == 1
    assert details["questions"][0]["evaluation"]["scores"]["technical_correctness"] == 9.0

    stats = db.get_dashboard_stats()
    assert stats["total_interviews"] == 1
    assert stats["best_score"] == 85.8
    assert stats["total_questions_evaluated"] == 1

    trend = db.get_score_trend()
    assert len(trend) == 1
    assert trend[0]["id"] == sid


def test_delete_session_cascades(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    sid = db.create_session(
        interview_type="HR",
        difficulty="Beginner",
        topics=["Teamwork"],
        question_count=5,
    )
    qid = db.add_question(
        session_id=sid,
        question_index=1,
        category="hr",
        topic="Teamwork",
        difficulty="Beginner",
        question_text="Tell me about a time you worked on a team.",
    )
    db.save_evaluation(
        question_id=qid,
        session_id=sid,
        scores={
            "technical_correctness": 7.0,
            "conceptual_understanding": 7.0,
            "clarity": 8.0,
            "relevance": 8.0,
            "communication": 8.0,
        },
        overall_score=77.5,
        strengths=[],
        missing_points=[],
        correct_explanation="Use STAR.",
        improved_answer="Improved example.",
        improvement_tips=[],
    )

    assert db.delete_session(sid) is True
    assert db.get_session(sid) is None
    assert db.get_dashboard_stats()["total_questions_evaluated"] == 0


def test_delete_all_and_filtering(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    s1 = db.create_session(
        interview_type="Technical", difficulty="Beginner", topics=["Python"], question_count=5
    )
    db.create_session(
        interview_type="HR", difficulty="Intermediate", topics=["Leadership"], question_count=5
    )
    db.complete_session(
        session_id=s1,
        overall_score=72.0,
        technical_score=70.0,
        communication_score=75.0,
        report={"overall_score": 72.0},
    )

    assert len(db.list_sessions(interview_type="Technical")) == 1
    assert len(db.list_sessions(status="in_progress")) == 1
    assert db.delete_all_sessions() == 2
    assert db.list_sessions() == []


def test_follow_up_parent_relationship(tmp_path: Path) -> None:
    db = _make_db(tmp_path)
    sid = db.create_session(
        interview_type="Technical", difficulty="Advanced", topics=["SQL"], question_count=5
    )
    parent_id = db.add_question(
        session_id=sid,
        question_index=1,
        category="technical",
        topic="SQL",
        difficulty="Advanced",
        question_text="How do B-tree indexes speed up queries?",
    )
    follow_id = db.add_question(
        session_id=sid,
        question_index=1,
        category="technical",
        topic="SQL",
        difficulty="Advanced",
        question_text="When might a B-tree index hurt write performance?",
        is_follow_up=True,
        parent_question_id=parent_id,
    )

    details = db.get_session_details(sid)
    assert details is not None
    assert details["questions"][1]["id"] == follow_id
    assert details["questions"][1]["is_follow_up"] is True
    assert details["questions"][1]["parent_question_id"] == parent_id
