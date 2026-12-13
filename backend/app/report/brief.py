"""Quick Brief: a short, decision-oriented reading of a saved report.

Built only from the report's own data, with fixed rules: no AI call, no search, nothing stored. The same report
always gives the same brief, so switching views or exporting never starts a new investigation. Older reports
that lack the written sections still get a brief, taken from their older fields, and say so.
"""

from __future__ import annotations

import re
from ..schemas import Brief, BriefItem, BriefKind as Kind, BriefLens as Lens, BriefMatch, Claim, QualitativeSection, Report

_ID = re.compile(r"\b(S\d{1,3})\b")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")
# Sentences every section repeats; they describe the method, not this idea.
_BOILERPLATE = re.compile(
    r"^(Treat details attributed to|The search was limited|Searches cover|A reachable URL|Web searches can|'Not found' means|"
    r"Paper evidence is limited to titles|Product evidence is limited to short excerpts|Competitor excerpts are short|Shared words)", re.I)
_CAUTION = re.compile(r"^(Do not|Don't|Never|Avoid)\b", re.I)
_PREFIX = re.compile(r"^(Evidence|From your submission|Assumption|Unresolved question|Decision|Unverified hypothesis|Unconfirmed hypothesis|Potential opportunity)\s*:\s*", re.I)
_QUALITY_LEAD = re.compile(r"^(Partially AI-analysed|Fully AI-analysed|Degraded|This is an evidence-only report|This report was made with an earlier)", re.I)

ORDER: dict[Lens, tuple[str, ...]] = {
    "research": ("originality", "existing_work", "feasibility", "differentiation", "potential"),
    "commercial": ("differentiation", "feasibility", "potential", "existing_work", "originality"),
    "hardware": ("feasibility", "differentiation", "existing_work", "potential", "originality"),
    "impact": ("potential", "feasibility", "differentiation", "existing_work", "originality"),
}


def lens_of(report: Report) -> Lens:
    kind = (report.profile.idea_type or "").lower() if hasattr(report.profile, "idea_type") else ""
    cat = report.idea.category
    if cat == "research" or kind == "research":
        return "research"
    if cat == "hardware" or kind == "hardware":
        return "hardware"
    if cat == "social_impact":
        return "impact"
    return "commercial"


def _sentences(text: str, n: int) -> str:
    parts = [p.strip() for p in _SENT.split(" ".join((text or "").split())) if p.strip()]
    return " ".join(parts[:n])


def _strip(text: str) -> tuple[str, str]:
    """('Assumption: x' -> ('x', 'assumption')); the prefix decides the kind when there is one."""
    m = _PREFIX.match(text)
    if not m:
        return text, ""
    head = m.group(1).lower()
    rest = text[m.end():]
    inner = _PREFIX.match(rest)
    if inner and inner.group(1).lower() == "unresolved question":
        head, rest = "unresolved question", rest[inner.end():]
    if head == "unresolved question":
        return rest[:1].upper() + rest[1:], "missing"
    kind = {"evidence": "evidence", "assumption": "assumption", "unverified hypothesis": "assumption",
            "unconfirmed hypothesis": "assumption", "potential opportunity": "inference", "decision": "inference", "from your submission": "inference"}[head]
    return rest[:1].upper() + rest[1:], kind


def _claim_kind(c: Claim) -> Kind:
    return {"VERIFIED": "evidence", "INFERRED": "inference", "UNVERIFIED": "assumption", "NOT_FOUND": "missing"}[c.label]  # type: ignore[return-value]


def _item(c: Claim) -> BriefItem:
    text, kind = _strip(c.text)
    return BriefItem(text=text, kind=kind or _claim_kind(c), source_ids=list(c.source_ids) or _ID.findall(text))  # type: ignore[arg-type]


def _section_item(text: str, kind: Kind) -> BriefItem:
    return BriefItem(text=text, kind=kind, source_ids=list(dict.fromkeys(_ID.findall(text))))


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()[:90]


