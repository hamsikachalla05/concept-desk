"""Academic search via the Semantic Scholar Graph API. Works without a key (shared,
heavily rate-limited pool); SEMANTIC_SCHOLAR_API_KEY gives a dedicated limit."""

from __future__ import annotations

import httpx

from ...config import get_settings
from ...http import request_json
from .base import Adapter, RawResult

API = "https://api.semanticscholar.org/graph/v1/paper/search"
FIELDS = "title,authors,year,abstract,externalIds,url,citationCount,venue"


class SemanticScholarAdapter(Adapter):
    provider = "semantic_scholar"
    cacheable = True
    label = "Semantic Scholar"
    source_type = "paper"
    required_env = None

    async def search(self, client: httpx.AsyncClient, query: str, limit: int) -> list[RawResult]:
        headers = {}
        key = get_settings().semantic_scholar_api_key
        if key:
            headers["x-api-key"] = key
        data = await request_json(
            client,
            self.provider,
            "GET",
            API,
            params={"query": query, "limit": limit, "fields": FIELDS},
            headers=headers,
        )
        out: list[RawResult] = []
        for p in (data or {}).get("data", []) or []:
            title = p.get("title")
            ext = p.get("externalIds") or {}
            doi = ext.get("DOI")
            url = f"https://doi.org/{doi}" if doi else p.get("url")
            if not title or not url:
                continue
            out.append(
                RawResult(
                    title=title,
                    url=url,
                    excerpt=(p.get("abstract") or "")[:1500],
                    metadata={
                        "doi": doi,
                        "s2_id": p.get("paperId"),
                        "s2_url": p.get("url"),
                        "year": p.get("year"),
                        "authors": [a.get("name") for a in (p.get("authors") or [])[:8] if a.get("name")],
                        "citation_count": p.get("citationCount"),
                        "venue": p.get("venue") or None,
                        "abstract": p.get("abstract"),
                    },
                    verification="verified",
                    verification_note="Bibliographic metadata returned by the Semantic Scholar API.",
                )
            )
        return out
