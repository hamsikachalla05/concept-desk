"""Faithfulness rules from the 12 Dec 2026 review of five live reports.

Two kinds of test. The replays run the five recorded reports (searches and model answers saved
offline, so nothing touches the network) through today's pipeline and assert general properties,
never the wording of one report. The unseen examples are made-up ideas and sources that no rule
was written against, so a rule that only fits the five reports fails here.
"""

import gzip
import json
from pathlib import Path

import pytest

from app.research import economics as econ
from app.research import feasibility as feas
from app.research import integrity as ig
from app.research.adapters.base import Adapter, RawResult
from app.research.claims import DOCUMENTED, HYPOTHESIS, OPPORTUNITY
from app.research.evidence import EvidenceRegistry
from app.research.fakes import FakeAdapter, FakeLLM
from app.research.pipeline import ResearchPipeline
from app.research.scoring import confidence
from app.schemas import Claim, IdeaIn, ProviderStatus, Report, Source

DATA = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "five_reports_20261212.json.gz").read_bytes()))
KEYS = sorted(DATA)


class Replay(Adapter):
    def __init__(self, provider, source_type, searches):
        self.provider, self.label, self.source_type, self._searches = provider, provider, source_type, searches

    async def search(self, client, query, limit):
        return [RawResult(r["title"], r["url"], r["excerpt"], dict(r["metadata"]), r["verification"])
                for r in self._searches.get(query, [])][:limit]


_cache: dict[str, Report] = {}


async def replay(key: str) -> Report:
    if key not in _cache:
        d = DATA[key]
        ads = [Replay("tavily", "web", d["search"].get("tavily", {})), Replay("github", "github", d["search"].get("github", {})),
               Replay("openalex", "paper", d["search"].get("openalex", {})), Replay("semantic_scholar", "paper", d["search"].get("semantic_scholar", {}))]
        _cache[key] = await ResearchPipeline(adapters=ads, llm=FakeLLM(d["model"]), verify_urls=False).run(IdeaIn(**d["idea"]))
    return _cache[key]


def registry_of(report: Report) -> EvidenceRegistry:
    reg = EvidenceRegistry()
    reg._sources = {s.id: s for s in report.sources}  # noqa: SLF001 - a read-only view of the finished report
    return reg


def all_claims(r: Report) -> list[Claim]:
    return [*r.executive_summary, *r.problem_audience, *r.final_assessment, *r.gaps, r.novelty.statement, *(d.rationale for d in r.differentiation)]


def recommendation_texts(r: Report) -> list[str]:
    return [r.mvp.summary, *r.mvp.features, *r.mvp.architecture, *(i for p in r.roadmap for i in p.items),
            *(x.mitigation for x in r.risks), *(s.choice for s in r.stack), *(f"{d.title}. {d.rationale.text}" for d in r.differentiation)]


@pytest.fixture(params=KEYS)
def key(request):
    return request.param


# ====================================================================== replays of the five reports


async def test_no_claim_says_a_source_lacks_what_its_own_title_or_abstract_states(key):
    r = await replay(key)
    reg, claims = registry_of(r), all_claims(r)
    for c in claims:
        if c.text.startswith((DOCUMENTED, OPPORTUNITY)):
            continue
        assert ig.contradicted_absence(c, reg, claims) is None, c.text


async def test_novelty_is_only_ever_a_hypothesis_that_names_what_to_check(key):
    r = await replay(key)
    for c in all_claims(r):
        if ig.claims_novelty(c.text):
            assert c.label in ("UNVERIFIED", "NOT_FOUND"), c.text
            assert ig.NOT_FOUND_PHRASE in c.text.lower(), c.text


async def test_the_submitters_money_and_constraints_are_kept_word_for_word(key):
    r = await replay(key)
    promises = ig.commitments(r.idea)
    shown = " ".join(c.text for c in r.problem_audience)
    for sentence in promises.statements:
        assert sentence in shown
    for text in recommendation_texts(r):
        if ig.changes_plan(text, promises):
            assert ig.EXTENSION in text or text.startswith("Extension:"), text


