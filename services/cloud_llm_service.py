"""Cloud LLM adapters (Groq & Google Gemini) + bounded Groq-to-Gemini runtime fallback."""

from __future__ import annotations

import time
from typing import Any

import requests

from config import GROQ_PREFERRED_MODELS
from services.ollama_service import (
    OllamaAuthError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    OllamaRateLimitError,
    OllamaResponseError,
    OllamaStatus,
    OllamaTimeoutError,
)
from utils.helpers import extract_json_object

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


def _pick_supported_groq_model(
    requested: str,
    available_models: list[str],
) -> str | None:
    """Choose a verified chat model from Groq's live /models response."""
    if requested and requested in available_models:
        return requested

    for preferred in GROQ_PREFERRED_MODELS:
        if preferred in available_models:
            return preferred

    non_chat_tokens = ("whisper", "guard", "tts", "embed", "orpheus", "safeguard", "playai")
    chat_candidates = [
        m for m in available_models
        if not any(tok in m.lower() for tok in non_chat_tokens)
    ]
    if not chat_candidates:
        return None
    for family in ("gpt-oss", "qwen", "llama"):
        match = next((m for m in chat_candidates if family in m.lower()), None)
        if match:
            return match
    return chat_candidates[0]


class GroqLLMService:
    """Free-tier Groq cloud LLM client verifying models live against /openai/v1/models."""

    def __init__(
        self,
        api_key: str,
        model: str = "",
        timeout: int = 45,
        max_retries: int = 1,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = GROQ_BASE_URL
        self.model = (model or "").strip()
        self.timeout = int(timeout)
        self.max_retries = max(0, int(max_retries))
        self.session = session or requests.Session()
        self._resolved_model: str | None = None

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _fetch_models(self, timeout: float = 5.0) -> list[str]:
        resp = self.session.get(
            f"{self.base_url}/models",
            headers=self._headers(),
            timeout=timeout,
        )
        if resp.status_code in (401, 403):
            raise OllamaAuthError("Groq API key was rejected (HTTP 401/403). Check GROQ_API_KEY.")
        if resp.status_code == 429:
            raise OllamaRateLimitError("Groq rate limit hit while checking models (HTTP 429).")
        resp.raise_for_status()
        payload = resp.json()
        return [
            str(m.get("id"))
            for m in payload.get("data", [])
            if isinstance(m, dict) and m.get("id")
        ]

    def _ensure_model(self) -> str:
        """Return a model verified against Groq's live models endpoint."""
        if self._resolved_model:
            return self._resolved_model
        models = self._fetch_models(timeout=min(10.0, float(self.timeout)))
        chosen = _pick_supported_groq_model(self.model, models)
        if not chosen:
            raise OllamaModelNotFoundError(
                "No supported Groq chat model was returned by Groq's /models endpoint."
            )
        self._resolved_model = chosen
        return chosen

    def check_status(self, timeout: float = 5.0) -> OllamaStatus:
        """Verify Groq API key and resolve an active chat model from /models."""
        if not self.api_key:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url="Groq Cloud",
                model=self.model or "auto-detect",
                error_message="GROQ_API_KEY is not configured.",
            )
        start = time.perf_counter()
        try:
            models = self._fetch_models(timeout=timeout)
        except OllamaAuthError as exc:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url="Groq Cloud",
                model=self.model or "auto-detect",
                error_message=str(exc),
            )
        except OllamaRateLimitError as exc:
            return OllamaStatus(
                connected=True,
                model_available=False,
                base_url="Groq Cloud",
                model=self.model or "auto-detect",
                error_message=str(exc),
            )
        except requests.RequestException as exc:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url="Groq Cloud",
                model=self.model or "auto-detect",
                error_message=f"Could not reach Groq API ({type(exc).__name__}).",
            )

        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        chosen = _pick_supported_groq_model(self.model, models)
        if chosen:
            self._resolved_model = chosen
        return OllamaStatus(
            connected=True,
            model_available=bool(chosen),
            base_url="Groq Cloud",
            model=chosen or (self.model or "none"),
            available_models=models,
            error_message="" if chosen else "No supported chat model found on Groq.",
            latency_ms=latency_ms,
        )

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        json_mode: bool = False,
        num_predict: int = 900,
        num_ctx: int = 4096,
        retries: int | None = None,
    ) -> str:
        if not self.api_key:
            raise OllamaAuthError("GROQ_API_KEY is missing. Add it to Streamlit Secrets.")

        active_model = self._ensure_model()
        payload: dict[str, Any] = {
            "model": active_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": float(temperature),
            "max_tokens": int(num_predict),
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        allowed = self.max_retries if retries is None else max(0, int(retries))
        last_err: Exception | None = None
        for attempt in range(allowed + 1):
            try:
                resp = self.session.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
                if resp.status_code in (401, 403):
                    raise OllamaAuthError("Groq API key was rejected (HTTP 401/403). Check GROQ_API_KEY.")
                if resp.status_code == 404:
                    self._resolved_model = None
                    raise OllamaModelNotFoundError(f"Groq model '{active_model}' not found.")
                if resp.status_code == 429:
                    raise OllamaRateLimitError("Groq free-tier rate limit hit (HTTP 429).")
                if resp.status_code >= 500:
                    raise OllamaResponseError(f"Groq API server error HTTP {resp.status_code}.")
                if resp.status_code >= 400:
                    raise OllamaResponseError(f"Groq API rejected request (HTTP {resp.status_code}).")
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise OllamaResponseError("Groq returned an empty response.")
                return content.strip()
            except (OllamaAuthError, OllamaRateLimitError, OllamaModelNotFoundError):
                raise
            except OllamaResponseError as exc:
                if "HTTP 4" in str(exc):
                    raise
                last_err = exc
            except requests.exceptions.Timeout as exc:
                last_err = OllamaTimeoutError(f"Groq request timed out after {self.timeout}s.")
                if attempt >= allowed:
                    raise last_err from exc
            except requests.exceptions.ConnectionError as exc:
                last_err = OllamaConnectionError("Cannot reach Groq API. Check network connectivity.")
                if attempt >= allowed:
                    raise last_err from exc
            except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
                last_err = OllamaResponseError(f"Groq request failed ({type(exc).__name__}).")
                if attempt >= allowed:
                    raise last_err from exc
            if attempt < allowed:
                time.sleep(0.5 * (attempt + 1))

        raise last_err or OllamaResponseError("Groq request failed.")

    def chat_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        num_predict: int = 900,
        num_ctx: int = 4096,
    ) -> tuple[dict[str, Any], str]:
        prompt_to_send = user_prompt
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                raw = self.chat(
                    system_prompt=system_prompt,
                    user_prompt=prompt_to_send,
                    temperature=temperature,
                    json_mode=True,
                    num_predict=num_predict,
                    retries=0,
                )
                return extract_json_object(raw), raw
            except (OllamaAuthError, OllamaRateLimitError, OllamaModelNotFoundError):
                raise
            except OllamaResponseError as exc:
                if "HTTP 4" in str(exc):
                    raise
                last_error = exc
            except (OllamaConnectionError, OllamaTimeoutError) as exc:
                last_error = exc
            except ValueError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    prompt_to_send = (
                        user_prompt
                        + "\n\nIMPORTANT: Reply with ONLY one valid JSON object matching the schema."
                    )
            if attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))

        if isinstance(last_error, Exception):
            raise last_error
        raise OllamaResponseError("Groq returned invalid JSON.")


