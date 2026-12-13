"""Stage 1: turn the submission into a structured idea profile and search plan."""

from __future__ import annotations

import logging
import re
from typing import Any

from ..llm.client import LLMClient, LLMError
from ..config import get_settings
from ..llm.prompts import CONTRIBUTIONS_ASK, GROUND_RULES, LLMProfile, LLMProfileV2, understanding_prompt
from ..schemas import Contribution, IdeaIn, IdeaProfile, SearchQueries
from .components import method_components, with_components
from . import relevance as rel
from .ideatype import GUIDES, kind_of
from .text import content_terms, keywords

log = logging.getLogger("concept_desk.understanding")

CATEGORY_TERMS: dict[str, list[str]] = {
    "software": ["software tool", "application"],
    "ai_ml": ["machine learning", "AI assistant"],
    "saas": ["SaaS platform", "web service"],
    "research": ["research method", "study"],
    "hardware": ["device", "hardware prototype"],
    "social_impact": ["nonprofit tool", "community platform"],
    "consumer": ["consumer app", "mobile app"],
    "other": ["tool"],
}

CATEGORY_LABEL = {
    "software": "Software",
    "ai_ml": "AI/ML",
    "saas": "SaaS",
    "research": "Research",
    "hardware": "Hardware",
    "social_impact": "Social impact",
    "consumer": "Consumer product",
    "other": "Other",
}


def _first_sentence(text: str) -> str:
    m = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)
    return m[0] if m else text


LEAD_VERBS = {
    "turns", "turn", "builds", "build", "sends", "send", "gives", "give", "makes", "lets", "helps", "tells", "creates",
    "create", "allows", "provides", "provide", "uses", "actually", "said", "simply", "easily", "automatically", "quickly",
}


def _feature_phrases(idea: IdeaIn, limit: int = 6) -> list[str]:
    """Split the description/solution into short clauses and keep the meaningful ones."""
    text = " ".join(filter(None, [idea.solution, idea.description]))
    clauses = re.split(r"[.;:\n]|,\s|\band\b|\bwith\b|\bthat\b|\bwhich\b|\bso\b", text)
    out: list[str] = []
    for c in clauses:
        terms = [t for t in content_terms(c) if t not in LEAD_VERBS]
        if 2 <= len(terms) <= 8:
            phrase = " ".join(terms[:4])
            words = set(phrase.split())
            if not any(words <= set(o.split()) or set(o.split()) <= words for o in out):
                out.append(phrase)
        if len(out) >= limit:
            break
    if len(out) < 3:
        out += [k for k in keywords(text, 6) if k not in out][: 3 - len(out)]
    return out


def heuristic_profile(idea: IdeaIn) -> IdeaProfile:
    full = " ".join(filter(None, [idea.title, idea.description, idea.problem, idea.solution, idea.audience, idea.pdf_notes]))
    kws = keywords(full, 12)
    singles = [k for k in kws if " " not in k]
    top = kws[:4]
    cat_terms = CATEGORY_TERMS.get(idea.category, ["tool"])
    core = " ".join(singles[:3]) or idea.title

    web = list(
        dict.fromkeys(
            [
                idea.title,
                f"{core} {cat_terms[0]}",
                f"{' '.join(top[:2])} app",
                f"{idea.title} alternatives",
                f"best {' '.join(singles[:2])} tools",
            ]
        )
    )
    github = list(dict.fromkeys([" ".join(singles[:2]), " ".join(singles[1:3]), " ".join(singles[:1] + singles[2:3])]))
    academic = list(dict.fromkeys([" ".join(singles[:3]), " ".join(kws[:2]), " ".join(content_terms(idea.problem or idea.description)[:4])]))

    comps = _components(idea)
    contributions = _heuristic_contributions(idea, comps)
    features, academic = with_components(_feature_phrases(idea), [q for q in academic if q.strip()], comps, _anchor(kws, comps), first=True)
    return IdeaProfile(
        core_problem=idea.problem or _first_sentence(idea.description),
        proposed_solution=idea.solution or idea.description,
        target_audience=idea.audience or "Not specified in the submission.",
        main_functionality=_first_sentence(idea.solution or idea.description),
        key_features=features,
        technical_requirements=[t.strip() for t in (idea.tech_preferences or "").split(",") if t.strip()],
        keywords=kws,
        alternative_terms=cat_terms,
        competing_categories=[f"{CATEGORY_LABEL.get(idea.category, 'Other')} products for {' '.join(singles[:2])}"],
        search_queries=SearchQueries(
            web=[q for q in web if q.strip()],
            github=[q for q in github if q.strip()],
            academic=[q for q in academic if q.strip()],
        ),
        generated_by="heuristic",
        idea_type=kind_of(idea),
        contributions=contributions,
    )


def _distinct(queries: list[str]) -> list[str]:
    """Drop repeats and unfilled placeholders."""
    out: dict[str, str] = {}
    for q in queries:
        if q.strip() and not re.search(r"[<>{}]", q):
            out.setdefault(" ".join(q.lower().split()), q.strip())
    return list(out.values())


def _heuristic_contributions(idea: IdeaIn, comps: list[str]) -> list[Contribution]:
    """Without a model: the idea's own statement of what it does, then its named methods."""
    lead = _first_sentence(idea.solution or idea.description)[:200]
    out = [Contribution(id="C1", text=lead, kind="capability", essential=True)]
    for i, c in enumerate(comps[:4], start=1):
        out.append(Contribution(id=f"C1.{i}", text=c, kind="component", essential=False, parent="C1"))
    return out


