"""Deterministic checks that keep a report faithful to the idea and to its sources.

No language model is called here. Each check is a plain rule over text, so it behaves the
same for every idea:

* components    the idea's named parts (methods, features), and which sources cover each
* ranking       relevance-first ordering of papers; citations only break near-ties
* scholarly     web results that are really papers join the paper pool
* contradiction a claim that a source lacks X, when that source's own title or abstract
                (or another section of the report) says X
* paper claims  what a paper proves or guarantees needs its text, not just an abstract
* novelty       "novel", "first", "unique" only as a hypothesis, naming the closest work
* guarantees    one statistical guarantee is never presented as another
* commitments   recommendations may extend the submitted plan but never silently replace it
* kinds         every summary statement says whether it is the submitter's own fact,
                a finding from evidence, an assumption or a recommendation
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from ..schemas import Claim, IdeaIn, Source
from .claims import HYPOTHESIS, missing_terms
from .economics import AMOUNT_RE, PERCENT_RE
from .evidence import EvidenceRegistry, is_absence
from .text import core_terms, passages, relevance, stem, stem_set

# ------------------------------------------------------------------ components

_DASHES = re.compile(r"[\-‐-―/&+]")
# Words that name the kind of thing rather than which thing ("Gauge R&R analysis" is about gauges).
COMPONENT_GENERIC = {stem(w) for w in """
analysis analyses analysi benchmark benchmarks method methods methodology framework frameworks system systems approach approaches tool tools
platform platforms support based using model models technique techniques pipeline pipelines module modules feature features component
components protocol protocols process processes service services solution solutions application applications integration integrated
custom simple short basic advanced automated automatic real time quality standard standards evidence formal new novel
""".split()}


def norm(text: str) -> str:
    return _DASHES.sub(" ", text or "")


def terms(text: str) -> set[str]:
    return stem_set(norm(text)) - COMPONENT_GENERIC


def component_list(key_features: list[str], limit: int = 7) -> list[str]:
    out: list[str] = []
    for f in key_features:
        if terms(f) and not any(terms(f) == terms(o) for o in out):
            out.append(f)
    return out[:limit]


def coverage_in(component: str, text: str, threshold: float = 0.6) -> float:
    """Share of the component's words found close together in the text (best passage)."""
    t = terms(component)
    if not t or not text:
        return 0.0
    return max((len(t & stem_set(norm(p))) / len(t) for p in passages(text)), default=0.0)


def covers(component: str, text: str, threshold: float = 0.6) -> bool:
    t = terms(component)
    need = 1.0 if len(t) <= 2 else threshold
    return bool(t) and coverage_in(component, text) >= need - 1e-9


def components_covered(components: list[str], src: Source, extra: str = "") -> list[str]:
    text = f"{src.title}. {src.excerpt} {src.metadata.get('abstract') or ''} {src.metadata.get('description') or ''} {extra}"
    return [c for c in components if covers(c, text)]


# ------------------------------------------------------------------ the unified paper pool

SCHOLARLY_DOMAINS = (
    "doi.org", "arxiv.org", "ovid.com", "sciencedirect.com", "springer.com", "link.springer.com", "wiley.com", "nature.com", "science.org",
    "acm.org", "ieee.org", "ieeexplore.ieee.org", "aclanthology.org", "openreview.net", "ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov",
    "cambridge.org", "frontiersin.org", "mdpi.com", "tandfonline.com", "sagepub.com", "plos.org", "biorxiv.org", "medrxiv.org", "ssrn.com",
    "semanticscholar.org", "jstor.org", "proceedings.mlr.press", "papers.nips.cc", "neurips.cc", "copernicus.org", "agu.org", "iop.org",
)
_ABSTRACT_RE = re.compile(r"(^|\n|#)\s*#*\s*abstract\b", re.I)
_ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", re.I)
_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s?#\"'<>]+)", re.I)


def looks_scholarly(src: Source) -> bool:
    """A web result that is a paper (a journal page, a preprint, a paper PDF) rather than a product or an article."""
    host = re.sub(r"^https?://(www\.)?", "", src.url.lower()).split("/")[0]
    on_scholarly_site = any(host == d or host.endswith("." + d) for d in SCHOLARLY_DOMAINS)
    pdf_with_abstract = src.url.lower().split("?")[0].endswith(".pdf") and bool(_ABSTRACT_RE.search(src.excerpt or ""))
    return on_scholarly_site and (bool(_ABSTRACT_RE.search(src.excerpt or "")) or "doi.org" in host or "arxiv" in host) or pdf_with_abstract


