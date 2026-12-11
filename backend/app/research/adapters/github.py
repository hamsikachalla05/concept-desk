"""GitHub repository search via the GitHub REST API.

Works without a token (about 10 searches a minute); CONCEPT_DESK_GITHUB_TOKEN raises the
limit. Every repository in a report came from an actual API response, so its metadata
is marked verified against the API.
"""

from __future__ import annotations

import re

import httpx

from ...config import get_settings
from ...http import UpstreamError, request_json
from .base import Adapter, RawResult

API = "https://api.github.com"
REPO_URL_RE = re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100})/?$")


def _headers() -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = get_settings().github_token
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def repo_to_result(item: dict) -> RawResult:
    full_name = item["full_name"]
    return RawResult(
        title=full_name,
        url=item["html_url"],
        excerpt=item.get("description") or "",
        metadata={
            "full_name": full_name,
            "owner": (item.get("owner") or {}).get("login"),
            "name": item.get("name"),
            "description": item.get("description"),
            "stars": item.get("stargazers_count"),
            "language": item.get("language"),
            "updated_at": item.get("pushed_at") or item.get("updated_at"),
            "topics": item.get("topics") or [],
            "archived": item.get("archived", False),
            "fork": item.get("fork", False),
        },
        verification="verified",
        verification_note="Metadata returned by the GitHub REST API at retrieval time.",
    )


class GitHubAdapter(Adapter):
    provider = "github"
    cacheable = True
    label = "GitHub repositories"
    source_type = "github"
    required_env = None  # optional: CONCEPT_DESK_GITHUB_TOKEN

    async def search(self, client: httpx.AsyncClient, query: str, limit: int) -> list[RawResult]:
        data = await request_json(
            client,
            self.provider,
            "GET",
            f"{API}/search/repositories",
            params={"q": f"{query} fork:false", "per_page": limit},
            headers=_headers(),
        )
        items = (data or {}).get("items", []) or []
        return [repo_to_result(i) for i in items if i.get("full_name") and i.get("html_url")]


async def verify_repo_url(client: httpx.AsyncClient, url: str) -> RawResult | None:
    """Confirm a GitHub URL names a real repository. Returns None if it does not."""
    m = REPO_URL_RE.match(url.strip())
    if not m:
        return None
    owner, name = m.group(1), m.group(2).removesuffix(".git")
    try:
        item = await request_json(client, "github", "GET", f"{API}/repos/{owner}/{name}", headers=_headers(), retries=1)
    except UpstreamError as exc:
        if exc.status == 404:
            return None
        raise
    return repo_to_result(item)
