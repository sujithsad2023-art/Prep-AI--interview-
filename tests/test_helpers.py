"""Unit tests for JSON extraction, duplicate detection, and resume parsing."""

from __future__ import annotations

import pytest

from utils.helpers import (
    clean_text,
    extract_json_object,
    extract_resume_text,
    is_question_duplicate,
    safe_html,
)


def test_extract_json_from_markdown_fence_and_trailing_comma() -> None:
    raw = 'Here is the JSON:\n```json\n{"question": "What is SQL?", "extra": 1,}\n```\nHope that helps!'
    parsed = extract_json_object(raw)
    assert parsed["question"] == "What is SQL?"
    assert parsed["extra"] == 1


def test_extract_json_invalid_raises() -> None:
    with pytest.raises(ValueError):
        extract_json_object("No JSON object here at all.")


def test_is_question_duplicate_detection() -> None:
    prev = ["Explain the difference between supervised and unsupervised learning."]
    assert is_question_duplicate(
        "What is the difference between supervised and unsupervised learning?", prev
    )
    assert not is_question_duplicate("How do hash tables handle collisions?", prev)


def test_clean_text_and_safe_html() -> None:
    assert clean_text("  Hello\t\tWorld\n\n\n\nNext  ") == "Hello World\n\nNext"
    assert safe_html("<script>alert('x')</script>") == "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;"


def test_extract_resume_text_txt_and_unsupported() -> None:
    txt_bytes = b"Senior Python Developer\n\nExperience with SQL and ML."
    extracted = extract_resume_text("resume.txt", txt_bytes)
    assert "Senior Python Developer" in extracted

    with pytest.raises(ValueError, match="Unsupported file type"):
        extract_resume_text("resume.exe", b"binary")


def test_extract_json_with_trailing_brace_commentary() -> None:
    raw = '{"question": "What is Python?"} note: {ignore me}'
    assert extract_json_object(raw)["question"] == "What is Python?"
