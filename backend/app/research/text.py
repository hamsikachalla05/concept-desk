"""Deterministic text utilities: tokenising, keyword extraction and lexical relevance.

These power the heuristic idea profile, source relevance, feature matching, and the
claim-support check. They are deliberately simple and reproducible.
"""

from __future__ import annotations

import re
from functools import lru_cache
import unicodedata
from collections import Counter

STOPWORDS = set(
    """
    a about above after again against all also am an and any app application apps are aren't as at be because
    been before being below between both but by can cannot could did do does doing don't down during each easy
    every few for from further get gets getting give go good great had has have having he help helps her here
    hers him his how i idea if in into is it its itself just let lets like make makes making many may me more
    most much must my new no nor not now of off on once one only or other our ours out over own people platform
    product really same service should simple so some such than that the their them then there these they thing
    things this those through to too tool under until up use used user users using very via want wants was way
    we well were what when where which while who whom why will with without would you your yours
    based better allow allows across around within each per etc instead lot lots need needs often
    """.split()
)

_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9+#.\-]*[a-zA-Z0-9+#]|[a-zA-Z]")


def tokens(text: str) -> list[str]:
    return [t.lower().strip(".-") for t in _WORD.findall(text or "")]


# Used only to judge whether a source is on topic, never for evidence checks, which need
# the stricter `stem` below. Longest first. The derivational endings let word families meet: competitor /
# competitive / competition, validation / validator / validate, evaluation / evaluate.
TOPIC_SUFFIXES = ("ations", "ation", "ators", "ator", "ated", "ates", "ate", "itions", "ition", "itive", "itors", "itor",
            "ings", "ing", "ers", "ies", "es", "ed", "er", "ive", "s")


def stem(word: str) -> str:
    """A tiny suffix-stripper, enough to match 'notes'/'note' and 'tracking'/'track'."""
    return _strip(word, ("ings", "ing", "ers", "ies", "es", "ed", "er", "s"))


def topic_stem(word: str) -> str:
    """A looser stem for relevance: competitor / competitive share one stem."""
    return _strip(word, TOPIC_SUFFIXES)


@lru_cache(maxsize=50_000)  # the same few thousand words are stemmed tens of thousands of times per report
def _strip(word: str, suffixes: tuple[str, ...]) -> str:
    w = word.lower()
    for suf in suffixes:
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def content_terms(text: str) -> list[str]:
    return [t for t in tokens(text) if t not in STOPWORDS and len(t) > 2]


def stem_set(text: str) -> set[str]:
    return {stem(t) for t in content_terms(text)}


def keywords(text: str, limit: int = 12) -> list[str]:
    """Top content terms and bigrams by frequency, original order for ties."""
    terms = content_terms(text)
    counts = Counter(terms)
    bigrams = Counter(
        f"{a} {b}" for a, b in zip(terms, terms[1:]) if a != b
    )
    scored: dict[str, float] = {}
    for t, c in counts.items():
        scored[t] = c
    for bg, c in bigrams.items():
        if c >= 2:
            scored[bg] = c * 1.5
    order = {t: i for i, t in enumerate(terms)}
    ranked = sorted(scored, key=lambda t: (-scored[t], order.get(t.split()[0], 0)))
    out: list[str] = []
    for t in ranked:
        if any(t in o or o in t for o in out if " " in o or " " in t):
            continue
        out.append(t)
        if len(out) >= limit:
            break
    return out


# Words so common in product pages and paper abstracts that matching them says nothing
# about whether a source is about the idea. They are ignored when scoring relevance.
GENERIC = {
    "ai", "web", "online", "digital", "technology", "technologies", "tech", "based", "system", "systems", "data",
    "platform", "tool", "tools", "software", "application", "management", "project", "projects", "automated",
    "automation", "automatic", "integrated", "integration", "intelligent", "smart", "approach", "method", "methods",
    "framework", "analysis", "service", "services", "model", "models", "study", "research", "paper", "papers",
    "solution", "solutions", "process", "information", "user", "users", "new", "novel", "improve", "support",
    "help", "learning", "network", "time", "design", "development", "use", "using", "work", "real", "world",
    "high", "low", "large", "small", "simple", "easy", "free", "best", "powered", "driven", "generation",
}
GENERIC_STEMS = {topic_stem(w) for w in GENERIC} | GENERIC


