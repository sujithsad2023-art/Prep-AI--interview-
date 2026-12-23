"""Local Ollama HTTP API client with bounded retries, detailed 4xx errors, and JSON parsing."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import requests

from config import get_settings
from utils.helpers import extract_json_object


class OllamaError(Exception):
    """Base error for local Ollama interactions."""


class OllamaConnectionError(OllamaError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaModelNotFoundError(OllamaError):
    """Raised when the requested model is not installed locally in Ollama."""


class OllamaTimeoutError(OllamaError):
    """Raised when a local Ollama request times out."""


class OllamaResponseError(OllamaError):
    """Raised when Ollama or a cloud LLM returns an error status or invalid payload."""


class OllamaAuthError(OllamaError):
    """Raised on authentication/authorization failures (HTTP 401/403). Never retried or fallen back."""


class OllamaRateLimitError(OllamaError):
    """Raised when a cloud provider rate limit is exceeded (HTTP 429). Eligible for fallback."""


@dataclass
class OllamaStatus:
    """Result of checking local Ollama server connectivity and model readiness."""

    connected: bool
    model_available: bool
    base_url: str
    model: str
    available_models: list[str] = field(default_factory=list)
    error_message: str = ""
    latency_ms: float | None = None
    checked_at: float = field(default_factory=time.time)

    @property
    def is_ready(self) -> bool:
        return self.connected and self.model_available

    @property
    def instructions(self) -> str:
        if not self.connected:
            return (
                "Start the local Ollama server by running `ollama serve` in your terminal "
                f"(expected at {self.base_url}), or launch the Ollama desktop app."
            )
        if not self.model_available:
            return (
                f"Model `{self.model}` is not installed locally. "
                f"Pull it manually when ready using: `ollama pull {self.model}`"
            )
        return "Local Ollama server and model are ready."


class OllamaService:
    """Resilient wrapper over the local Ollama REST API with strictly bounded retry budget."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
        max_retries: int | None = None,
        session: requests.Session | None = None,
    ) -> None:
        cfg = get_settings()
        self.base_url = (base_url or cfg.ollama_base_url).rstrip("/")
        self.model = model or cfg.ollama_model
        self.timeout = int(timeout if timeout is not None else cfg.ollama_timeout)
        self.max_retries = max(0, int(max_retries if max_retries is not None else cfg.ollama_max_retries))
        self.session = session or requests.Session()

    def check_status(self, timeout: float = 3.0) -> OllamaStatus:
        """Verify server connectivity and whether the configured model is available."""
        start = time.perf_counter()
        url = f"{self.base_url}/api/tags"
        try:
            resp = self.session.get(url, timeout=timeout)
            resp.raise_for_status()
            payload = resp.json()
        except requests.exceptions.ConnectionError:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url=self.base_url,
                model=self.model,
                error_message=f"Could not connect to Ollama at {self.base_url}.",
            )
        except requests.exceptions.Timeout:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url=self.base_url,
                model=self.model,
                error_message="Connection to Ollama timed out.",
            )
        except (requests.RequestException, ValueError) as exc:
            return OllamaStatus(
                connected=False,
                model_available=False,
                base_url=self.base_url,
                model=self.model,
                error_message=f"Ollama status check failed ({type(exc).__name__}).",
            )

        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        raw_models = payload.get("models", []) if isinstance(payload, dict) else []
        available_models = [
            str(m.get("name") or m.get("model") or "")
            for m in raw_models
            if isinstance(m, dict) and (m.get("name") or m.get("model"))
        ]
        model_available = self._matches_model(self.model, available_models)
        error_msg = (
            "" if model_available else f"Model '{self.model}' was not found in your local Ollama library."
        )

        return OllamaStatus(
            connected=True,
            model_available=model_available,
            base_url=self.base_url,
            model=self.model,
            available_models=available_models,
            error_message=error_msg,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _matches_model(target: str, available: list[str]) -> bool:
        target_norm = target.strip().lower()
        for name in available:
            name_norm = name.strip().lower()
            if name_norm == target_norm:
                return True
            if ":" not in target_norm and name_norm.split(":", 1)[0] == target_norm:
                return True
        return False

    @staticmethod
    def _extract_error_detail(resp: requests.Response) -> str:
        try:
            data = resp.json()
            if isinstance(data, dict) and data.get("error"):
                return str(data["error"])[:240]
        except ValueError:
            pass
        return (resp.text or "").strip()[:180]

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        json_mode: bool = False,
        num_predict: int = 768,
        num_ctx: int = 4096,
        retries: int | None = None,
    ) -> str:
        """Send a chat completion request to local Ollama with explicit retry budget."""
        url = f"{self.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": float(temperature),
                "num_predict": int(num_predict),
                "num_ctx": int(num_ctx),
            },
        }
        if json_mode:
            payload["format"] = "json"

        allowed_retries = self.max_retries if retries is None else max(0, int(retries))
        last_error: Exception | None = None

        for attempt in range(allowed_retries + 1):
            try:
                resp = self.session.post(url, json=payload, timeout=self.timeout)
                if resp.status_code == 404:
                    raise OllamaModelNotFoundError(
                        f"Model '{self.model}' is not available locally. "
                        f"Run `ollama pull {self.model}` to download it."
                    )
                if 400 <= resp.status_code < 500:
                    detail = self._extract_error_detail(resp)
                    raise OllamaResponseError(
                        f"Ollama rejected request (HTTP {resp.status_code}): {detail or 'Bad request.'}"
                    )
                if resp.status_code >= 500:
                    detail = self._extract_error_detail(resp)
                    raise OllamaResponseError(
                        f"Ollama returned server error HTTP {resp.status_code}: {detail or 'Internal error.'}"
                    )

                data = resp.json()
                message = data.get("message", {}) if isinstance(data, dict) else {}
                content = message.get("content", "") if isinstance(message, dict) else ""
                if not isinstance(content, str) or not content.strip():
                    raise OllamaResponseError("Ollama returned an empty response.")
                return content.strip()
            except (OllamaModelNotFoundError, OllamaResponseError) as exc:
                # Never retry 4xx client errors or missing model
                if isinstance(exc, OllamaModelNotFoundError) or "HTTP 4" in str(exc):
                    raise
                last_error = exc
                if attempt >= allowed_retries:
                    raise
            except requests.exceptions.ConnectionError as exc:
                last_error = OllamaConnectionError(
                    f"Cannot reach Ollama at {self.base_url}. Ensure `ollama serve` is running."
                )
                if attempt >= allowed_retries:
                    raise last_error from exc
            except requests.exceptions.Timeout as exc:
                last_error = OllamaTimeoutError(
                    f"Ollama request timed out after {self.timeout}s. Please try again."
                )
                if attempt >= allowed_retries:
                    raise last_error from exc
            except (requests.RequestException, ValueError) as exc:
                last_error = OllamaResponseError(
                    f"Failed to receive a valid response from Ollama ({type(exc).__name__})."
                )
                if attempt >= allowed_retries:
                    raise last_error from exc

            time.sleep(0.4 * (attempt + 1))

        raise last_error or OllamaResponseError("Ollama request failed unexpectedly.")

    def chat_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        num_predict: int = 900,
        num_ctx: int = 4096,
    ) -> tuple[dict[str, Any], str]:
        """Request a structured JSON object with a single bounded total retry budget.

        Prevents retry amplification: internal chat() runs with retries=0 so total
        HTTP calls never exceed (self.max_retries + 1).
        """
        prompt_to_send = user_prompt
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                raw_content = self.chat(
                    system_prompt=system_prompt,
                    user_prompt=prompt_to_send,
                    temperature=temperature,
                    json_mode=True,
                    num_predict=num_predict,
                    num_ctx=num_ctx,
                    retries=0,  # Strictly bounded total budget across network + JSON retries
                )
                parsed = extract_json_object(raw_content)
                return parsed, raw_content
            except (OllamaModelNotFoundError,) as exc:
                raise exc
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
                        + "\n\nIMPORTANT: Your previous reply was not valid JSON. "
                        "Reply with ONLY a single valid JSON object matching the schema."
                    )

            if attempt < self.max_retries:
                time.sleep(0.4 * (attempt + 1))

        if isinstance(last_error, OllamaError):
            raise last_error
        raise OllamaResponseError(
            f"Model returned invalid JSON after {self.max_retries + 1} attempt(s): {last_error}"
        )
