"""Evaluation Engine V2: turns criterion ratings into scores, deterministically.

A language model rates criteria against the anchors in `rubrics.py` (similarity per retrieved
solution in the interpret call; the other dimensions in the synthesis call). Everything here is
plain Python over those ratings and the retrieved evidence:

* validation: unknown criteria dropped, invalid ratings and missing criteria become insufficient
  evidence (never zero), invented source ids removed, the same quotation not counted twice;
* caps: proposed benefits, core-contribution overlap, failed searches;
* the score: a weighted mean over the rated criteria only, as a whole number from 0 to 100;
* the state: scored, provisional or withheld, from essential criteria and weighted coverage;
* confidence per dimension, with caps that can only lower it.

The weights, thresholds and caps are judgements, not validated measurements. See
docs/EVALUATION_V2_DESIGN.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from statistics import mean
from typing import Any, Callable, Iterable

from ..schemas import (
    Contribution,
    ContributionCoverage,
    CriterionResult,
    EvidenceRef,
    Evaluation,
    Score,
    ScoreVariant,
    SolutionComparison,
    Source,
)
from . import rubrics as rb
from .integrity import covers as _names
from .scoring import _owner, source_quality

DISCLAIMER = ("A heuristic assessment: criterion ratings (0-4) against written anchors, combined with fixed weights. It is not a validated "
              "measurement, a probability or a prediction of success.")
CONFIDENCE_WEIGHTS = {"contribution_coverage": 0.30, "source_quality": 0.20, "direct_relevance": 0.20,
                      "independence": 0.10, "inspection_depth": 0.10, "consistency": 0.10}
LEVELS = ["low", "medium", "high"]
STATUS = ("supported", "submission_only", "insufficient")


def _lower(level: str, to: str) -> str:
    return to if LEVELS.index(to) < LEVELS.index(level) else level


@dataclass
class Context:
    """What the engine knows besides the model's ratings."""

    sources: dict[str, Source]
    contributions: list[Contribution]
    comparisons: list[SolutionComparison]
    kind: str
    category: str
    searches_worked: dict[str, float]  # "web" and "papers": share of planned searches that worked (0 when not run)
    quote_found: Callable[[str, str], bool] = lambda q, s: False
    viability_problem: str | None = None
    category_note: str | None = None
    provider_note: str | None = None
    min_coverage: float = 0.6
    provisional_coverage: float = 0.4
    assessment_missing: str | None = None  # why the model's assessment is not available
    flags: list[str] = field(default_factory=list)
    family: str = "commercial"  # novelty rubric family: research | commercial
    family_reason: str | None = None
    claim: Any = None  # the model's novelty_claim: contribution, differs, test, maturity

    @property
    def relevant_searches(self) -> float:
        return self.searches_worked.get("papers", 0.0) if self.kind == "research" else self.searches_worked.get("web", 0.0)

    @property
    def essential_ids(self) -> list[str]:
        return [c.id for c in self.contributions if c.essential] or [c.id for c in self.contributions[:1]]

    @property
    def on_topic(self) -> list[SolutionComparison]:
        """Compared solutions that address at least the same problem area: the baseline novelty is judged against."""
        return [c for c in self.comparisons if (c.overlap.get("problem") or 0) >= 2 and c.whole_overlap is not None]

    @property
    def cores_unaddressed(self) -> bool:
        """No compared solution addresses any core contribution or one of its parts."""
        cores = set(self.essential_ids)
        hit = {c.split(".")[0] for x in self.comparisons for c in x.covers}
        return bool(cores) and not (cores & hit)

    def contribution_coverage(self, covered: set[str]) -> float:
        """Share of the core contributions the sources address. A core contribution counts fully when a source
        addresses it; otherwise its supporting components count for at most half of it, in proportion."""
        cores = self.essential_ids
        if not cores:
            return 0.0
        total = 0.0
        for cid in cores:
            if cid in covered:
                total += 1.0
                continue
            parts = [c.id for c in self.contributions if c.parent == cid]
            if parts:
                total += 0.5 * sum(p in covered for p in parts) / len(parts)
        return total / len(cores)


# ------------------------------------------------------------------ helpers


