"""Academic search via OpenAlex (https://openalex.org). No key needed for light use;
OPENALEX_API_KEY raises the daily budget."""

from __future__ import annotations

import httpx

from ...config import get_settings
from ...http import request_json
from .base import Adapter, RawResult

API = "https://api.openalex.org/works"


def reconstruct_abstract(inv: dict | None) -> str | None:
    if not inv:
        return None
    positions: list[tuple[int, str]] = []
    for word, idxs in inv.items():
        for i in idxs:
            positions.append((i, word))
    return " ".join(w for _, w in sorted(positions)) or None


class OpenAlexAdapter(Adapter):
    provider = "openalex"
    cacheable = True
    label = "OpenAlex (academic works)"
    source_type = "paper"
    required_env = None

    async def search(self, client: httpx.AsyncClient, query: str, limit: int) -> list[RawResult]:
        params: dict[str, str | int] = {"search": query, "per-page": limit}
        s = get_settings()
        if s.openalex_mailto:
            params["mailto"] = s.openalex_mailto
        key = s.openalex_api_key
        if key:
            params["api_key"] = key
        data = await request_json(client, self.provider, "GET", API, params=params)
        out: list[RawResult] = []
        for w in (data or {}).get("results", []) or []:
            title = w.get("display_name") or w.get("title")
            if not title:
                continue
            doi = w.get("doi")
            loc = w.get("primary_location") or {}
            url = doi or loc.get("landing_page_url") or w.get("id")
            if not url:
                continue
            abstract = reconstruct_abstract(w.get("abstract_inverted_index"))
            out.append(
                RawResult(
                    title=title,
                    url=url,
                    excerpt=(abstract or "")[:1500],
                    metadata={
                        "doi": doi.replace("https://doi.org/", "") if doi else None,
                        "openalex_id": w.get("id"),
                        "year": w.get("publication_year"),
                        "authors": [
                            (a.get("author") or {}).get("display_name")
                            for a in (w.get("authorships") or [])[:8]
                            if (a.get("author") or {}).get("display_name")
                        ],
                        "citation_count": w.get("cited_by_count"),
                        "venue": ((loc.get("source") or {}) or {}).get("display_name"),
                        "abstract": abstract,
                        "type": w.get("type"),
                    },
                    verification="verified",
                    verification_note="Bibliographic metadata returned by the OpenAlex API.",
                )
            )
        return out