async def test_a_plan_that_keeps_nothing_per_payment_is_said_plainly(key):
    r = await replay(key)
    broke = [u for u in econ.unit_economics(r.idea) if u.problem]
    if not broke:
        assert not any("keeps ₹0" in c.text or "keeps $0" in c.text for c in r.executive_summary)
        return
    assert any("keeps" in c.text and u.money(u.retained) in c.text for u in broke for c in r.executive_summary)
    assert any(x.severity == "high" and "keeps" in x.risk for x in r.risks)
    assert any(f.name == "Unit economics" and f.level == "high" for f in r.feasibility.factors)


async def test_every_summary_statement_says_what_kind_it_is(key):
    r = await replay(key)
    for c in [*r.executive_summary, *r.problem_audience, *r.final_assessment]:
        if c.label == "NOT_FOUND" or "sources searched" in c.text or "pages retrieved" in c.text:
            continue
        assert c.text.startswith(ig.KNOWN_PREFIXES), c.text
        if c.text.startswith("Evidence: "):
            assert c.source_ids, c.text
        if c.text.startswith("Assumption: "):
            assert c.label == "UNVERIFIED", c.text


async def test_no_method_is_given_a_different_guarantee_without_a_warning(key):
    r = await replay(key)
    stated = ig.stated_guarantees(r.idea, ig.component_list(r.profile.key_features))
    texts = [c.text for c in all_claims(r)] + [f"{s.choice}: {s.reason}" for s in r.stack] + [x.risk for x in r.risks] + [r.mvp.summary, *r.mvp.features]
    for t in texts:
        if ig.conflation(t, stated):
            assert "(Check:" in t, t


async def test_the_best_retrieved_paper_for_each_component_is_kept(key):
    r = await replay(key)
    comps = ig.component_list(r.profile.key_features)
    kept = {p.source_id for p in r.research}
    papers = [s for s in r.sources if s.type == "paper"]
    for c in comps:
        named = [s for s in papers if c in (s.metadata.get("components") or [])]
        if named and len(r.research) == 8:
            assert kept & {s.id for s in named}, c


async def test_papers_are_listed_by_relevance_not_by_citations(key):
    r = await replay(key)
    # A paper may come before a clearly more relevant one only if it is not merely the more cited one.
    cites = [(p.citation_count or 0, p.relevance) for p in r.research]
    for (ca, ra), (cb, rb) in zip(cites, cites[1:]):
        if rb >= ra + 2 * ig.TIE and cb < ca:
            pytest.fail("a more cited, less relevant paper was put first")


async def test_confidence_reports_component_coverage(key):
    r = await replay(key)
    for s in r.scores:
        parts = s.inputs["confidence_parts"]
        assert set(parts) >= {"components", "full_text", "searches"}
        if s.value is not None and s.key != "feasibility" and parts["components"] < 0.5:
            assert s.confidence != "high", s.key


async def test_feasibility_rules_need_what_the_idea_actually_proposes(key):
    r = await replay(key)
    names = {f.name for f in r.feasibility.factors}
    triggered = r.scores[2].inputs["triggered_by"]
    for rule, word in triggered.items():
        assert word.lower() not in ("dataset", "datasets", "data set"), (rule, word)
    assert "Custom model training" not in names or "train" in " ".join(r.idea.model_dump(exclude_none=True).values()).lower()


async def test_the_gcace_style_contradiction_is_resolved_in_the_recording():
    """The recorded synthesis said a paper lacks confidence-sequence guarantees although its title says Confidence-Sequence."""
    r = await replay("gcace")
    text = " ".join(d.rationale.text for d in r.differentiation)
    assert "lacks formal confidence-sequence" not in text.split("An earlier draft said")[0]
    assert any("still has to be shown" in d.rationale.text for d in r.differentiation)


# ====================================================================== unseen examples