def _closest(report: Report, sections: dict[str, QualitativeSection], lens: Lens) -> list[BriefMatch]:
    comps = {s: c for c in report.competitors for s in c.source_ids}
    papers = {p.source_id: p for p in report.research}
    repos = {r.source_id: r for r in report.open_source}

    shows: dict[str, str] = {}
    for s in sections.values():
        for e in s.evidence:
            shows.setdefault(e.source_id, _strip(e.shows)[0])

    def match(sid: str, closeness: str) -> BriefMatch | None:
        if sid in papers and closeness == "direct competitor":
            closeness = "direct prior work"
        if sid in comps:
            c = comps[sid]
            return BriefMatch(name=c.name, url=c.url, type="product", closeness=closeness, what=_sentences(c.description.text, 1), source_id=sid)
        if sid in papers:
            p = papers[sid]
            return BriefMatch(name=p.title, url=p.url, type="paper", closeness=closeness, what=shows.get(sid) or _sentences(p.explanation.text, 1), source_id=sid)
        if sid in repos:
            r = repos[sid]
            return BriefMatch(name=r.full_name, url=r.url, type="repository", closeness=closeness,
                              what=shows.get(sid) or _sentences(r.relevance_note or r.description or "", 1), source_id=sid)
        return None

    out: list[BriefMatch] = []
    seen: set[str] = set()

    def add(m: BriefMatch | None) -> None:
        if m and m.source_id not in seen and m.name.lower() not in {x.name.lower() for x in out}:
            seen.add(m.source_id)
            out.append(m)

    # 1. What the written analysis itself named as closest, in its own order.
    for role in ("direct competitor", "partial overlap"):
        for key in ("existing_work", "originality", "differentiation"):
            for e in sections.get(key, QualitativeSection(key=key, title="", assessment="")).evidence:  # type: ignore[arg-type]
                if e.role == role:
                    add(match(e.source_id, role))
    # 2. Then the lists, closest first. A research idea is compared with papers before products.
    ranked_comps = sorted(report.competitors, key=lambda c: ({"direct": 0, "indirect": 1}.get(c.kind, 2), -c.relevance))
    direct_papers = [p for p in report.research if p.relationship == "direct"]
    groups = ([direct_papers, ranked_comps, report.open_source] if lens == "research" else [ranked_comps, direct_papers, report.open_source])
    for g in groups:
        for x in g:
            sid = x.source_id if hasattr(x, "source_id") else x.source_ids[0]  # type: ignore[union-attr]
            kind = getattr(x, "kind", None)
            add(match(sid, f"{kind} competitor" if kind in ("direct", "indirect") else "related product" if kind else
                      "directly related paper" if getattr(x, "relationship", "") == "direct" else "related repository"))
    return out[:3]


