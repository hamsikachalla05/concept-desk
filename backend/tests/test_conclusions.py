"""What a report may conclude. Cases come from the five-idea audit of 11 Dec 2026."""

import pytest
import httpx

from app.llm.client import LLMClient
from app.research import pages
from app.research.claims import DOCUMENTED, HYPOTHESIS, OPPORTUNITY, contradicted_by, sort_conclusion
from app.research.evidence import EvidenceRegistry, is_absence
from app.research.pages import html_to_text, read_page
from app.research.pipeline import ResearchPipeline
from app.research.text import feature_mentioned, own_site
from app.schemas import Claim, IdeaIn


def reg(*texts, title="Daily Planner"):
    r = EvidenceRegistry()
    for i, t in enumerate(texts):
        r.add(type="web", provider="tavily", title=f"{title} {i}", url=f"https://p{i}.example/", excerpt=t, verification="reachable")
    return r


# ------------------------------------------------------------------ absence

@pytest.mark.parametrize("text", [
    "Existing studies focus on runoff or road dust but not specifically on rainwater.",
    "Automated reminders are not mentioned in any of the surveyed competitors.",
    "Few existing tools combine both in one place.",
    "Current studies do not link them to highway traffic.",
    "Existing solutions do not clearly advertise integrated appointment scheduling.",
])
def test_absence_wording_is_recognised_and_never_verified(text):
    r = reg("Studies of road dust and highway runoff and rainwater reminders tools in one place link traffic competitors surveyed")
    assert is_absence(text)
    assert r.validate_claim(Claim(text=text, label="VERIFIED", source_ids=["S1"])).label != "VERIFIED"


@pytest.mark.parametrize("text", ["Families lack a sustainable way to remember someone.", "Owners forget doses when they have no routine."])
def test_the_users_own_problem_is_not_an_absence_claim(text):
    assert not is_absence(text)
    assert "pages retrieved" not in reg("x").validate_claim(Claim(text=text, label="INFERRED")).text


def test_absence_claim_contradicted_by_a_product_page_is_found():
    r = reg("Daily planner with reminders for every task.")
    assert contradicted_by("Automated reminders are not mentioned in any of the surveyed competitors.", r, {"S1"}).id == "S1"
    assert contradicted_by("Blockchain badges are not mentioned in any of the surveyed competitors.", r, {"S1"}) is None


def test_contradicted_gap_is_removed_from_the_report():
    p = ResearchPipeline(adapters=[], llm=LLMClient(), verify_urls=False)
    p.registry = reg("Daily planner with reminders for every task.")
    assert p._conclusion("No competitor offers automated reminders.", ["S1"], "", "", {"S1"}) is None
    assert any("rests on something not existing" in f.message for f in p.registry.flags)


# ------------------------------------------------------------------ documented, potential, hypothesis

def test_three_kinds_of_gap():
    r = EvidenceRegistry()
    r.add(type="web", provider="tavily", title="Planner app complaints", url="https://www.reddit.com/r/planner/1", verification="reachable", excerpt="Reviewers say the app is too expensive for students and has no offline mode.")
    doc = sort_conclusion("Price matters.", ["S1"], r, how_to_test="x", quote="too expensive for students")
    assert doc.label == "VERIFIED" and doc.text.startswith(DOCUMENTED)
    assert r.validate_claim(doc).label == "VERIFIED"
    opp = sort_conclusion("A cheaper student plan could stand out.", ["S1"], r, how_to_test="x")
    assert opp.label == "INFERRED" and opp.text.startswith(OPPORTUNITY)
    hyp = sort_conclusion("No competitor offers a student plan.", ["S1"], r, how_to_test="Ask ten students")
    assert hyp.label == "UNVERIFIED" and hyp.text.startswith(HYPOTHESIS) and "Ask ten students" in hyp.text


def test_invented_or_promotional_quote_does_not_document_a_need():
    r = reg("Our wonderful app organises your whole day beautifully.")
    for q in ("users are furious about missing reminders", "organises your whole day beautifully"):
        assert sort_conclusion("Users want it.", ["S1"], r, how_to_test="x", quote=q).label != "VERIFIED"


def test_verified_claim_needs_an_exact_quote():
    p = ResearchPipeline(adapters=[], llm=LLMClient(), verify_urls=False)
    p.registry = reg("Daily planner with reminders for every task.")
    item = lambda q: type("I", (), dict(text="It has reminders.", label="VERIFIED", source_ids=["S1"], quote=q))()  # noqa: E731
    assert p._llm_claim(item("planner with reminders for"), set()).label == "VERIFIED"
    assert p._llm_claim(item("has the best reminders"), set()).label == "INFERRED"