def doi_from_url(url: str) -> str | None:
    m = _ARXIV_RE.search(url)
    if m:
        return f"10.48550/arxiv.{m.group(1)}"
    m = _DOI_RE.search(url)
    return m.group(1).rstrip(".").lower() if m else None


def clean_title(title: str) -> str:
    """'[PDF] Prediction-powered inference : Science' -> 'Prediction-powered inference'."""
    t = re.sub(r"^\s*\[(pdf|html)\]\s*", "", title, flags=re.I)
    t = re.split(r"\s+[:|\-–—]\s+(science|nature|journal|proceedings|arxiv|springer|wiley|sciencedirect|ovid|ieee|acm)\b", t, flags=re.I)[0]
    return t.strip() or title


@dataclass
class PaperRank:
    score: float
    components: list[str]
    focus: float  # how much of the title is about the component it covers best
    domain: float  # how far the paper is about the idea's own problem, not just its methods
    citations: int


FILLER = {stem(w) for w in """exist existing however howev rather rath require requires lack lacks actual actually often many current currently
consequently fail fails provide provides allow allows enable enables need needs make makes help helps possess theoretical focus focuses
access first days""".split()} | {"howev", "rath", "posses", "acces", "focu", "cours"}


def domain_terms(idea: IdeaIn, core_problem: str, components: list[str], keywords: list[str] = ()) -> set[str]:  # type: ignore[assignment]
    """Words of the idea's application area: its title and keywords, plus the words its problem keeps
    coming back to, minus the method words. A paper about the same methods in another field shares few of them."""
    method = set().union(*(core_terms(norm(c)) for c in components)) if components else set()
    named = core_terms(norm(" ".join([idea.title, *keywords])))
    texts = {" ".join(f.lower().split()): f for f in (idea.description, idea.problem or core_problem, idea.solution or "", idea.audience or "") if f}
    fields = [core_terms(norm(f)) for f in texts.values()]  # a field pasted twice counts once
    # A word the submitter uses in two different fields is part of what the idea is about.
    salient = {t for t in set().union(*fields) if sum(t in f for f in fields) >= 2} - FILLER
    return (named | salient) - method


def rank_paper(src: Source, components: list[str], domain: set[str]) -> PaperRank:
    title = clean_title(src.title)
    body = f"{src.excerpt} {src.metadata.get('abstract') or ''}"
    best, focus, hits = 0.0, 0.0, []
    for c in components:
        t = terms(c)
        if not t:
            continue
        in_title = len(t & terms(title)) / len(t)
        if in_title >= (1.0 if len(t) <= 2 else 0.6):
            hits.append(c)
            best = max(best, 1.0)
            focus = max(focus, len(t & terms(title)) / max(1, len(terms(title))))
        elif covers(c, body):
            hits.append(c)
            best = max(best, 0.6)
    comp = min(1.0, best + 0.15 * max(0, len(hits) - 1)) if hits else 0.0
    dom = relevance(domain, f"{title} {body}") if domain else 0.0
    score = 0.35 * comp + 0.35 * min(1.0, dom / 0.5) + 0.20 * min(1.0, src.relevance / 0.6) + 0.10 * focus
    return PaperRank(round(score, 4), hits, round(focus, 3), dom, int(src.metadata.get("citation_count") or 0))


TIE = 0.05  # citations decide only between papers this close in relevance


def ranked(papers: list[Source], ranks: dict[str, PaperRank]) -> list[Source]:
    """Most relevant first. A paper ahead by TIE or more is never overtaken, however often the other is cited."""
    def key(s: Source):
        r = ranks[s.id]
        return (-math.floor(r.score / TIE), -math.log10(1 + r.citations), -r.score)
    return sorted(papers, key=key)


