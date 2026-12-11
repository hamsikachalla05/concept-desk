"""Who is speaking: an independent source, or somebody with something to sell?

Only independent evidence can document that people need something. When it is not clear
who is speaking, the page does not count as independent.
"""

from __future__ import annotations

import re
from typing import Literal

from ..schemas import Source
from .text import domain_of, registrable_domain

Origin = Literal["independent", "vendor", "unclear"]

_INDEPENDENT_HOSTS = {
    # discussion and customer reviews
    "reddit.com", "stackexchange.com", "stackoverflow.com", "quora.com", "trustpilot.com", "consumerreports.org", "which.co.uk", "news.ycombinator.com",
    # news and reference
    "bbc.co.uk", "bbc.com", "reuters.com", "apnews.com", "theguardian.com", "nytimes.com", "washingtonpost.com", "theverge.com", "wired.com", "arstechnica.com",
    "techcrunch.com", "bikeradar.com", "road.cc", "cyclingweekly.com", "wikipedia.org", "theconversation.com", "npr.org", "economist.com",
    # research
    "nature.com", "science.org", "sciencedirect.com", "springer.com", "wiley.com", "mdpi.com", "frontiersin.org", "plos.org", "arxiv.org", "acm.org", "ieee.org",
    "jstor.org", "tandfonline.com", "sagepub.com", "doi.org", "biorxiv.org", "medrxiv.org", "pewresearch.org", "who.int", "un.org", "oecd.org", "worldbank.org",
}
_PUBLIC_SUFFIX = re.compile(r"(\.|^)(gov|edu|mil|int)(\.[a-z]{2})?$|\.(ac|gov|nhs|gouv|govt)\.[a-z]{2}$|\.europa\.eu$")
# Press releases, paid "market reports" and shops.
_VENDOR_HOSTS = {
    "prnewswire.com", "businesswire.com", "globenewswire.com", "einpresswire.com", "openpr.com", "accesswire.com", "prweb.com", "prlog.org",
    "dataintelo.com", "fortunebusinessinsights.com", "snsinsider.com", "6wresearch.com", "grandviewresearch.com", "marketsandmarkets.com", "mordorintelligence.com",
    "apps.apple.com", "play.google.com", "chromewebstore.google.com", "amazon.com", "etsy.com", "ebay.com", "producthunt.com",
}
_PROMOTION = re.compile(
    r"\b(book a (free )?(demo|call)|free trial|start (your )?free|sign up (free|now|today)|get started (free|now|today|for free)|request (a )?(demo|quote)|"
    r"add to (cart|basket)|buy now|shop now|order now|our (app|platform|product|software|solution|customers|team|service|clinic customers)|"
    r"we (help|offer|provide|built|designed|specialise|specialize)|no credit card|contact sales|download (the|our) app|pricing plans?|"
    r"affiliate (links?|commission)|sponsored (post|content)|press release|advertisement)\b", re.I)
_LIST = re.compile(r"\b(\d+ )?best\b|\btop \d+\b|\balternatives\b|\bvs\.?\b|\breviewed\b", re.I)


def _in(host: str, hosts: set[str]) -> bool:
    return any(host == h or host.endswith("." + h) for h in hosts)


def origin(src: Source, product_domains: set[str] = frozenset(), full_text: str = "") -> Origin:  # type: ignore[assignment]
    if src.type == "paper":
        return "independent"
    if src.type == "github":
        return "vendor"  # a project describing itself
    host = domain_of(src.url).split(":")[0]
    if _in(host, _VENDOR_HOSTS) or registrable_domain(src.url) in product_domains or re.search(r"press-?releases?", src.url, re.I):
        return "vendor"
    if _PUBLIC_SUFFIX.search(host):
        return "independent"
    if _in(host, _INDEPENDENT_HOSTS):
        return "unclear" if _LIST.search(src.title) else "independent"  # "best of" lists are often paid for
    if _PROMOTION.search(f"{src.title} {src.excerpt} {full_text[:6000]}") or re.search(r"/(pricing|shop|store|products?)\b", src.url, re.I):
        return "vendor"
    return "unclear"
