"""Five-level scores from written rules.

Each score is one of five levels (10, 30, 50, 70, 90). The rules below are judgements made
in advance, not measurements: nothing here has been validated statistically, and nothing
predicts success. A score is withheld when the evidence cannot justify it. In particular,
not finding something never raises or lowers a score.

Confidence says how far the evidence behind a score can be trusted. It measures how complete
the evidence is, not whether the searches ran. It is the weighted mean of seven parts, each 0 to 1:

    components    0.25  share of the idea's named parts (methods, features) that the score's sources cover
    quality       0.20  how reliable each source is (QUALITY below)
    independence  0.15  number of different sites or authors, full marks at four
    relevance     0.15  how closely the sources match the idea, full marks at 0.6
    consistency   0.10  share of the evidence that points the same way
    full_text     0.10  share of the sources whose full text was read, not just an excerpt or abstract
    searches      0.05  share of the planned searches that worked

High is 0.75 or more, medium 0.5 or more. With fewer than three independent sources it can
be medium at most, and with one it is low. If the sources cover fewer than half of the idea's
parts it can be medium at most, and with under a quarter it is low. If any planned search for
the score failed, confidence drops one level, and to low if fewer than half worked.
"""

from __future__ import annotations

from statistics import mean

from ..schemas import Claim, Competitor, FeasibilityFactor, FeatureComparison, Paper, ProviderStatus, Repo, Score, Source
from .feasibility import BUSINESS_FACTOR_RE, Rule
from .text import registrable_domain

DISCLAIMER = ("A rough five-level judgement (10, 30, 50, 70 or 90) from written rules. It has not been statistically validated. "
              "Not a probability or a prediction of success.")
WEIGHTS = {"components": 0.25, "quality": 0.20, "independence": 0.15, "relevance": 0.15, "consistency": 0.10, "full_text": 0.10, "searches": 0.05}
QUALITY = {"full page read": 1.0, "paper in two indexes": 1.0, "paper": 0.9, "repository": 0.8, "page opened": 0.6, "not opened": 0.4, "unreachable": 0.1}
CONFIDENCE_RULE = ("Confidence measures how complete the evidence is: 0.25 × share of your idea's named parts the sources cover + 0.20 × source quality "
                   "+ 0.15 × independence + 0.15 × relevance + 0.10 × consistency + 0.10 × share read in full + 0.05 × searches that worked. "
                   "High from 0.75, medium from 0.5; at most medium with fewer than three independent sources or under half of the parts covered, "
                   "low with one source or under a quarter covered; one level lower if any search failed, low if fewer than half worked.")
ORDER = ["low", "medium", "high"]


def band(v: int) -> str:
    return "low" if v < 34 else ("moderate" if v < 67 else "high")


def source_quality(s: Source) -> float:
    if s.type == "paper":
        return QUALITY["paper in two indexes" if s.metadata.get("cross_verified") else "paper"]
    if s.type == "github":
        return QUALITY["repository"]
    if s.verification in ("unreachable", "failed"):
        return QUALITY["unreachable"]
    if s.metadata.get("checked_against") == "full page":
        return QUALITY["full page read"]
    return QUALITY["page opened" if s.verification in ("reachable", "verified") else "not opened"]


def _owner(s: Source) -> str:
    """Who is behind a source, so ten pages from one site count once."""
    if s.type == "github":
        return f"github:{s.metadata.get('owner') or s.url}"
    if s.type == "paper":
        return f"paper:{(s.metadata.get('authors') or [s.title])[0]}"
    return registrable_domain(s.url)


def full_text(s: Source) -> bool:
    return s.metadata.get("checked_against") == "full page"


def confidence(sources: list[Source], providers: list[ProviderStatus], needed: list[str], votes: list[str],
               components: list[str] | None = None) -> tuple[str, dict[str, float]]:
    """(level, parts). `votes` says which way each piece of evidence points; `components` are the idea's named parts."""
    pmap = {p.provider: p for p in providers}
    runs = [pmap[n].queries_ok / max(1, pmap[n].queries_ok + pmap[n].queries_failed) if n in pmap and pmap[n].available else 0.0 for n in needed]
    owners = len({_owner(s) for s in sources})
    covered = set().union(*(set(s.metadata.get("components") or []) for s in sources)) if sources else set()
    share = len(covered & set(components)) / len(components) if components else (1.0 if sources else 0.0)
    parts = {
        "components": share,
        "quality": mean(source_quality(s) for s in sources) if sources else 0.0,
        "independence": min(1.0, owners / 4),
        "relevance": mean(min(1.0, s.relevance / 0.6) for s in sources) if sources else 0.0,
        "consistency": max(votes.count(v) for v in votes) / len(votes) if votes else 0.0,
        "full_text": mean(full_text(s) for s in sources) if sources else 0.0,
        "searches": mean(runs) if runs else 0.0,
    }
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    level = "high" if total >= 0.75 else ("medium" if total >= 0.5 else "low")
    # Searches that failed leave evidence out, so what was found is less certain, never more.
    if runs and parts["searches"] < 0.5:
        level = "low"
    elif runs and parts["searches"] < 1:
        level = ORDER[max(0, ORDER.index(level) - 1)]
    if owners < 2 or (components and share < 0.25):
        level = "low"
    elif owners < 3 or (components and share < 0.5):
        level = min(level, "medium", key=ORDER.index)
    return level, {k: round(v, 2) for k, v in parts.items()}


