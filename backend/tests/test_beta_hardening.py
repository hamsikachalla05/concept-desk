"""Final checks before the public beta: labels, gaps, code relevance, limits, privacy and notices."""

import asyncio
import threading
import uuid
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app import limits
from app.config import Settings, get_settings
from app.db import Analysis, Base, Idea, UsageRow, get_engine, reset_engine, session_scope
from app.report.notices import EVIDENCE_ONLY, OUTDATED, PARTIAL, is_outdated, with_notices
from app.research import facts, repofit
from app.research.claims import DOCUMENTED, OPPORTUNITY, need_from
from app.research.evidence import EvidenceRegistry
from app.research.fakes import FakeLLM
from app.research.pipeline import ResearchPipeline
from app.research.provenance import origin
from app.research.text import core_terms
from app.llm.client import LLMClient
from app.schemas import METHODOLOGY_V1 as METHODOLOGY, Claim

from .factories import IDEA, adapters, desk_cookie
from .test_api import client, wait_done  # noqa: F401
from .test_api import DESK, IDEA as BODY, OTHER


def reg(excerpt, *, url="https://example.com/a", type="web", title="A page", **meta):
    r = EvidenceRegistry()
    r.add(type=type, provider="x", title=title, url=url, excerpt=excerpt, metadata=meta, verification="reachable")
    return r


def label(text, excerpt, **kw):
    return reg(excerpt, **kw).validate_claim(Claim(text=text, label="VERIFIED", source_ids=["S1"])).label


# ------------------------------------------------------------------ 2. VERIFIED is conservative

POLL = "A 2015 poll conducted by Harris Poll found that 64 percent of adults over the age of 40 were interested in natural burial."


@pytest.mark.parametrize("text,expected", [
    ("A 2015 poll found 64% of adults over the age of 40 were interested in natural burial.", "VERIFIED"),
    ("A 2016 poll found 64% of adults over the age of 40 were interested in natural burial.", "UNVERIFIED"),  # the real mistake
    ("A 2015 poll found 46% of adults over the age of 40 were interested in natural burial.", "UNVERIFIED"),
    ("A 2015 poll found 64% of adults over the age of 50 were interested in natural burial.", "UNVERIFIED"),
    ("A 2015 poll by Gallup found adults over the age of 40 were interested in natural burial.", "INFERRED"),
    ("A 2015 poll confirms adults over the age of 40 were interested in natural burial.", "INFERRED"),
])
def test_dates_figures_and_names_must_be_in_the_source(text, expected):
    assert label(text, POLL) == expected


def test_publication_year_cannot_vouch_for_a_year_in_the_text():
    kw = dict(type="paper", year=2016, url="https://doi.org/10.1/x")
    assert label("A 2016 poll found adults over the age of 40 were interested in natural burial.", POLL, **kw) == "UNVERIFIED"
    assert label("Adults over the age of 40 were interested in natural burial (2016).", POLL, **kw) == "VERIFIED"


def test_a_figure_from_another_part_of_the_page_is_not_confirmation():
    far = "Cyclists wear helmets to stay safe on busy roads every day. " + "Unrelated words about gardens and kitchens. " * 30 + "Founded in 1998."
    assert label("Cyclists wear helmets to stay safe on busy roads since 1998.", far) == "INFERRED"


@pytest.mark.parametrize("a,b,same", [("64%", "64 percent", True), ("1,500 users", "1500 users", True), ("$5 million", "5 million", False),
                                      ("5 million", "$5 million", False), ("64%", "64 people", False), ("2 years", "two years", True)])
def test_the_same_figure_written_differently(a, b, same):
    assert (not facts.problems(f"It says {a}.", [f"It says {b}."])[0]) is same


def test_codes_and_source_ids_are_not_figures():
    assert facts.quantities("The MPU6050 sensor (S16) and COVID-19 and B2B") == set()


def test_names_at_the_start_of_a_sentence():
    assert facts.names("Several apps exist.") == []
    assert facts.names("TickTick offers streaks.") == ["TickTick"]
    assert "Harris Poll" in facts.names("A survey by Harris Poll was run.")