def test_unit_economics_reads_many_ways_of_writing_a_price():
    def one(text):
        return econ.unit_economics(IdeaIn(title="Unseen idea", description="x" * 30, solution=text))

    zero = one("Members pay $20 a month; $15 goes to the coach and $5 covers hosting.")
    assert zero and zero[0].problem and zero[0].retained == 0
    loss = one("Riders pay €10 per ride and €12 is paid to the driver as a guaranteed fare.")
    assert loss and loss[0].problem and loss[0].retained == -2
    fine = one("Customers pay ₹500 per box, of which 20% goes to the farmer.")
    assert fine and not fine[0].problem and fine[0].retained == 400
    rs = one("Each subscription of Rs 300 includes a 10% commission for the seller and Rs 200 goes to the kitchen partner.")
    assert rs and rs[0].retained == 70
    assert one("We raised $2 million in 2024 from investors.") == []
    assert "keeps $0" in zero[0].summary() and "loses €2" in loss[0].summary()


def _registry(*sources: Source) -> EvidenceRegistry:
    reg = EvidenceRegistry()
    for s in sources:
        reg._sources[s.id] = s  # noqa: SLF001
    return reg


def _paper(sid, title, abstract="", cites=0, relevance=0.5):
    return Source(id=sid, type="paper", provider="openalex", title=title, url=f"https://doi.org/10.1/{sid}", retrieved_at="2026-12-12T00:00:00Z",
                  excerpt=abstract, metadata={"abstract": abstract, "citation_count": cites}, relevance=relevance)


def test_a_claim_that_a_paper_lacks_what_its_title_names_is_replaced():
    reg = _registry(_paper("S1", "Conformal Risk Control for Recommender Feedback Loops"))
    bad = Claim(text="Prior work (S1) studies feedback loops but lacks conformal risk control.", label="INFERRED")
    found = ig.contradicted_absence(bad, reg, [bad])
    assert found and found.where == "title"
    fixed = ig.resolve_contradiction(bad, found, reg)
    assert fixed.label == "UNVERIFIED" and "S1" in fixed.source_ids and "abstract" in fixed.text
    fine = Claim(text="Prior work (S1) lacks a field deployment in hospitals.", label="INFERRED")
    assert ig.contradicted_absence(fine, reg, [fine]) is None


def test_a_claim_contradicted_by_another_section_is_caught():
    reg = _registry(_paper("S4", "A study of soil sensors", "We measured soil moisture."))
    positive = Claim(text="S4 reports calibrated nitrate readings from field probes.", label="INFERRED", source_ids=["S4"])
    negative = Claim(text="S4 does not provide calibrated nitrate readings.", label="INFERRED", source_ids=["S4"])
    found = ig.contradicted_absence(negative, reg, [positive, negative])
    assert found and found.where == "another section"


def test_what_a_paper_proves_needs_more_than_its_abstract():
    reg = _registry(_paper("S2", "Sequential tests for drift", "We propose sequential tests for drift in sensor networks."))
    proves = Claim(text="S2 proves Type I error control under optional stopping.", label="VERIFIED", source_ids=["S2"])
    out = ig.check_paper_claim(proves, reg)
    assert out.label in ("INFERRED", "UNVERIFIED") and "abstract" in out.note
    lacks = Claim(text="S2 does not guarantee bounded detection delay.", label="INFERRED", source_ids=["S2"])
    assert ig.check_paper_claim(lacks, reg).label == "UNVERIFIED"


@pytest.mark.parametrize("text", [
    "Our approach is the first to combine acoustic sensing with crop insurance.",
    "This framework is novel because it merges two audits.",
    "The service uniquely pairs tutors with parents.",
    "No prior work has combined these signals.",
    "The pipeline joins radar mapping and inundation mapping, which has not been demonstrated together in the cited literature.",
])
def test_novelty_becomes_a_hypothesis_naming_the_closest_work(text):
    src = _paper("S9", "Acoustic crop monitoring")
    out = ig.hedge_novelty(Claim(text=text, label="INFERRED"), ig.Closest(src, "Acoustic crop monitoring", ["acoustic sensing"]), _registry(src))
    assert out.label == "UNVERIFIED" and out.text.startswith(HYPOTHESIS)
    assert ig.NOT_FOUND_PHRASE in out.text and "S9" in out.text and "acoustic sensing" in out.text
    assert not ig.claims_novelty("No unique capability was identified.")


