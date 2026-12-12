"""Test doubles for adapters and the LLM. Used by the test suite and the demo builder.

They are never wired into the running API.
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel

from ..http import UpstreamError
from ..llm.client import LLMClient, LLMError
from .adapters.base import Adapter, RawResult


class FakeAdapter(Adapter):
    def __init__(self, provider: str, source_type: str, results: list[RawResult] | None = None,
                 error: UpstreamError | None = None, available: bool = True, reason: str | None = None,
                 label: str | None = None):
        self.provider = provider  # type: ignore[misc]
        self.source_type = source_type  # type: ignore[misc]
        self.label = label or provider  # type: ignore[misc]
        self._results = results or []
        self._error = error
        self._available = available
        self._reason = reason
        self.calls: list[str] = []

    def availability(self) -> tuple[bool, str | None]:
        return self._available, self._reason

    async def search(self, client: httpx.AsyncClient, query: str, limit: int) -> list[RawResult]:
        self.calls.append(query)
        if self._error:
            raise self._error
        return self._results[:limit]


class FakeLLM(LLMClient):
    """Returns canned outputs keyed by output model class name."""

    name = "fake"

    def __init__(self, outputs: dict[str, Any], fail: set[str] | None = None):
        self.outputs = outputs
        self.fail = fail or set()

    @property
    def enabled(self) -> bool:
        return True

    async def generate(self, system: str, prompt: str, model: type[BaseModel], **_):  # type: ignore[override]
        base = model.__name__.removesuffix("V2")  # a v2 output model falls back to the recorded v1 answer
        if model.__name__ in self.fail or base in self.fail:
            raise LLMError("simulated model failure")
        out = self.outputs.get(model.__name__, self.outputs.get(base))
        if out is None:
            raise LLMError("no canned output")
        return model.model_validate(out)
