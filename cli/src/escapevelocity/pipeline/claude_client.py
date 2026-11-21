"""Claude API client with prompt caching, structured outputs, and retries."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

import anthropic

logger = logging.getLogger(__name__)

_MODEL_PRICING = {
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
    "claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0},
}
_DEFAULT_PRICING = {"input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.50}


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    _pricing: dict = None  # type: ignore[assignment]

    @property
    def total_input(self) -> int:
        return self.input_tokens + self.cache_read_tokens + self.cache_creation_tokens

    @property
    def estimated_cost(self) -> float:
        p = self._pricing or _DEFAULT_PRICING
        return (
            self.input_tokens * p["input"] / 1_000_000
            + self.output_tokens * p["output"] / 1_000_000
            + self.cache_read_tokens * p["cache_read"] / 1_000_000
            + self.cache_creation_tokens * p["cache_write"] / 1_000_000
        )


class ClaudeClient:
    """Thin wrapper around the Anthropic SDK with caching, retries, and
    structured-output helpers."""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-20250514",
        max_retries: int = 3,
    ):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.max_retries = max_retries
        pricing = _MODEL_PRICING.get(model, _DEFAULT_PRICING)
        self.usage = TokenUsage(_pricing=pricing)

    def complete(
        self,
        system: str,
        user_message: str,
        *,
        cache_system: bool = True,
        max_tokens: int = 4096,
        tools: list[dict] | None = None,
        **extra,
    ) -> dict:
        """Send a message and return the parsed response."""

        if cache_system:
            system_content = [
                {
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        else:
            system_content = system

        kwargs: dict = {
            "model": self.model,
            "system": system_content,
            "messages": [{"role": "user", "content": user_message}],
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                response = self.client.messages.create(**kwargs)
                self._track_usage(response.usage)
                return self._parse_response(response)

            except anthropic.RateLimitError as exc:
                last_error = exc
                if attempt < self.max_retries - 1:
                    wait = 2 ** (attempt + 1)
                    logger.warning("Rate-limited — retrying in %ds", wait)
                    time.sleep(wait)

            except anthropic.APIStatusError as exc:
                last_error = exc
                if exc.status_code >= 500 and attempt < self.max_retries - 1:
                    wait = 2 ** (attempt + 1)
                    logger.warning("Server error %d — retrying in %ds", exc.status_code, wait)
                    time.sleep(wait)
                else:
                    raise

        raise last_error  # type: ignore[misc]

    def complete_structured(
        self,
        system: str,
        user_message: str,
        output_schema: dict,
        tool_name: str = "structured_output",
        **kwargs,
    ) -> dict:
        """Get structured JSON output via tool use."""

        tools = [
            {
                "name": tool_name,
                "description": f"Return the structured result for: {tool_name}",
                "input_schema": output_schema,
            }
        ]
        response = self.complete(system, user_message, tools=tools, **kwargs)

        for block in response["content"]:
            if block["type"] == "tool_use" and block["name"] == tool_name:
                return block["input"]

        for block in response["content"]:
            if block["type"] == "text":
                try:
                    return json.loads(block["text"])
                except json.JSONDecodeError:
                    pass

        raise ValueError(f"No structured output from Claude — got: {response}")

    def get_text(self, system: str, user_message: str, **kwargs) -> str:
        """Get a plain-text response."""
        response = self.complete(system, user_message, **kwargs)
        parts = [b["text"] for b in response["content"] if b["type"] == "text"]
        return "\n".join(parts)

    def _track_usage(self, usage) -> None:
        self.usage.input_tokens += usage.input_tokens
        self.usage.output_tokens += usage.output_tokens
        if hasattr(usage, "cache_read_input_tokens"):
            self.usage.cache_read_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0
        if hasattr(usage, "cache_creation_input_tokens"):
            self.usage.cache_creation_tokens += getattr(usage, "cache_creation_input_tokens", 0) or 0

    @staticmethod
    def _parse_response(response) -> dict:
        result: dict = {"stop_reason": response.stop_reason, "content": []}
        for block in response.content:
            if block.type == "text":
                result["content"].append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                result["content"].append(
                    {
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    }
                )
        return result