def select_papers(ordered: list[Source], ranks: dict[str, PaperRank], components: list[str], limit: int, min_domain: float = 0.0) -> list[Source]:
    """The best paper for each component first, so a foundational paper is never crowded out; then papers about the
    idea's own problem, by rank; papers that only share a method with it come last."""
    chosen: list[Source] = []
    for c in components:
        best = [s for s in ordered if c in ranks[s.id].components and s not in chosen]
        if best:
            # A title that is mostly the method's own name is where the method comes from.
            top = max(best, key=lambda s: (round(ranks[s.id].focus, 1), ranks[s.id].domain >= min_domain, ranks[s.id].score, ranks[s.id].citations))
            chosen.append(top)
    chosen += [s for s in ordered if s not in chosen and ranks[s.id].domain >= min_domain]
    chosen += [s for s in ordered if s not in chosen]
    keep = chosen[:limit]
    return [s for s in ordered if s in keep]


# ------------------------------------------------------------------ claims that name sources

ID_RE = re.compile(r"\bS(\d{1,3})\b")
SOURCE_ABSENCE_RE = re.compile(
    r"\b(lacks?|lacking|without|missing|absent|(?:does|do|did)n?'?t? not|doesn't|don't|didn't|fails? to|no (?:formal |explicit |rigorous )?|"
    r"not (?:\w+ ){0,2}?(?:provide|offer|include|have|give|prove|establish|address|support|cover|guarantee)\w*|only (?:addresses|covers|studies))\b",
    re.I)
_MISSING_PHRASE = re.compile(
    r"\b(?:lacks?|lacking|without|missing|(?:does|do|did) not (?:\w+ ){0,2}?(?:provide|offer|include|have|give|prove|establish|address|support|cover)\w*|"
    r"fails? to (?:\w+ )?)\s+(?:any |a |an |the )?(?P<x>[^.;,()]+)", re.I)
# Words that frame what a paper is said to lack rather than name it.
PAPER_FRAME = {stem(w) for w in "formal formally explicit explicitly rigorous rigorously guarantee guarantees guaranteed theoretical provable proof support existing prior work paper study approach method".split()}
PAPER_CLAIM_RE = re.compile(
    r"\b(prov(e|es|ed|en|ides?)|guarantee\w*|theorem\w*|bounds?|anytime.valid|type.?(i|1)\b|error control|coverage|run.length|unbiased|"
    r"consisten\w+|assum\w+|methodolog\w*|novel\w*|first\b|optimal\w*|converge\w*|valid\w*)\b", re.I)


def ids_in(claim: Claim) -> list[str]:
    return list(dict.fromkeys([*claim.source_ids, *(f"S{m}" for m in ID_RE.findall(claim.text))]))


def missing_phrase(text: str) -> str:
    m = _MISSING_PHRASE.search(text)
    return " ".join(m.group("x").split()[:8]) if m else ""


@dataclass
class Contradiction:
    source: Source
    phrase: str
    where: str  # "title", "abstract" or "another section"
    shown: str = ""  # the words there that say it


def _shown(want: set[str], text: str) -> str:
    """The words of `text`, in its own order and spelling, that match `want`."""
    words = [w for w in re.findall(r"[A-Za-z][\w\-\u2010-\u2015]*", text) if terms(w) & want]
    return " ".join(dict.fromkeys(words))


def contradicted_absence(claim: Claim, registry: EvidenceRegistry, others: list[Claim]) -> Contradiction | None:
    """Does a source this claim names already say what the claim says it lacks?"""
    if not is_absence(claim.text, strict=False) and not SOURCE_ABSENCE_RE.search(claim.text):
        return None
    for sid in ids_in(claim):
        src = registry.get(sid)
        if not src:
            continue
        # Only the clauses that say something is missing, not the ones that say what the source does.
        clauses = [c for c in re.split(r"[;,]|\bbut\b|\bwhile\b|\bwhereas\b|\bhowever\b", claim.text)
                   if SOURCE_ABSENCE_RE.search(c) or is_absence(c, strict=False)]
        for clause in clauses:
            want = {stem(w) for w in missing_terms(clause)} | terms(missing_phrase(clause))
            want = {w for w in want if w not in PAPER_FRAME and not re.fullmatch(r"s\d+", w)} - COMPONENT_GENERIC
            if not want:
                continue
            need = max(1, math.ceil(0.6 * len(want)))
            title = terms(clean_title(src.title))
            phrase = missing_phrase(clause) or " ".join(sorted(want))
            if len(want & title) >= need:
                return Contradiction(src, phrase, "title", _shown(want, clean_title(src.title)))
            body = f"{src.excerpt} {src.metadata.get('abstract') or ''}"
            hit = next((p for p in passages(body) if len(want & terms(p)) >= need), None)
            if hit:
                return Contradiction(src, phrase, "abstract", _shown(want, hit))
            for o in others:
                if o is claim or sid not in ids_in(o) or SOURCE_ABSENCE_RE.search(o.text) or is_absence(o.text, strict=False):
                    continue
                if len(want & terms(o.text)) >= need:
                    return Contradiction(src, phrase, "another section", _shown(want, o.text))
    return None