# Stop words for descriptions that still carry meaning when a source is matched against
# the idea's key terms (an "idea validation" product is about ideas).
RELEVANCE_KEEP = {"idea", "ideas"}


def core_terms(text: str) -> set[str]:
    """Stemmed content terms with generic words removed.

    Hyphenated compounds count as their parts ("evidence-backed" -> evidence, back), so
    "AI-powered" in an idea matches "powered by AI" in a source.
    """
    out: set[str] = set()
    for t in tokens(text):
        for p in (t.split("-") if "-" in t else [t]):
            if len(p) > 2 and (p not in STOPWORDS or p in RELEVANCE_KEEP):
                out.add(topic_stem(p))
    return out - GENERIC_STEMS


def relevance(profile_terms: set[str], text: str) -> float:
    """Share of the idea's stemmed key terms that appear in the source text (0..1)."""
    if not profile_terms:
        return 0.0
    src = core_terms(text)
    hits = len((profile_terms - GENERIC_STEMS) & src)
    return round(min(1.0, hits / max(4, min(len(profile_terms), 12))), 3)


def phrase_supported(phrase: str, text: str, threshold: float = 0.6) -> bool:
    """True when most content terms of `phrase` appear in `text` (stemmed)."""
    p = stem_set(phrase)
    if not p:
        return False
    t = stem_set(text)
    return len(p & t) / len(p) >= threshold


NUMBER_RE = re.compile(
    r"(?:\$|£|€|₹|\brs\.?|\binr)\s?\d[\d,.]*\s?(?:k|m|bn|b|million|billion|trillion)?|\d[\d,.]*\s?(?:%|percent|million|billion|trillion|x\b)",
    re.IGNORECASE,
)


def numeric_claims(text: str) -> list[str]:
    """Statistics-like fragments (percentages, money, large counts) in a sentence."""
    return [m.group(0).strip() for m in NUMBER_RE.finditer(text or "")]


def normalise_number(s: str) -> str:
    return re.sub(r"[^\d.]", "", s).rstrip(".")


URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


def urls_in(text: str) -> list[str]:
    return [u.rstrip(".,;") for u in URL_RE.findall(text or "")]


def domain_of(url: str) -> str:
    m = re.match(r"https?://([^/]+)", url or "")
    host = (m.group(1) if m else "").lower()
    return host[4:] if host.startswith("www.") else host


def matched_terms(profile_terms: set[str], text: str) -> set[str]:
    return (profile_terms - GENERIC_STEMS) & core_terms(text)


# Words that describe any code repository ("open-source code on GitHub"), so sharing them
# with an idea says nothing about what the repository does. "Intelligence" is here because
# of "artificial intelligence".
REPO_GENERIC_STEMS = {topic_stem(w) for w in ("open", "source", "code", "github", "repository", "repo", "back", "build", "intelligence",
                                              "artificial")}


def _topic_sequence(text: str) -> list[str]:
    return [topic_stem(p) for t in tokens(text) for p in t.split("-") if p]


def topic_phrases(texts: list[str]) -> set[tuple[str, str]]:
    """Two-word phrases ("idea validation") that name the idea's topic. At least one word
    must be specific; purely generic pairs ("data analysis") are left out."""
    out: set[tuple[str, str]] = set()
    for text in texts:
        seq = _topic_sequence(text)
        core = core_terms(text) - REPO_GENERIC_STEMS
        for a, b in zip(seq, seq[1:]):
            if len(a) > 2 and len(b) > 2 and a not in STOPWORDS - RELEVANCE_KEEP and b not in STOPWORDS - RELEVANCE_KEEP \
                    and not {a, b} & REPO_GENERIC_STEMS and {a, b} & core:
                out.add((a, b))
    return out


def has_phrase(phrases: set[tuple[str, str]], text: str) -> bool:
    seq = _topic_sequence(text)
    return any(pair in phrases for pair in zip(seq, seq[1:]))