def shown_features(comparison: FeatureComparison, name: str) -> int:
    return sum(v == "mentioned" for r in comparison.rows if r.competitor == name for v in r.cells.values())


def compute_scores(
    competitors: list[Competitor],
    comparison: FeatureComparison,
    repos: list[Repo],
    papers: list[Paper],
    rules: list[Rule],
    providers: list[ProviderStatus],
    triggers: dict[str, str] | None = None,
    *,
    sources: list[Source] | None = None,
    needs: list[Claim] | None = None,
    kind: str = "software",
    factors: list[FeasibilityFactor] | None = None,
    similar_repos: set[str] | None = None,
    judged: bool = True,
    components: list[str] | None = None,
    viability: str | None = None,
) -> list[Score]:
    pmap = {p.provider: p for p in providers}
    smap = {s.id: s for s in sources or []}
    needs = needs or []

    def ok(name: str) -> bool:
        return name in pmap and pmap[name].available and pmap[name].queries_ok > 0

    web_ok, papers_ok = ok("tavily"), ok("openalex") or ok("semantic_scholar")
    # Without a language model nobody has compared the products with the idea, so nothing may be scored on them.
    unjudged = "the products and papers found could not be compared with your idea, because the language model was unavailable."
    direct = [c for c in competitors if c.kind == "direct"]
    indirect = [c for c in competitors if c.kind == "indirect"]
    half = max(1, (len(comparison.features) + 1) // 2)
    # Close = the product's own page shows at least half of the key features. This is read from its text, so it
    # does not change when the model labels the same product direct one run and indirect the next.
    close = [c for c in [*direct, *indirect] if shown_features(comparison, c.name) >= half]

    def share_ok(names: list[str]) -> float:
        tried = [(pmap[n].queries_ok, pmap[n].queries_failed) for n in names if n in pmap and pmap[n].available]
        return sum(o for o, _ in tried) / max(1, sum(o + f for o, f in tried)) if tried else 0.0
    direct_papers = [p for p in papers if p.relationship == "direct"]
    is_research = kind == "research"

    def make(key: str, name: str, level: int | None, why: str, method: str, criteria: list[str], inputs: dict, ids: list[str],
             needed: list[str], votes: list[str]) -> Score:
        ids = list(dict.fromkeys(ids))
        conf, parts = confidence([smap[i] for i in ids if i in smap], providers, needed, votes, components)
        return Score(
            key=key, name=name, value=level, band="insufficient" if level is None else band(level),  # type: ignore[arg-type]
            criteria=criteria, method=f"{method} {CONFIDENCE_RULE}", inputs={**inputs, "confidence_parts": parts},
            explanation=f"Not scored: {why} A number here would be a guess." if level is None else why,
            source_ids=ids[:10], confidence="low" if level is None else conf, disclaimer=DISCLAIMER,  # type: ignore[arg-type]
        )

    # 1. Similarity ----------------------------------------------------------------------
    if is_research:
        level = None if not judged else 70 if len(direct_papers) >= 3 else 50 if direct_papers else 30 if len(papers) >= 3 else None
        similarity = make(
            "similarity", "Similarity to existing solutions", level,
            f"{len(direct_papers)} of the {len(papers)} papers kept study the same question or method. Only abstracts were read, so the top level is not used."
            if level else unjudged if not judged else "too few related papers were found to compare with, which does not mean none exist.",
            "For a study, compared with papers: 30 = background papers only, 50 = one or two papers on the same question, 70 = three or more.",
            ["Papers judged to study the same question or method"], {"direct_papers": len(direct_papers), "papers": len(papers)},
            [p.source_id for p in direct_papers or papers], ["openalex", "semantic_scholar"], [p.relationship for p in papers])
    else:
        level = None
        if web_ok and competitors and judged:
            level = (90 if len(close) >= 3 else 70 if close or len(direct) >= 3 else 50 if direct else 30 if indirect else 10)
        similarity = make(
            "similarity", "Similarity to existing solutions", level,
            f"{len(direct)} direct and {len(indirect)} indirect competitors were found; {len(close)} of them show at least half of your key features."
            if level else ("web search unavailable, so products could not be compared." if not web_ok else unjudged if not judged else
                           "no comparable products were found, which does not mean none exist."),
            ("" if web_ok else "Web search unavailable. ") +
            "10 = only adjacent products, 30 = indirect competitors, 50 = one or two direct competitors, 70 = three or more, or one that shows at least half "
            "of your key features, 90 = three that each show at least half.",
            ["Direct competitors: same job, same audience", "Your key features shown in their own text"],
            {"direct": len(direct), "indirect": len(indirect), "showing_half_the_features": len(close), "features_compared": len(comparison.features)},
            [i for c in (direct or competitors)[:6] for i in c.source_ids], ["tavily"], [c.kind for c in competitors])

    # 2. Differentiation -------------------------------------------------------------------
    level, why = None, ""
    if is_research:
        base = 30 if len(direct_papers) >= 3 else 50 if direct_papers else None
        why = f"{len(direct_papers)} papers study the same question or method"
        missing = "no closely comparable papers were found, so there is nothing to judge a difference against."
    else:
        base = None if not web_ok else 10 if len(close) >= 3 else 30 if direct or close else 50 if indirect else None
        why = (f"{len(close)} competitors show at least half of your key features and {len(direct)} are direct" if direct or close
               else f"{len(indirect)} indirect competitors were found")
        missing = ("web search did not run, so competitors could not be compared." if not web_ok else
                   "no direct or indirect competitor was found, so there is nothing to judge a difference against.")
    if not judged and web_ok:
        base, missing = None, unjudged
    # A level above 30 rests on not finding close competitors. If many searches failed, that absence says little.
    searched = share_ok(["openalex", "semantic_scholar"] if is_research else ["tavily"])
    if is_research:
        searched = max(share_ok(["openalex"]), share_ok(["semantic_scholar"]))  # one complete index is a full search
    if base is not None and base >= 50 and searched < 0.75:
        base, missing = None, (f"only {round(searched * 100)}% of the planned searches worked and the competitors found are not close, so some searches failed "
                               "and closer products may have been missed. Not finding them is not evidence of a difference.")
    if base is not None:
        level = base  # stated needs are counted once, under potential, not here as well
        why += "."
    differentiation = make(
        "differentiation", "Differentiation potential", level, why if level else missing,
        "10 = three or more close competitors (showing at least half your key features), 30 = any direct or close competitor, 50 = indirect competitors "
        "only. Only how close the competitors are counts here; demand is judged under potential. Not scored above 30 when fewer than three quarters "
        "of the searches worked. Features we did not see are not counted as missing.",
        ["How close the competitors found are"],
        {"direct": len(direct_papers if is_research else direct), "close": len(close), "searches_worked": round(searched, 2)},
        [p.source_id for p in direct_papers] if is_research else [i for c in (direct or indirect)[:6] for i in c.source_ids],
        ["openalex"] if is_research else ["tavily"], [c.kind for c in competitors] or [p.relationship for p in papers])

    # 3. Feasibility ------------------------------------------------------------------------
    # Technical feasibility: money, customers and operations are judged in the report text, not in this score.
    levels = [f.level for f in factors if not BUSINESS_FACTOR_RE.search(f.name)] if factors else [r.level for r in rules]
    high, moderate = levels.count("high"), levels.count("moderate")
    built = [r for r in repos if r.source_id in (similar_repos or set())]
    if high >= 4:
        level = 10
    elif high >= 2:
        level = 30
    elif high == 1 or moderate >= 3:
        level = 50
    elif levels or kind == "software":
        level = 90 if kind == "software" and moderate <= 1 and len(built) >= 2 else 70
    else:
        level = None
    feasibility = make(
        "feasibility", "Technical feasibility", level,
        f"{high} high and {moderate} moderate difficulties were identified."
        + (f" {len(built)} open-source projects already do something similar." if built else "")
        + ("" if levels else " No known difficulty was recognised in your description, which does not mean there is none.")
        if level else "no known difficulty was recognised in your description, which does not mean there is none.",
        "Counts the difficulties listed under feasibility: 10 = four or more high, 30 = two or three high, 50 = one high or three moderate, 70 = fewer, "
        "90 = software with at most one moderate difficulty and two or more similar open-source projects.",
        ["High and moderate difficulties for this kind of idea", "Open-source projects that already do it"],
        {"high": high, "moderate": moderate, "similar_projects": len(built), "triggered_by": triggers or {}, "idea_type": kind},
        [r.source_id for r in built[:5]], [], levels)
    if level is not None:
        feasibility.confidence = "medium" if levels else "low"
        feasibility.method = feasibility.method.replace(CONFIDENCE_RULE, "Confidence is medium at most, because difficulties are judged from your description.")

    # 4. Research ---------------------------------------------------------------------------
    n = len(direct_papers)
    level = None
    if papers_ok and papers:
        n = n if judged else 0
        level = 90 if n >= 5 else 70 if n >= 3 else 50 if n else 30 if len(papers) >= 3 else 10
    research = make(
        "research", "Research relevance", level,
        f"{n} papers on the same question or method and {len(papers) - n} background papers were kept. High means there is literature to build on."
        if level else ("no academic index could be searched." if not papers_ok else "no relevant papers were found, which does not mean none exist."),
        "10 = one or two background papers, 30 = three or more, 50 = one or two papers on the same question, 70 = three or four, 90 = five or more.",
        ["Papers on the same question or method", "Background papers"], {"direct_papers": n, "background_papers": len(papers) - n},
        [p.source_id for p in papers], ["openalex", "semantic_scholar"], [p.relationship for p in papers])

    # 5. Potential (key "opportunity") ----------------------------------------------------
    # Built from demand (or, for a study, an unresolved problem) and feasibility only: never from differentiation,
    # so a stated need is counted once. Needs come from retrieved, independent sources; a need written only in the
    # submission, or on a page selling a solution, is not evidence of demand.
    need_srcs = {n.source_ids[0]: smap[n.source_ids[0]] for n in needs if n.source_ids and n.source_ids[0] in smap}
    owners = {_owner(src) for src in need_srcs.values()}
    feas_v = feasibility.value
    level, caps = None, []
    if is_research:
        unresolved = {_owner(src) for src in need_srcs.values() if src.type == "paper"}
        studied = len(papers) >= 3  # significance: a body of work treats the question as worth studying
        if unresolved and feas_v is not None:
            level = 70 if len(unresolved) >= 2 and studied else 50
            if not studied:
                caps.append("fewer than three related papers were kept, so the question's significance is not shown")
        why = (f"{len(unresolved)} paper{'s' if len(unresolved) != 1 else ''} from different authors state{'s' if len(unresolved) == 1 else ''} an unresolved "
               f"problem, and {len(papers)} related papers were kept." if unresolved else
               "no retrieved paper states that the problem is unresolved, so its significance is not shown. Gaps the report suggests are hypotheses, "
               "and a problem described only in your submission is not evidence.")
        method_text = ("For a study: 50 = one paper states the problem is unresolved, 70 = papers from two or more author groups do and at least three related "
                       "papers were kept; at most 30 if methodological feasibility is below 50.")
        criteria = ["Papers stating the problem is unresolved", "Body of related work (significance)", "Methodological feasibility"]
        needed = ["openalex", "semantic_scholar"]
        inputs = {"unresolved_problem_sources": len(unresolved), "related_papers": len(papers), "feasibility": feas_v}
    else:
        if owners and feas_v is not None:
            level = 70 if len(owners) >= 2 else 50
        why = (f"{len(owners)} independent source{'s' if len(owners) != 1 else ''} state{'s' if len(owners) == 1 else ''} the need in their own words."
               if owners else "no independent source states this need. A need described only in your submission, or on a page selling a solution, is not "
               "evidence of demand.")
        method_text = ("50 = one independent source states the need, 70 = two or more independent sources do; at most 30 if technical feasibility is "
                       "below 50 or if your own figures leave the business nothing per sale. It does not forecast demand.")
        criteria = ["Needs quoted from independent sources", "Technical feasibility", "Unit economics from your own figures"]
        needed = ["tavily"]
        inputs = {"independent_need_sources": len(owners), "feasibility": feas_v, "viability_problem": bool(viability)}
        if viability:
            caps.append(viability)
    if level is not None and feas_v is not None and feas_v < 50:
        caps.append(f"feasibility is {feas_v}")
    if level is not None and caps:
        level = min(level, 30 if (feas_v is not None and feas_v < 50) or (viability and not is_research) else 50)
        why += " Capped because " + "; ".join(caps) + "."
    if owners and feas_v is None:
        why = "feasibility could not be scored, so potential is not scored either."
    opportunity = make(
        "opportunity", "Opportunity assessment", level, why, method_text, criteria, inputs, list(need_srcs), needed, ["need"] * len(need_srcs))
    if level is not None:
        opportunity.confidence = min(opportunity.confidence, feasibility.confidence, key=ORDER.index)  # type: ignore[assignment]
    return [similarity, differentiation, feasibility, research, opportunity]
