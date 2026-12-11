"""What a report may conclude from what was, and was not, found.

Two rules. Not finding something is never evidence that it does not exist. And a claim
that competitors lack something is removed when the text we retrieved shows otherwise.
"""

from __future__ import annotations

import re

from ..schemas import Claim, Source
from .evidence import EvidenceRegistry, is_absence
from .text import matched_terms, plain_words, stem, stem_set

DOCUMENTED = "Documented need: "
OPPORTUNITY = "Potential opportunity: "
HYPOTHESIS = "Unverified hypothesis: "

_CLAUSE = re.compile(r"[,;]|\b(?=but\b)|\b(?:suggesting|indicating|leaving|representing|providing|presenting|creating|offering|enabling|which|while|whereas|so that)\b", re.I)

# Words that frame an absence claim rather than name the missing thing, and adjectives that
# only dress it up ("automated reminders" is still about reminders).
_FRAME = """
competitor competitors product products tool tools toolkit solution solutions platform platforms service services provider providers vendor
existing current surveyed identified retrieved reviewed comparable direct directly explicit explicitly specific specifically mention mentioned
mentions list listed lists offer offered offers provide provides include includes included inclusion feature features functional functionality
capability market gap opportunity differentiation differentiator distinguish distinguishes distinguishing unique potential proposed idea source
sources page pages study studies research paper papers literature open-source repository repositories project projects lack lacks lacking absent
missing none few fewer limited combine combines single emphasize emphasise present available documented found described description any other most
evident unlike competing addition adds key primary primarily clear modest focus focuses instead rather not does approach model
automated automatic automatically integrated integration dedicated unified seamless advanced smart simple modern robust personalised personalized
address addresses addressed measure measures measured measurement measurements prior supplied recent but
proactive real-time dynamic comprehensive custom tailored innovative
""".split()
_FRAME_STEMS = {stem(w) for w in _FRAME} | {stem(p) for w in _FRAME for p in w.split("-")} | set(_FRAME)


# A quotation only documents a need if it says something is hard, missing, costly or unknown.
_NEED = re.compile(
    r"\b(lack\w*|limit(s|ed|ation\w*)|difficult\w*|challeng\w*|problem\w*|needs? (for|to)|needed|unmet|unable|cannot|can.t|doesn.t|expensive|costly|"
    r"complain\w*|gaps?|further (research|work|stud\w+)|future (research|work|stud\w+)|unclear|unknown|poorly|barriers?|struggl\w*|burden\w*|"
    r"tedious|time.consuming|errors?|mistakes?|frustrat\w*|annoying|hard to|too (many|much|few|expensive|complex)|scarce|rarely|"
    r"shortage|fails?|failed|abandon\w*|penalt\w*|missing|wish\w*|worr\w*)\b", re.I)


def states_need(quote: str) -> bool:
    # "This device lacks..." is about the one thing that source describes, not about people's needs.
    return bool(_NEED.search(quote)) and not re.search(r"\b(this|that|our|their|the proposed) (device|system|method|prototype|model|paper|app|helmet)\b", quote, re.I)


def missing_terms(text: str) -> set[str]:
    """The words naming what the claim says is missing."""
    clauses = [c for c in _CLAUSE.split(text) if is_absence(c, strict=False)]
    terms = {t for c in clauses for t in stem_set(c)} - _FRAME_STEMS
    return terms or stem_set(text) - _FRAME_STEMS


def contradicted_by(text: str, registry: EvidenceRegistry, product_ids: set[str]) -> Source | None:
    """A retrieved source that shows the thing this claim says nobody has, if there is one.

    Word-based, so it only catches plain contradictions. One-word matches are trusted only
    in the pages of products we have identified.
    """
    terms = missing_terms(text)
    if not terms:
        return None
    for src in registry.all():
        if len(terms) < 3 and src.id not in product_ids:
            continue
        for passage in registry.passages(src.id):
            if len(terms & stem_set(passage)) / len(terms) >= (1.0 if len(terms) < 4 else 0.8):
                return src
    return None


def sort_conclusion(text: str, source_ids: list[str], registry: EvidenceRegistry, *, how_to_test: str, quote: str = "") -> Claim:
    """Label a gap or differentiation idea as documented, a reasonable reading, or a guess."""
    for prefix in (DOCUMENTED, OPPORTUNITY, HYPOTHESIS):
        text = text.removeprefix(prefix)
    known = [s for s in dict.fromkeys(source_ids) if registry.get(s)]
    if quote and states_need(quote):
        sid = next((s for s in known if registry.quote_found(quote, s)), None)
        claim = need_from(quote, sid, text, registry) if sid else None
        if claim:
            return claim
    if known and not is_absence(text):
        return Claim(text=OPPORTUNITY + text, label="INFERRED", source_ids=known)
    test = how_to_test.strip().rstrip(".")
    return Claim(text=f"{HYPOTHESIS}{text.rstrip('. ')}. How to test: {test}.", label="UNVERIFIED", source_ids=known)


def same_need(a: Claim, b: Claim) -> bool:
    """One quotation inside another, from the same source."""
    x, y = (plain_words(c.text.removeprefix(DOCUMENTED)) for c in (a, b))
    return a.source_ids == b.source_ids and (x in y or y in x)


def need_from(quote: str, sid: str, meaning: str, registry: EvidenceRegistry) -> Claim | None:
    """What a quoted need counts for: documented if an independent source says it about this
    idea's subject, only a possibility if a seller says it, nothing if it is about something else."""
    if not states_need(quote) or not registry.quote_found(quote, sid):
        return None
    if registry.idea_terms:
        near = next((p for p in registry.passages(sid) if f" {plain_words(quote)} " in f" {plain_words(p)} "), quote)
        if len(matched_terms(registry.idea_terms, quote)) < 2 and len(matched_terms(registry.idea_terms, near)) < 3:
            return None
    who = registry.origin(sid)
    if who == "independent":
        return documented(quote, sid, meaning, registry)
    said = "a company's own page says" if who == "vendor" else "a page we could not confirm as independent says"
    c = Claim(text=f'{OPPORTUNITY}{said} "{quote.strip().rstrip(".")}"', label="INFERRED", source_ids=[sid],
              note="Not counted as evidence of demand, because the source may be selling the answer." + (f" What it suggests: {meaning}" if meaning else ""))
    registry.quoted.add(c.text)
    return c


def documented(quote: str, sid: str, meaning: str, registry: EvidenceRegistry) -> Claim:
    """A need quoted word for word from a source. The quote is the verified part; the reading of it is a note."""
    c = Claim(text=f'{DOCUMENTED}"{quote.strip().rstrip(".")}"', label="VERIFIED", source_ids=[sid],
              note="From an independent source." + (f" What this suggests (interpretation): {meaning}" if meaning else ""))
    registry.quoted.add(c.text)
    return c