def contributions_from(raw: list, idea: IdeaIn) -> list[Contribution]:
    """The model's core contributions (C1, C2 ...) with their supporting components (C1.1, C1.2 ...).

    No fixed limit on how many are core: the hierarchy is what keeps the coverage measure honest,
    because a supporting component only counts towards the core contribution it serves."""
    out: list[Contribution] = []
    seen: set[str] = set()

    def clean(text: Any) -> str:
        return " ".join(str(text or "").split())[:200]
    for c in raw[:8]:
        text = clean(getattr(c, "text", ""))
        if len(text) < 4 or text.lower() in seen:
            continue
        seen.add(text.lower())
        cid = f"C{sum(x.parent is None for x in out) + 1}"
        out.append(Contribution(id=cid, text=text, kind=getattr(c, "kind", "capability"), essential=True))
        n = 0
        for part in list(getattr(c, "supporting", []) or [])[:6]:
            part = clean(part)
            if len(part) < 3 or part.lower() in seen:
                continue
            seen.add(part.lower())
            n += 1
            out.append(Contribution(id=f"{cid}.{n}", text=part, kind="component", essential=False, parent=cid))
    return out or _heuristic_contributions(idea, _components(idea))


def with_contribution_queries(queries: SearchQueries, raw: list, kind: str) -> SearchQueries:
    """Targeted searches for the essential contributions, first in line within the same budgets."""
    targeted = [" ".join(str(getattr(c, "query", "") or "").split())[:80] for c in raw]
    targeted = [q for q in targeted if len(q) >= 6][:2]
    if not targeted:
        return queries
    if kind == "research":
        queries.academic = _distinct([*targeted, *queries.academic])[:4]
    else:
        queries.web = _distinct([*queries.web[:1], *targeted, *queries.web[1:]])[:6]
        queries.academic = _distinct([*queries.academic[:2], *targeted[:1], *queries.academic[2:]])[:4]
    return queries


def _components(idea: IdeaIn) -> list[str]:
    text = " ".join(filter(None, [idea.description, idea.solution, idea.problem, getattr(idea, "pdf_notes", None)]))
    return method_components(text, exclude=idea.title)


def refine(idea, profile):
    """Keep submitted text intact; separate method searches from visible capabilities."""
    text = "\n".join(filter(None, [idea.description, idea.problem, idea.solution, idea.pdf_notes]))
    lines = [s.strip() for s in re.split(r"[\n;]|(?<=[.!?])\s+", text) if s.strip()]
    profile.validation_requirements = [s for s in lines if rel.INSTRUCTION.match(s) or
                                       re.search(r"\b(?:needs?|requires?) (?:further )?(?:testing|validation)\b", s, re.I)]
    profile.constraints = [s for s in lines if s not in profile.validation_requirements and
                           re.search(r"\b(?:shall|must|cannot|limited to|at most|no more than)\b", s, re.I)]
    methods = [x for x in _components(idea) if rel.method(x)]
    profile.research_methods = methods if profile.idea_type == "research" else []
    profile.mechanisms = list(dict.fromkeys([x for x in profile.technical_requirements if rel.method(x)]
                                            + ([] if profile.research_methods else methods)))
    profile.key_features = [x for x in profile.key_features if rel.method(x) and
                            x not in profile.constraints + profile.validation_requirements and
                            (profile.idea_type == "research" or x not in methods)]
    rel.plan(idea.title, profile.search_queries, profile)


def _anchor(keywords: list[str], comps: list[str]) -> str:
    joined = " ".join(comps).lower()
    return next((k for k in keywords if k.lower() not in joined and len(k) > 2), "")


async def build_profile(idea: IdeaIn, llm: LLMClient) -> tuple[IdeaProfile, str | None]:
    """Return (profile, warning). Falls back to the heuristic profile if the LLM fails."""
    if not llm.enabled:
        return heuristic_profile(idea), None
    try:
        v2 = get_settings().evaluation_engine in ("v2", "qualitative")
        prompt = understanding_prompt(idea.model_dump(exclude_none=True), "\n".join(f"- {k}: {g.searches}" for k, g in GUIDES.items()))
        out = await llm.generate(GROUND_RULES, prompt + (CONTRIBUTIONS_ASK if v2 else ""), LLMProfileV2 if v2 else LLMProfile, task="understand")
    except LLMError as exc:
        log.warning("understanding stage fell back to heuristics: %s", type(exc).__name__)
        return heuristic_profile(idea), f"The language model could not structure the idea ({exc}); keyword extraction was used instead."
    base = heuristic_profile(idea)
    q = out.search_queries
    comps = _components(idea)
    # Always also search the submitter's own title, not just the model's rewording.
    queries = SearchQueries(
        web=_distinct([idea.title, *q.web, *out.alternative_terms[:2], *base.search_queries.web])[:6],
        github=_distinct(q.github or base.search_queries.github)[:4],
        academic=_distinct([*q.academic, *base.search_queries.academic])[:4],
    )
    features, queries.academic = with_components(out.key_features, _distinct([*q.academic, *base.search_queries.academic]), comps,
                                                 _anchor(out.keywords or base.keywords, comps))
    raw = list(getattr(out, "contributions", []) or [])
    kind = kind_of(idea, out.idea_type)
    if v2:
        queries = with_contribution_queries(queries, raw, kind)
    return (
        IdeaProfile(
            **{**out.model_dump(exclude={"search_queries", "contributions"}), "key_features": features,
               "contributions": contributions_from(raw, idea) if v2 else [], "idea_type": kind_of(idea, out.idea_type),
               **({"target_audience": idea.audience} if idea.audience else {})},
            search_queries=queries,
            generated_by="llm",
        ),
        None,
    )