def test_one_statistical_guarantee_is_not_passed_off_as_another():
    idea = IdeaIn(title="Line monitor", description="Monitoring a bottling line with CUSUM charts.",
                  solution="CUSUM charts with a guaranteed in-control average run length of 500.\nBootstrap intervals with 95% coverage.")
    comps = ["CUSUM charts", "Bootstrap intervals"]
    stated = ig.stated_guarantees(idea, comps)
    assert stated == {"CUSUM charts": {"arl"}, "Bootstrap intervals": {"coverage"}}
    assert ig.conflation("CUSUM charts keep the Type I error at 5% over the whole run.", stated)
    assert ig.conflation("CUSUM charts keep the average run length above 500.", stated) is None
    assert ig.conflation("Bootstrap intervals give 95% coverage.", stated) is None


def test_recommendations_may_extend_the_plan_but_never_silently_replace_it():
    idea = IdeaIn(title="Coach club", description="A coaching club for runners, run by volunteers in the park.",
                  solution="Members pay $20 a month; $15 goes to the coach and $5 covers hosting. Beginner sessions are free.")
    promises = ig.commitments(idea)
    assert any("$20" in s for s in promises.statements)
    assert ig.changes_plan("Charge $30 and take a 20% commission from coaches.", promises)
    assert ig.changes_plan("Switch to an advertising-funded model.", promises)
    assert ig.changes_plan("Add a referral programme and a waitlist page.", promises) is None
    marked = ig.mark_extension("Charge $30.", "uses figures not in your submission ($30)")
    assert marked.startswith(ig.EXTENSION) and "your own plan is unchanged" in marked


def test_citations_only_break_ties_between_equally_relevant_papers():
    comps = ["sap flow sensing"]
    domain = {"orchard", "irrig"}
    relevant = _paper("S1", "Sap flow sensing for orchard irrigation", "Sap flow sensing in orchards guides irrigation.", cites=3, relevance=0.6)
    famous = _paper("S2", "Deep learning", "A review of deep learning.", cites=50000, relevance=0.3)
    ranks = {s.id: ig.rank_paper(s, comps, domain) for s in (relevant, famous)}
    assert [s.id for s in ig.ranked([famous, relevant], ranks)] == ["S1", "S2"]
    twin_a = _paper("S3", "Sap flow sensing in orchards", "Sap flow sensing in orchard irrigation.", cites=900, relevance=0.6)
    twin_b = _paper("S4", "Sap flow sensing in orchards", "Sap flow sensing in orchard irrigation.", cites=2, relevance=0.6)
    ranks = {s.id: ig.rank_paper(s, comps, domain) for s in (twin_a, twin_b)}
    assert [s.id for s in ig.ranked([twin_b, twin_a], ranks)] == ["S3", "S4"]


def test_a_foundational_paper_is_not_crowded_out_by_papers_that_only_share_words():
    comps = ["conformal prediction", "label shift"]
    domain = {"radiology", "triag"}
    founding = _paper("S1", "Conformal prediction", "A tutorial on conformal prediction.", cites=0, relevance=0.3)
    crowd = [_paper(f"S{i}", f"Radiology triage with deep networks {i}", "Radiology triage models and label shift in hospitals.", relevance=0.6)
             for i in range(2, 9)]
    pool = [founding, *crowd]
    ranks = {s.id: ig.rank_paper(s, comps, domain) for s in pool}
    chosen = ig.select_papers(ig.ranked(pool, ranks), ranks, comps, 4)
    assert founding in chosen and len(chosen) == 4


