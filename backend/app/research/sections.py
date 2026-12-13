"""The five qualitative sections that replace numerical scores (methodology q1).

The synthesis call writes them from the evidence digest; this module checks every part against the retrieved
sources before anything reaches the report:

- evidence must name a source in the digest; a quote counts only if it is found in that source's own text;
- a source's role is checked against the interpret call's per-source comparison and the competitor's kind:
  sharing a domain, words or one technique never makes a direct competitor (the three-level consistency rule);
- sentences that claim the idea is novel, first, unique or publishable, that grade it (high/low, scores), or that
  say something does not exist when a retrieved source shows it, are removed, and the removal is noted;
- ids cited in the text that are not in the digest are removed;
- failed searches become a stated limitation: insufficient evidence, never confirmed absence.

When no language model answers, the sections are written from the retrieved data alone and say so.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..schemas import QualitativeSection, SectionEvidence, SolutionComparison, Source
from ..llm.prompts import POTENTIAL_LENS, sections_ask
from .evaluation import direct_ok
from . import provenance, relevance

TITLES = {
    "originality": "Originality",
    "existing_work": "Existing work and similarity",
    "differentiation": "Differentiation",
    "feasibility": "Technical feasibility",
    "potential": {"research": "Research potential", "commercial": "Commercial potential", "social": "Social potential"},
}
ORDER = ("originality", "existing_work", "differentiation", "feasibility", "potential")
OVERCLAIM_RE = re.compile(r"\b(novel(ty)?|first[- ](of[- ]its[- ]kind|to)|the first\b(?! (?:prototype|iteration|pilot|experiment|version|trial|step)\b(?! (?:ever|to|in the world)))|unique(ly)?|unprecedented|ground-?breaking|"
                          r"revolutionary|no (one|other|existing|prior|similar)\b|nothing (like|similar)|has never been|never been (done|built)|"
                          r"publishable|publication[- ]worthy|worthy of publication)", re.I)
GRADE_RE = re.compile(r"\b((very\s+|fairly\s+|relatively\s+)?(high|medium|moderate|low)\s+(novelty|originality|feasibility|potential|similarity|"
                      r"differentiation)|(novelty|originality|feasibility|potential|similarity|differentiation)\s+(is|was|of)\s+(very\s+)?"
                      r"(high|medium|moderate|low)\b|(score[sd]?|rated|rating|grade[sd]?)\s+(of\s+|at\s+)?\d|\d+\s*(/|out of)\s*(10|100|5)\b)", re.I)
# "Competitor X lacks Y": the sources are excerpts, so a lack is never established (GROUND_RULES)
LACK_RE = re.compile(r"\b(lacks?|lacking|does not (offer|support|provide|have|include)|doesn't (offer|support|provide|have|include)|"
                     r"do not (offer|support|provide|have|include)|without (any )?(formal|statistical|support))\b", re.I)
CUT_RE = re.compile(r",?\s+(but|while|whereas|although|yet)\s+|;\s+", re.I)
ID_RE = re.compile(r"\bS\d{1,3}\b")
SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])")


@dataclass
class Checks:
    sources: dict[str, Source]
    allowed: set[str]  # ids in the digest
    comparisons: list[SolutionComparison]
    competitor_kind: dict[str, str]  # source id -> direct | indirect | adjacent | alternative
    paper_relationship: dict[str, str]  # source id -> direct | background
    quote_found: Callable[[str, str], bool]
    contradicted: Callable[[str], Source | None]  # a source that shows what an absence claim says is missing
    searches_worked: dict[str, float]
    failed_searches: list[str]
    lens: str  # research | commercial | social
    kind: str  # research | software | ... (the idea type)
    removed: list[str] = field(default_factory=list)  # what was taken out, for the validation notes
    full_text: dict[str, str] = field(default_factory=dict)


def potential_lens(category: str, kind: str) -> str:
    if category == "research" or kind == "research":
        return "research"
    if category == "social_impact":
        return "social"
    return "commercial"


def title_of(key: str, lens: str) -> str:
    t = TITLES[key]
    return t[lens] if isinstance(t, dict) else t


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


# ------------------------------------------------------------------ roles


def role_for(sid: str, said: str, ck: Checks) -> tuple[str, str | None]:
    """The role the evidence supports, and a note when it differs from what the model said."""
    comp = next((c for c in ck.comparisons if c.source_id == sid), None)
    ov = comp.overlap if comp else {}
    g = lambda k: ov.get(k) or 0  # noqa: E731
    src = ck.sources.get(sid)
    typ = comp.type if comp else ("product" if sid in ck.competitor_kind else "paper" if src and src.type == "paper"
                                  else "repository" if src and src.type == "github" else "web")
    is_product = typ == "product" or sid in ck.competitor_kind
    kind = ck.competitor_kind.get(sid, "")
    shares = bool(comp and comp.covers) or g("problem") >= 2 or g("contribution") >= 2 or g("capability") >= 2

    if said == "direct competitor":
        if is_product and (kind == "direct" or (not kind and comp and direct_ok(kind, ov, False))):
            return said, None
        if typ == "paper" and ck.paper_relationship.get(sid) != "background" and comp and direct_ok("", ov, True) and g("problem") >= 3:
            return said, None
        better = "partial overlap" if (shares or kind in ("direct", "indirect")) else (
            "transferable research" if typ in ("paper", "repository") and g("methodology") >= 2 else "background")
        return better, "the source's own text and comparison do not show it doing the same core job"
    if said == "partial overlap":
        if shares or kind in ("direct", "indirect") or (typ == "paper" and ck.paper_relationship.get(sid) == "direct"):
            return said, None
        if typ in ("paper", "repository") and g("methodology") >= 2:
            return "transferable research", "it shares a method, not part of the idea itself"
        return "background", "no shared contribution or feature was found in its text"
    if said == "transferable research":
        if is_product and not typ == "repository":
            return ("partial overlap" if shares else "background"), "a product, not research or code to reuse"
        return said, None
    return said, None


# ------------------------------------------------------------------ text checks


def _clean_text(text: str, ck: Checks, where: str, lack: bool = True) -> str:
    """Removes overclaims, grades, contradicted absence claims and unknown ids, sentence by sentence."""
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    keep = []
    for sent in SENT_RE.split(text):
        if OVERCLAIM_RE.search(sent) and not re.search(r"\b(not|cannot|can't|no evidence|would need|do not|does not)\b", sent, re.I):
            ck.removed.append(f"{where}: removed a claim of novelty or publication-worthiness the searches cannot support: {sent[:160]}")
            continue
        if GRADE_RE.search(sent):
            ck.removed.append(f"{where}: removed a rating-like statement: {sent[:160]}")
            continue
        if lack and LACK_RE.search(sent) and ID_RE.search(sent):  # limitations may say what a source does not show
            head = CUT_RE.split(sent)[0]
            if head != sent and len(head) >= 30 and not LACK_RE.search(head):
                ck.removed.append(f"{where}: cut a claim that a source lacks something (only excerpts were read): {sent[:160]}")
                sent = head.rstrip(" ,;") + "."
            else:
                ck.removed.append(f"{where}: removed a claim that a source lacks something (only excerpts were read): {sent[:160]}")
                continue
        src = ck.contradicted(sent)
        if src is not None:
            ck.removed.append(f"{where}: removed a claim that something does not exist, because {src.id} shows it: {sent[:160]}")
            continue
        bad = [i for i in ID_RE.findall(sent) if i not in ck.allowed]
        for i in bad:
            sent = re.sub(rf"\s*\(?\b{i}\b\)?", "", sent)
        keep.append(sent.strip())
    # Only collapse identical sentences, including identical citation IDs.
    return " ".join(dict.fromkeys(s for s in keep if s))


def _list(items: Any, ck: Checks, where: str, limit: int, lack: bool = True) -> list[str]:
    out = []
    for x in list(items or [])[: limit + 2]:
        t = _clean_text(str(x), ck, where, lack)
        if t and t not in out:
            out.append(t)
    return out[:limit]


def _evidence(items: Any, ck: Checks, where: str) -> list[SectionEvidence]:
    out: list[SectionEvidence] = []
    seen = set()
    for e in list(items or [])[:6]:
        sid = str(_get(e, "source_id", "")).strip()
        if sid not in ck.allowed or sid not in ck.sources or sid in seen:
            if sid and sid not in seen:
                ck.removed.append(f"{where}: dropped evidence citing {sid}, which is not among the sources given")
            continue
        seen.add(sid)
        role, note = role_for(sid, str(_get(e, "role", "background")), ck)
        quote = " ".join(str(_get(e, "quote", "") or "").split())
        checked = bool(quote) and ck.quote_found(quote, sid)
        src = ck.sources[sid]
        shows = _clean_text(str(_get(e, "shows", "")), ck, where)
        shows_original = shows
        origin = src.metadata.get("origin") or provenance.origin(src)
        supported = relevance.support(shows, relevance.witnesses(src, ck.full_text.get(sid, "")))
        if not supported:
            ck.removed.append(f"{where}: {sid} did not establish the full statement. Check the source before relying on it.")
            shows = "Unconfirmed hypothesis: " + (shows or "the relevance of this source needs review.")
        elif origin == "vendor":
            shows = "Provider claim (not independently verified): " + shows
        elif src.type == "web" and origin == "unclear":
            shows = "Reported by this page (independence unclear): " + shows
        # A real quotation can still be about a different finding. A supported
        # paraphrase stands on its source ID without an unrelated quotation.
        if checked and supported and not relevance.support(shows_original, [quote]):
            quote = ""
            checked = False
        out.append(SectionEvidence(source_id=sid, role=role, shows=shows, quote=quote if checked else "",  # type: ignore[arg-type]
                                   provenance=origin, support=("excerpt" if checked else "paraphrase") if supported else "uncertain",
                                   quote_checked=checked, role_note=note))
    return out[:5]


def _search_limits(ck: Checks, key: str) -> list[str]:
    out = []
    worked = ck.searches_worked
    weak = [k for k, v in worked.items() if v < 1]
    if key in ("originality", "existing_work", "differentiation") and weak:
        parts = ", ".join(f"{'web' if k == 'web' else 'paper'} searches {round(worked[k] * 100)}% worked" for k in weak)
        out.append(f"Not every search worked ({parts}), so a closer match may exist: this is insufficient evidence, not confirmed absence.")
    if key in ("originality", "existing_work") and ck.kind == "research":
        out.append("Papers were judged from their titles and abstracts only, not their full text.")
    return out


# ------------------------------------------------------------------ building


def from_model(raw: Any, ck: Checks, demonstrated_hint: str = "") -> list[QualitativeSection]:
    out = []
    previous_actions = set()
    for key in ORDER:
        sec = _get(raw, key)
        if sec is None:
            continue
        where = title_of(key, ck.lens)
        assessment = _clean_text(_get(sec, "assessment", ""), ck, where)
        if not assessment:
            continue
        limits = _list(_get(sec, "limitations"), ck, where, 3, lack=False)
        for extra in _search_limits(ck, key):
            if extra not in limits:
                limits.append(extra)
        if not limits:  # every section says what its evidence cannot show
            limits.append("Based on the retrieved excerpts and abstracts only; the full pages and papers were not read, so details may differ.")
        qs = QualitativeSection(key=key, title=where, assessment=assessment,  # type: ignore[arg-type]
                                evidence=_evidence(_get(sec, "evidence"), ck, where),
                                limitations=limits, recommendations=_list(_get(sec, "recommendations"), ck, where, 3))
        # Retain a repeated step when it is the only actionable guidance here.
        distinct = [a for a in qs.recommendations if a not in previous_actions]
        if distinct:
            qs.recommendations = distinct
        previous_actions.update(qs.recommendations)
        uncertain = [e.source_id for e in qs.evidence if e.support == "uncertain"]
        if uncertain:
            qs.limitations.insert(0, "Treat details attributed to " + ", ".join(uncertain) +
                                   " as hypotheses. The available text does not establish every detail.")
        if key == "originality":
            qs.proposed = _clean_text(_get(sec, "proposed", ""), ck, where) or None
            qs.demonstrated = _clean_text(_get(sec, "demonstrated", ""), ck, where) or "Nothing demonstrated yet, according to the submission."
        out.append(qs)
    return out


def from_evidence(ck: Checks, *, proposed: str, competitors: list[Any], papers: list[Any], factors: list[Any], why: str) -> list[QualitativeSection]:
    """Written from the retrieved data alone, when no language model answered. Says so in every section."""
    note = f"Written from the retrieved data alone, without a language model ({why}). Run it again later for the full analysis."
    best = [c for c in ck.comparisons if c.source_id in ck.sources][:4]
    ev = []
    for c in best:
        said = "direct competitor" if ck.competitor_kind.get(c.source_id) == "direct" else "partial overlap"
        role, _ = role_for(c.source_id, said, ck)
        ev.append(SectionEvidence(source_id=c.source_id, role=role, shows=ck.sources[c.source_id].title[:140]))  # type: ignore[arg-type]
    if not ev:
        for c in competitors[:3]:
            sid = c.source_ids[0]
            if sid in ck.sources:
                ev.append(SectionEvidence(source_id=sid, role="partial overlap", shows=c.description.text[:200]))
        for p in papers[:2]:
            if p.source_id in ck.sources:
                ev.append(SectionEvidence(source_id=p.source_id, role="background" if p.relationship != "direct" else "partial overlap",
                                          shows=p.title[:200]))
    names = ", ".join(f"{ck.sources[e.source_id].title[:60]} ({e.source_id})" for e in ev[:3])
    found = (f"The closest sources found were {names}." if ev else "No closely related products, papers or repositories were found "
             "in the sources searched.")
    lim = _search_limits(ck, "existing_work") + [note]
    secs = [
        QualitativeSection(key="originality", title=title_of("originality", ck.lens), written_by="evidence",
                           assessment=f"Originality was not assessed without a language model. {found} Compare the idea with them directly.",
                           proposed=proposed or None, demonstrated="Not assessed.", evidence=ev[:3], limitations=lim),
        QualitativeSection(key="existing_work", title=title_of("existing_work", ck.lens), written_by="evidence", assessment=found,
                           evidence=ev, limitations=lim, recommendations=["Read the closest sources in full and note what each does and does not do."]),
        QualitativeSection(key="differentiation", title=title_of("differentiation", ck.lens), written_by="evidence",
                           assessment="Differentiation was not assessed without a language model.", limitations=[note]),
        QualitativeSection(key="feasibility", title=title_of("feasibility", ck.lens), written_by="evidence",
                           assessment=("Known difficulties for ideas of this kind: " + "; ".join(f"{_get(f, 'name')}" for f in factors[:5]) + "."
                                       if factors else "Technical feasibility was not assessed without a language model."),
                           limitations=[note]),
        QualitativeSection(key="potential", title=title_of("potential", ck.lens), written_by="evidence",
                           assessment=f"{title_of('potential', ck.lens)} was not assessed without a language model.", limitations=[note]),
    ]
    return secs


def sections_ask_for(lens: str) -> str:
    return sections_ask(POTENTIAL_LENS.get(lens, POTENTIAL_LENS["commercial"]))