class GeminiLLMService:
    """Free-tier Google AI Studio Gemini client using x-goog-api-key header auth."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.8-flash",
        timeout: int = 45,
        max_retries: int = 1,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = GEMINI_BASE_URL
        self.model = model
        self.timeout = int(timeout)
        self.max_retries = max(0, int(max_retries))
        self.session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        # Key sent in HTTP header (never in URL query string to prevent proxy/log leaks)
        return {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }

    def check_status(self, timeout: float = 5.0) -> OllamaStatus:
        if not self.api_key:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url="Google Gemini",
                model=self.model,
                error_message="GEMINI_API_KEY is not configured.",
            )
        start = time.perf_counter()
        try:
            resp = self.session.get(
                f"{self.base_url}/models/{self.model}",
                headers=self._headers(),
                timeout=timeout,
            )
            if resp.status_code in (400, 401, 403):
                return OllamaStatus(
                    connected=False,
                    model_available=False,
                    base_url="Google Gemini",
                    model=self.model,
                    error_message="Gemini API key was rejected. Check GEMINI_API_KEY.",
                )
            if resp.status_code == 404:
                return OllamaStatus(
                    connected=True,
                    model_available=False,
                    base_url="Google Gemini",
                    model=self.model,
                    error_message=f"Gemini model '{self.model}' not found. Set GEMINI_MODEL in secrets.",
                )
            if resp.status_code == 429:
                return OllamaStatus(
                    connected=True,
                    model_available=False,
                    base_url="Google Gemini",
                    model=self.model,
                    error_message="Gemini free-tier rate limit hit (HTTP 429).",
                )
            resp.raise_for_status()
        except requests.RequestException as exc:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url="Google Gemini",
                model=self.model,
                error_message=f"Could not reach Gemini API ({type(exc).__name__}).",
            )
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return OllamaStatus(
            connected=True,
            model_available=True,
            base_url="Google Gemini",
            model=self.model,
            latency_ms=latency_ms,
        )

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        json_mode: bool = False,
        num_predict: int = 900,
        num_ctx: int = 4096,
        retries: int | None = None,
    ) -> str:
        if not self.api_key:
            raise OllamaAuthError("GEMINI_API_KEY is missing. Add it to Streamlit Secrets.")

        gen_cfg: dict[str, Any] = {
            "temperature": float(temperature),
            "maxOutputTokens": int(num_predict),
        }
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }
        url = f"{self.base_url}/models/{self.model}:generateContent"
        allowed = self.max_retries if retries is None else max(0, int(retries))
        last_err: Exception | None = None

        for attempt in range(allowed + 1):
            try:
                resp = self.session.post(
                    url,
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
                if resp.status_code in (401, 403):
                    raise OllamaAuthError("Gemini API key was rejected (HTTP 401/403). Check GEMINI_API_KEY.")
                if resp.status_code == 404:
                    raise OllamaModelNotFoundError(f"Gemini model '{self.model}' not found.")
                if resp.status_code == 429:
                    raise OllamaRateLimitError("Gemini free-tier rate limit hit (HTTP 429).")
                if resp.status_code >= 500:
                    raise OllamaResponseError(f"Gemini API server error HTTP {resp.status_code}.")
                if resp.status_code >= 400:
                    raise OllamaResponseError(f"Gemini API rejected request (HTTP {resp.status_code}).")
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                if not isinstance(text, str) or not text.strip():
                    raise OllamaResponseError("Gemini returned an empty response.")
                return text.strip()
            except (OllamaAuthError, OllamaRateLimitError, OllamaModelNotFoundError):
                raise
            except OllamaResponseError as exc:
                if "HTTP 4" in str(exc):
                    raise
                last_err = exc
            except requests.exceptions.Timeout as exc:
                last_err = OllamaTimeoutError(f"Gemini request timed out after {self.timeout}s.")
                if attempt >= allowed:
                    raise last_err from exc
            except requests.exceptions.ConnectionError as exc:
                last_err = OllamaConnectionError("Cannot reach Gemini API. Check network connectivity.")
                if attempt >= allowed:
                    raise last_err from exc
            except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
                last_err = OllamaResponseError(f"Gemini request failed ({type(exc).__name__}).")
                if attempt >= allowed:
                    raise last_err from exc
            if attempt < allowed:
                time.sleep(0.5 * (attempt + 1))

        raise last_err or OllamaResponseError("Gemini request failed.")

    def chat_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        num_predict: int = 900,
        num_ctx: int = 4096,
    ) -> tuple[dict[str, Any], str]:
        prompt_to_send = user_prompt
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                raw = self.chat(
                    system_prompt=system_prompt,
                    user_prompt=prompt_to_send,
                    temperature=temperature,
                    json_mode=True,
                    num_predict=num_predict,
                    retries=0,
                )
                return extract_json_object(raw), raw
            except (OllamaAuthError, OllamaRateLimitError, OllamaModelNotFoundError):
                raise
            except OllamaResponseError as exc:
                if "HTTP 4" in str(exc):
                    raise
                last_error = exc
            except (OllamaConnectionError, OllamaTimeoutError) as exc:
                last_error = exc
            except ValueError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    prompt_to_send = (
                        user_prompt
                        + "\n\nIMPORTANT: Reply with ONLY one valid JSON object matching the schema."
                    )
            if attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))

        if isinstance(last_error, Exception):
            raise last_error
        raise OllamaResponseError("Gemini returned invalid JSON.")


def _is_fallback_eligible(exc: Exception) -> bool:
    """Return True only for transient errors (429, 5xx, timeout, network) — never auth errors."""
    if isinstance(exc, OllamaAuthError):
        return False
    if isinstance(exc, (OllamaRateLimitError, OllamaTimeoutError, OllamaConnectionError)):
        return True
    if isinstance(exc, OllamaResponseError):
        msg = str(exc)
        return "HTTP 5" in msg or "server error" in msg.lower()
    return False


class FallbackLLMService:
    """Bounded primary -> secondary cloud LLM wrapper (e.g., Groq -> Gemini).

    Never falls back on authentication errors (HTTP 401/403).
    """

    def __init__(self, primary: GroqLLMService, fallback: GeminiLLMService) -> None:
        self.primary = primary
        self.fallback = fallback
        self.base_url = "Groq Cloud"
        self.model = primary.model or "auto-detect"
        self.last_provider_used = "Groq Cloud"

    def check_status(self, timeout: float = 5.0) -> OllamaStatus:
        p_status = self.primary.check_status(timeout=timeout)
        if p_status.is_ready:
            self.base_url = p_status.base_url
            self.model = p_status.model
            self.last_provider_used = p_status.base_url
            return p_status

        # Never silently mask an invalid primary API key
        err_lower = p_status.error_message.lower()
        if "rejected" in err_lower or "401" in err_lower or "403" in err_lower:
            return p_status

        f_status = self.fallback.check_status(timeout=timeout)
        if f_status.is_ready:
            self.base_url = f_status.base_url
            self.model = f_status.model
            self.last_provider_used = f_status.base_url
            return f_status
        return p_status

    def chat(self, **kwargs: Any) -> str:
        try:
            res = self.primary.chat(**kwargs)
            self.last_provider_used = "Groq Cloud"
            return res
        except Exception as exc:
            if not _is_fallback_eligible(exc):
                raise
            res = self.fallback.chat(**kwargs)
            self.last_provider_used = "Google Gemini"
            return res

    def chat_json(self, **kwargs: Any) -> tuple[dict[str, Any], str]:
        try:
            res = self.primary.chat_json(**kwargs)
            self.last_provider_used = "Groq Cloud"
            return res
        except Exception as exc:
            if not _is_fallback_eligible(exc):
                raise
            res = self.fallback.chat_json(**kwargs)
            self.last_provider_used = "Google Gemini"
            return res