def test_web_results_that_are_papers_join_the_paper_pool():
    paper_page = Source(id="S1", type="web", provider="tavily", title="Doubly robust estimation : Science", url="https://www.science.org/doi/10.1126/science.adi6000",
                        retrieved_at="2026-12-12T00:00:00Z", excerpt="# Doubly robust estimation\n## Abstract\nA framework for ...")
    product = Source(id="S2", type="web", provider="tavily", title="Acme Monitor - pricing", url="https://acme.example/pricing",
                     retrieved_at="2026-12-12T00:00:00Z", excerpt="Plans from $10 a month.")
    assert ig.looks_scholarly(paper_page) and not ig.looks_scholarly(product)
    assert ig.clean_title(paper_page.title) == "Doubly robust estimation"
    assert ig.doi_from_url("https://arxiv.org/abs/2601.01234") == "10.48550/arxiv.2601.01234"


@pytest.mark.parametrize("text,fires", [
    ("We will collect a public dataset of hospital wait times and publish it.", False),
    ("Probe datasets are kept fixed so drift can be attributed.", False),
    ("The system works without training any model; it uses fixed rules.", False),
    ("We train a classifier on labelled photos of leaves.", True),
    ("Fine-tuning a small language model on support tickets.", True),
    ("We build a forecasting model from past sales.", True),
])
def test_custom_model_training_needs_training_intent(text, fires):
    idea = IdeaIn(title="Unseen idea", description=text + " " + "Plain words follow here.", category="software")
    assert any(r.key == "ml_training" for r in feas.detect(idea)) is fires


def test_confidence_falls_when_the_sources_cover_few_of_the_ideas_parts():
    def src(i, comps):
        return Source(id=f"S{i}", type="paper", provider="openalex", title=f"Paper {i}", url=f"https://doi.org/10.1/{i}", retrieved_at="2026-12-12T00:00:00Z",
                      metadata={"authors": [f"Author {i}"], "components": comps, "cross_verified": True}, relevance=0.9)
    providers = [ProviderStatus(provider="openalex", label="OpenAlex", available=True, queries_ok=3)]
    comps = ["a", "b", "c", "d"]
    full, _ = confidence([src(i, comps) for i in range(5)], providers, ["openalex"], ["direct"] * 5, comps)
    thin, parts = confidence([src(i, ["a"]) for i in range(5)], providers, ["openalex"], ["direct"] * 5, comps)
    assert parts["components"] == 0.25 and thin in ("low", "medium")
    assert ["low", "medium", "high"].index(thin) < ["low", "medium", "high"].index(full) or full == "medium"
    none, _ = confidence([src(i, []) for i in range(5)], providers, ["openalex"], ["direct"] * 5, comps)
    assert none == "low"  # every search worked, yet nothing covers the idea


def test_statement_kinds():
    reg = _registry(_paper("S1", "Rainwater microplastics", "We measured microplastics in rainwater."))
    sub = "A study of microplastics in rainwater collected on city rooftops."
    assert ig.classify(Claim(text="The study measures microplastics in rainwater on city rooftops.", label="INFERRED"), sub, reg) == "submission"
    assert ig.classify(Claim(text="Microplastics were measured in rainwater.", label="VERIFIED", source_ids=["S1"]), sub, reg) == "evidence"
    assert ig.classify(Claim(text="Run a pilot on two rooftops first.", label="INFERRED"), sub, reg) == "recommendation"
    assert ig.classify(Claim(text="Councils will fund the sampling.", label="INFERRED"), sub, reg) == "assumption"
    advice = Claim(text="Worth testing: start with whether rooftop samples differ by season.", label="INFERRED", source_ids=["S1"])
    assert ig.classify(advice, sub, reg) == "recommendation"
    out = ig.apply_kind(Claim(text="Councils will fund the sampling.", label="INFERRED"), sub, reg)
    assert out.text.startswith("Assumption: ") and out.label == "UNVERIFIED"


# ====================================================================== an unseen idea end to end