def normalise_title(title: str) -> str:
    """Comparison key for titles: ignores case, accents, punctuation, quotes and spacing."""
    t = unicodedata.normalize("NFKD", title or "").lower()
    return "".join(ch for ch in t if ch.isalnum())


def product_key(name: str) -> str:
    """Comparison key for product names: 'Koncept AI', 'koncept.ai' and 'KonceptAI' match."""
    n = re.sub(r"(?<=[a-z])AI$", " ai", (name or "").strip())
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKD", n).lower())
    while len(words) > 1 and words[-1] in {"ai", "app", "inc", "io", "com"}:
        words.pop()
    return "".join(words)


# Hosts where each customer gets a subdomain: two of these are not the same product.
SHARED_HOSTS = {"github.io", "gitlab.io", "vercel.app", "netlify.app", "herokuapp.com", "pages.dev", "web.app", "onrender.com",
                "streamlit.app", "lovable.app", "replit.app", "webflow.io", "framer.website", "wixsite.com", "wordpress.com",
                "blogspot.com", "notion.site", "hf.space", "carrd.co"}
_SECOND_LEVEL = {"co", "com", "org", "net", "ac", "gov", "edu"}


def registrable_domain(url: str) -> str:
    """'app.example.co.uk' -> 'example.co.uk'; subdomains of shared hosts stay separate."""
    host = domain_of(url).split(":")[0]
    parts = host.split(".")
    if len(parts) <= 2 or any(host.endswith("." + h) for h in SHARED_HOSTS):
        return host
    n = 3 if len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL else 2
    return ".".join(parts[-n:])


# ------------------------------------------------------------------ passages and near-duplicates


def passages(text: str, words: int = 70, step: int = 35) -> list[str]:
    """Overlapping windows, so a match means the words occur close together."""
    w = (text or "").split()
    if len(w) <= words:
        return [" ".join(w)] if w else []
    return [" ".join(w[i:i + words]) for i in range(0, len(w) - step, step)]


def best_passage(text: str, terms: set[str], limit: int) -> str:
    """The part of a text that says most about the idea, at most `limit` characters."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    size = max(20, limit // 7)
    top = max(passages(text, size, size // 2), key=lambda p: len(matched_terms(terms, p)))
    return top[:limit]


def plain_words(text: str) -> str:
    """Lower-case words only: for finding a quotation whatever its punctuation."""
    t = unicodedata.normalize("NFKC", text or "").lower().replace("\u2019", "'")
    return " ".join(re.findall(r"[^\W_]+", t))


def shingles(text: str, n: int = 5) -> set[str]:
    w = plain_words(text).split()
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def near_duplicate(a: set[str], b: set[str], threshold: float = 0.6) -> bool:
    """True when most of the shorter text also appears in the other one."""
    small = min(len(a), len(b))
    return small >= 12 and len(a & b) / small >= threshold


# Adjectives that dress a feature up without changing what it is.
SOFT_STEMS = {stem(w) for w in ("automated", "automatic", "automatically", "smart", "advanced", "integrated", "integration", "dedicated",
                                "simple", "easy", "unified", "seamless", "personalised", "personalized", "custom", "based", "system")}


def feature_mentioned(feature: str, text: str, threshold: float = 0.6) -> bool:
    """Does this text mention the feature, with its main words close together?"""
    terms = stem_set(feature) - SOFT_STEMS or stem_set(feature)
    return bool(terms) and any(len(terms & stem_set(p)) / len(terms) >= threshold for p in passages(text))


def own_site(name: str, url: str, idea_terms: set[str] = frozenset()) -> bool:
    """Is this URL on the product's own website, rather than a shop, directory or review?"""
    compact = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())  # noqa: E731
    label = compact(registrable_domain(url).split(".")[0])
    key = product_key(name)
    if len(key) >= 3 and key in label:
        return True
    if len(label) >= 4 and label in compact(name):
        return True
    words = [w for w in re.findall(r"[a-z0-9]{5,}", name.lower()) if topic_stem(w) not in idea_terms | GENERIC_STEMS]
    return any(w in label for w in words)
