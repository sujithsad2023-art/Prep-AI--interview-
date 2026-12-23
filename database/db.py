"""SQLite database manager with versioned non-destructive migrations and strict validation."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Sequence

from config import (
    DEFAULT_VOICE_ID,
    VALID_ANSWER_MODALITIES,
    VALID_SESSION_STATUSES,
    get_settings,
)
from utils.helpers import safe_json_loads
from utils.scoring import clamp_score

SCHEMA_VERSION = 2


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class InterviewDatabase:
    """Manages SQLite persistence for sessions, questions, evaluations, profile, and preferences."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else Path(get_settings().db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection with foreign keys and auto-commit."""
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """Create baseline tables and apply non-destructive additive migrations."""
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS interview_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    interview_type TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    topics_json TEXT NOT NULL,
                    question_count INTEGER NOT NULL,
                    follow_ups_enabled INTEGER NOT NULL DEFAULT 1,
                    resume_summary TEXT DEFAULT '',
                    job_description TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    overall_score REAL,
                    technical_score REAL,
                    communication_score REAL,
                    report_json TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS interview_questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    question_index INTEGER NOT NULL,
                    parent_question_id INTEGER,
                    is_follow_up INTEGER NOT NULL DEFAULT 0,
                    category TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    question_text TEXT NOT NULL,
                    candidate_answer TEXT,
                    asked_at TEXT NOT NULL,
                    answered_at TEXT,
                    FOREIGN KEY (session_id) REFERENCES interview_sessions(id) ON DELETE CASCADE,
                    FOREIGN KEY (parent_question_id) REFERENCES interview_questions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS answer_evaluations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_id INTEGER NOT NULL UNIQUE,
                    session_id INTEGER NOT NULL,
                    technical_correctness REAL NOT NULL,
                    conceptual_understanding REAL NOT NULL,
                    clarity REAL NOT NULL,
                    relevance REAL NOT NULL,
                    communication REAL NOT NULL,
                    overall_score REAL NOT NULL,
                    strengths_json TEXT NOT NULL,
                    missing_points_json TEXT NOT NULL,
                    correct_explanation TEXT NOT NULL,
                    improved_answer TEXT NOT NULL,
                    improvement_tips_json TEXT NOT NULL,
                    raw_response TEXT DEFAULT '',
                    evaluated_at TEXT NOT NULL,
                    FOREIGN KEY (question_id) REFERENCES interview_questions(id) ON DELETE CASCADE,
                    FOREIGN KEY (session_id) REFERENCES interview_sessions(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_questions_session
                    ON interview_questions(session_id, question_index);
                CREATE INDEX IF NOT EXISTS idx_evaluations_session
                    ON answer_evaluations(session_id);
                CREATE INDEX IF NOT EXISTS idx_sessions_created
                    ON interview_sessions(created_at DESC);
                """
            )
            self._apply_migrations(conn)

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        """Apply additive, non-destructive migrations using PRAGMA user_version."""
        current_version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
        if current_version >= SCHEMA_VERSION:
            return

        # v2: Voice metadata, skipped flag, user_profile & user_preferences tables
        self._add_column_if_missing(
            conn, "interview_questions", "is_skipped", "INTEGER NOT NULL DEFAULT 0"
        )
        self._add_column_if_missing(
            conn, "interview_questions", "answer_modality", "TEXT NOT NULL DEFAULT 'text'"
        )
        self._add_column_if_missing(
            conn, "interview_questions", "transcript_confidence", "REAL"
        )
        self._add_column_if_missing(
            conn,
            "interview_sessions",
            "interviewer_voice",
            f"TEXT NOT NULL DEFAULT '{DEFAULT_VOICE_ID}'",
        )
        self._add_column_if_missing(
            conn, "interview_sessions", "target_duration_min", "INTEGER"
        )

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS user_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                display_name TEXT NOT NULL DEFAULT 'Candidate',
                target_role TEXT NOT NULL DEFAULT 'Software Engineer',
                experience_level TEXT NOT NULL DEFAULT 'Junior (0–2 yrs)',
                bio TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_preferences (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # Ensure single profile row exists
        conn.execute(
            """
            INSERT OR IGNORE INTO user_profile (id, display_name, target_role, experience_level, bio, updated_at)
            VALUES (1, 'Candidate', 'Software Engineer', 'Junior (0–2 yrs)', '', ?)
            """,
            (_utc_now_iso(),),
        )
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")

    @staticmethod
    def _add_column_if_missing(
        conn: sqlite3.Connection, table: str, column: str, definition: str
    ) -> None:
        existing = {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table});").fetchall()
        }
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------

    def create_session(
        self,
        *,
        interview_type: str,
        difficulty: str,
        topics: Sequence[str],
        question_count: int,
        follow_ups_enabled: bool = True,
        resume_summary: str = "",
        job_description: str = "",
        interviewer_voice: str = DEFAULT_VOICE_ID,
        target_duration_min: int | None = None,
    ) -> int:
        """Insert a validated interview session and return its ID."""
        if int(question_count) <= 0:
            raise ValueError("question_count must be greater than zero.")
        if target_duration_min is not None and int(target_duration_min) <= 0:
            raise ValueError("target_duration_min must be greater than zero.")

        now = _utc_now_iso()
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO interview_sessions (
                    interview_type, difficulty, topics_json, question_count,
                    follow_ups_enabled, resume_summary, job_description,
                    interviewer_voice, target_duration_min, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'in_progress', ?)
                """,
                (
                    interview_type.strip(),
                    difficulty.strip(),
                    json.dumps(list(topics)),
                    int(question_count),
                    1 if follow_ups_enabled else 0,
                    resume_summary.strip(),
                    job_description.strip(),
                    (interviewer_voice or DEFAULT_VOICE_ID).strip().lower(),
                    int(target_duration_min) if target_duration_min is not None else None,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def add_question(
        self,
        *,
        session_id: int,
        question_index: int,
        category: str,
        topic: str,
        difficulty: str,
        question_text: str,
        is_follow_up: bool = False,
        parent_question_id: int | None = None,
    ) -> int:
        """Insert an asked interview question, verifying cross-session parent integrity."""
        now = _utc_now_iso()
        with self.connect() as conn:
            if parent_question_id is not None:
                parent = conn.execute(
                    "SELECT session_id FROM interview_questions WHERE id = ?",
                    (int(parent_question_id),),
                ).fetchone()
                if parent is None:
                    raise ValueError(f"Parent question {parent_question_id} does not exist.")
                if int(parent["session_id"]) != int(session_id):
                    raise ValueError("parent_question_id must belong to the same session.")

            cursor = conn.execute(
                """
                INSERT INTO interview_questions (
                    session_id, question_index, parent_question_id, is_follow_up,
                    category, topic, difficulty, question_text, asked_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(session_id),
                    int(question_index),
                    int(parent_question_id) if parent_question_id is not None else None,
                    1 if is_follow_up else 0,
                    category.lower(),
                    topic,
                    difficulty,
                    question_text.strip(),
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def save_candidate_answer(
        self,
        question_id: int,
        answer_text: str,
        *,
        answer_modality: str = "text",
        transcript_confidence: float | None = None,
    ) -> None:
        """Store or update the candidate's response and input modality for a question."""
        modality = answer_modality if answer_modality in VALID_ANSWER_MODALITIES else "text"
        now = _utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE interview_questions
                SET candidate_answer = ?,
                    answer_modality = ?,
                    transcript_confidence = ?,
                    is_skipped = 0,
                    answered_at = ?
                WHERE id = ?
                """,
                (
                    answer_text.strip(),
                    modality,
                    float(transcript_confidence) if transcript_confidence is not None else None,
                    now,
                    int(question_id),
                ),
            )

    def mark_question_skipped(self, question_id: int) -> None:
        """Persistently mark a question as skipped so reloads/reruns do not trap the user."""
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE interview_questions
                SET is_skipped = 1, answered_at = COALESCE(answered_at, ?)
                WHERE id = ?
                """,
                (_utc_now_iso(), int(question_id)),
            )

    def save_evaluation(
        self,
        *,
        question_id: int,
        session_id: int,
        scores: dict[str, float],
        overall_score: float,
        strengths: Sequence[str],
        missing_points: Sequence[str],
        correct_explanation: str,
        improved_answer: str,
        improvement_tips: Sequence[str],
        raw_response: str = "",
    ) -> int:
        """Persist a validated answer evaluation and return its actual row ID."""
        # Validate score bounds and cross-session integrity before writing
        validated_scores = {
            k: clamp_score(scores[k], 0.0, 10.0)
            for k in (
                "technical_correctness",
                "conceptual_understanding",
                "clarity",
                "relevance",
                "communication",
            )
        }
        validated_overall = clamp_score(overall_score, 0.0, 100.0)
        now = _utc_now_iso()

        with self.connect() as conn:
            q_row = conn.execute(
                "SELECT session_id FROM interview_questions WHERE id = ?",
                (int(question_id),),
            ).fetchone()
            if q_row is None:
                raise ValueError(f"Question {question_id} does not exist.")
            if int(q_row["session_id"]) != int(session_id):
                raise ValueError("Evaluation session_id does not match the question's session.")

            conn.execute(
                """
                INSERT INTO answer_evaluations (
                    question_id, session_id,
                    technical_correctness, conceptual_understanding,
                    clarity, relevance, communication, overall_score,
                    strengths_json, missing_points_json,
                    correct_explanation, improved_answer, improvement_tips_json,
                    raw_response, evaluated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(question_id) DO UPDATE SET
                    technical_correctness = excluded.technical_correctness,
                    conceptual_understanding = excluded.conceptual_understanding,
                    clarity = excluded.clarity,
                    relevance = excluded.relevance,
                    communication = excluded.communication,
                    overall_score = excluded.overall_score,
                    strengths_json = excluded.strengths_json,
                    missing_points_json = excluded.missing_points_json,
                    correct_explanation = excluded.correct_explanation,
                    improved_answer = excluded.improved_answer,
                    improvement_tips_json = excluded.improvement_tips_json,
                    raw_response = excluded.raw_response,
                    evaluated_at = excluded.evaluated_at
                """,
                (
                    int(question_id),
                    int(session_id),
                    validated_scores["technical_correctness"],
                    validated_scores["conceptual_understanding"],
                    validated_scores["clarity"],
                    validated_scores["relevance"],
                    validated_scores["communication"],
                    validated_overall,
                    json.dumps(list(strengths)),
                    json.dumps(list(missing_points)),
                    correct_explanation,
                    improved_answer,
                    json.dumps(list(improvement_tips)),
                    raw_response,
                    now,
                ),
            )
            # Fetch actual row ID reliably (lastrowid is stale/0 on SQLite DO UPDATE)
            row = conn.execute(
                "SELECT id FROM answer_evaluations WHERE question_id = ?",
                (int(question_id),),
            ).fetchone()
            return int(row["id"])

    def complete_session(
        self,
        *,
        session_id: int,
        overall_score: float,
        technical_score: float,
        communication_score: float,
        report: dict[str, Any],
    ) -> None:
        """Mark an interview session as completed and store its validated final report."""
        now = _utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE interview_sessions
                SET status = 'completed',
                    overall_score = ?,
                    technical_score = ?,
                    communication_score = ?,
                    report_json = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (
                    clamp_score(overall_score, 0.0, 100.0),
                    clamp_score(technical_score, 0.0, 100.0),
                    clamp_score(communication_score, 0.0, 100.0),
                    json.dumps(report),
                    now,
                    int(session_id),
                ),
            )

    def abandon_session(self, session_id: int) -> None:
        """Mark an unanswered session as abandoned."""
        with self.connect() as conn:
            conn.execute(
                "UPDATE interview_sessions SET status = 'abandoned', completed_at = ? WHERE id = ?",
                (_utc_now_iso(), int(session_id)),
            )

    def get_follow_up_counts(self, session_id: int) -> dict[int, int]:
        """Count persisted follow-up questions per parent question ID in a session."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT parent_question_id, COUNT(*) AS cnt
                FROM interview_questions
                WHERE session_id = ? AND is_follow_up = 1 AND parent_question_id IS NOT NULL
                GROUP BY parent_question_id
                """,
                (int(session_id),),
            ).fetchall()
        return {int(row["parent_question_id"]): int(row["cnt"]) for row in rows}

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        """Fetch a single session row parsed into a dict."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM interview_sessions WHERE id = ?",
                (int(session_id),),
            ).fetchone()
        return self._deserialize_session(row) if row else None

    def get_session_details(self, session_id: int) -> dict[str, Any] | None:
        """Fetch a session together with all its ordered questions and evaluations."""
        session = self.get_session(session_id)
        if not session:
            return None

        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    q.id AS q_id,
                    q.question_index,
                    q.parent_question_id,
                    q.is_follow_up,
                    q.is_skipped,
                    q.answer_modality,
                    q.transcript_confidence,
                    q.category,
                    q.topic,
                    q.difficulty,
                    q.question_text,
                    q.candidate_answer,
                    q.asked_at,
                    q.answered_at,
                    e.id AS eval_id,
                    e.technical_correctness,
                    e.conceptual_understanding,
                    e.clarity,
                    e.relevance,
                    e.communication,
                    e.overall_score AS eval_overall_score,
                    e.strengths_json,
                    e.missing_points_json,
                    e.correct_explanation,
                    e.improved_answer,
                    e.improvement_tips_json,
                    e.evaluated_at
                FROM interview_questions q
                LEFT JOIN answer_evaluations e ON e.question_id = q.id
                WHERE q.session_id = ?
                ORDER BY q.id ASC
                """,
                (int(session_id),),
            ).fetchall()

        questions: list[dict[str, Any]] = []
        for row in rows:
            evaluation: dict[str, Any] | None = None
            if row["eval_id"] is not None:
                evaluation = {
                    "scores": {
                        "technical_correctness": row["technical_correctness"],
                        "conceptual_understanding": row["conceptual_understanding"],
                        "clarity": row["clarity"],
                        "relevance": row["relevance"],
                        "communication": row["communication"],
                    },
                    "overall_score": row["eval_overall_score"],
                    "strengths": safe_json_loads(row["strengths_json"], []),
                    "missing_points": safe_json_loads(row["missing_points_json"], []),
                    "correct_explanation": row["correct_explanation"] or "",
                    "improved_answer": row["improved_answer"] or "",
                    "improvement_tips": safe_json_loads(row["improvement_tips_json"], []),
                    "evaluated_at": row["evaluated_at"],
                }

            questions.append(
                {
                    "id": row["q_id"],
                    "question_index": row["question_index"],
                    "parent_question_id": row["parent_question_id"],
                    "is_follow_up": bool(row["is_follow_up"]),
                    "is_skipped": bool(row["is_skipped"]),
                    "answer_modality": row["answer_modality"] or "text",
                    "transcript_confidence": row["transcript_confidence"],
                    "category": row["category"],
                    "topic": row["topic"],
                    "difficulty": row["difficulty"],
                    "question_text": row["question_text"],
                    "candidate_answer": row["candidate_answer"] or "",
                    "asked_at": row["asked_at"],
                    "answered_at": row["answered_at"],
                    "evaluation": evaluation,
                }
            )

        session["questions"] = questions
        return session

    def list_sessions(
        self,
        *,
        limit: int = 50,
        interview_type: str | None = None,
        status: str | None = None,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List interview sessions newest first with optional filtering and pagination."""
        clauses: list[str] = []
        params: list[Any] = []

        if interview_type and interview_type != "All":
            clauses.append("s.interview_type = ?")
            params.append(interview_type)
        if status and status != "All":
            if status not in VALID_SESSION_STATUSES:
                return []
            clauses.append("s.status = ?")
            params.append(status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([int(limit), max(0, int(offset))])

        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    s.*,
                    (
                        SELECT COUNT(*)
                        FROM answer_evaluations e
                        WHERE e.session_id = s.id
                    ) AS answered_count
                FROM interview_sessions s
                {where_sql}
                ORDER BY s.created_at DESC, s.id DESC
                LIMIT ? OFFSET ?
                """,
                params,
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            item = self._deserialize_session(row)
            item["answered_count"] = int(row["answered_count"])
            results.append(item)
        return results

    def get_dashboard_stats(self) -> dict[str, Any]:
        """Compute consistent aggregate KPIs scoped to completed interviews."""
        with self.connect() as conn:
            total_all = int(
                conn.execute("SELECT COUNT(*) AS cnt FROM interview_sessions").fetchone()["cnt"]
            )
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS completed_count,
                    AVG(overall_score) AS avg_score,
                    MAX(overall_score) AS best_score,
                    AVG(technical_score) AS avg_technical,
                    AVG(communication_score) AS avg_communication
                FROM interview_sessions
                WHERE status = 'completed' AND overall_score IS NOT NULL
                """
            ).fetchone()

            q_row = conn.execute(
                """
                SELECT COUNT(*) AS completed_answered
                FROM answer_evaluations e
                INNER JOIN interview_sessions s ON s.id = e.session_id
                WHERE s.status = 'completed'
                """
            ).fetchone()

            all_q_row = conn.execute(
                "SELECT COUNT(*) AS all_answered FROM answer_evaluations"
            ).fetchone()

            clarity_row = conn.execute(
                """
                SELECT AVG(e.clarity) AS avg_clarity,
                       AVG(e.communication) AS avg_comm_raw,
                       AVG(e.relevance) AS avg_rel_raw
                FROM answer_evaluations e
                INNER JOIN interview_sessions s ON s.id = e.session_id
                WHERE s.status = 'completed'
                """
            ).fetchone()

        completed_count = int(row["completed_count"] or 0)
        avg_clarity = float(clarity_row["avg_clarity"] or 0.0) * 10.0 if clarity_row["avg_clarity"] is not None else 0.0
        avg_comm_r = float(clarity_row["avg_comm_raw"] or 0.0) * 10.0 if clarity_row["avg_comm_raw"] is not None else 0.0
        avg_rel_r = float(clarity_row["avg_rel_raw"] or 0.0) * 10.0 if clarity_row["avg_rel_raw"] is not None else 0.0
        avg_confidence = (
            round(avg_comm_r * 0.40 + avg_clarity * 0.35 + avg_rel_r * 0.25, 1)
            if completed_count > 0
            else 0.0
        )

        return {
            "total_all_sessions": total_all,
            "total_interviews": completed_count,
            "avg_score": round(float(row["avg_score"]), 1) if row["avg_score"] is not None else 0.0,
            "best_score": round(float(row["best_score"]), 1) if row["best_score"] is not None else 0.0,
            "avg_technical": round(float(row["avg_technical"]), 1) if row["avg_technical"] is not None else 0.0,
            "avg_communication": round(float(row["avg_communication"]), 1) if row["avg_communication"] is not None else 0.0,
            "avg_clarity": round(avg_clarity, 1),
            "avg_confidence": avg_confidence,
            "total_questions_evaluated": int(q_row["completed_answered"] or 0),
            "all_questions_evaluated": int(all_q_row["all_answered"] or 0),
        }

    def get_score_trend(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return the MOST RECENT `limit` completed sessions ordered chronologically (oldest→newest)."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    s.id, s.interview_type, s.difficulty,
                    s.overall_score, s.technical_score, s.communication_score,
                    s.completed_at, s.created_at,
                    AVG(e.clarity) * 10.0 AS clarity_score,
                    (AVG(e.communication) * 0.40 + AVG(e.clarity) * 0.35 + AVG(e.relevance) * 0.25) * 10.0 AS confidence_score
                FROM interview_sessions s
                LEFT JOIN answer_evaluations e ON e.session_id = s.id
                WHERE s.status = 'completed' AND s.overall_score IS NOT NULL
                GROUP BY s.id
                ORDER BY COALESCE(s.completed_at, s.created_at) DESC, s.id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()

        results = [dict(row) for row in rows]
        results.reverse()  # Display left-to-right chronologically
        return results

    def delete_session(self, session_id: int) -> bool:
        """Delete a single session and cascade-remove its questions and evaluations."""
        with self.connect() as conn:
            cursor = conn.execute(
                "DELETE FROM interview_sessions WHERE id = ?",
                (int(session_id),),
            )
            return cursor.rowcount > 0

    def delete_all_sessions(self) -> int:
        """Remove all interview history records and return count of deleted sessions."""
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM interview_sessions")
            return cursor.rowcount

    # ------------------------------------------------------------------
    # Profile & Preferences
    # ------------------------------------------------------------------

    def get_profile(self) -> dict[str, str]:
        """Return the local candidate profile."""
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM user_profile WHERE id = 1").fetchone()
        if not row:
            return {
                "display_name": "Candidate",
                "target_role": "Software Engineer",
                "experience_level": "Junior (0–2 yrs)",
                "bio": "",
                "updated_at": "",
            }
        return {
            "display_name": row["display_name"],
            "target_role": row["target_role"],
            "experience_level": row["experience_level"],
            "bio": row["bio"],
            "updated_at": row["updated_at"],
        }

    def save_profile(
        self,
        *,
        display_name: str,
        target_role: str,
        experience_level: str,
        bio: str,
    ) -> None:
        """Persist edits to the local candidate profile."""
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO user_profile (id, display_name, target_role, experience_level, bio, updated_at)
                VALUES (1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    display_name = excluded.display_name,
                    target_role = excluded.target_role,
                    experience_level = excluded.experience_level,
                    bio = excluded.bio,
                    updated_at = excluded.updated_at
                """,
                (
                    display_name.strip() or "Candidate",
                    target_role.strip() or "Software Engineer",
                    experience_level.strip(),
                    bio.strip(),
                    _utc_now_iso(),
                ),
            )

    def get_preference(self, key: str, default: str = "") -> str:
        """Fetch a persisted user preference value."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT value FROM user_preferences WHERE key = ?",
                (str(key),),
            ).fetchone()
        return str(row["value"]) if row else default

    def set_preference(self, key: str, value: Any) -> None:
        """Persist a single user preference value."""
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (str(key), str(value), _utc_now_iso()),
            )

    def get_all_preferences(self) -> dict[str, str]:
        """Return all persisted preferences as a dict."""
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM user_preferences").fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    @staticmethod
    def _deserialize_session(row: sqlite3.Row) -> dict[str, Any]:
        keys = set(row.keys())
        return {
            "id": int(row["id"]),
            "interview_type": row["interview_type"],
            "difficulty": row["difficulty"],
            "topics": safe_json_loads(row["topics_json"], []),
            "question_count": int(row["question_count"]),
            "follow_ups_enabled": bool(row["follow_ups_enabled"]),
            "resume_summary": row["resume_summary"] or "",
            "job_description": row["job_description"] or "",
            "interviewer_voice": row["interviewer_voice"] if "interviewer_voice" in keys else DEFAULT_VOICE_ID,
            "target_duration_min": row["target_duration_min"] if "target_duration_min" in keys else None,
            "status": row["status"],
            "overall_score": row["overall_score"],
            "technical_score": row["technical_score"],
            "communication_score": row["communication_score"],
            "report": safe_json_loads(row["report_json"], None) if row["report_json"] else None,
            "created_at": row["created_at"],
            "completed_at": row["completed_at"],
        }