SOCIAL = IdeaIn(
    title="ShareCart - neighbourhood grocery runs",
    description="A neighbourhood service where volunteers do grocery runs for elderly residents who cannot travel.",
    solution="Residents pay ₹40 per delivery, of which ₹30 goes to the volunteer and ₹10 covers fuel. Deliveries happen within 2 hours.",
    audience="elderly residents in Pune",
    category="social_impact",
)


def _synthesis(**over):
    claim = {"text": "", "label": "INFERRED", "source_ids": [], "quote": "", "kind": "assumption"}
    base = {
        "executive_summary": [{**claim, "text": "ShareCart is the first service to combine volunteers with grocery runs."},
                              {**claim, "text": "Residents pay ₹40, of which ₹30 goes to volunteers and ₹10 to fuel, leaving nothing."}],
        "problem_audience": [{**claim, "text": "Elderly residents in Pune cannot travel to shops.", "kind": "submission"}],
        "novelty_statement": {**claim, "text": "The model is unique."},
        "feasibility_factors": [{"name": "Volunteer supply", "level": "moderate", "note": "Volunteers must be recruited."}],
        "external_apis": [], "data_dependencies": [], "bottlenecks": [], "security": [],
        "effort_estimate": {**claim, "text": "A pilot takes weeks."},
        "stack": [{"layer": "Ops", "choice": "WhatsApp groups", "reason": "Already used."}],
        "gaps": [], "differentiation": [{"title": "Charge a subscription", "rationale": {**claim, "text": "Move to a ₹199 monthly subscription with a 15% commission."}, "how_to_test": "Ask ten residents."}],
        "mvp_summary": "A hand-run pilot where residents pay ₹60 per delivery.",
        "mvp_features": ["Order by phone"], "mvp_out_of_scope": [], "mvp_architecture": ["Phone call, volunteer, delivery"],
        "roadmap": [{"phase": "Pilot", "duration": "2 weeks", "items": ["Serve ten residents"]}],
        "risks": [{"risk": "Volunteers drop out", "severity": "moderate", "mitigation": "Offer a stipend.", "label": "INFERRED"}],
        "final_assessment": [{**claim, "text": "You should start with one housing society."}],
    }
    return {**base, **over}


async def test_an_unseen_social_venture_keeps_its_model_and_surfaces_its_economics():
    profile = {"core_problem": "Elderly residents cannot reach shops.", "proposed_solution": "Volunteer grocery runs.", "target_audience": "elderly residents",
               "main_functionality": "Grocery delivery by volunteers.", "key_features": ["volunteer grocery runs", "two-hour delivery"],
               "technical_requirements": [], "keywords": ["grocery delivery", "elderly"], "alternative_terms": [], "competing_categories": [],
               "idea_type": "service", "search_queries": {"web": ["grocery delivery for elderly"], "github": [], "academic": []}}
    llm = FakeLLM({"LLMProfile": profile, "LLMInterpretation": {"competitors": [], "papers": [], "repositories": [], "needs": [], "irrelevant_web": []},
                   "LLMSynthesis": _synthesis()})
    web = FakeAdapter("tavily", "web", [RawResult("ElderMart - groceries for seniors", "https://eldermart.example/", "ElderMart delivers groceries to elderly people.")])
    r = await ResearchPipeline(adapters=[web], llm=llm, verify_urls=False).run(SOCIAL)

    # The economics: ₹40 in, ₹30 + ₹10 out, nothing kept.
    assert any("keeps ₹0" in c.text for c in r.executive_summary)
    assert sum("₹40" in c.text for c in r.executive_summary) == 1  # said once, not again in the model's words
    assert any(f.name == "Unit economics" and f.level == "high" for f in r.feasibility.factors)
    assert r.risks[0].severity == "high" and "₹0" in r.risks[0].risk
    # The submitter's own words are kept, and the changed price is shown as an extension.
    assert any("₹40 per delivery" in c.text for c in r.problem_audience)
    assert r.mvp.summary.startswith(ig.EXTENSION)
    assert r.differentiation[0].title.startswith("Extension:")
    # Novelty only as a hypothesis.
    assert all(ig.NOT_FOUND_PHRASE in c.text.lower() for c in [*r.executive_summary, r.novelty.statement] if ig.claims_novelty(c.text))
    # Kinds.
    assert any(c.text.startswith("Recommendation: ") for c in r.final_assessment)


