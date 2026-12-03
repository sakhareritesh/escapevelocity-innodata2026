"""Multi-provider LLM client — unified interface for Claude, Gemini, Groq, DeepSeek, OpenRouter."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    _cost_per_m_input: float = 0.0
    _cost_per_m_output: float = 0.0

    @property
    def total_input(self) -> int:
        return self.input_tokens + self.cache_read_tokens + self.cache_creation_tokens

    @property
    def estimated_cost(self) -> float:
        return (
            self.input_tokens * self._cost_per_m_input / 1_000_000
            + self.output_tokens * self._cost_per_m_output / 1_000_000
        )


class BaseLLMClient:
    """Interface that all provider clients implement."""

    provider: str = "base"

    def __init__(self):
        self.usage = TokenUsage()
        self.max_retries = 3

    def complete_structured(
        self,
        system: str,
        user_message: str,
        output_schema: dict,
        tool_name: str = "structured_output",
        *,
        cache_system: bool = True,
        max_tokens: int = 4096,
    ) -> dict:
        raise NotImplementedError

    def _retry_with_backoff(self, fn, retryable_check):
        last_error = None
        for attempt in range(self.max_retries):
            try:
                return fn()
            except Exception as exc:
                last_error = exc
                if retryable_check(exc) and attempt < self.max_retries - 1:
                    wait = 2 ** (attempt + 1)
                    logger.warning("%s: retrying in %ds — %s", self.provider, wait, exc)
                    time.sleep(wait)
                elif not retryable_check(exc):
                    raise
        raise last_error


class GeminiClient(BaseLLMClient):
    """Google Gemini API client via google-generativeai SDK."""

    provider = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash"):
        super().__init__()
        try:
            from google import genai
        except ImportError:
            raise ImportError(
                "google-genai package required for Gemini. "
                "Install with: pip install google-genai"
            )
        self.genai = genai
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.usage._cost_per_m_input = 0.0
        self.usage._cost_per_m_output = 0.0

    def complete_structured(
        self,
        system: str,
        user_message: str,
        output_schema: dict,
        tool_name: str = "structured_output",
        *,
        cache_system: bool = True,
        max_tokens: int = 4096,
    ) -> dict:
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            response_schema=self._convert_schema(output_schema),
            temperature=0.3,
        )

        def _call():
            response = self.client.models.generate_content(
                model=self.model,
                contents=user_message,
                config=config,
            )
            self._track_usage(response)
            text = response.text
            if not text:
                raise ValueError(f"Empty response from Gemini: {response}")
            return json.loads(text)

        def _retryable(exc):
            exc_str = str(type(exc).__name__).lower()
            return "rate" in exc_str or "resource" in exc_str or "503" in str(exc)

        return self._retry_with_backoff(_call, _retryable)

    def _track_usage(self, response) -> None:
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            meta = response.usage_metadata
            self.usage.input_tokens += getattr(meta, "prompt_token_count", 0) or 0
            self.usage.output_tokens += getattr(meta, "candidates_token_count", 0) or 0

    @staticmethod
    def _convert_schema(schema: dict) -> dict:
        cleaned = _strip_unsupported_keys(schema)
        return cleaned


class GroqClient(BaseLLMClient):
    """Groq API client (OpenAI-compatible)."""

    provider = "groq"

    def __init__(self, api_key: str, model: str = "qwen/qwen3.8-27b"):
        super().__init__()
        try:
            from groq import Groq
        except ImportError:
            raise ImportError(
                "groq package required for Groq. "
                "Install with: pip install groq"
            )
        self.client = Groq(api_key=api_key)
        self.model = model
        self.usage._cost_per_m_input = 0.0
        self.usage._cost_per_m_output = 0.0

    def complete_structured(
        self,
        system: str,
        user_message: str,
        output_schema: dict,
        tool_name: str = "structured_output",
        *,
        cache_system: bool = True,
        max_tokens: int = 4096,
    ) -> dict:
        sys_msg = system
        if "json" not in sys_msg.lower():
            sys_msg += "\n\nRespond with valid JSON only."

        def _call():
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_message},
                ],
                max_tokens=max_tokens,
                temperature=0.3,
                response_format={"type": "json_object"},
            )
            choice = response.choices[0]
            if hasattr(response, "usage") and response.usage:
                self.usage.input_tokens += response.usage.prompt_tokens or 0
                self.usage.output_tokens += response.usage.completion_tokens or 0
            text = choice.message.content
            if not text:
                raise ValueError(f"Empty response from Groq: {response}")
            result = json.loads(text)
            return _coerce_to_schema(result, output_schema)

        def _retryable(exc):
            return "rate" in str(type(exc).__name__).lower() or "503" in str(exc)

        return self._retry_with_backoff(_call, _retryable)


class OpenAICompatibleClient(BaseLLMClient):
    """Client for any OpenAI-compatible API (DeepSeek, OpenRouter, etc.)."""

    provider = "openai-compatible"

    _PROVIDER_DEFAULTS = {
        "deepseek": {
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-chat",
            "cost_input": 0.14,
            "cost_output": 0.28,
        },
        "openrouter": {
            "base_url": "https://openrouter.ai/api/v1",
            "model": "auto",
            "cost_input": 0.0,
            "cost_output": 0.0,
        },
    }

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        base_url: str | None = None,
        provider_name: str = "deepseek",
    ):
        super().__init__()
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError(
                "openai package required for DeepSeek/OpenRouter. "
                "Install with: pip install openai"
            )
        defaults = self._PROVIDER_DEFAULTS.get(provider_name, {})
        self.provider = provider_name
        resolved_url = base_url or defaults.get("base_url", "https://api.deepseek.com")
        resolved_model = model or defaults.get("model", "deepseek-chat")
        self.client = OpenAI(api_key=api_key, base_url=resolved_url)
        self.model = resolved_model
        self.usage._cost_per_m_input = defaults.get("cost_input", 0.0)
        self.usage._cost_per_m_output = defaults.get("cost_output", 0.0)

    def complete_structured(
        self,
        system: str,
        user_message: str,
        output_schema: dict,
        tool_name: str = "structured_output",
        *,
        cache_system: bool = True,
        max_tokens: int = 4096,
    ) -> dict:
        sys_msg = system
        if "json" not in sys_msg.lower():
            sys_msg += "\n\nRespond with valid JSON only."

        def _call():
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_message},
                ],
                max_tokens=max_tokens,
                temperature=0.3,
                response_format={"type": "json_object"},
            )
            choice = response.choices[0]
            if hasattr(response, "usage") and response.usage:
                self.usage.input_tokens += response.usage.prompt_tokens or 0
                self.usage.output_tokens += response.usage.completion_tokens or 0
            text = choice.message.content
            if not text:
                raise ValueError(f"Empty response from {self.provider}: {response}")
            result = json.loads(text)
            return _coerce_to_schema(result, output_schema)

        def _retryable(exc):
            return "rate" in str(type(exc).__name__).lower() or "503" in str(exc)

        return self._retry_with_backoff(_call, _retryable)


# ── Helpers ────────────────────────────────────────────────────


def _strip_unsupported_keys(schema: dict) -> dict:
    """Remove keys Gemini's response_schema doesn't support (e.g. minItems)."""
    skip = {"minItems", "maxItems", "additionalProperties"}
    out = {}
    for k, v in schema.items():
        if k in skip:
            continue
        if isinstance(v, dict):
            out[k] = _strip_unsupported_keys(v)
        elif isinstance(v, list):
            out[k] = [_strip_unsupported_keys(i) if isinstance(i, dict) else i for i in v]
        else:
            out[k] = v
    return out


def _coerce_to_schema(result, schema: dict) -> dict:
    """Best-effort coercion for JSON-mode responses that may nest output under a key."""
    if isinstance(result, list):
        props = schema.get("properties", {})
        for key, prop in props.items():
            if prop.get("type") == "array":
                return {key: result}
        return {"items": result}
    if not isinstance(result, dict):
        return result
    required = set(schema.get("required", []))
    if required and not required.intersection(result.keys()):
        for v in result.values():
            if isinstance(v, dict) and required.intersection(v.keys()):
                return v
            if isinstance(v, list) and len(result) == 1:
                for key, prop in schema.get("properties", {}).items():
                    if prop.get("type") == "array":
                        return {key: v}
    return result


# ── Factory ────────────────────────────────────────────────────

PROVIDER_REGISTRY = {
    "claude": "claude",
    "anthropic": "claude",
    "gemini": "gemini",
    "google": "gemini",
    "groq": "groq",
    "deepseek": "deepseek",
    "openrouter": "openrouter",
}


def create_client(
    provider: str,
    api_key: str,
    model: str | None = None,
) -> BaseLLMClient:
    """Create an LLM client for the given provider.

    Supported providers: claude, gemini, groq, deepseek, openrouter.
    """
    resolved = PROVIDER_REGISTRY.get(provider.lower(), provider.lower())

    if resolved == "claude":
        from .claude_client import ClaudeClient
        return ClaudeClient(api_key=api_key, model=model or "claude-sonnet-5-5")

    elif resolved == "gemini":
        return GeminiClient(api_key=api_key, model=model or "gemini-2.5-flash")

    elif resolved == "groq":
        return GroqClient(api_key=api_key, model=model or "qwen/qwen3.8-27b")

    elif resolved == "deepseek":
        return OpenAICompatibleClient(
            api_key=api_key, model=model or "deepseek-chat", provider_name="deepseek",
        )

    elif resolved == "openrouter":
        return OpenAICompatibleClient(
            api_key=api_key, model=model or "auto", provider_name="openrouter",
        )

    else:
        raise ValueError(
            f"Unknown provider '{provider}'. "
            f"Supported: {', '.join(sorted(set(PROVIDER_REGISTRY.values())))}"
        )
