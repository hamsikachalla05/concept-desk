"""Do the specifics in a claim (years, figures, names) really appear in what it cites?

Sharing words with a source is not enough: "a 2016 poll" shares almost every word with
"a 2015 poll". A missing figure or year means the claim is unsupported. A missing name, or a
figure found only in some unrelated part of the source, means we cannot be sure.
"""

from __future__ import annotations

import re

from .text import STOPWORDS, passages, plain_words, stem, stem_set

_WORDS = {w: str(i) for i, w in enumerate("two three four five six seven eight nine ten eleven twelve".split(), 2)} | {"twenty": "20", "thirty": "30", "hundred": "100"}
_UNITS = {"%": "%", "percent": "%", "per cent": "%", "k": "thousand", "thousand": "thousand", "m": "million", "million": "million", "bn": "billion",
          "billion": "billion", "trillion": "trillion"}
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9_.])(?<![A-Za-z]-)(?P<cur>[$£€]\s?)?(?P<n>\d[\d,]*(?:\.\d+)?)(?:st|nd|rd|th)?"
    r"\s?(?P<u>%|percent\b|per cent\b|thousand\b|million\b|billion\b|trillion\b|(?:k|m|bn)\b)?(?![A-Za-z])", re.I)
_WORD_NUMBER = re.compile(r"\b(" + "|".join(_WORDS) + r")\b(?:\s(percent|per cent|thousand|million|billion))?", re.I)
# Strong wording that a source must use itself.
_STRONG = re.compile(r"\b(all|every|always|never|proves?|proven|confirms?|confirmed|guarantees?|most|majority|widely|core|leading|largest|fastest|only|"
                     r"first|best|strong|strongly|universal|universally|significant|significantly|essential|valued)\b", re.I)
_COMMON_SHORT = {"AI", "UI", "UX", "MVP", "SaaS", "I"}
_ORDINARY = STOPWORDS | set(
    """existing several many most some few these those such other another each both users user people families cyclists students clinics
    owners products product apps tools competitors research studies study papers academic literature open source market current recent
    similar related documented building clinical hardware software regulatory technical automated potential unverified found however
    although because while when where there here their they according based using with without from into over under after before""".split())

Quantity = tuple[str, str]  # (value, unit)


def _clean(text: str) -> str:
    return re.sub(r"[‐-‒−]", "-", (text or "").replace(" ", " ").replace(" ", " "))


def _value(n: str) -> str:
    n = n.replace(",", "")
    return (n.rstrip("0").rstrip(".") if "." in n else n).lstrip("0") or "0"


def quantities(text: str) -> set[Quantity]:
    """Years, counts, percentages and money written as digits."""
    out = set()
    for m in _NUMBER.finditer(_clean(text)):
        out.add((_value(m["n"]), ("money " if m["cur"] else "") + _UNITS.get((m["u"] or "").lower(), "")))
    return out


def word_quantities(text: str) -> set[Quantity]:
    return {(_WORDS[m[1].lower()], _UNITS.get((m[2] or "").lower(), "")) for m in _WORD_NUMBER.finditer(_clean(text))}


def _has(q: Quantity, found: set[Quantity]) -> bool:
    value, unit = q
    return any(v == value and (not unit or u == unit) for v, u in found)


def names(text: str, brands: set[str] = frozenset()) -> list[str]:  # type: ignore[assignment]
    """Names of people, products, organisations and the like: capitalised words, and codes such as MPU6050.

    The first word of a sentence is capitalised anyway, so alone it counts only if it looks
    like a name or is one of `brands`.
    """
    text = _clean(text)
    out: list[str] = []
    for m in re.finditer(r"[A-Z0-9][\w'’&+]*(?:[-. ](?=[A-Z0-9])[A-Z0-9][\w'’&+]*)*", text):
        words = re.split(r"[ ]", m[0])
        before = text[: m.start()].rstrip()
        if m.start() and text[m.start() - 1].isalnum():
            continue
        if not before or before[-1] in ".!?:":  # start of a sentence
            first = words[0]
            looks_like_name = bool(re.search(r"[a-z][A-Z]|\d|^[A-Z]{2,}$", first)) or first.lower() in brands
            if first.lower() in _ORDINARY or (len(words) == 1 and not looks_like_name):
                words = words[1:]
        words = [w for w in words if re.search("[A-Za-z]", w) and w not in _COMMON_SHORT]
        words = [re.sub(r"['’]s?$", "", w) for w in words]
        if words and not all(w.lower() in STOPWORDS or re.fullmatch(r"S\d{1,3}", w) for w in words):
            out.append(" ".join(words))
    return list(dict.fromkeys(out))


def brand_words(texts: list[str]) -> set[str]:
    """Words these texts only ever write with a capital."""
    upper, lower = set(), set()
    for t in texts:
        upper |= {w.lower() for w in re.findall(r"(?<=[a-z,] )[A-Z][a-z]{3,}\b", t)}
        lower |= set(re.findall(r"\b[a-z]{4,}\b", t))
    return upper - lower - _ORDINARY


def problems(claim: str, texts: list[str], *, known: str = "", years: set[str] = frozenset(), brands: set[str] = frozenset()) -> tuple[list[str], list[str]]:  # type: ignore[assignment]
    """(what is missing from the sources, what cannot be confirmed) for one claim.

    `known` is the user's own submission, whose names need no source. `years` are the
    publication years of cited papers, which may only be used as "(2024)".
    """
    wrong: list[str] = []
    unsure: list[str] = []
    windows = [p for t in texts for p in passages(_clean(t))]
    terms = stem_set(claim)
    per_window = [(quantities(p) | word_quantities(p), len(terms & stem_set(p)) / len(terms) if terms else 0) for p in windows]

    for q in sorted(quantities(claim) | word_quantities(claim)):
        label = f"{q[0]}{q[1].replace('money ', '')}"
        if q[0] in years and re.search(rf"\({q[0]}\)|published in {q[0]}\b", claim):
            continue
        digits = q in quantities(claim)
        near = [share for found, share in per_window if _has(q, found)]
        if not near:
            (wrong if digits else unsure).append(f"the figure {label} is not in the cited source")
        elif max(near) < 0.35:
            unsure.append(f"the figure {label} appears in the source only in another context")

    haystack = f" {plain_words(' '.join(texts))} "
    compact = haystack.replace(" ", "")
    mine = f" {plain_words(known)} "
    for name in names(claim, brands):
        n = plain_words(name)
        squeezed = n.replace(" ", "")
        if not n or f" {n} " in haystack or f" {n} " in mine or (len(squeezed) >= 5 and squeezed in compact):
            continue
        missing = [w for w in n.split() if f" {w} " not in haystack and f" {w} " not in mine]
        unsure.append(f"the name {name} is not in the cited source" if missing else f"the source does not use the name {name}")

    source_stems = {stem(w) for w in plain_words(" ".join(texts)).split()}
    for m in _STRONG.finditer(claim):
        if stem(m[0].lower()) not in source_stems:
            unsure.append(f"the source does not say \"{m[0].lower()}\"")
    return list(dict.fromkeys(wrong)), list(dict.fromkeys(unsure))