def short_title(src: Source, words: int = 9) -> str:
    t = clean_title(src.title).split()
    return " ".join(t[:words]) + ("…" if len(t) > words else "")


def full_text_read(src: Source, registry: EvidenceRegistry) -> bool:
    return src.id in registry.full_text


def resolve_contradiction(claim: Claim, c: Contradiction, registry: EvidenceRegistry, how_to_test: str = "") -> Claim:
    read = "Its full text was read." if full_text_read(c.source, registry) else \
        "Only its title and abstract were available, so what it proves or guarantees was not checked."
    where = {"title": "its title", "abstract": "its abstract", "another section": "another section of this report"}[c.where]
    said = f"\"{c.shown}\"" if c.shown else c.phrase.strip()
    text = (f"{HYPOTHESIS}any difference from \"{short_title(c.source)}\" ({c.source.id}) still has to be shown. An earlier draft said it lacks "
            f"{c.phrase.strip()}, but {where} mentions {said}. {read} How to test: read its method section and compare it with your proposal"
            + (f"; {how_to_test.strip().rstrip('.')}" if how_to_test else "") + ".")
    registry.flag("warning", f"Removed a claim that {c.source.id} lacks something, because {where} mentions it", claim.text)
    return Claim(text=text, label="UNVERIFIED", source_ids=[c.source.id],
                 note="A claim that this source lacks it was contradicted by the source itself or by the report.")


def check_paper_claim(claim: Claim, registry: EvidenceRegistry) -> Claim:
    """What a paper proves, guarantees or contributes needs its text. An abstract only supports what it says."""
    papers = [registry.get(i) for i in ids_in(claim)]
    papers = [p for p in papers if p and p.type == "paper"]
    if not papers or not PAPER_CLAIM_RE.search(claim.text) or claim.label == "NOT_FOUND":
        return claim
    c = claim.model_copy(deep=True)
    abstract_only = not any(full_text_read(p, registry) for p in papers)
    absence = bool(SOURCE_ABSENCE_RE.search(c.text)) or is_absence(c.text, strict=False)
    note = None
    if absence:
        c.label = "UNVERIFIED"
        note = "An abstract cannot show that a paper lacks something; only its full text could."
    elif abstract_only and c.label == "VERIFIED":
        support = registry.support(c.text, [p.id for p in papers])
        c.label = "INFERRED" if support >= 0.6 else "UNVERIFIED"
        note = "Only the abstract and metadata were available, so what the paper proves or guarantees was not checked."
    elif abstract_only:
        note = "Only the abstract and metadata were available, so what the paper proves or guarantees was not checked."
        if c.label == "INFERRED" and registry.support(c.text, [p.id for p in papers]) < 0.25:
            c.label = "UNVERIFIED"
    if note:
        c.note = "; ".join(filter(None, [c.note, note]))
    return c


# ------------------------------------------------------------------ novelty

NOVELTY_RE = re.compile(
    r"\b(novel(ty)?|uniquely|is unique|are unique|unique (combination|approach|framework|capability|feature)|unprecedented|first[- ](of[- ]its[- ]kind|ever)|"
    r"(is|are|be|was) the first|the first (to|framework|approach|system|study|method|platform|tool|time)|"
    r"no (prior|previous|existing|other) (work|research|stud\w+|solutions?|approach\w*|method\w*|paper\w*|products?|tools?)|"
    r"(has|have)(n't| not) (yet )?been (done|studied|explored|proposed|attempted|built|combined|addressed|demonstrated|shown|reported|integrated)|never been|new to the (field|literature)|"
    r"fills? (a|the|this) (gap|void)|(no|nobody|none) (else )?(has|have) (combined|built|done|proposed))\b", re.I)
NEGATED_NOVELTY = re.compile(r"\b(no|not|isn't|is not|nothing)\s+(\w+\s+)?(novel|unique|new)\b|\bno unique\b", re.I)
NOT_FOUND_PHRASE = "not found in the sources searched"


