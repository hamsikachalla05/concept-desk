"""The three live V2 runs of 12 Dec 2026 (GCACE, Velnora before and after the optimisation), replayed offline through today's engine.

The fixture holds what those runs retrieved and the models' actual answers (comparison call and
assessment), saved from the local answer cache. The assessment was given in the earlier, longer
format; it is read here through the same validation, so the before/after differences come from the
engine's rules, not from new model answers. Run with -s for the criterion-level table.
"""

import gzip
import json
from pathlib import Path

import pytest

from app.research import economics as econ
from app.research import evaluation as ev
from app.research.evidence import EvidenceRegistry
from app.schemas import Contribution, IdeaIn, Score, Source

LIVE = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "live_v2_20261212.json.gz").read_bytes()))


def replay(key: str):
    d = LIVE[key]
    rep = d["report"]
    sources = {s["id"]: Source.model_validate(s) for s in rep["sources"]}
    reg = EvidenceRegistry()
    reg._sources = dict(sources)  # noqa: SLF001 - read-only replay
    contributions = [Contribution.model_validate(c) for c in rep["evaluation"]["contributions"]]
    items = []
    names = {c["source_id"]: c["name"] for c in rep["evaluation"]["comparisons"]}
    for group, typ in (("competitors", "product"), ("papers", "paper"), ("repositories", "repository")):
        for x in d["interpret"].get(group, []):
            src = sources.get(x["source_id"])
            if src is None or x.get("relationship") == "unrelated" or x.get("role") == "unrelated":
                continue
            items.append((x["source_id"], x.get("name") or names.get(x["source_id"]) or src.title[:120], typ, x.get("overlap"), x.get("covers") or []))
    idea = IdeaIn.model_validate(rep["idea"])
    broke = [u for u in econ.unit_economics(idea) if u.problem]
    ctx = ev.Context(sources=sources, contributions=contributions, comparisons=ev.compare(items, contributions, sources),
                     kind=rep["profile"].get("idea_type") or "software", category=idea.category,
                     searches_worked=rep["evaluation"]["searches_worked"], quote_found=lambda q, s: bool(q) and reg.quote_found(q, s),
                     viability_problem=(f"your own figures leave the business {broke[0].money(broke[0].retained)} per payment" if broke else None))
    return ev.evaluate(d["assessment"], ctx)


def before(key: str) -> dict[str, Score]:
    return {s["key"]: Score.model_validate(s) for s in LIVE[key]["report"]["scores"]}


@pytest.mark.parametrize("key", sorted(LIVE))
def test_live_runs_replay_with_the_same_dimensions_and_rules(key):
    scores, record = replay(key)
    assert [s.key for s in scores] == ["novelty", "similarity", "differentiation", "feasibility", "potential"]
    for s in scores:
        assert (s.value is None) == (s.state == "withheld")


def test_gcace_closest_match_now_overlaps_on_method():
    scores, record = replay("gcace")
    s44 = next(c for c in record.comparisons if c.source_id == "S44")
    assert s44.overlap["methodology"] >= 3 and len(s44.covers) > 1 and s44.notes
    sim = next(s for s in scores if s.key == "similarity")
    old = before("gcace")["similarity"]
    assert sim.value >= old.value  # more overlap found in the same source; never less


def test_velnora_margin_still_sets_economic_sustainability_to_zero():
    scores, _ = replay("velnora")
    pot = next(s for s in scores if s.key == "potential")
    sus = next(r for r in pot.criteria_detail if r.key == "sustainability")
    assert sus.rating == 0


def test_velnora_novelty_from_an_unseen_combination_is_no_longer_rated_high():
    """The second live Velnora answer rated core originality 3 because 'combining 30-day customer acquisition
    with a cashback split is not in sources', and integration 3 from the submission alone."""
    scores, _ = replay("velnora_b")
    nov = next(s for s in scores if s.key == "novelty")
    assert nov.value < before("velnora_b")["novelty"].value
    assert all(r.rating is None or r.rating <= 2 for r in nov.criteria_detail)


def test_print_before_after(capsys):
    def print(*a):  # the Windows console may not take every character in a source title
        import builtins
        builtins.print(" ".join(map(str, a)).encode("ascii", "replace").decode())
    with capsys.disabled():
        for key in sorted(LIVE):
            scores, record = replay(key)
            old = before(key)
            print(f"\n== {key}: closest {LIVE[key]['report']['evaluation']['closest_match']} -> {record.closest_match}")
            for s in scores:
                o = old[s.key]
                print(f"  {s.key:15} before {o.value}({o.state},{o.confidence}) after {s.value}({s.state},{s.confidence})"
                      + (f" caps {s.confidence_caps}" if s.confidence_caps else ""))
                ob = {r.key: r.rating for r in o.criteria_detail}
                changed = [f"{r.key} {ob.get(r.key)}->{r.rating}" for r in s.criteria_detail if ob.get(r.key) != r.rating]
                if changed:
                    print("     criteria changed:", ", ".join(changed))
                if s.key == "novelty":
                    for r in s.criteria_detail:
                        print(f"     {r.key:18} {ob.get(r.key)}->{r.rating} {r.novelty_type or '':13} {r.status:15} {[e.source_id for e in r.evidence]} "
                              + " | ".join(r.adjustments))
                    print("     limitations:", " | ".join(s.limitations[:3]))
            for c in record.comparisons[:3]:
                print(f"  compared {c.source_id} whole={c.whole_overlap} overlap={c.overlap} covers={c.covers} notes={c.notes}")
