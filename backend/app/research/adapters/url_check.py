"""URL reachability checks for web sources.

Reachable only means the page answered. It does not mean the page supports a claim:
claim support is checked separately against the retrieved text.
"""

from __future__ import annotations

import asyncio

import httpx

from ...http import USER_AGENT, scholar_blocked


async def check_url(client: httpx.AsyncClient, url: str) -> tuple[str, str]:
    """Return (verification, note) for one URL."""
    if not url.startswith(("http://", "https://")):
        return "failed", "Not an http(s) URL."
    if scholar_blocked(url):
        # Not a failure of the page: this deployment makes no requests to Semantic Scholar without a key.
        return "unchecked", "Not checked: Semantic Scholar is switched off in this deployment."
    try:
        resp = await client.head(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
        if resp.status_code in (403, 405, 501) or resp.status_code >= 500:
            # Many sites refuse HEAD or bots; try a small GET before concluding.
            resp = await client.get(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-2048"}, follow_redirects=True)
    except httpx.TimeoutException:
        return "unchecked", "Reachability check timed out."
    except httpx.HTTPError:
        return "unreachable", "The address could not be reached when checked."
    if resp.status_code < 400:
        return "reachable", f"Responded HTTP {resp.status_code} when checked."
    if resp.status_code in (401, 403, 429):
        return "unchecked", f"The site refused automated checks (HTTP {resp.status_code})."
    return "unreachable", f"Responded HTTP {resp.status_code} when checked."


async def check_urls(client: httpx.AsyncClient, urls: list[str], concurrency: int = 6) -> dict[str, tuple[str, str]]:
    sem = asyncio.Semaphore(concurrency)

    async def one(u: str) -> tuple[str, tuple[str, str]]:
        async with sem:
            return u, await check_url(client, u)

    results = await asyncio.gather(*(one(u) for u in dict.fromkeys(urls)))
    return dict(results)