def claims_novelty(text: str) -> bool:
    return bool(NOVELTY_RE.search(text)) and not NEGATED_NOVELTY.search(text)


def soften(text: str) -> str:
    t = re.sub(r"\b(is|are) (genuinely |truly |entirely |completely )?novel\b", r"\1 " + NOT_FOUND_PHRASE, text, flags=re.I)
    t = re.sub(r"\buniquely\s+", "", t, flags=re.I)
    t = re.sub(r"\b(is|are) unique\b", r"\1 distinctive", t, flags=re.I)
    t = re.sub(r"\bunique\b", "distinctive", t, flags=re.I)
    t = re.sub(r"\bnovel\b", "new", t, flags=re.I)
    t = re.sub(r"\b(is|are|be|was) the first\b", r"\1 among the first", t, flags=re.I)
    t = re.sub(r"\bfills? (a|the|this) (gap|void)\b", "may address an open question", t, flags=re.I)
    return t


@dataclass
class Closest:
    source: Source
    name: str
    overlap: list[str] = field(default_factory=list)


def hedge_novelty(claim: Claim, closest: Closest | None, registry: EvidenceRegistry) -> Claim:
    if not claims_novelty(claim.text) or NOT_FOUND_PHRASE in claim.text.lower():
        return claim
    body = soften(claim.text.removeprefix(HYPOTHESIS)).rstrip(". ")
    if NOT_FOUND_PHRASE in body.lower():
        text = f"{HYPOTHESIS}{body}, which is not evidence that it is new."
    else:
        text = f"{HYPOTHESIS}{body}. This was {NOT_FOUND_PHRASE}, which is not evidence that it is new."
    ids = list(claim.source_ids)
    if closest:
        what = f"whether it already covers {', '.join(closest.overlap[:3])}" if closest.overlap else "how far it overlaps with your idea"
        text += f" Closest work found: {closest.name} ({closest.source.id}); check {what}."
        ids = list(dict.fromkeys([*ids, closest.source.id]))
    registry.flag("warning", "A novelty claim was rewritten as a hypothesis", claim.text)
    return Claim(text=text, label="UNVERIFIED", source_ids=ids,
                 note="Novelty can only be a hypothesis: a limited search cannot show that nothing similar exists.")


# ------------------------------------------------------------------ statistical guarantees

GUARANTEES: dict[str, tuple[str, str]] = {
    "arl": ("average run length", r"average run.length|\barl\b|in.control run.length"),
    "type_i": ("Type I error control", r"type.?(i|1)\b(?![iv])|false.alarm (rate|probability)|false.positive rate|family.?wise error|significance level"),
    "anytime": ("anytime-valid validity", r"anytime.valid|optional stopping|time.uniform|confidence sequences?|e.process\w*"),
    "coverage": ("confidence-interval coverage", r"\bcoverage\b|confidence intervals?|valid intervals?"),
    "fdr": ("false discovery rate control", r"false discovery rate|\bfdr\b"),
    "unbiased": ("unbiasedness", r"\bunbiased(ness)?\b"),
}
# Pairs that are easily confused and are not the same guarantee.
DISTINCT = {frozenset(p) for p in (("arl", "type_i"), ("arl", "coverage"), ("type_i", "fdr"), ("coverage", "type_i"), ("arl", "fdr"), ("arl", "anytime"))}


def guarantees_in(text: str) -> set[str]:
    return {k for k, (_, pat) in GUARANTEES.items() if re.search(pat, text, re.I)}


def stated_guarantees(idea: IdeaIn, components: list[str]) -> dict[str, set[str]]:
    """Which guarantee the submitter attaches to which method, read sentence by sentence."""
    text = " ".join(filter(None, [idea.description, idea.solution, idea.problem]))
    out: dict[str, set[str]] = {}
    # Clause by clause, so a guarantee is attached only to the method it is written next to.
    for clause in re.split(r"(?<=[.!?])\s+|\n+|[;:,]|\band\b", text):
        g = guarantees_in(clause)
        if not g:
            continue
        for c in components:
            if covers(c, clause):
                own = guarantees_in(c)  # "anytime-valid" is part of the method's name
                if g - own:
                    out.setdefault(c, set()).update(g - own)
    return out


