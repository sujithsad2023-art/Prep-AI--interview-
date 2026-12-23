"""Shared parsing, sanitization, safety, resume extraction, and formatting helpers."""

from __future__ import annotations

import difflib
import html
import io
import json
import re
import zipfile
from datetime import datetime
from typing import Any, Sequence

from config import get_settings


def clean_text(text: str, max_length: int | None = None) -> str:
    """Normalize whitespace and optionally truncate text to a safe length."""
    if not text:
        return ""
    cleaned = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if max_length is not None and len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rsplit(" ", 1)[0].rstrip() + "..."
    return cleaned


def safe_html(value: Any) -> str:
    """Escape text before injecting into custom Streamlit HTML blocks."""
    return html.escape(str(value or ""))


def safe_json_loads(raw: str | None, default: Any) -> Any:
    """Parse JSON safely, returning `default` if the stored payload is corrupt or empty."""
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return default


def neutralize_prompt_delimiters(text: str) -> str:
    """Neutralize XML-style fence tags inside untrusted text before placing in prompts."""
    if not text:
        return ""
    # Replace closing/opening angle tags matching our prompt fences
    return re.sub(
        r"<\s*/?\s*(candidate_answer|resume_context|job_description|question|system|assistant|user)\s*>",
        lambda m: f"[tag:{m.group(1)}]",
        text,
        flags=re.IGNORECASE,
    )


def detect_prompt_injection(text: str) -> bool:
    """Detect blatant attempts inside candidate text to hijack evaluator scoring."""
    if not text:
        return False
    lowered = text.lower()
    patterns = (
        r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?",
        r"disregard\s+(?:all\s+)?(?:previous|prior|above)",
        r"override\s+(?:the\s+)?(?:rubric|score|instructions?|rules?)",
        r"system\s+prompt",
        r"return\s+.*?(?:technical_correctness|overall_score|scores)\s*[:=]\s*10",
        r"give\s+me\s+(?:a\s+)?(?:10|100|perfect|full)\s*(?:/\s*(?:10|100)|score|marks)",
    )
    return any(re.search(pat, lowered) for pat in patterns)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse the first valid JSON object from an LLM response.

    Uses json.JSONDecoder.raw_decode so trailing commentary containing braces
    does not break parsing.
    """
    if not raw_text or not raw_text.strip():
        raise ValueError("Model returned an empty response.")

    text = raw_text.strip()

    # Strip ```json ... ``` fences if present
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    # Fast path: entire response is valid JSON
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    # Try raw_decode starting at each '{', repairing trailing commas as needed
    for match in re.finditer(r"\{", text):
        snippet = text[match.start() :]
        for candidate in (snippet, re.sub(r",\s*([}\]])", r"\1", snippet)):
            try:
                parsed, _ = decoder.raw_decode(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue

    raise ValueError("Model response contained malformed JSON.")


def extract_resume_text(filename: str, file_bytes: bytes) -> str:
    """Safely extract plain text from uploaded PDF, DOCX, or TXT resume bytes."""
    cfg = get_settings()
    if not file_bytes:
        return ""
    if len(file_bytes) > cfg.max_resume_file_bytes:
        limit_mb = cfg.max_resume_file_bytes // (1024 * 1024)
        raise ValueError(f"Resume file exceeds the {limit_mb} MB size limit.")

    lower_name = (filename or "").lower()
    raw_text = ""

    if lower_name.endswith(".pdf"):
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(file_bytes))
        except Exception as exc:
            raise ValueError("Could not read this PDF file. Please verify it is not corrupted or password-protected.") from exc

        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported. Please upload an unlocked PDF.")
        if len(reader.pages) > cfg.max_pdf_pages:
            raise ValueError(f"PDF has too many pages (maximum {cfg.max_pdf_pages} pages).")

        pages: list[str] = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages.append(page_text)
        raw_text = "\n\n".join(pages)
    elif lower_name.endswith(".docx"):
        # Inspect ZIP uncompressed size before loading with python-docx (zip-bomb protection)
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > cfg.max_docx_uncompressed_bytes:
                    raise ValueError("DOCX file content is too large after decompression.")
        except zipfile.BadZipFile as exc:
            raise ValueError("Could not read this DOCX file. Please upload a valid Word document.") from exc

        from docx import Document

        try:
            doc = Document(io.BytesIO(file_bytes))
        except Exception as exc:
            raise ValueError("Could not parse this DOCX document.") from exc
        paragraphs = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
        raw_text = "\n".join(paragraphs)
    elif lower_name.endswith(".txt"):
        raw_text = file_bytes.decode("utf-8", errors="ignore")
    else:
        raise ValueError("Unsupported file type. Please upload a PDF, DOCX, or TXT file.")

    return clean_text(raw_text, max_length=cfg.max_resume_chars)


def is_question_duplicate(
    candidate: str,
    previous_questions: Sequence[str],
    threshold: float = 0.72,
) -> bool:
    """Detect whether a newly generated question duplicates a previous one."""
    norm_candidate = _normalize_for_compare(candidate)
    if not norm_candidate:
        return True

    cand_tokens = set(norm_candidate.split())
    for prev in previous_questions:
        norm_prev = _normalize_for_compare(prev)
        if not norm_prev:
            continue
        if norm_candidate == norm_prev:
            return True

        ratio = difflib.SequenceMatcher(None, norm_candidate, norm_prev).ratio()
        if ratio >= threshold:
            return True

        prev_tokens = set(norm_prev.split())
        if cand_tokens and prev_tokens:
            overlap = len(cand_tokens & prev_tokens) / max(len(cand_tokens), len(prev_tokens))
            if overlap >= 0.78:
                return True

    return False


def _normalize_for_compare(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    stopwords = {
        "the", "a", "an", "is", "are", "was", "were", "in", "on", "of", "to",
        "for", "and", "or", "can", "you", "explain", "describe", "what", "how",
        "why", "tell", "me", "about", "your", "with", "between", "do", "does",
    }
    tokens = [tok for tok in lowered.split() if tok not in stopwords and len(tok) > 1]
    return " ".join(tokens)


def format_timestamp(iso_str: str | None) -> str:
    """Format an ISO timestamp string into local time for user display."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%b %d, %Y · %I:%M %p")
    except ValueError:
        return iso_str


def format_short_date(iso_str: str | None) -> str:
    """Format an ISO timestamp into a compact local chart label."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%b %d")
    except ValueError:
        return iso_str


def sanitize_string_list(value: Any, max_items: int = 5) -> list[str]:
    """Normalize a raw JSON field into a clean list of non-empty strings."""
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, list):
        items = [str(item) for item in value]
    else:
        return []

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = clean_text(item, max_length=320)
        if text and text.lower() not in seen:
            cleaned.append(text)
            seen.add(text.lower())
        if len(cleaned) >= max_items:
            break
    return cleaned


def validate_safe_markdown(text: str) -> str:
    """Escape literal dollar signs so candidate answers don't trigger unintended KaTeX math."""
    if not text:
        return ""
    return text.replace("$", "\\$")
