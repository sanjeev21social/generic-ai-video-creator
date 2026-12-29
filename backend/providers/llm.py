"""LLM providers: OllamaProvider (local CPU-friendly), MockLLMProvider, and future paid stubs."""

import json
import re
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.config import get_settings
from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.interfaces import CostEstimate, LLMProvider, LLMResponse, ProviderHealth


class LLMProviderError(RuntimeError):
    """Raised when a local LLM provider cannot complete a request."""


def _extract_json_object(text: str) -> dict[str, Any]:
    """Extract and parse a JSON object even if wrapped in markdown fences or containing raw newlines."""
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fenced:
        cleaned = fenced.group(1).strip()
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        # Strict=False tolerates raw control chars/newlines emitted by small local models (e.g., Hindi text)
        parsed = json.loads(cleaned, strict=False)
    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON response must be an object.")
    return parsed


class OllamaProvider(LLMProvider):
    """Local Ollama runtime client tuned for 8 GB RAM CPU inference (never auto-pulls models)."""

    provider_name = "ollama"
    execution_mode = "local"
    requires_api_key = False

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        context_length: int | None = None,
        timeout_seconds: int | None = None,
        max_retries: int | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.effective_ai_base_url).rstrip("/")
        self.model = model or settings.effective_ai_model
        self.context_length = context_length or settings.ai_context_length
        self.timeout_seconds = timeout_seconds or settings.effective_ai_timeout
        self.max_retries = settings.ai_max_retries if max_retries is None else max_retries

    def list_installed_models(self) -> list[str]:
        with httpx.Client(timeout=min(10, self.timeout_seconds)) as client:
            resp = client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            return [m.get("name", "") for m in data.get("models", []) if m.get("name")]

    def _model_matches(self, installed: list[str]) -> bool:
        target = self.model.lower()
        target_base = target.split(":")[0]
        for name in installed:
            n = name.lower()
            if n == target or (":" not in target and n.split(":")[0] == target_base):
                return True
        return False

    def health_check(self) -> ProviderHealth:
        try:
            models = self.list_installed_models()
        except Exception as exc:
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=False,
                model_available=False,
                message=(
                    f"Ollama unreachable at {self.base_url} ({exc}). "
                    "Start Ollama locally or switch AI_PROVIDER=mock for development."
                ),
                details={"base_url": self.base_url, "configured_model": self.model},
            )

        has_model = self._model_matches(models)
        if not has_model:
            return ProviderHealth(
                provider_name=self.provider_name,
                capability=self.capability,
                execution_mode=self.execution_mode,
                available=True,
                model_available=False,
                message=(
                    f"Ollama is running, but model '{self.model}' is not installed. "
                    f"Run manually: ollama pull {self.model}"
                ),
                details={"base_url": self.base_url, "installed_models": models},
            )

        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message=f"Ollama ready with model '{self.model}'.",
            details={"base_url": self.base_url, "installed_models": models},
        )

    def _post_chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        @retry(
            stop=stop_after_attempt(max(1, self.max_retries + 1)),
            wait=wait_exponential(multiplier=1, min=1, max=6),
            retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
            reraise=True,
        )
        def _execute() -> dict[str, Any]:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                return resp.json()

        return _execute()

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx": self.context_length,
                "num_predict": max_tokens,
                "temperature": temperature,
            },
        }
        try:
            data = self._post_chat(payload)
        except Exception as exc:
            raise LLMProviderError(
                f"Ollama generation failed for model '{self.model}': {exc}. "
                "Verify Ollama is running and the model is pulled locally. "
                "No automatic fallback to paid providers occurred."
            ) from exc

        text = str(data.get("message", {}).get("content", "")).strip()
        if not text:
            raise LLMProviderError("Ollama returned an empty response.")

        return LLMResponse(
            text=text,
            provider_name=self.provider_name,
            model_name=self.model,
            execution_mode=self.execution_mode,
            is_mock=False,
            prompt_tokens=int(data.get("prompt_eval_count", 0) or 0),
            completion_tokens=int(data.get("eval_count", 0) or 0),
            raw={"done_reason": data.get("done_reason")},
        )

    def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> dict[str, Any]:
        """Request strict JSON from Ollama (uses `format: json` + 1 repair retry for 1.5B models)."""
        sys_msg = (
            (system_prompt + "\n" if system_prompt else "")
            + "Respond ONLY with a valid JSON object. Do not include markdown commentary."
        )
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": prompt},
        ]
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {
                "num_ctx": self.context_length,
                "num_predict": max_tokens,
                "temperature": temperature,
            },
        }
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                data = self._post_chat(payload)
                raw_text = str(data.get("message", {}).get("content", "")).strip()
                if not raw_text:
                    raise ValueError("Empty response from Ollama.")
                return _extract_json_object(raw_text)
            except Exception as exc:
                last_error = exc
                if attempt == 0:
                    payload["messages"] = [
                        {"role": "system", "content": "Return ONLY a single valid JSON object. No extra text."},
                        {"role": "user", "content": f"Fix and output valid JSON only for this task:\n{prompt}"},
                    ]
                    payload["options"]["temperature"] = 0.0
        raise LLMProviderError(
            f"Failed to parse valid JSON from Ollama model '{self.model}' after retry: {last_error}"
        )