def conflation(text: str, stated: dict[str, set[str]]) -> tuple[str, str, str] | None:
    """(method, stated guarantee, claimed guarantee) when text gives a method a different guarantee than the submitter did."""
    if re.search(r"\bdifferent (propert|guarantee)|\bnot the same\b|\bdistinct\b", text, re.I):
        return None  # a sentence that tells the two apart is not a conflation
    said = guarantees_in(text)
    for method, gs in stated.items():
        if not covers(method, text, 0.6) and not covers(method, text, 0.5):
            continue
        for claimed in said - gs - guarantees_in(method):
            for g in gs:
                if frozenset((g, claimed)) in DISTINCT:
                    return method, GUARANTEES[g][0], GUARANTEES[claimed][0]
    return None


def conflation_note(found: tuple[str, str, str]) -> str:
    method, stated, claimed = found
    return (f"Your submission states {stated} for {method}; {claimed} is a different guarantee, and this report did not check "
            "that the method provides it.")


def guarantee_facts(stated: dict[str, set[str]]) -> list[str]:
    return [f"your proposal gives {m} a guarantee of {' and '.join(GUARANTEES[g][0] for g in sorted(gs))}" for m, gs in stated.items()]


# ------------------------------------------------------------------ the submitter's commitments

MODEL_WORDS = ("free", "paid", "pay", "subscription", "commission", "cashback", "cash back", "refund", "advertis", "ads", "freemium", "premium",
               "donation", "grant", "sponsor", "marketplace", "guarantee", "membership", "revenue share", "royalt", "licen", "tuition",
               "fee", "discount", "deposit", "insurance", "loan", "equity")
CONSTRAINT_RE = re.compile(
    r"\b(within \d+\s*(days?|weeks?|months?|hours?)|\d+\s*[–-]\s*\d+\s*(minute|min|second|hour)s?|\d+\s*(minute|min|day|week|month)s?\b|"
    r"regional.language\w*|vernacular|offline|low.(cost|bandwidth|income)|affordable|only\b[^.,;]{0,30}|without\b[^.,;]{0,30}|"
    r"no (?!one\b)\w+(?: \w+)?|must\b[^.,;]{0,40}|open.source|privacy|on.device|non.profit|not.for.profit)", re.I)


def _model_words(text: str) -> set[str]:
    low = text.lower()
    return {w for w in MODEL_WORDS if re.search(rf"\b{re.escape(w)}", low)}


def _figures(text: str) -> set[str]:
    out = {re.sub(r"[^\d.]", "", m.group(0)) for m in AMOUNT_RE.finditer(text)}
    out |= {m.group("num") + "%" for m in PERCENT_RE.finditer(text)}
    return {f for f in out if f}


@dataclass
class Commitments:
    statements: list[str]  # the submitter's own sentences about money and constraints, verbatim
    words: set[str]
    figures: set[str]
    halves: bool  # the submission says "half" in words

    def short(self) -> str:
        return " ".join(self.statements)[:220]


def commitments(idea: IdeaIn) -> Commitments:
    text = " ".join(filter(None, [idea.title, idea.description, idea.problem, idea.audience, idea.solution]))
    # Sentence by sentence, field by field: a field without a final full stop must not run into the next.
    sents = [s.strip() for f in (idea.description, idea.solution, idea.problem) if f
             for s in re.split(r"(?<=[.!?])\s+|\n+", f) if s.strip()]
    money = [s for s in sents if AMOUNT_RE.search(s) or PERCENT_RE.search(s) or _model_words(s) & {"pay", "paid", "free", "fee", "subscription",
                                                                                                     "commission", "cashback", "cash back", "split"}]
    rest = [s for s in sents if s not in money and CONSTRAINT_RE.search(s)]
    return Commitments(statements=list(dict.fromkeys([*money, *rest]))[:3], words=_model_words(text), figures=_figures(text),
                       halves=bool(re.search(r"\bhalf\b", text, re.I)))


def changes_plan(text: str, c: Commitments) -> str | None:
    """Why this recommendation changes, rather than extends, the submitted plan; None when it does not."""
    if not c.statements:
        return None
    new_words = _model_words(text) - c.words - {"pay", "paid", "fee"}
    new_figures = _figures(text) - c.figures
    if re.search(r"\bhalf\b|\b50 ?%", text, re.I) and not c.halves and "50%" not in c.figures and new_words:
        new_figures.add("half")
    why = []
    if new_words:
        why.append("introduces " + ", ".join(sorted(new_words)))
    if new_figures:
        why.append("uses figures not in your submission (" + ", ".join(sorted(new_figures)) + ")")
    if not why:
        return None
    # Only a change to money or to how the offer works counts; new technical words do not.
    return "; ".join(why)


