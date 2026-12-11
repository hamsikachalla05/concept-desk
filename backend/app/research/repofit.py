"""Is a repository useful for this idea? Written rules only, so it costs no model calls.

A repository stays if its own description covers something the idea must do. Games, fan
projects, crypto, exercises, link lists and abandoned code are left out, unless the idea
itself is about those things.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from .text import REPO_GENERIC_STEMS, SOFT_STEMS, core_terms, has_phrase, matched_terms

_UNRELATED = {
    "a game or fan project": r"game(s|play|jam|show)?|minecraft|mario|pokemon|spider[- ]?man|spidey|batman|star ?wars|marvel|anime|zombies?|discord bot|roblox|fan(art| project| made)",
    "crypto": r"crypto\w*|blockchain|ethereum|solidity|smart contracts?|web3|nft|bitcoin|token sale",
    "an exercise or tutorial": r"tutorials?|exercises?|homework|assignment|coursework|bootcamp|workshop|course|codecademy|udemy|freecodecamp|100 ?days|leetcode|hackerrank|interview questions?|"
                               r"hello world|learning purposes?|practice (project|app)|my first",
    "a list of links": r"awesome-?\w*|curated list|list of (resources|links|papers|tools)|cheat ?sheet",
    "a starter template": r"boilerplate|starter( kit)?|templates?|scaffold(ing)?|skeleton",
}
_UNRELATED_RE = {why: re.compile(rf"\b({p})\b", re.I) for why, p in _UNRELATED.items()}
STRONG = 4  # this many of the idea's specific words outweigh age, but not a mismatch of kind
OLD_DAYS = 4 * 365


def _plain(text: str) -> str:
    """'CrashHelmet', 'crash-helmet' and 'to-do' written as words."""
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text or "")
    text = re.sub(r"[-_/.]", " ", text)
    return re.sub(r"\bto ?dos?\b", "todo", text, flags=re.I)


def repo_text(meta: dict[str, Any], title: str = "", excerpt: str = "") -> str:
    parts = [meta.get("name") or title.split("/")[-1], meta.get("description") or excerpt, " ".join(meta.get("topics") or [])]
    return _plain(" ".join(filter(None, parts)))


def unsuitable(text: str, idea_text: str) -> str | None:
    """Why this kind of repository is no use, or None. Not held against ideas about the same thing."""
    idea = _plain(idea_text)
    for why, pattern in _UNRELATED_RE.items():
        if pattern.search(text) and not pattern.search(idea):
            return why
    return None


def fit(text: str, meta: dict[str, Any], *, functions: list[str], terms: set[str], idea_text: str, phrases: set[tuple[str, str]] = frozenset(),  # type: ignore[assignment]
        now: datetime | None = None) -> tuple[int, str | None]:
    """(how many of the idea's functions it covers, why it is left out or None)."""
    bad = unsuitable(text, idea_text)
    if bad:
        return 0, bad
    words = core_terms(text)
    specific = matched_terms({t for t in terms | core_terms(_plain(idea_text)) if t not in REPO_GENERIC_STEMS}, text)
    covered = 0
    for f in functions:
        need = core_terms(_plain(f)) - REPO_GENERIC_STEMS - SOFT_STEMS
        if need and len(need & words) / len(need) >= 0.5:
            covered += 1
    if has_phrase(phrases, text):  # the idea's own words together, such as "habit tracker"
        covered += 1
    named = len(matched_terms(terms - REPO_GENERIC_STEMS, text))  # words from the idea's own title and features
    if len(specific) < 2 or named < 1 or (functions and not covered):
        return covered, "does not do anything the idea needs"
    strong = len(specific) >= STRONG
    if meta.get("archived") and not strong:
        return covered, "archived"
    if meta.get("fork") and not strong:
        return covered, "a copy of another project"
    updated = str(meta.get("updated_at") or "")[:10]
    try:
        age = ((now or datetime.now(timezone.utc)).date() - datetime.fromisoformat(updated).date()).days
    except ValueError:
        age = 0
    if age > OLD_DAYS and (meta.get("stars") or 0) < 5 and not strong:
        return covered, "abandoned"
    return covered, None