# ------------------------------------------------------------------ features, sites, duplicates

def test_adjectives_do_not_hide_a_feature():
    assert feature_mentioned("Automated reminders", "Daily planner with reminders")
    assert not feature_mentioned("Automated reminders", "Daily planner with themes")


def test_own_site_versus_shop():
    assert own_site("VetSnap", "https://vetsnap.com/")
    assert not own_site("Aleck Tocsen", "https://www.merlincycles.com/x", {"helmet"})


def test_near_identical_pages_count_once():
    t = "The council announced on Monday that a new composting service for salons will start in March across the whole of the city region."
    r = reg(t, t + " Read more here.", "Something entirely different about vets and their medicine cupboards, with enough words to be compared properly.")
    assert r.merge_duplicates() == 1 and len(r.of_type("web")) == 2


def test_products_on_one_review_page_stay_separate():
    p = ResearchPipeline(adapters=[], llm=LLMClient(), verify_urls=False)
    p.registry.add(type="web", provider="tavily", title="Best crash sensors reviewed", url="https://mag.example/blog/best-sensors",
                   excerpt="ICEdot clips on to helmets. Specialized ANGi detects crashes.", verification="reachable")
    from app.llm.prompts import LLMInterpretation
    from app.research.understanding import heuristic_profile
    out = LLMInterpretation.model_validate({"papers": [], "competitors": [
        {"source_id": "S1", "name": n, "kind": "direct", "description": "Detects crashes."} for n in ("ICEdot", "Specialized ANGi")]})
    idea = IdeaIn(title="Helmet sensor", description="A clip-on sensor that detects crashes for cyclists.", category="hardware")
    assert p._competitors_from_llm(out, heuristic_profile(idea)) == []
    assert {c.name for c in p._merge_competitors(p.leads)} == {"ICEdot", "Specialized ANGi"}


# ------------------------------------------------------------------ full pages

def test_html_to_text_drops_menus_and_scripts():
    t = html_to_text("<nav>Menu</nav><script>x()</script><h1>Title</h1><p>Body &amp; more</p>")
    assert t == "Title\nBody & more"


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://localhost/x", "http://10.0.0.5/", "http://169.254.169.254/latest", "ftp://a.example/"])
async def test_private_addresses_are_never_opened(url):
    def boom(request):
        raise AssertionError("must not be requested")
    async with httpx.AsyncClient(transport=httpx.MockTransport(boom)) as c:
        text, why = await read_page(c, url)
    assert text is None and "public" in why


async def _public(host):
    return True


@pytest.mark.parametrize("robots,ok", [("User-agent: *\nDisallow: /", False), ("User-agent: *\nDisallow: /private", True)])
async def test_robots_is_respected(monkeypatch, robots, ok):
    monkeypatch.setattr(pages, "is_public_host", _public)
    body = "<p>" + "Plain words about the product. " * 20 + "</p>"

    def handler(request):
        return httpx.Response(200, text=robots) if request.url.path == "/robots.txt" else httpx.Response(200, html=body)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        text, why = await read_page(c, "https://shop.example/a", force_refresh=True)
    assert bool(text) is ok


async def test_redirect_to_private_address_is_refused(monkeypatch):
    async def host(h):
        return h == "shop.example"
    monkeypatch.setattr(pages, "is_public_host", host)

    def handler(request):
        return httpx.Response(404) if request.url.path == "/robots.txt" else httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        text, _ = await read_page(c, "https://shop.example/a", force_refresh=True)
    assert text is None


def test_describing_words_added_to_a_product_name_do_not_drop_it():
    from app.research.evidence import EvidenceRegistry
    from app.research.text import topic_stem
    reg = EvidenceRegistry(); s = reg.add(provider="t", type="web", title="Aleck Tocsen Crash Helmet Sensor",
        url="https://example.com/tocsen", excerpt="The Tocsen clips on. An emergency alert is sent.", verification="unchecked")
    sid = s if isinstance(s, str) else s.id
    assert reg.printed_name("Tocsen Crash Sensor", sid, {topic_stem(w) for w in ("crash", "sensor", "helmet")}).startswith("Tocsen")
    assert reg.printed_name("Smart Helmet with Emergency Alert", sid, {topic_stem(w) for w in ("crash", "sensor", "helmet")}) is None  # ordinary words are no brand
    assert reg.printed_name("Inventa Crash Sensor", sid, {topic_stem(w) for w in ("crash", "sensor", "helmet")}) is None


def test_a_sentence_about_one_device_is_not_a_need():
    from app.research.claims import states_need
    assert not states_need("this device still lacks collision detection")
    assert states_need("clinics struggle with paper logs")