EXTENSION = "Extension beyond your submission: "


def mark_extension(text: str, why: str) -> str:
    if text.startswith(EXTENSION):
        return text
    return f"{EXTENSION}{text} ({why}; your own plan is unchanged)"


# ------------------------------------------------------------------ the four kinds of statement

KIND_PREFIX = {
    "submission": "From your submission: ",
    "evidence": "Evidence: ",
    "assumption": "Assumption: ",
    "recommendation": "Recommendation: ",
}
KNOWN_PREFIXES = (*KIND_PREFIX.values(), HYPOTHESIS, "Documented need: ", "Potential opportunity: ", EXTENSION)
RECOMMEND_RE = re.compile(
    r"^(start|run|pilot|test|build|focus|partner|consider|prioriti[sz]e|validate|interview|launch|define|"
    r"measure|compare|read|check|collect|publish|release|avoid|recruit|survey|narrow|decide|keep the)\b(?!\s+(is|are|was|were|has|have)\b)|"
    r"\b(should|recommend\w*|it would be (wise|worth)|is worth|would benefit|next step)\b", re.I)


# Words that make a statement about other work or the market rather than about the idea itself.
MARKET_RE = re.compile(r"\b(competitors?|rivals?|existing|alternatives?|incumbents?|prior work|literature|market|other (tools|products|platforms|apps|services))\b", re.I)
ADVICE_START_RE = re.compile(r"^(worth testing|next step|a good first step|we recommend|it is worth)\b|^(start|run|pilot|test|focus|partner|"
                             r"prioriti[sz]e|validate|interview|launch|measure|compare|check|survey|narrow|avoid)\s+(with|by|on|a|an|the|whether|how|if|your|one|two|small)\b", re.I)
ABOUT_IDEA_RE = re.compile(r"^(the|this|your) (proposal|proposed|idea|project|framework|platform|concept|study|research|app|product|service|system)\b|^it (combines|aims|uses|offers|targets|proposes)\b", re.I)


def submission_overlap(text: str, submission: str) -> float:
    t = terms(text)
    return len(t & terms(submission)) / len(t) if t else 0.0


def classify(claim: Claim, submission: str, registry: EvidenceRegistry, hint: str = "") -> str:
    if hint.startswith("!"):  # set by our own code, which knows where the statement came from
        return hint[1:]
    usable = [s for s in claim.source_ids if registry.get(s)]
    body = claim.text
    if ADVICE_START_RE.match(body):  # advice stays advice even when it cites a source
        return "recommendation"
    if usable and claim.label in ("VERIFIED", "INFERRED") and not registry.is_self_claim(body):
        return "evidence"
    if RECOMMEND_RE.search(body) or hint == "recommendation":
        return "recommendation"
    if MARKET_RE.search(body):  # a statement about what else exists is never just a restatement
        return "assumption"
    about_idea = registry.is_self_claim(body) or hint == "submission" or bool(ABOUT_IDEA_RE.match(body))
    if not usable and about_idea and submission_overlap(body, submission) >= 0.4:
        return "submission"
    if not usable and submission_overlap(body, submission) >= 0.6:
        return "submission"
    return "assumption"


def apply_kind(claim: Claim, submission: str, registry: EvidenceRegistry, hint: str = "") -> Claim:
    # Search results ("not found among the sources searched") are already plain about what they are.
    if claim.label == "NOT_FOUND" or claim.text.startswith(KNOWN_PREFIXES) or re.search(r"sources searched|pages retrieved", claim.text, re.I):
        return claim
    kind = classify(claim, submission, registry, hint)
    c = claim.model_copy(deep=True)
    c.text = KIND_PREFIX[kind] + c.text[0].upper() + c.text[1:] if c.text else c.text
    if kind == "submission":
        c.label = "INFERRED"
        c.note = "; ".join(filter(None, [c.note, "Restates your submission; not checked against sources."]))
    elif kind == "assumption" and c.label in ("VERIFIED", "INFERRED"):
        c.label = "UNVERIFIED"
        c.note = "; ".join(filter(None, [c.note, "A judgement with no cited source, so treat it as an assumption to check."]))
    elif kind == "recommendation" and c.label == "VERIFIED":
        c.label = "INFERRED"
    return c
