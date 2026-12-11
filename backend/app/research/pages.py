"""Reads the full text of a few important pages, so claims are not judged on search snippets alone.

Polite and bounded: public http(s) hosts only, robots.txt respected, HTML only, size and
time capped, a handful of pages per report, saved for a day. If a page cannot be read the
report falls back to the search excerpt and says so.
"""

from __future__ import annotations

import asyncio
import ipaddress
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .. import cache
from ..http import USER_AGENT

MAX_BYTES = 1_500_000
MAX_TEXT = 20_000
MIN_TEXT = 200
PAGE_SECONDS = 10.0
MAX_REDIRECTS = 3

_SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "aside", "form", "template", "button", "iframe"}
_BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "section", "article", "ul", "ol", "table", "dt", "dd"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._skip: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip.append(tag)
        elif tag in _BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self._skip:
            while self._skip and self._skip.pop() != tag:
                pass
        elif tag in _BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def html_to_text(html: str) -> str:
    p = _TextExtractor()
    p.feed(html)
    lines = (" ".join(line.split()) for line in "".join(p.out).split("\n"))
    return "\n".join(line for line in lines if line)[:MAX_TEXT]


async def is_public_host(host: str) -> bool:
    """Never let a search result point this server at its own or a private network."""
    if not host:
        return False
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)


class _Unreadable(Exception):
    pass


async def _get(client: httpx.AsyncClient, url: str, limit: int) -> tuple[httpx.Response, bytes]:
    async with client.stream("GET", url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain"}, follow_redirects=False) as resp:
        body = b""
        if resp.status_code < 300:
            async for chunk in resp.aiter_bytes():
                body += chunk
                if len(body) >= limit:
                    break
        return resp, body[:limit]


async def _allowed_by_robots(client: httpx.AsyncClient, url: str) -> bool:
    u = urlsplit(url)
    try:
        resp, body = await _get(client, f"{u.scheme}://{u.netloc}/robots.txt", 100_000)
    except httpx.HTTPError:
        return True
    if resp.status_code in (401, 403):
        return False
    if resp.status_code != 200:
        return True
    rp = RobotFileParser()
    rp.parse(body.decode("utf-8", "replace").splitlines())
    return rp.can_fetch(USER_AGENT, url)


async def _read(client: httpx.AsyncClient, url: str) -> str:
    for _ in range(MAX_REDIRECTS + 1):
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not await is_public_host(u.hostname or ""):
            raise _Unreadable("the address is not a public web page")
        if not await _allowed_by_robots(client, url):
            raise _Unreadable("the site asks automated readers not to open it")
        resp, body = await _get(client, url, MAX_BYTES)
        if resp.is_redirect and resp.headers.get("location"):
            url = urljoin(url, resp.headers["location"])
            continue
        if resp.status_code >= 300:
            raise _Unreadable(f"it answered HTTP {resp.status_code}")
        if "html" not in resp.headers.get("content-type", ""):
            raise _Unreadable("it is not a web page")
        text = html_to_text(body.decode(resp.charset_encoding or "utf-8", "replace"))
        if len(text) < MIN_TEXT:
            raise _Unreadable("it has no readable text without running scripts")
        return text
    raise _Unreadable("it redirects too many times")


async def read_page(client: httpx.AsyncClient, url: str, force_refresh: bool = False) -> tuple[str | None, str]:
    """(text, reason): text is None when the page could not be read, and reason says why."""
    if not force_refresh:
        saved = cache.get_page(url)
        if saved:
            return saved, ""
    try:
        text = await asyncio.wait_for(_read(client, url), PAGE_SECONDS)
    except _Unreadable as exc:
        return None, str(exc)
    except TimeoutError:
        return None, "it took too long to answer"
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, LookupError):
        return None, "it could not be reached"
    cache.put_page(url, text)
    return text, ""


async def read_pages(client: httpx.AsyncClient, urls: list[str], force_refresh: bool = False, concurrency: int = 4) -> dict[str, tuple[str | None, str]]:
    sem = asyncio.Semaphore(concurrency)

    async def one(u: str):
        async with sem:
            return u, await read_page(client, u, force_refresh)

    return dict(await asyncio.gather(*(one(u) for u in dict.fromkeys(urls))))