def test_the_users_own_words_need_no_source():
    r = reg("Planner for students with exam reminders and study dates.")
    r.idea_text = "Zebra Planner for students"
    assert r.validate_claim(Claim(text="Planner for students with exam reminders, unlike Zebra Planner", label="VERIFIED", source_ids=["S1"])).label != "UNVERIFIED"


# ------------------------------------------------------------------ 3. documented needs

NEED = "Clinics struggle with paper records of controlled drugs."


@pytest.mark.parametrize("url,type,expected", [
    ("https://www.reddit.com/r/vet/1", "web", "independent"),
    ("https://www.dea.gov/report", "web", "independent"),
    ("https://www.ox.ac.uk/study", "web", "independent"),
    ("https://doi.org/10.1/x", "paper", "independent"),
    ("https://www.prnewswire.com/x", "web", "vendor"),
    ("https://apps.apple.com/app/x", "web", "vendor"),
    ("https://brand.com/press-release/x", "web", "vendor"),
    ("https://github.com/a/b", "github", "vendor"),
    ("https://someblog.net/post", "web", "unclear"),
])
def test_who_is_speaking(url, type, expected):
    assert origin(reg(NEED, url=url, type=type).get("S1")) == expected


def test_a_products_own_blog_is_a_seller():
    s = reg(NEED, url="https://blog.logrx.com/why").get("S1")
    assert origin(s) == "unclear" and origin(s, {"logrx.com"}) == "vendor"
    assert origin(reg("Book a demo of our platform today.", url="https://x.net").get("S1")) == "vendor"


@pytest.mark.parametrize("url,prefix,lab", [("https://www.reddit.com/r/vet/1", DOCUMENTED, "VERIFIED"),
                                            ("https://www.prnewswire.com/x", OPPORTUNITY, "INFERRED"),
                                            ("https://someblog.net/post", OPPORTUNITY, "INFERRED")])
def test_only_independent_evidence_documents_a_need(url, prefix, lab):
    r = reg(NEED, url=url)
    r.idea_terms = core_terms("controlled drug records for vet clinics")
    c = r.validate_claim(need_from("Clinics struggle with paper records", "S1", "", r))
    assert c.text.startswith(prefix) and c.label == lab


def test_a_true_need_about_something_else_is_dropped():
    r = reg("The unique structure of livestock keratin waste makes its valorization a great challenge.", type="paper")
    r.idea_terms = core_terms("memorial tree from hair and nail clippings subscription")
    assert need_from("makes its valorization a great challenge", "S1", "", r) is None


def test_a_model_cannot_call_something_documented():
    p = ResearchPipeline(adapters=[], llm=LLMClient(), verify_urls=False)
    p.registry = reg(NEED)
    item = type("I", (), dict(text="Documented need for digital drug records.", label="VERIFIED", source_ids=["S1"], quote="Clinics struggle with paper records"))()
    c = p._llm_claim(item, set())
    assert "ocumented" not in c.text and c.label == "INFERRED"


# ------------------------------------------------------------------ 4. repositories

HELMET = dict(functions=["Crash detection", "Automatic text message", "GPS location sharing"], terms=core_terms("helmet crash sensor crash detection gps location bicycle"),
              idea_text="A clip-on sensor for bicycle helmets that detects a crash and texts emergency contacts with a GPS location")


def keep(name, description, idea=HELMET, **meta):
    m = {"name": name, "description": description, "stars": 10, "updated_at": "2026-06-01", **meta}
    return repofit.fit(repofit.repo_text(m), m, **idea)[1] is None


@pytest.mark.parametrize("name,description,kept", [
    ("Crash-Detection-Helmet", "a bike helmet that detects crashes (app to call emergency services)", True),
    ("SmartHelmet", "Crash detection with MPU6050 and GPS for a bicycle helmet", True),
    ("Spidey-tracker", "Spider-Man themed tactical multi-tracker firmware for espressif 32 with GPS", False),
    ("MarioKartHelmet", "Helmet with sensor that shows Mario Kart items after a crash", False),
    ("awesome-bike-crash", "A curated list of bicycle crash detection resources", False),
    ("crash-course", "Tutorial: detect a crash with a helmet sensor, step by step exercise", False),
    ("mesh-radio", "Long range radio API", False),
])
def test_repositories_must_do_something_the_idea_needs(name, description, kept):
    assert keep(name, description) is kept