def build_brief(report: Report) -> Brief:
    lens = lens_of(report)
    sections = {s.key: s for s in report.sections}
    older = not sections

    # Conclusion: the decision line when there is one; otherwise the opening of the originality part, which the
    # brief does not repeat anywhere else.
    conclusion: list[BriefItem] = []
    decision = next((c for c in report.final_assessment if c.text.lower().startswith("decision")), None)
    first = sections.get("originality") or sections.get("existing_work")
    if decision:
        conclusion.append(_item(decision))
    elif first:
        conclusion.append(_section_item(_sentences(first.assessment, 2), "inference"))
    else:
        lead = next((c for c in report.executive_summary if not _QUALITY_LEAD.match(c.text)), None) or next(iter(report.executive_summary), None)
        if lead:
            conclusion.append(_item(lead))

    # Does something similar exist?
    if "existing_work" in sections:
        similar = _section_item(_sentences(sections["existing_work"].assessment, 2), "inference")
    else:
        similar = _item(report.novelty.statement)

    # Differentiation.
    if "differentiation" in sections:
        differentiation = _section_item(_sentences(sections["differentiation"].assessment, 2), "inference")
    elif report.differentiation:
        d = report.differentiation[0]
        differentiation = BriefItem(text=f"{d.title}: {_strip(d.rationale.text)[0]}", kind=_claim_kind(d.rationale), source_ids=d.rationale.source_ids)
    else:
        differentiation = None

    # Feasibility constraints.
    feasibility: list[BriefItem] = []
    if "feasibility" in sections:
        feasibility.append(_section_item(_sentences(sections["feasibility"].assessment, 2), "inference"))
    else:
        hard = [f for f in report.feasibility.factors if f.level == "high"] or report.feasibility.factors[:1]
        feasibility += [BriefItem(text=f"{f.name}: {f.note}", kind="inference") for f in hard[:2]]
    for b in report.feasibility.bottlenecks[:2]:
        if _key(b) not in {_key(x.text) for x in feasibility}:
            feasibility.append(BriefItem(text=b, kind="inference"))

    # Biggest unresolved challenge and the evidence gaps.
    unresolved = [_item(c) for c in report.final_assessment if "unresolved" in c.text.lower()]
    gaps: list[BriefItem] = []
    seen = {_key(x.text) for x in unresolved}
    for key in ORDER[lens]:
        s = sections.get(key)
        for lim in (s.limitations if s else []):
            if _BOILERPLATE.match(lim) or _key(lim) in seen:
                continue
            seen.add(_key(lim))
            gaps.append(_section_item(lim, "missing"))
    gaps += [_item(c) for c in report.executive_summary if c.label == "NOT_FOUND" and _key(c.text) not in seen]
    if older and not gaps:
        gaps = [_item(c) for c in report.gaps if c.label in ("NOT_FOUND", "UNVERIFIED")]
    challenge = unresolved[0] if unresolved else (gaps.pop(0) if gaps else None)
    gaps = (unresolved[1:] + gaps)[:3]

    # Next steps: each section's recommendations, taken in turn in the order this kind of idea needs.
    steps: list[BriefItem] = []
    pools = [[r for r in sections[k].recommendations if not _CAUTION.match(r)] for k in ORDER[lens] if k in sections]
    seen = set()
    while len(steps) < 5 and any(pools):
        for pool in pools:
            while pool:
                r = pool.pop(0)
                if _key(r) not in seen:
                    seen.add(_key(r))
                    steps.append(_section_item(r, "action"))
                    break
            if len(steps) == 5:
                break
    if len(steps) < 3:  # older reports: the first version and the roadmap
        for x in [*report.mvp.features[:2], *(p.items[0] for p in report.roadmap if p.items)]:
            if len(steps) >= 5:
                break
            if _key(x) not in seen:
                seen.add(_key(x))
                steps.append(BriefItem(text=x, kind="action"))

    # Coverage, compactly.
    lim = report.limitations
    searched = [p for p in lim.providers if p.available and p.queries_ok > 0]
    coverage = (f"{len(report.sources)} sources: {len(report.competitors)} products, {len(report.research)} papers, "
                f"{len(report.open_source)} repositories, from {len(searched)} of {len(lim.providers)} search services.")
    q = report.quality
    if q:
        coverage += {"fully_ai": " Every candidate source was read by the AI.",
                     "partial": f" Partly AI-analysed ({len(q.interpreted)} of {len(q.candidates)} candidate sources read).",
                     "degraded": " The AI read only some sources; the rest were judged by fixed rules.",
                     "evidence_only": " The AI writing step did not run; this is built from the evidence alone."}[q.status]
    notes = [n for n in lim.notes if re.search(r"every query failed|was not searched|could not be searched|unavailable", n, re.I)][:2]
    if report.mode == "evidence_only":
        notes.insert(0, "Evidence only: the AI did not write this report, so the brief is built from the sources and fixed rules.")
    if older:
        notes.append("This report was made before the brief existed, so parts of it are taken from older fields.")

    return Brief(lens=lens, conclusion=conclusion[:2], similar=similar, closest=_closest(report, sections, lens),
                 differentiation=differentiation, feasibility=feasibility[:3], challenge=challenge, gaps=gaps,
                 next_steps=steps[:5], coverage=coverage, coverage_notes=notes, from_older_fields=older)


def with_brief(report: Report) -> Report:
    """The report as it is read: the same data plus its Quick Brief. Never stored."""
    out = report.model_copy()
    out.brief = build_brief(report)
    return out
