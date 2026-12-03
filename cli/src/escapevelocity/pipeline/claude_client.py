"""Claude API client with prompt caching, structured outputs, and retries."""

from __future__ import annotations

import json
import logging
import threading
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
        self._lock = threading.Lock()   # agents run concurrently
        self.calls = 0
        self.force_tool_choice = True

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
        if extra.get("tool_choice"):
            kwargs["tool_choice"] = extra["tool_choice"]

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

            except anthropic.APIConnectionError as exc:
                last_error = exc
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** (attempt + 1))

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
        # Force the tool where the model allows it. Some models reject forced
        # tool_choice ("tool"/"any"); then use "auto" with an explicit instruction,
        # and remember that for this client.
        response = None
        if self.force_tool_choice:
            try:
                response = self.complete(
                    system, user_message, tools=tools,
                    tool_choice={"type": "tool", "name": tool_name}, **kwargs,
                )
            except anthropic.BadRequestError as exc:
                if "tool_choice" not in str(exc):
                    raise
                self.force_tool_choice = False
                logger.info("%s does not accept forced tool_choice; using auto", self.model)
        if response is None:
            response = self.complete(
                system,
                user_message + f"\n\nReturn your answer by calling the `{tool_name}` tool.",
                tools=tools, tool_choice={"type": "auto"}, **kwargs,
            )
        if response.get("stop_reason") == "max_tokens":
            raise ValueError(f"{tool_name}: output hit max_tokens and was truncated")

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
        with self._lock:
            self.calls += 1
            self.usage.input_tokens += usage.input_tokens
            self.usage.output_tokens += usage.output_tokens
            self.usage.cache_read_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0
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
