"""Web search via Tavily (https://tavily.com). Requires TAVILY_API_KEY."""

from __future__ import annotations

import httpx

from ...config import get_settings
from ...http import request_json
from .base import Adapter, RawResult

TAVILY_URL = "https://api.tavily.com/search"


class TavilyAdapter(Adapter):
    provider = "tavily"
    cacheable = True
    label = "Web search (Tavily)"
    source_type = "web"
    required_env = "TAVILY_API_KEY"

    def availability(self) -> tuple[bool, str | None]:
        if not get_settings().tavily_api_key:
            return False, "TAVILY_API_KEY is not set, so the open web (product sites, competitors) was not searched."
        return True, None

    async def search(self, client: httpx.AsyncClient, query: str, limit: int) -> list[RawResult]:
        key = get_settings().tavily_api_key
        data = await request_json(
            client,
            self.provider,
            "POST",
            TAVILY_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "query": query,
                "max_results": limit,
                "search_depth": "basic",
                "include_answer": False,  # we never use a provider-written summary as evidence
                "include_raw_content": False,
            },
        )
        out: list[RawResult] = []
        for r in (data or {}).get("results", []) or []:
            url = r.get("url")
            title = r.get("title")
            if not url or not title:
                continue  # incomplete results are not evidence
            out.append(
                RawResult(
                    title=title,
                    url=url,
                    excerpt=(r.get("content") or "")[:1500],
                    metadata={"search_score": r.get("score")},
                )
            )
        return out
