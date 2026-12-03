"""Hard spending cap shared by every agent in a pipeline run."""

from __future__ import annotations

import threading


class BudgetExceeded(RuntimeError):
    """Raised instead of making an LLM call the budget cannot cover."""


class CostGuard:
    """Tracks spend across all LLM clients and refuses calls past the cap.

    Before each call the pipeline reserves the worst-case cost of that call.
    If the call could not fit even after every in-flight call finishes, it is
    refused (BudgetExceeded). If it only conflicts with in-flight calls, it
    waits for them. Concurrent agents therefore never overshoot the cap.
    """

    def __init__(self, limit_usd: float, clients: list):
        self.limit = float(limit_usd or 0.0)
        self.clients = clients
        self._reserved = 0.0
        self._cond = threading.Condition()

    def spent(self) -> float:
        return sum(c.usage.estimated_cost for c in self.clients)

    def remaining(self) -> float:
        if self.limit <= 0:
            return float("inf")
        return self.limit - self.spent() - self._reserved

    def can_afford(self, amount: float) -> bool:
        return self.limit <= 0 or self.limit - self.spent() >= amount

    def reserve(self, amount: float, what: str) -> "_Reservation":
        with self._cond:
            while True:
                if self.limit <= 0:
                    break
                spent = self.spent()
                if spent + amount > self.limit:
                    raise BudgetExceeded(
                        f"{what}: skipped, it could cost up to ${amount:.3f} and only "
                        f"${self.limit - spent:.3f} of the ${self.limit:.2f} cap is left"
                    )
                if spent + self._reserved + amount <= self.limit:
                    break
                self._cond.wait(timeout=5)
            self._reserved += amount
        return _Reservation(self, amount)

    def _release(self, amount: float) -> None:
        with self._cond:
            self._reserved = max(0.0, self._reserved - amount)
            self._cond.notify_all()


class _Reservation:
    def __init__(self, guard: CostGuard, amount: float):
        self.guard = guard
        self.amount = amount

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.guard._release(self.amount)
        return False


def worst_case_cost(client, input_tokens: int, max_output_tokens: int) -> float:
    """Upper bound for one call, from the client's own price table."""
    usage = getattr(client, "usage", None)
    pricing = getattr(usage, "_pricing", None)
    if pricing:
        return (input_tokens * pricing["input"] + max_output_tokens * pricing["output"]) / 1_000_000
    cin = getattr(usage, "_cost_per_m_input", 0.0) or 0.0
    cout = getattr(usage, "_cost_per_m_output", 0.0) or 0.0
    return (input_tokens * cin + max_output_tokens * cout) / 1_000_000


def estimate_tokens(*texts: str) -> int:
    """Rough token count (about 3.5 characters per token for code-heavy text)."""
    return int(sum(len(t) for t in texts) / 3.5) + 50


def structured_call(
    client,
    *,
    system: str,
    user: str,
    schema: dict,
    tool_name: str,
    max_tokens: int,
    guard: CostGuard | None = None,
    label: str = "",
    cache_system: bool = True,
) -> dict:
    """One structured LLM call, paid for only if the budget can cover its worst case."""
    def call() -> dict:
        return client.complete_structured(
            system=system,
            user_message=user,
            output_schema=schema,
            tool_name=tool_name,
            cache_system=cache_system,
            max_tokens=max_tokens,
        )

    if guard is None:
        return call()
    schema_tokens = estimate_tokens(str(schema))
    cost = worst_case_cost(client, estimate_tokens(system, user) + schema_tokens, max_tokens)
    with guard.reserve(cost, label or tool_name):
        return call()