def test_a_game_idea_keeps_game_code():
    idea = dict(functions=["Multiplayer chess game"], terms=core_terms("multiplayer chess game online"), idea_text="A multiplayer chess game for schools")
    assert keep("chess-game", "Multiplayer chess game server", idea)


def test_dead_code_is_dropped_unless_it_fits_very_well():
    weak, strong = "Helmet crash logger", "Bicycle helmet sensor that detects a crash and shares GPS location with emergency contacts"
    for meta in ({"archived": True}, {"fork": True}, {"updated_at": "2017-01-01", "stars": 0}):
        assert not keep("x", weak, **meta) and keep("x", strong, **meta)


# ------------------------------------------------------------------ 5. limits

def req(ip="1.1.1.1", *xff):
    return Request({"type": "http", "client": (ip, 1), "headers": [(b"x-forwarded-for", x.encode()) for x in xff]})


@pytest.fixture
def limited(monkeypatch, tmp_path):
    for k, v in {"PUBLIC_LIMITS": "true", "LIMIT_REPORTS_PER_DESK_PER_DAY": "3", "LIMIT_REPORTS_PER_IP_PER_DAY": "5", "LIMIT_REPORTS_TOTAL_PER_DAY": "7",
                 "DATABASE_URL": f"sqlite:///{tmp_path.as_posix()}/l.db"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    reset_engine()
    Base.metadata.create_all(get_engine())
    yield
    reset_engine()


def together(n, make):
    """How many of n simultaneous requests, each on its own connection, got through."""
    gate, ok, odd = threading.Barrier(n), [], []

    def one(i):
        db = session_scope()
        try:
            gate.wait()
            desk, request = make(i)
            for _ in range(200):
                try:
                    limits.take_report(db, desk, request)
                    db.commit()
                    ok.append(i)
                except HTTPException:
                    db.rollback()
                except Exception as e:  # SQLite allows one writer at a time
                    db.rollback()
                    if "locked" in str(e):
                        continue
                    odd.append(e)
                break
        finally:
            db.close()

    ts = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not odd, odd
    return len(ok)


def test_new_browser_ids_at_the_same_moment_do_not_beat_the_network_limit(limited):
    assert together(20, lambda i: (str(uuid.uuid4()), req("1.1.1.1"))) == 5


def test_new_networks_at_the_same_moment_do_not_beat_the_overall_limit(limited):
    assert together(20, lambda i: (str(uuid.uuid4()), req(f"2.2.2.{i}"))) == 7


def test_forged_addresses_at_the_same_moment_count_as_one_network(limited):
    assert together(20, lambda i: (str(uuid.uuid4()), req("1.1.1.1", f"6.6.6.{i}"))) == 5


def test_forged_entries_before_our_proxys_are_ignored(limited, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    get_settings.cache_clear()
    assert together(20, lambda i: (str(uuid.uuid4()), req("10.0.0.1", f"6.6.6.{i}, 5.5.5.5"))) == 5


def test_one_report_at_a_time(limited):
    db = session_scope()
    idea = Idea(desk_id="d", title="t", description="d")
    db.add(idea)
    db.flush()
    db.add(Analysis(idea_id=idea.id, desk_id="d", status="running", progress=[]))
    db.commit()
    with pytest.raises(HTTPException, match="in progress"):
        limits.take_report(db, "d", req())
    assert db.query(UsageRow).filter(UsageRow.count > 0).count() == 0  # and it cost nothing
    db.close()


@pytest.mark.parametrize("hops,headers,expected", [
    ("0", ["9.9.9.9"], "1.1.1.1"), ("1", ["9.9.9.9, 5.5.5.5"], "5.5.5.5"), ("2", ["6.6.6.6, 5.5.5.5, 10.0.0.1"], "5.5.5.5"),
    ("1", ["6.6.6.6", "5.5.5.5"], "5.5.5.5"),  # two separate headers
    ("3", ["5.5.5.5"], "1.1.1.1"), ("1", ["nonsense"], "1.1.1.1"), ("1", [], "1.1.1.1"), ("1", ["5.5.5.5:443"], "5.5.5.5"),
])
def test_which_address_counts(monkeypatch, hops, headers, expected):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", hops)
    get_settings.cache_clear()
    assert limits.client_ip(req("1.1.1.1", *headers)) == expected


def test_one_ipv6_home_is_one_network():
    assert limits.client_ip(req("2001:db8:1:2::1")) == limits.client_ip(req("2001:db8:1:2:ffff::9")) != limits.client_ip(req("2001:db8:1:3::1"))
    assert limits.client_ip(req("::ffff:1.2.3.4")) == "1.2.3.4"


@pytest.mark.parametrize("env,on", [("production", True), ("prod", True), ("PRODUCTION", True), ("staging", True), ("development", False), ("test", False)])
def test_a_typo_in_the_environment_name_leaves_limits_on(env, on):
    assert Settings(app_env=env, public_limits=None).limits_on is on


def test_browser_id_resets_hit_the_hourly_network_limit(client, monkeypatch):  # noqa: F811
    from app.ratelimit import RateLimiter
    from app.routers import analyses
    monkeypatch.setattr(analyses, "_ip_limiter", RateLimiter(3, 3600))
    codes = [client.post("/api/analyses", json=BODY, headers=desk_cookie()).status_code for _ in range(5)]
    assert codes == [202, 202, 202, 429, 429]


# ------------------------------------------------------------------ 6 and 7. what a report is not

async def test_evidence_only_reports_say_so_first():
    r = await ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False).run(IDEA)
    assert r.mode == "evidence_only" and not r.llm_used and r.methodology == METHODOLOGY
    assert r.executive_summary[0].text.startswith(EVIDENCE_ONLY) and r.limitations.notes[0].startswith(EVIDENCE_ONLY)
    again = with_notices(with_notices(r))
    assert sum(c.text.startswith(EVIDENCE_ONLY) for c in again.executive_summary) == 1


async def test_a_half_finished_ai_analysis_says_so():
    from .test_hallucination import llm_outputs
    r = await ResearchPipeline(adapters=adapters(), llm=FakeLLM(llm_outputs([]), fail={"LLMInterpretation"}), verify_urls=False).run(IDEA)
    assert r.mode == "live" and r.executive_summary[0].text.startswith(PARTIAL)


async def test_old_reports_are_marked_and_demo_is_not():
    r = await ResearchPipeline(adapters=adapters(), llm=LLMClient(), verify_urls=False).run(IDEA)
    assert not is_outdated(r)
    old = r.model_copy(deep=True)
    old.methodology = None
    shown = with_notices(old)
    assert shown.executive_summary[0].text.startswith(OUTDATED) and shown.limitations.notes[0].startswith(OUTDATED)
    old.is_demo = True
    assert not is_outdated(old)


def test_old_reports_are_marked_in_the_app_list_and_pdf(client):  # noqa: F811
    aid = client.post("/api/analyses", json=BODY, headers=DESK).json()["id"]
    wait_done(client, aid)
    db = session_scope()
    a = db.get(Analysis, aid)
    a.report = {k: v for k, v in a.report.items() if k != "methodology"}
    db.commit()
    db.close()
    got = client.get(f"/api/analyses/{aid}", headers=DESK).json()
    assert got["report"]["executive_summary"][0]["text"].startswith(OUTDATED)
    assert next(x for x in client.get("/api/analyses", headers=DESK).json() if x["id"] == aid)["headline"].startswith(OUTDATED)
    assert client.get(f"/api/analyses/{aid}/pdf", headers=DESK).status_code == 200


def test_saved_model_answers_from_older_methods_are_not_reused(monkeypatch):
    from app.config import get_settings
    from app.llm.prompts import prompt_version
    from app.schemas import METHODOLOGY_V2
    assert METHODOLOGY in prompt_version()  # which is part of every saved answer's key
    monkeypatch.setenv("EVALUATION_ENGINE", "v2")
    get_settings.cache_clear()
    assert METHODOLOGY_V2 in prompt_version() and METHODOLOGY not in prompt_version()


# ------------------------------------------------------------------ 8. privacy

def test_no_endpoint_shows_or_changes_another_desks_work(client):  # noqa: F811
    made = client.post("/api/analyses", json=BODY, headers=DESK).json()
    aid, iid = made["id"], made["idea_id"]
    wait_done(client, aid)
    tries = [client.get(f"/api/analyses/{aid}", headers=OTHER), client.get(f"/api/analyses/{aid}/pdf", headers=OTHER),
             client.post(f"/api/analyses/{aid}/rerun", headers=OTHER), client.delete(f"/api/analyses/{aid}", headers=OTHER),
             client.patch(f"/api/ideas/{iid}/bookmark", json={"bookmarked": True}, headers=OTHER)]
    assert [t.status_code for t in tries] == [404] * 5
    assert not any("Study Buddy" in t.text for t in tries)
    for q in ("", "?q=study", "?q=%25", "?bookmarked=false"):
        assert aid not in client.get(f"/api/analyses{q}", headers=OTHER).text
    assert client.get(f"/api/analyses/{aid}", headers=DESK).json()["bookmarked"] is False


def test_every_private_endpoint_needs_a_desk_session(client):  # noqa: F811
    """Fails if somebody adds an endpoint without protecting it."""
    from fastapi.routing import APIRoute

    from app.main import app
    from app.routers import analyses
    from app.session import desk_session

    def uses(dep, target):
        return any(d.call is target or uses(d, target) for d in dep.dependencies)

    public = {"/api/health", "/api/demo/report", "/api/demo/report/pdf"}
    routes = [r for r in [*app.routes, *analyses.router.routes] if isinstance(r, APIRoute) and r.path.startswith("/api/")]
    assert len(routes) > len(public) + 5
    assert public < {r.path for r in routes}
    for r in routes:
        if r.path not in public:
            assert uses(r.dependant, desk_session), r.path


@pytest.mark.parametrize("bad", ["1", "desk-test-0001", "3f2b8c1e-9a4d-1e7b-8c61-5d0a92f7b314", "x" * 42, "x" * 44, "a" * 42 + "!"])
def test_made_up_session_cookies_get_a_new_desk(bad):
    from app.session import desk_of, desk_session
    r = Request({"type": "http", "headers": [(b"cookie", f"cd_session={bad}".encode())]})
    assert desk_session(r) == desk_of(r.state.session_token) and r.state.session_token != bad


def test_old_desk_ids_are_checked_before_moving():
    from app.routers.analyses import legacy_desk_id
    for bad in ["1", "00000000-0000-4000-8000-000000000000", "11111111-1111-4111-8111-111111111111",
                "3f2b8c1e-9a4d-1e7b-8c61-5d0a92f7b314", "3f2b8c1e-9a4d-4e7b-8c61-5d0a92f7b314x"]:
        assert legacy_desk_id(bad) is None
    for _ in range(500):
        assert legacy_desk_id(str(uuid.uuid4()).upper())


def test_private_answers_are_not_kept_by_browsers_or_proxies(client):  # noqa: F811
    assert client.get("/api/analyses", headers=DESK).headers["Cache-Control"] == "no-store"


# ------------------------------------------------------------------ 1. the built-in example

def test_the_example_shows_todays_rules():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    copies = [(root / p).read_text(encoding="utf-8") for p in
              ("shared/demo-report.json", "backend/app/assets/demo-report.json", "frontend/src/data/demo-report.json")]
    assert len(set(copies)) == 1
    demo = json.loads(copies[0])
    from app.schemas import METHODOLOGY_Q
    assert demo["methodology"] == METHODOLOGY_Q, "run: python -m scripts.build_demo"
    assert demo["scores"] == [], "the example shows the written assessment, not scores"
    assert [q["key"] for q in demo["sections"]] == ["originality", "existing_work", "differentiation", "feasibility", "potential"]
    assert all(q["written_by"] == "model" and q["evidence"] and q["limitations"] and q["recommendations"] for q in demo["sections"])
    assert demo["is_demo"] and demo["limitations"]["notes"][0].startswith("DEMO DATA")
    assert {g["label"] for g in demo["gaps"]} >= {"VERIFIED", "INFERRED", "UNVERIFIED"}
    assert {c["kind"] for c in demo["competitors"]} == {"direct", "indirect", "alternative"}
    assert {p["relationship"] for p in demo["research"]} == {"direct", "background"}
    assert all(s["confidence"] in ("low", "medium", "high") for s in demo["scores"])
    assert all(".example" in s["url"] or "//example.com" in s["url"] or "/10.5555/" in s["url"] for s in demo["sources"])
