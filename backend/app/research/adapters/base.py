"""Research source adapter interface.

An adapter turns a query into raw results from one external API. It never invents
results: on failure it raises `UpstreamError`, and the pipeline records the failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

import httpx


@dataclass
class RawResult:
    title: str
    url: str
    excerpt: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    verification: str = "unchecked"
    verification_note: str | None = None
    retrieved_at: datetime | None = None


class Adapter:
    provider: ClassVar[str]
    label: ClassVar[str]
    source_type: ClassVar[str]
    required_env: ClassVar[str | None] = None
    cacheable: ClassVar[bool] = False  # only real sources opt in, so test data can never be saved as evidence
    cache_version: ClassVar[int] = 1  # bump when an adapter reads its API differently

    def availability(self) -> tuple[bool, str | None]:
        """(available, reason-if-not)."""
        return True, None

    async def search(self, client: httpx.AsyncClient, query: str, limit: int) -> list[RawResult]:
        raise NotImplementedError