class MockLLMProvider(LLMProvider):
    """Deterministic offline provider for development, tests, and environments without Ollama.

    Clearly marks every output with is_mock=True / execution_mode='mock' so mock content
    is never confused with real local AI inference.
    """

    provider_name = "mock"
    execution_mode = "mock"
    requires_api_key = False

    def __init__(self, model: str = "mock-deterministic-v1") -> None:
        self.model = model

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message="MockLLMProvider ready (deterministic development mode — not real AI inference).",
            details={"is_mock": True},
        )

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        # Generic deterministic response respecting requested language hint
        text = (
            f"[MOCK LLM RESPONSE — {self.model}] "
            f"Generated structured output for prompt: {prompt[:240]}"
        )
        return LLMResponse(
            text=text,
            provider_name=self.provider_name,
            model_name=self.model,
            execution_mode=self.execution_mode,
            is_mock=True,
            prompt_tokens=max(1, len(prompt.split())),
            completion_tokens=max(1, len(text.split())),
        )

    def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> dict[str, Any]:
        return {"mock": True, "summary": prompt[:200]}


class _DisabledPaidLLMProvider(LLMProvider):
    execution_mode = "paid"
    requires_api_key = True

    def __init__(self, provider_name: str, display_name: str, default_model: str = "") -> None:
        self.provider_name = provider_name
        self.display_name = display_name
        self.model = default_model

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=False,
            model_available=False,
            message=f"{self.display_name} is disabled by default in Zero-Cost Mode (future adapter stub).",
        )

    def estimate_cost(self, units: float = 1.0, model_name: str = "") -> CostEstimate:
        return CostEstimate(
            provider_name=self.provider_name,
            model_name=model_name or self.model,
            execution_mode="paid",
            estimated_usd=round(units * 0.002, 4),
            units=units,
            unit_label="1k_tokens",
            note="Placeholder estimate — configure actual pricing before enabling paid adapters.",
        )

    def generate(self, prompt: str, system_prompt: str = "", temperature: float = 0.4, max_tokens: int = 2048) -> LLMResponse:
        raise PaidProviderDisabledError(
            f"Paid LLM provider '{self.provider_name}' is not enabled in zero-cost MVP mode."
        )

    def generate_json(self, prompt: str, system_prompt: str = "", temperature: float = 0.2, max_tokens: int = 2048) -> dict[str, Any]:
        raise PaidProviderDisabledError(
            f"Paid LLM provider '{self.provider_name}' is not enabled in zero-cost MVP mode."
        )


def OpenAIProvider() -> LLMProvider:
    return _DisabledPaidLLMProvider("openai", "OpenAI API", "gpt-4o-mini")


def GeminiProvider() -> LLMProvider:
    return _DisabledPaidLLMProvider("gemini", "Google Gemini API", "gemini-2.0-flash")


def ClaudeProvider() -> LLMProvider:
    return _DisabledPaidLLMProvider("anthropic", "Anthropic Claude API", "claude-3-5-sonnet")