def valid_rating(value: Any) -> int | None:
    """0-4 as an integer, or None. A rating outside the scale is not trusted, and not clamped."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and 0 <= value <= 4 else None


def weighted(results: Iterable[tuple[float, int | None]]) -> tuple[int | None, float]:
    """(score 0-100, coverage). Unrated criteria are left out of both sums, never counted as 0."""
    pairs = [(w, r) for w, r in results if r is not None]
    covered = sum(w for w, _ in pairs)
    if not pairs or covered <= 0:
        return None, 0.0
    return round(100 * sum(w * r for w, r in pairs) / (4 * covered)), round(covered, 4)


def _key(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def exists_label(s: Source) -> str:
    if s.type == "paper":
        return "indexed paper" + (" (two indexes)" if s.metadata.get("cross_verified") else "")
    if s.type == "github":
        return "repository"
    return {"reachable": "page reachable", "verified": "page reachable", "unreachable": "page unreachable",
            "failed": "page unreachable"}.get(s.verification, "retrieved, link not checked")


def depth(s: Source) -> float:
    if s.metadata.get("checked_against") == "full page":
        return 1.0
    if s.type == "paper":
        return 0.5  # an abstract states the contribution, not the details
    if s.type == "github" or s.verification in ("reachable", "verified"):
        return 0.6
    return 0.3


# ------------------------------------------------------------------ similarity (per solution)


def overlap_of(raw: Any) -> dict[str, int | None]:
    data = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw or {})
    return {c.key: valid_rating(data.get(c.key)) for c in rb.SIMILARITY.criteria}


def whole_overlap(overlap: dict[str, int | None]) -> tuple[int | None, float]:
    return weighted((c.weight, overlap.get(c.key)) for c in rb.SIMILARITY.criteria)


def _floor(ov: dict[str, int | None], key: str, to: int, why: str, notes: list[str]) -> None:
    if ov.get(key) is None or ov[key] < to:  # type: ignore[operator]
        before = ov.get(key)
        ov[key] = to
        notes.append(f"{key} overlap raised from {'unrated' if before is None else before} to {to}: {why}")


def _consistent(ov: dict[str, int | None], covers: set[str], contributions: list[Contribution], notes: list[str]) -> None:
    """Overlap a source cannot have when it matches no core contribution. Three levels:
    - problem-level similarity (no contribution matched): it cannot deliver part of the contribution (at most 1);
    - one shared supporting technique (e.g. a statistical method the idea uses): at most 1 for the core contribution
      and 2 for methodology, since the idea's main method is more than that one technique;
    - several supporting components of a core contribution, at least half of its parts: at most 2 (a significant part).
    A source matching a core contribution is not touched. Only lowers, and each change is noted."""
    parts_of: dict[str, list[str]] = {}
    for c in contributions:
        if c.parent:
            parts_of.setdefault(c.parent, []).append(c.id)
    matched = sorted(covers)
    share = max((len([p for p in ps if p in covers]) / len(ps) for ps in parts_of.values() if ps), default=0.0)
    if not matched:
        caps, why = {"contribution": 1}, "it matches none of the idea's contributions (similarity at the problem level)"
    elif len(matched) == 1 or share < 0.5:
        caps, why = {"contribution": 1, "methodology": 2}, f"it shares only supporting component {', '.join(matched)}, not a core contribution"
    else:
        caps, why = {"contribution": 2}, f"it matches supporting components {', '.join(matched)} but no core contribution"
    for key, cap in caps.items():
        if (ov.get(key) or 0) > cap:
            notes.append(f"{key} overlap lowered from {ov[key]} to {cap}: {why}")
            ov[key] = cap


def compare(items: list[tuple[str, str, str, Any, list[str]]], contributions: list[Contribution],
            sources: dict[str, Source]) -> list[SolutionComparison]:
    """items: (source_id, name, type, overlap, covers). Unknown sources and contribution ids are dropped.

    Cross-check: when a source's own retrieved text names the idea's key components (found by plain
    matching in the pipeline), its methodology and capability overlap cannot be rated below what that
    shows, and the contributions those components belong to count as covered. This can only raise
    overlap, and every change is recorded in the comparison's notes.

    Consistency check: a source that matches none of the core contributions (only supporting
    components, or nothing) cannot be rated above 2 for core-contribution overlap ("delivers a
    significant part of it"). This can only lower that one rating; it is recorded in the notes."""
    ids = {c.id for c in contributions}
    cores = {c.id for c in contributions if c.essential} or {c.id for c in contributions if c.parent is None}
    out: dict[str, SolutionComparison] = {}
    for sid, name, typ, raw, cov in items:
        if sid not in sources or raw is None:
            continue
        ov = overlap_of(raw)
        named = [str(x) for x in (sources[sid].metadata.get("components") or [])][:8]
        notes: list[str] = []
        covers = {c for c in cov if c in ids}
        if named:
            n = len(named)
            why = f"the source's own text names {n} of the idea's key components ({', '.join(named[:3])})"
            _floor(ov, "methodology", 3 if n >= 2 else 2, why, notes)
            _floor(ov, "capability", 3 if n >= 2 else 2, why, notes)
            hit = {c.id for c in contributions if any(_names(x, c.text) for x in named)}
            if hit - covers:
                notes.append(f"counted as covering {', '.join(sorted(hit - covers))}: they contain components the source names")
            covers |= hit
        if cores and not (covers & cores):
            _consistent(ov, covers, contributions, notes)
        value, share = whole_overlap(ov)
        prev = out.get(sid)
        if prev and (prev.whole_overlap or -1) >= (value if value is not None else -1):
            continue
        out[sid] = SolutionComparison(source_id=sid, name=name, type=typ, overlap=ov, covers=sorted(covers),
                                      whole_overlap=value, coverage=share, named_components=named, notes=notes)
    return sorted(out.values(), key=lambda c: -(c.whole_overlap if c.whole_overlap is not None else -1))


def distributed(contributions: list[Contribution], comparisons: list[SolutionComparison]) -> list[ContributionCoverage]:
    return [ContributionCoverage(id=c.id, text=c.text, essential=c.essential, parent=c.parent,
                                 covered_by=[x.source_id for x in comparisons if c.id in x.covers]) for c in contributions]


def closest(comparisons: list[SolutionComparison]) -> SolutionComparison | None:
    """The closest supported match: highest whole-idea overlap among solutions whose core-contribution overlap was rated."""
    rated = [c for c in comparisons if c.overlap.get("contribution") is not None and c.whole_overlap is not None]
    return max(rated, key=lambda c: (c.whole_overlap, c.coverage), default=None)


def direct_ok(kind: str, overlap: dict[str, int | None], is_paper: bool) -> bool:
    """Same domain is not enough to be a direct match."""
    g = lambda k: overlap.get(k) or 0  # noqa: E731
    if is_paper:
        return g("contribution") >= 2 or g("methodology") >= 3
    return g("problem") >= 3 and (g("contribution") >= 2 or g("capability") >= 2)


# ------------------------------------------------------------------ criterion validation


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


CLAIM_PARTS = (("contribution", "a concrete contribution"), ("differs", "how it differs from existing approaches"),
               ("test", "a way to test the claim"))


def claim_gaps(claim: Any) -> list[str]:
    """What a novelty claim leaves out. Each part needs a few real words; terminology alone is not a contribution."""
    gaps = []
    for key, label in CLAIM_PARTS:
        text = str(_get(claim, key, "") or "").strip()
        if len(re.findall(r"[A-Za-z0-9\u0900-\u097F]{2,}", text)) < 4:
            gaps.append(label)
    return gaps


def _independent(a: CriterionResult, b: CriterionResult) -> bool:
    """Two axes count separately unless the model tied both to the same contribution."""
    return not (a.parts and b.parts and set(a.parts) & set(b.parts))


def aggregate(rubric: rb.Rubric, results: list[CriterionResult]) -> None:
    """Novelty: sets each criterion's weight and role. The advance counts 40%, the strongest innovation axis 45%
    and the best other axis about an independent contribution 15%. With no other applicable, independent axis the
    15% is shared proportionally; when one applies but could not be rated, its 15% stays unrated (coverage falls)."""
    w_adv, w_top, w_add = rubric.aggregate  # type: ignore[misc]
    order = [c.key for c in rubric.criteria]
    adv = next(r for r in results if r.essential)
    axes = [r for r in results if r is not adv]
    for r in axes:
        r.weight = 0.0
        if not r.applicable:
            r.role = "not part of this idea"
    applicable = [r for r in axes if r.applicable]
    rated = sorted((r for r in applicable if r.rating is not None), key=lambda r: (-(r.rating or 0), order.index(r.key)))
    adv.weight, adv.role = w_adv, "advance over the closest work"
    if not applicable:
        top = axes[0]
        top.applicable, top.rating, top.status = True, 0, "submission_only"
        top.anchor = rubric.criterion(top.key).anchors[0]  # type: ignore[union-attr]
        top.role = "strongest innovation axis"
        top.adjustments.append("No substantive innovation of any kind is described, so the strongest innovation axis counts as 0.")
        adv.weight, top.weight = w_adv / (w_adv + w_top), w_top / (w_adv + w_top)
        return
    if not rated:
        applicable[0].weight, applicable[0].role = w_top, "strongest innovation axis (not rated)"
        return
    top = rated[0]
    top.weight, top.role = w_top, "strongest innovation axis"
    others = [r for r in applicable if r is not top]
    for r in others:
        if not _independent(r, top):
            r.role = "same contribution as the strongest axis; not counted twice"
    indep = [r for r in others if _independent(r, top)]
    if not indep:
        adv.weight, top.weight = w_adv / (w_adv + w_top), w_top / (w_adv + w_top)
        top.adjustments.append("No additional, independent contribution applies, so its 15% is shared proportionally with the "
                               "advance and this axis.")
        return
    best = next((r for r in rated[1:] if r in indep), None)
    if best is None:
        indep[0].weight, indep[0].role = w_add, "additional independent contribution (not rated)"
    else:
        best.weight, best.role = w_add, "additional independent contribution"
    for r in indep:
        if r.role is None:
            r.role = "not counted: weaker than the counted axes"


def assess(rubric: rb.Rubric, dim: Any, ctx: Context, *, attr: str = "rating", proposed: bool = False) -> list[CriterionResult]:
    """Validates the model's ratings for one dimension and applies the caps. Every criterion of the
    rubric gets a result; anything missing or invalid is insufficient evidence."""
    given: dict[str, Any] = {}
    items = dim if isinstance(dim, list) else (_get(dim, "criteria", []) or [])
    for item in items:
        key = str(_get(item, "id", None) or _get(item, "criterion", "") or "").strip()
        if rubric.criterion(key) is None:
            if key:
                ctx.flags.append(f"{rubric.name}: the model rated an unknown criterion '{key[:40]}'; ignored.")
            continue
        given.setdefault(key, item)  # the first answer for a criterion counts
    novelty = rubric.aggregate is not None
    gaps = claim_gaps(ctx.claim) if novelty else []
    max_overlap = max((c.overlap.get("contribution") or 0 for c in ctx.comparisons), default=0)
    compared = [c for c in ctx.comparisons if c.whole_overlap is not None]
    used: set[tuple[str, str]] = set()
    results: list[CriterionResult] = []
    for c in sorted(rubric.criteria, key=lambda c: -c.weight):
        item = given.get(c.key)
        r = CriterionResult(key=c.key, name=c.name, weight=c.weight, essential=c.essential, basis=c.basis)
        if item is None:
            r.reasoning = ctx.assessment_missing or "Not rated by the model."
            results.append(r)
            continue
        raw_rating = _get(item, attr) if attr != "rating_full" else _get(item, "full", _get(item, "rating_full"))
        rating = valid_rating(raw_rating)
        if novelty:
            r.parts = [str(x) for x in (_get(item, "parts", []) or [])][:6]
            if c.axis and _get(item, "applies", True) is False:
                r.applicable = False
                r.reasoning = str(_get(item, "why", None) or _get(item, "reasoning", "") or "")[:600]
                results.append(r)
                continue
            if proposed:  # the proposed rating is never below what the evidence supports
                supported_raw = valid_rating(_get(item, "rating"))
                if rating is None or (supported_raw is not None and supported_raw > rating):
                    rating, raw_rating = supported_raw, _get(item, "rating")
        src_ids = _get(item, "src", None)
        if src_ids is None:
            src_ids = _get(item, "source_ids", []) or []
        status = _get(item, "status", None)
        if status not in STATUS:  # compact answers carry no status: it follows from the rating and the sources
            status = "insufficient" if rating is None else "supported" if src_ids else "submission_only"
        r.reasoning = str(_get(item, "why", None) or _get(item, "reasoning", "") or "")[:600]
        r.benefit = _get(item, "benefit", None) if _get(item, "benefit", None) in ("proposed", "demonstrated", "n/a") else None
        if raw_rating is not None and rating is None:
            r.adjustments.append(f"The model gave {str(raw_rating)[:10]!s}, which is not a rating from 0 to 4; treated as insufficient evidence.")
        # sources: only ids that were retrieved
        ids, bad = [], []
        for sid in src_ids:
            (ids if sid in ctx.sources else bad).append(sid)
        if bad:
            r.adjustments.append(f"Removed source ids that were not retrieved: {', '.join(map(str, bad[:5]))}.")
            ctx.flags.append(f"{rubric.name} / {c.name}: the model cited ids that were not retrieved ({', '.join(map(str, bad[:5]))}).")
        quote = str(_get(item, "quote", "") or "")[:300]
        ev = []
        for i, sid in enumerate(dict.fromkeys(ids)):
            q = quote if i == 0 else ""
            ev.append(EvidenceRef(source_id=sid, exists=exists_label(ctx.sources[sid]), quote=q, quote_checked=bool(q) and ctx.quote_found(q, sid)))
        # the same quotation (or, without one, the same source) supports one evidence criterion per dimension
        if c.basis in ("evidence", "evidence_only"):
            kept = []
            for e in ev:
                k = (e.source_id, _key(e.quote))
                if k in used:
                    r.adjustments.append(f"{e.source_id} already supports another criterion here with the same evidence; not counted twice.")
                    continue
                used.add(k)
                kept.append(e)
            ev = kept
        r.evidence = ev
        against = _get(item, "against", None)
        if against is None:
            against = _get(item, "contradicting_source_ids", []) or []
        r.contradicted_by = [s for s in against if s in ctx.sources]
        if rating is None or status == "insufficient":
            r.status, r.rating = "insufficient", None
            results.append(r)
            continue
        if status == "supported" and not ev:
            status = "submission_only"
            r.adjustments.append("Marked as supported, but no valid source was left: treated as judged from the submission.")
        if c.basis == "comparison" and not compared and not proposed:
            r.status, r.rating = "insufficient", None
            r.adjustments.append("Needs retrieved solutions to compare with, and none was compared.")
            results.append(r)
            continue
        if c.basis == "evidence_only" and status != "supported":
            r.status, r.rating = "insufficient", None
            r.adjustments.append("Needs a retrieved source; a rating from the submission alone is not accepted here.")
            results.append(r)
            continue
        # caps
        before = rating
        if c.proposed_cap is not None and r.benefit != "demonstrated" and rating > c.proposed_cap:
            rating = c.proposed_cap
            r.adjustments.append(f"Capped at {c.proposed_cap}: the benefit is proposed, not demonstrated.")
        if novelty and c.essential:
            cap = max(0, 5 - max_overlap) if max_overlap >= 3 else 4
            if ctx.relevant_searches < 0.75 and not proposed:
                cap = min(cap, 3)
            if rating > cap:
                rating = cap
                why = (f"a compared solution already overlaps the core contribution at {max_overlap}/4" if max_overlap >= 3
                       else f"only {round(ctx.relevant_searches * 100)}% of the relevant searches worked")
                r.adjustments.append(f"Capped at {cap}: {why}.")
        if rubric.key == "potential" and c.key == "economics" and ctx.viability_problem and rating > 0:
            rating = 0
            r.adjustments.append(f"Set to 0: {ctx.viability_problem}")
        if before - rating >= 2:
            r.contradicted_by = r.contradicted_by or ["(evidence elsewhere in this report)"]
        # novelty: originality needs a stated, testable contribution, and evidence for anything above 1 (rules, not contradictions)
        if novelty and gaps and rating > 1:
            rating = 1
            r.adjustments.append(f"Capped at 1: the submission does not state {', '.join(gaps)}; terminology, complexity and "
                                 "ambition are not novelty.")
        if novelty and not proposed and rating > 1 and status != "supported":
            rating = 1
            r.adjustments.append("Capped at 1: a rating above 1 needs cited sources showing what exists; this rests on the submission.")
        if novelty and not proposed and rating >= 3:
            compared_ids = {x.source_id for x in ctx.comparisons}
            if not any(e.source_id in compared_ids for e in ev):
                rating = 2
                r.adjustments.append("Capped at 2: a rating of 3 or 4 needs cited compared solutions that show what exists today.")
            elif len(ctx.on_topic) < 2:
                rating = 2
                r.adjustments.append("Capped at 2: fewer than two on-topic solutions were compared, so what already exists is not "
                                     "known well enough to call this original.")
        r.rating, r.status = rating, status
        r.anchor = c.anchors[rating]
        results.append(r)
    order = [c.key for c in rubric.criteria]
    results = sorted(results, key=lambda r: order.index(r.key))
    if novelty:
        aggregate(rubric, results)
    return results


# ------------------------------------------------------------------ state and confidence


def state_of(rubric: rb.Rubric, results: list[CriterionResult], coverage: float, ctx: Context, *,
             proposed: bool = False) -> tuple[str, list[str]]:
    """(state, reasons)."""
    reasons: list[str] = []
    missing = [r.name for r in results if r.essential and r.rating is None]
    if missing:
        return "withheld", [f"the essential criterion '{', '.join(missing)}' could not be rated"]
    if rubric.aggregate:
        if any((r.role or "").startswith("strongest") and r.rating is None for r in results):
            return "withheld", ["no innovation axis the idea claims could be rated"]
        if any((r.role or "").startswith("additional") and r.rating is None for r in results):
            reasons.append("the additional contribution could not be rated; its 15% is left unrated, not reassigned")
        gaps = claim_gaps(ctx.claim)
        if gaps:
            reasons.append(f"the submission does not state {', '.join(gaps)}")
        if proposed:
            return ("provisional" if reasons else "scored"), reasons
    if coverage < ctx.provisional_coverage:
        return "withheld", [f"only {round(coverage * 100)}% of the criteria weight could be rated (at least {round(ctx.provisional_coverage * 100)}% is needed)"]
    if rubric.key == "novelty" and ctx.relevant_searches < 0.5:
        return "withheld", [f"only {round(ctx.relevant_searches * 100)}% of the relevant searches worked; not finding things is not evidence of novelty"]
    if coverage < ctx.min_coverage:
        reasons.append(f"{round(coverage * 100)}% of the criteria weight was rated (a full score needs {round(ctx.min_coverage * 100)}%)")
    weak = [r.name for r in results if r.essential and r.basis in ("evidence", "evidence_only") and r.status == "submission_only"]
    if weak:
        reasons.append(f"'{', '.join(weak)}' rests on your submission alone")
    if rubric.key == "novelty":
        if len(ctx.on_topic) < 2:
            reasons.append(f"only {len(ctx.on_topic)} on-topic solution(s) were compared; not finding matches is not originality")
        elif ctx.cores_unaddressed:
            reasons.append("no compared solution addresses a core contribution, so the closest work may have been missed")
    if rubric.key in ("novelty", "similarity", "differentiation") and 0.5 <= ctx.relevant_searches < 0.75:
        reasons.append(f"{round(ctx.relevant_searches * 100)}% of the relevant searches worked")
    if rubric.key == "novelty":
        used = [ctx.sources[e.source_id] for r in results for e in r.evidence if e.source_id in ctx.sources]
        if used and all(depth(s) <= 0.5 for s in used):
            reasons.append("the sources compared were read as abstracts or excerpts only")
    return ("provisional" if reasons else "scored"), reasons


def confidence_of(rubric_key: str, used: list[Source], results: list[CriterionResult], ctx: Context, state: str,
                  covered_ids: set[str]) -> tuple[str, dict[str, float], list[str]]:
    essential = ctx.essential_ids
    parts = {
        "contribution_coverage": ctx.contribution_coverage(covered_ids) if essential else (1.0 if used else 0.0),
        "source_quality": mean(source_quality(s) for s in used) if used else 0.0,
        "direct_relevance": mean(min(1.0, s.relevance / 0.6) for s in used) if used else 0.0,
        "independence": min(1.0, len({_owner(s) for s in used}) / 4) if used else 0.0,
        "inspection_depth": mean(depth(s) for s in used) if used else 0.0,
        "consistency": 1 - (sum(bool(r.contradicted_by) for r in results if r.rating is not None)
                            / max(1, sum(r.rating is not None for r in results))),
    }
    total = sum(CONFIDENCE_WEIGHTS[k] * v for k, v in parts.items())
    level = "high" if total >= 0.75 else "medium" if total >= 0.5 else "low"
    caps: list[str] = []

    def cap(to: str, why: str) -> None:
        nonlocal level
        if LEVELS.index(to) < LEVELS.index(level):
            level = to
            caps.append(why)

    if not used:
        cap("low", "no retrieved source supports this assessment")
    if used and all(depth(s) <= 0.5 for s in used):  # every dimension: a claim read in an excerpt is not a claim checked in full
        cap("medium", "judged from abstracts or excerpts only")
    if parts["contribution_coverage"] < 0.25:
        cap("low", "the sources cover under a quarter of the core contributions")
    elif parts["contribution_coverage"] < 0.5:
        cap("medium", "the sources cover under half of the core contributions")
    if any(r.essential and r.basis in ("evidence", "evidence_only") and r.status == "submission_only" for r in results):
        cap("low", "critical evidence is missing: an essential criterion rests on the submission alone")
    if rubric_key != "feasibility":
        if ctx.relevant_searches < 0.5:
            cap("low", f"only {round(ctx.relevant_searches * 100)}% of the relevant searches worked")
        elif ctx.relevant_searches < 1:
            down = LEVELS[max(0, LEVELS.index(level) - 1)]
            cap(down, f"{round(ctx.relevant_searches * 100)}% of the relevant searches worked")
    if any(r.contradicted_by for r in results if r.rating is not None):
        cap("low", "evidence points different ways on at least one criterion")
    if rubric_key == "novelty" and (len(ctx.on_topic) < 2 or ctx.cores_unaddressed):
        cap("low", "thin retrieval: too little on-topic prior work was found to judge originality")
    if state == "provisional":
        cap("medium", "the score is provisional")
    if state == "withheld":
        level = "low"
    return level, {k: round(v, 2) for k, v in parts.items()}, caps


def band_of(value: int | None) -> str:
    return "insufficient" if value is None else "low" if value < 34 else "moderate" if value < 67 else "high"


def next_action(rubric: rb.Rubric, results: list[CriterionResult], state: str, given: str) -> str:
    given = (given or "").strip()
    if given and len(given) <= 400:
        return given
    if state == "withheld":
        need = [r.name.lower() for r in results if r.rating is None and (r.essential or r.weight >= 0.2)]
        return "Find evidence for: " + ", ".join(need[:3]) + "." if need else "Gather evidence for the unrated criteria."
    if state == "provisional":
        need = [r.name.lower() for r in results if r.rating is None]
        return ("Firm this up by finding evidence for: " + ", ".join(need[:3]) + ".") if need else \
            "Back the criteria judged from your submission with independent sources."
    low = min((r for r in results if r.rating is not None), key=lambda r: (r.rating, -r.weight), default=None)
    crit = rubric.criterion(low.key) if low else None
    return f"Work on the weakest criterion, {low.name.lower()}: {crit.question}" if low and crit else "Re-check after the next search."


def _summary(results: list[CriterionResult], coverage: float, state: str, reasons: list[str]) -> str:
    rated = [r for r in results if r.rating is not None]
    applicable = [r for r in results if r.applicable]
    text = f"{len(rated)} of {len(applicable)} criteria rated ({round(coverage * 100)}% of the weight)."
    if len(applicable) < len(results):
        text += f" {len(results) - len(applicable)} not part of this idea."
    if state == "withheld":
        return f"Withheld: {'; '.join(reasons)}. {text} A number would be a guess."
    if state == "provisional":
        return f"Provisional: {'; '.join(reasons)}. {text}"
    return text


NOVELTY_METHOD = ("Novelty = 40% advance over the closest existing work + 45% the strongest innovation axis + 15% one additional "
                  "axis about an independent contribution, each rated 0-4 against written anchors and scaled to 0-100. If no "
                  "additional contribution applies, its 15% is shared proportionally between the other two; if one applies but "
                  "could not be rated, it stays unrated and the score is provisional. Evidence-supported originality uses the "
                  "ratings the compared sources support (above 1 needs cited sources, above 2 compared work showing what exists); "
                  "proposed originality uses the ratings if the proposal's claims hold. Both need a stated contribution, a "
                  "difference from existing approaches and a way to test it. These weights are an initial, unvalidated design choice.")


def make_score(key: str, rubric: rb.Rubric, results: list[CriterionResult], ctx: Context, *, used: list[Source],
               covered_ids: set[str], limitations: list[str], action: str, method: str, name: str | None = None) -> Score:
    value, coverage = weighted((r.weight, r.rating) for r in results)
    state, reasons = state_of(rubric, results, coverage, ctx)
    if state == "withheld":
        value = None
    level, parts, caps = confidence_of(rubric.key, used, results, ctx, state, covered_ids)
    lim = [x.strip()[:300] for x in limitations if x and x.strip()][:3]
    if ctx.provider_note and rubric.key != "similarity":
        lim.append(ctx.provider_note)
    return Score(
        key=key, name=name or rubric.name, value=value, band=band_of(value),  # type: ignore[arg-type]
        criteria=[f"{r.name} ({round(r.weight * 100)}%)" for r in results],
        method=method, inputs={"coverage": coverage, "state": state, "ratings": {r.key: r.rating for r in results}},
        explanation=_summary(results, coverage, state, reasons),
        source_ids=list(dict.fromkeys(s.id for s in used))[:12], confidence=level,  # type: ignore[arg-type]
        disclaimer=DISCLAIMER, engine="v2", state=state, coverage=coverage, higher_is=rubric.higher_is,  # type: ignore[arg-type]
        rubric=rubric.name, criteria_detail=results, confidence_parts=parts, confidence_caps=caps, limitations=lim,
        next_action=next_action(rubric, results, state, action),
    )


METHOD = ("Each criterion is rated 0-4 against written anchors (shown per criterion). The score is the weighted mean of the rated criteria, "
          "scaled to 0-100; criteria without enough evidence are left out, not counted as zero. Scored needs the essential criterion and at least "
          "{min}% of the weight; {prov}-{min}% or an essential criterion judged from the submission alone gives a provisional score; less is withheld. "
          "Confidence = 30% contribution coverage + 20% source quality + 20% relevance + 10% independence + 10% inspection depth + 10% consistency, "
          "then capped. These are unvalidated heuristics.")


# ------------------------------------------------------------------ the whole evaluation


def _used(results: list[CriterionResult], ctx: Context) -> list[Source]:
    ids = dict.fromkeys(e.source_id for r in results for e in r.evidence)
    return [ctx.sources[i] for i in ids if i in ctx.sources]


def _covered(used: list[Source], ctx: Context) -> set[str]:
    ids = {s.id for s in used}
    return {c for x in ctx.comparisons if x.source_id in ids for c in x.covers}


def evaluate(assessment: Any, ctx: Context) -> tuple[list[Score], Evaluation]:
    """Five scores (novelty, similarity, differentiation, feasibility, potential) and the evaluation record."""
    method = METHOD.format(min=round(ctx.min_coverage * 100), prov=round(ctx.provisional_coverage * 100))
    scores: dict[str, Score] = {}

    # similarity: the closest supported match, rated per solution in the interpret call
    best = closest(ctx.comparisons)
    sim_results: list[CriterionResult] = []
    for c in rb.SIMILARITY.criteria:
        rating = best.overlap.get(c.key) if best else None
        src = ctx.sources.get(best.source_id) if best else None
        sim_results.append(CriterionResult(
            key=c.key, name=c.name, weight=c.weight, essential=c.essential, basis=c.basis, rating=rating,
            status="supported" if rating is not None else "insufficient", anchor=c.anchors[rating] if rating is not None else None,
            reasoning=(f"Closest match: {best.name} ({best.source_id})." if best else
                       "No retrieved solution was compared with the idea." if not ctx.comparisons else "No compared solution could be rated on this."),
            evidence=[EvidenceRef(source_id=src.id, exists=exists_label(src))] if src and rating is not None else []))
    dist = distributed(ctx.contributions, ctx.comparisons)
    sim_lim = []
    if best:
        others = [x for x in ctx.comparisons if x.source_id != best.source_id and x.whole_overlap is not None]
        sim_lim.append(f"Closest supported match: {best.name} ({best.source_id}), {best.whole_overlap}/100 whole-idea overlap. "
                       f"{len(others)} other solutions were compared on their own; finding more does not raise this score.")
    ess = [d for d in dist if d.essential]
    if ess:
        n = sum(bool(d.covered_by) for d in ess)
        sup = [d for d in dist if d.parent]
        extra = f", and {sum(bool(d.covered_by) for d in sup)} of {len(sup)} supporting components" if sup else ""
        sim_lim.append(f"Distributed overlap: {n} of {len(ess)} core contributions{extra} are each addressed by at least one solution "
                       f"(different solutions may cover different parts).")
    if best and best.notes:
        sim_lim.append(f"Checked against the source text: {best.notes[0]}.")
    if ctx.relevant_searches < 0.75 and best:
        sim_lim.append(f"Only {round(ctx.relevant_searches * 100)}% of the relevant searches worked, so a closer solution may have been missed.")
    sim_used = [ctx.sources[x.source_id] for x in ctx.comparisons if x.whole_overlap is not None and x.source_id in ctx.sources][:10]
    sim_state_ctx = ctx
    scores["similarity"] = make_score("similarity", rb.SIMILARITY, sim_results, sim_state_ctx, used=sim_used,
                                      covered_ids={c for x in ctx.comparisons for c in x.covers}, limitations=sim_lim[:3], action="",
                                      method=method + " Similarity is the closest single match, rated per solution.")
    if best is None and ctx.comparisons:
        scores["similarity"].explanation = ("Withheld: no compared solution had its core-contribution overlap rated. "
                                           + scores["similarity"].explanation.split(": ", 1)[-1])

    # the dimensions rated in the synthesis call
    rubric_name, potential = rb.potential_rubric(ctx.category, ctx.kind)
    novelty_rubric = rb.NOVELTY_RUBRICS.get(ctx.family, rb.NOVELTY)
    ctx.claim = _get(assessment, "novelty_claim")
    dims = {"novelty": novelty_rubric, "differentiation": rb.DIFFERENTIATION, "feasibility": rb.FEASIBILITY, "potential": potential}
    for key, rubric in dims.items():
        dim = _get(assessment, key)
        results = assess(rubric, dim, ctx)
        used = _used(results, ctx)
        lim = list(_get(dim, "limitations", []) or [])
        if key == "potential" and ctx.category_note:
            lim.insert(0, ctx.category_note)
        if key == "novelty" and ctx.relevant_searches < 1:
            lim.insert(0, f"{round(ctx.relevant_searches * 100)}% of the relevant searches worked; failed searches are not treated as novelty.")
        s = make_score(key, rubric, results, ctx, used=used, covered_ids=_covered(used, ctx), limitations=lim,
                       action=str(_get(dim, "next_action", "") or ""), method=NOVELTY_METHOD if key == "novelty" else method)
        rated = [r for r in results if r.rating is not None]
        if key in ("novelty", "differentiation") and best and s.state != "withheld" and rated and not _get(dim, "next_action"):
            low = min(rated, key=lambda r: (r.rating, -r.weight))
            s.next_action = (f"Compare the idea directly with the closest match, {best.name} ({best.source_id}), and show evidence "
                             f"for its weakest criterion here, {low.name.lower()}.")
        if key == "feasibility":
            full = assess(rubric, dim, ctx, attr="rating_full")
            fv, fc = weighted((r.weight, r.rating) for r in full)
            fstate, _ = state_of(rubric, full, fc, ctx)
            s.variants.append(ScoreVariant(key="full_vision", label="Full vision", value=None if fstate == "withheld" else fv,
                                           state=fstate, coverage=fc, criteria_detail=full))  # type: ignore[arg-type]
            s.name = "Feasibility (MVP)"
        if key == "novelty":
            prop = assess(rubric, dim, ctx, attr="rating_full", proposed=True)
            pv, pc = weighted((r.weight, r.rating) for r in prop)
            pstate, _ = state_of(rubric, prop, pc, ctx, proposed=True)
            s.variants.append(ScoreVariant(key="proposed", label="Proposed originality (if its claims hold)",
                                           value=None if pstate == "withheld" else pv, state=pstate, coverage=pc,  # type: ignore[arg-type]
                                           criteria_detail=prop))
            s.name = "Novelty (evidence-supported)"
            s.notes.append(f"Rubric: {rb.FAMILY_NAME.get(ctx.family, ctx.family)} novelty, because {ctx.family_reason or 'of the category'}.")
            s.notes.append("Evidence-supported originality is what the retrieved comparisons support, not established originality: "
                           "automated retrieval cannot establish that something is new.")
            maturity = str(_get(ctx.claim, "maturity", "") or "")
            if ctx.family == "research" and maturity in rb.RESEARCH_MATURITY:
                s.notes.append(f"Research maturity (descriptive, not scored): {rb.RESEARCH_MATURITY[maturity]}. Research potential is "
                               f"not publication readiness: as submitted, it is {rb.PUBLICATION_READINESS[maturity]}.")
        scores[key] = s

    papers = [s for s in ctx.sources.values() if s.type == "paper"]
    maturity = str(_get(ctx.claim, "maturity", "") or "")
    record = Evaluation(
        schema_version=rb.SCHEMA_VERSION, novelty_family=ctx.family, novelty_family_reason=ctx.family_reason,
        research_maturity=maturity if ctx.family == "research" and maturity in rb.RESEARCH_MATURITY else None,
        rubric=rubric_name, contributions=ctx.contributions, comparisons=ctx.comparisons, distributed=dist,
        closest_match=best.source_id if best else None, searches_worked={k: round(v, 2) for k, v in ctx.searches_worked.items()},
        literature={"papers": len(papers), "papers_compared": sum(1 for x in ctx.comparisons if x.type == "paper"),
                    "essential_contributions_in_literature": sum(1 for d in ess if any(ctx.sources.get(i) and ctx.sources[i].type == "paper" for i in d.covered_by))},
        notes=[n for n in [ctx.category_note, ctx.provider_note, ctx.assessment_missing] if n],
    )
    return [scores[k] for k in rb.ORDER], record
