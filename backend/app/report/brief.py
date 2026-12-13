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
    text, kind = _strip(_clean(c.text))
    return BriefItem(text=text, kind=kind or _claim_kind(c), source_ids=list(c.source_ids) or _ID.findall(text))  # type: ignore[arg-type]


def _section_item(text: str, kind: Kind) -> BriefItem:
    text = _clean(text)
    return BriefItem(text=text, kind=kind, source_ids=list(dict.fromkeys(_ID.findall(text))))


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()[:90]


_STOP = set("""a an the of for and or to in on with by from into via as at be is are was were it its this that these those
than then so such can could may might must should will would not no only also both each any all more most one two three
before after against within without using use run test check""".split())
_STEP_PREFIX = re.compile(r"^(?:proposed(?: next step)?|next step|recommendation|recommended|action)\s*[:.-]\s*", re.I)
_ABSTRACT = re.compile(r"abstracts? only|titles? and abstracts?|only (?:the )?(?:titles?|abstracts?)|full[- ]text|beyond (?:the )?abstract", re.I)
_COVERAGE = re.compile(r"not searched|search (?:was )?limited|limited search|sources searched|not (?:in|among) the sources|digest", re.I)


def _clean(text: str) -> str:
    """Plain text for reading and for the PDF fonts: ordinary hyphens and spaces, no doubled spaces."""
    text = re.sub(r"[\u2010\u2011\u2012\u2013\u2212]", "-", text).replace("\u00a0", " ").replace("\u202f", " ")
    return " ".join(text.split())


def _words(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-z][a-z0-9-]+", text.lower()) if w not in _STOP and len(w) > 2}


def _similar(a: str, b: str, at: float = 0.5) -> bool:
    """Two lines that say much the same: most of the shorter one's words are in the other."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= at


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

    # Conclusion: what the report concludes, not a repeat of the similarity or differentiation lines. The decision line
    # when there is one; then the summary's own conclusion; the originality opening only as a last resort.
    conclusion: list[BriefItem] = []
    decision = next((c for c in report.final_assessment if c.text.lower().startswith("decision")), None)
    if decision:
        conclusion.append(_item(decision))
    else:
        for c in report.executive_summary:
            if _QUALITY_LEAD.match(c.text) or c.text.lower().startswith(("evidence:", "from your submission")):
                continue
            x = _item(c)
            if not any(y and _similar(x.text, y.text, 0.6) for y in (similar, differentiation)):
                conclusion.append(x)
                break
    if not conclusion:
        first = sections.get("originality") or sections.get("existing_work")
        if first:
            conclusion.append(_section_item(_sentences(first.assessment, 2), "inference"))
        elif report.executive_summary:
            conclusion.append(_item(report.executive_summary[0]))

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
    # One line per limitation: the same point in other words (abstract-only reading, a limited search) is said once.
    merged: list[BriefItem] = []
    for g in [*unresolved, *gaps]:
        theme = "abstract" if _ABSTRACT.search(g.text) else "coverage" if _COVERAGE.search(g.text) and len(g.text) < 140 else None
        same = next((m for m in merged if (theme and (_ABSTRACT.search(m.text) if theme == "abstract" else _COVERAGE.search(m.text)))
                     or _similar(m.text, g.text)), None)
        if same:
            same.source_ids = list(dict.fromkeys([*same.source_ids, *g.source_ids]))
            continue
        merged.append(g)
    unresolved_set = {id(x) for x in unresolved}
    challenge = next((x for x in merged if id(x) in unresolved_set), None) or (merged[0] if merged else None)
    gaps = [x for x in merged if x is not challenge][:3]

    # Next steps: each section's recommendations, taken in turn in the order this kind of idea needs.
    steps: list[BriefItem] = []
    pools = [[r for r in sections[k].recommendations if not _CAUTION.match(r)] for k in ORDER[lens] if k in sections]
    seen = set()
    while len(steps) < 5 and any(pools):
        for pool in pools:
            while pool:
                r = _STEP_PREFIX.sub("", _clean(pool.pop(0)))
                r = r[:1].upper() + r[1:]
                ids = set(_ID.findall(r))
                dup = any(_key(r) == _key(x.text) or _similar(r, x.text, 0.55)
                          or (ids and ids & set(x.source_ids) and _similar(r, x.text, 0.25)) for x in steps)
                if not dup:
                    steps.append(_section_item(r, "action"))
                    break
            if len(steps) == 5:
                break
    # When a step leans on a paper that was read only from its abstract, reading it in full comes first.
    abstract_only = any(_ABSTRACT.search(x.text) for x in [*gaps, *([challenge] if challenge else [])]) or \
        any(_ABSTRACT.search(n) for n in report.limitations.notes)
    papers = {p.source_id for p in report.research}
    leaning = list(dict.fromkeys(i for x in steps for i in x.source_ids if i in papers))
    if abstract_only and leaning and not any(re.search(r"\bread\b|full text|full paper", x.text, re.I) for x in steps[:1]):
        ids = leaning[:3]
        names = ", ".join(ids[:-1]) + (" and " if len(ids) > 1 else "") + ids[-1]
        their, were = ("their methods", "their results; only their abstracts were") if len(ids) > 1 else ("its method", "its results; only its abstract was")
        steps.insert(0, BriefItem(text=f"Read the full text of {names} before reproducing {their} or relying on {were} read here.",
                                  kind="action", source_ids=ids))
    if len(steps) < 3:  # older reports: the first version and the roadmap
        for x in [*report.mvp.features[:2], *(p.items[0] for p in report.roadmap if p.items)]:
            if len(steps) >= 5:
                break
            if _key(x) not in seen:
                seen.add(_key(x))
                steps.append(BriefItem(text=x, kind="action"))

    # Coverage, compactly and exactly: what was analysed, and which search services worked, failed or were not enabled.
    lim = report.limitations
    enabled = [p for p in lim.providers if p.available]
    failed = [p for p in enabled if p.queries_ok == 0 and p.queries_failed > 0]
    partial = [p for p in enabled if p.queries_ok > 0 and p.queries_failed > 0]
    disabled = [p for p in lim.providers if not p.available]
    def n(k: int, one: str, many: str) -> str:
        return f"{k} {one if k == 1 else many}"
    coverage = (f"{n(len(report.sources), 'source', 'sources')}: {n(len(report.competitors), 'product', 'products')}, "
                f"{n(len(report.research), 'paper', 'papers')}, {n(len(report.open_source), 'repository', 'repositories')}.")
    if not failed and not partial:
        coverage += f" All {len(enabled)} enabled search services completed." if len(enabled) > 1 else \
            (f" The one enabled search service completed." if enabled else "")
    else:
        coverage += f" {len(enabled) - len(failed)} of {len(enabled)} enabled search services returned results."
    q = report.quality
    if q:
        k, m = len(q.interpreted), len(q.candidates)
        coverage += {"fully_ai": f" AI analysed {k} of {m} retrieved candidate sources, from their titles, abstracts and excerpts.",
                     "partial": f" AI analysed {k} of {m} retrieved candidate sources, from their titles, abstracts and excerpts.",
                     "degraded": f" AI analysed {k} of {m} retrieved candidate sources; the rest were judged by fixed rules.",
                     "evidence_only": " The AI writing step did not run; this is built from the evidence alone."}[q.status]
    notes = [f"{p.label} failed: none of its searches returned results." for p in failed]
    notes += [f"{p.label}: {p.queries_failed} of {p.queries_ok + p.queries_failed} searches failed." for p in partial]
    if disabled:
        notes.append("Not enabled for this report: " + ", ".join(p.label for p in disabled) + ".")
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
