"""Token and USD metering with a hard spend cap, around any LLMProvider.

The cap is checked before every model call: if the spend so far plus a reserve for one more
call would exceed it, the call is not made and BudgetExceeded aborts the run.
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from platform_backend.agents.provider import LLMProvider, ModelReply, ModelUsage


@dataclass(frozen=True)
class Price:
    """USD per million tokens; cache write is the 5-minute TTL price."""

    input: float
    output: float
    cache_read: float
    cache_write: float


# Anthropic first-party prices (USD / MTok) as of 2026-11; cache writes are 1.25x input.
PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(4.0, 20.0, 0.20, 5.0),
    "claude-opus-5": Price(5.0, 25.0, 0.50, 6.25),
    "claude-sonnet-5-5": Price(2.0, 10.0, 0.10, 2.5),
    "claude-sonnet-5": Price(2.0, 10.0, 0.20, 2.5),
    # Haiku 5.5 cache prices are not in our reference table; 0.1x / 1.25x input assumed.
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01, 0.125),
    "claude-fable-5-2": Price(8.0, 40.0, 0.20, 10.0),
    "scripted": Price(0.0, 0.0, 0.0, 0.0),
}


def price_for(model: str) -> Price:
    if model not in PRICES:
        raise ValueError(f"No price for model {model}; add it to PRICES before a paid run")
    return PRICES[model]


def usage_cost(usage: ModelUsage, price: Price) -> float:
    return (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cached_tokens * price.cache_read
        + usage.cache_write_tokens * price.cache_write
    ) / 1_000_000


class BudgetExceeded(Exception):
    """Raised before a model call that could take the spend over the cap."""


@dataclass
class Spend:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    requests: int = 0
    usd: float = 0.0

    def add(self, usage: ModelUsage, usd: float) -> None:
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.cache_read_tokens += usage.cached_tokens
        self.cache_write_tokens += usage.cache_write_tokens
        self.requests += max(1, usage.requests)
        self.usd += usd


class SpendLedger:
    """Thread-safe spend accounting; each worker thread attributes spend to its scope."""

    def __init__(self, cap_usd: float) -> None:
        if cap_usd <= 0:
            raise ValueError("The USD cap must be positive")
        self.cap_usd = cap_usd
        self.total = Spend()
        self.by_tag: dict[str, Spend] = {}
        self._scopes: dict[str, Spend] = {}
        self._lock = threading.Lock()
        self._local = threading.local()

    @contextmanager
    def scope(self, key: str) -> Iterator[Spend]:
        spend = Spend()
        with self._lock:
            self._scopes[key] = spend
        previous = getattr(self._local, "key", None)
        self._local.key = key
        try:
            yield spend
        finally:
            self._local.key = previous

    def check(self, reserve_usd: float) -> None:
        with self._lock:
            if self.total.usd + reserve_usd > self.cap_usd:
                raise BudgetExceeded(
                    f"Spend {self.total.usd:.4f} USD + reserve {reserve_usd:.4f} USD "
                    f"would exceed the cap of {self.cap_usd:.2f} USD"
                )

    def record(self, usage: ModelUsage, usd: float, tag: str = "model") -> None:
        with self._lock:
            self.total.add(usage, usd)
            self.by_tag.setdefault(tag, Spend()).add(usage, usd)
            key = getattr(self._local, "key", None)
            if key is not None and key in self._scopes:
                self._scopes[key].add(usage, usd)


class MeteredProvider:
    """Wraps an LLMProvider: checks the cap before each call, records usage after it."""

    def __init__(
        self,
        inner: LLMProvider,
        ledger: SpendLedger,
        price: Price,
        *,
        tag: str = "model",
        reserve_input_tokens: int = 30_000,
    ) -> None:
        self._inner = inner
        self._tag = tag
        self._ledger = ledger
        self._price = price
        info = inner.model_info()
        max_output = int(info.get("max_output_tokens", 4096))
        self._reserve = usage_cost(ModelUsage(reserve_input_tokens, max_output), price)

    def _metered(self, reply: ModelReply) -> ModelReply:
        usage = reply.metadata.usage
        self._ledger.record(usage, usage_cost(usage, self._price), self._tag)
        return reply

    def invoke_structured(
        self, *, system_prompt: str, payload: dict[str, Any], schema: dict[str, Any]
    ) -> ModelReply:
        self._ledger.check(self._reserve)
        return self._metered(
            self._inner.invoke_structured(
                system_prompt=system_prompt, payload=payload, schema=schema
            )
        )

    def invoke_with_tools(
        self,
        *,
        system_prompt: str,
        payload: dict[str, Any],
        tools: dict[str, dict[str, Any]],
        schema: dict[str, Any],
    ) -> ModelReply:
        self._ledger.check(self._reserve)
        return self._metered(
            self._inner.invoke_with_tools(
                system_prompt=system_prompt, payload=payload, tools=tools, schema=schema
            )
        )

    def model_info(self) -> dict[str, Any]:
        return self._inner.model_info()

    def usage_info(self) -> ModelUsage:
        return self._inner.usage_info()