# ====================================================================== when the writing step fails


async def test_a_failed_writing_step_is_named_and_does_not_misstate_what_the_model_did():
    d = DATA["velnora"]
    ads = [Replay("tavily", "web", d["search"].get("tavily", {})), Replay("github", "github", d["search"].get("github", {})),
           Replay("openalex", "paper", d["search"].get("openalex", {})), Replay("semantic_scholar", "paper", d["search"].get("semantic_scholar", {}))]
    r = await ResearchPipeline(adapters=ads, llm=FakeLLM(d["model"], fail={"LLMSynthesis"}), verify_urls=False).run(IdeaIn(**d["idea"]))
    first = r.executive_summary[0].text
    assert r.mode == "evidence_only" and first.startswith("This is an evidence-only report")
    assert "could not write it" in first and "simulated model failure" in first
    assert "language model did choose the products and papers" in first and "simple rules" not in first
    assert r.limitations.notes[0] == first
    # The ₹0 margin is still worked out without the model.
    assert any("keeps ₹0" in c.text for c in r.executive_summary)


async def test_when_no_model_ran_at_all_the_notice_says_simple_rules_were_used():
    d = DATA["velnora"]
    ads = [Replay("tavily", "web", d["search"].get("tavily", {}))]
    r = await ResearchPipeline(adapters=ads, llm=FakeLLM(d["model"], fail={"LLMProfile", "LLMInterpretation", "LLMSynthesis"}), verify_urls=False).run(IdeaIn(**d["idea"]))
    assert r.mode == "evidence_only" and "picked by simple rules" in r.executive_summary[0].text


def test_the_pdf_marks_an_evidence_only_report_on_the_cover(monkeypatch):
    import asyncio  # noqa: PLC0415

    from app.report import pdf  # noqa: PLC0415

    seen: list[str] = []
    real = pdf.Paragraph

    class spy(real):  # noqa: N801
        def __init__(self, text, *a, **kw):
            seen.append(str(text))
            super().__init__(text, *a, **kw)

    monkeypatch.setattr(pdf, "Paragraph", spy)
    d = DATA["velnora"]
    ads = [Replay("tavily", "web", d["search"].get("tavily", {}))]
    r = asyncio.run(ResearchPipeline(adapters=ads, llm=FakeLLM(d["model"], fail={"LLMSynthesis"}), verify_urls=False).run(IdeaIn(**d["idea"])))
    assert pdf.render_pdf(r)[:4] == b"%PDF"
    assert any(t.startswith("EVIDENCE ONLY") for t in seen[:6])  # on the cover
    assert any("could not write it" in t for t in seen)  # and the reason, in the summary


# ------------------------------------------------------------------ source identity (beta)


def test_a_dropped_source_id_is_never_reused():
    from app.research.evidence import EvidenceRegistry

    reg = EvidenceRegistry()
    a = reg.add(type="web", provider="tavily", title="A", url="https://a.example/")
    b = reg.add(type="web", provider="tavily", title="B", url="https://b.example/")
    c = reg.add(type="web", provider="tavily", title="C", url="https://c.example/")
    reg.drop(b.id)
    d = reg.add(type="web", provider="tavily", title="D", url="https://d.example/")
    assert d.id not in {a.id, b.id, c.id}
    assert reg.get(c.id).title == "C" and reg.get(c.id).url == "https://c.example/"  # not overwritten
    assert reg.consistent("https://c.example/", [c.id]) == [c.id]
    assert reg.consistent("https://c.example/", [d.id]) == []
