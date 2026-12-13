"""Build shared/demo-report.json: a clearly labelled DEMO report from FICTIONAL sources.

Every product, repository and paper below is invented for demonstration and uses
reserved example domains (.example, example.com) and the Crossref test DOI prefix
10.5555, so none can be mistaken for a real citation. The model's answers are written by
hand below, and then go through the same checks and scoring as a real report. Nothing is
sent anywhere.

    python -m scripts.build_demo
"""

import asyncio
import json
from pathlib import Path

from app.config import get_settings
from app.research.adapters.base import RawResult
from app.research.fakes import FakeAdapter, FakeLLM
from app.research.pipeline import ResearchPipeline
from app.schemas import IdeaIn

IDEA = IdeaIn(
    title="Petal Clinic",
    description=(
        "A mobile app that diagnoses houseplant problems from a photo of a leaf and gives a step-by-step "
        "care plan, with a plant care journal that tracks recovery over time."
    ),
    problem="New plant owners can't tell overwatering from pests or disease, and generic advice online contradicts itself.",
    audience="first-time houseplant owners in small city apartments",
    solution="Photo diagnosis of leaf symptoms, a care plan with reminders, and a recovery journal with before-and-after photos.",
    category="ai_ml",
    tech_preferences="React Native, Python",
)

WEB = [
    RawResult("LeafLens - Houseplant disease diagnosis from a photo", "https://leaflens.example/",
              "LeafLens is a mobile app that diagnoses houseplant disease from a photo of a leaf and suggests treatments. "
              "It covers common pests and fungal problems for houseplant owners."),
    RawResult("Greenhouse Notes | Plant care journal and reminders", "https://greenhousenotes.example/",
              "Greenhouse Notes is a plant care journal for houseplant owners with watering reminders, a care log and photo timelines "
              "to track plant growth over time."),
    RawResult("SproutCheck: identify plants from a photo", "https://sproutcheck.example/",
              "SproutCheck identifies plants from a photo for gardeners and houseplant owners and offers a community forum "
              "where members discuss plant problems."),
    RawResult("The Potting Shed Helpline - ask a horticulturist", "https://pottingshed.example/helpline",
              "The Potting Shed Helpline is a subscription service where horticulturists answer houseplant care questions by chat "
              "and review photos of sick plants. Most plant apps lack a follow-up after the first diagnosis of a sick houseplant."),
    RawResult("10 best plant care apps (2026 review)", "https://blog.example.com/best-plant-apps",
              "A roundup of plant care apps, photo diagnosis tools and watering reminder apps for houseplant owners."),
]
REPOS = [
    RawResult("demo-garden/leaf-disease-classifier", "https://example.com/demo/repos/leaf-disease-classifier",
              "Leaf disease classification from photos with a small convolutional model, trained on plant leaf images.",
              {"full_name": "demo-garden/leaf-disease-classifier", "owner": "demo-garden", "name": "leaf-disease-classifier",
               "description": "Leaf disease classification from photos with a small convolutional model, trained on plant leaf images.",
               "stars": 1840, "language": "Python", "updated_at": "2026-10-02T00:00:00Z", "topics": ["plant", "disease", "photo"]},
              "verified", "DEMO DATA: fictional repository."),
    RawResult("demo-garden/plant-care-journal", "https://example.com/demo/repos/plant-care-journal",
              "Open-source houseplant care journal with watering reminders and photo log.",
              {"full_name": "demo-garden/plant-care-journal", "owner": "demo-garden", "name": "plant-care-journal",
               "description": "Open-source houseplant care journal with watering reminders and photo log.",
               "stars": 312, "language": "TypeScript", "updated_at": "2026-08-14T00:00:00Z", "topics": ["houseplant", "journal"]},
              "verified", "DEMO DATA: fictional repository."),
    RawResult("fern-lab/plant-symptom-dataset", "https://example.com/demo/repos/plant-symptom-dataset",
              "Labelled dataset of houseplant leaf symptom photos: overwatering, pests, fungal disease.",
              {"full_name": "fern-lab/plant-symptom-dataset", "owner": "fern-lab", "name": "plant-symptom-dataset",
               "description": "Labelled dataset of houseplant leaf symptom photos: overwatering, pests, fungal disease.",
               "stars": 96, "language": None, "updated_at": "2025-12-01T00:00:00Z", "topics": ["dataset", "plant"]},
              "verified", "DEMO DATA: fictional repository."),
]
PAPERS_A = [
    RawResult("Diagnosing houseplant leaf disease from smartphone photos", "https://doi.org/10.5555/demo.0001",
              "We evaluate photo-based diagnosis of houseplant leaf disease and pests from smartphone images taken by owners, "
              "and find accuracy drops sharply under home lighting. First-time houseplant owners struggle to tell overwatering from pests "
              "using photos alone.",
              {"doi": "10.5555/demo.0001", "year": 2024, "authors": ["A. Demo", "B. Example"], "citation_count": 41,
               "venue": "Demo Journal of Plant Informatics",
               "abstract": "We evaluate photo-based diagnosis of houseplant leaf disease and pests from smartphone images taken by owners, "
                           "and find accuracy drops sharply under home lighting. First-time houseplant owners struggle to tell "
                           "overwatering from pests using photos alone."}, "verified", "DEMO DATA: fictional paper."),
    RawResult("Care journals and novice gardener persistence", "https://doi.org/10.5555/demo.0002",
              "A study of how keeping a plant care journal with photos affects whether novice owners keep their plants alive.",
              {"doi": "10.5555/demo.0002", "year": 2023, "authors": ["C. Sample"], "citation_count": 12,
               "venue": "Proceedings of the Demo HCI Conference",
               "abstract": "A study of how keeping a plant care journal with photos affects whether novice owners keep their plants alive."},
              "verified", "DEMO DATA: fictional paper."),
]
REPOS.append(
    RawResult("demo-games/leaf-quest", "https://example.com/demo/repos/leaf-quest", "A puzzle game about plant leaves and photo hunts.",
              {"full_name": "demo-games/leaf-quest", "owner": "demo-games", "name": "leaf-quest", "description": "A puzzle game about plant leaves and photo hunts.",
               "stars": 77, "language": "C#", "updated_at": "2026-05-01T00:00:00Z", "topics": ["game"]},
              "verified", "DEMO DATA: fictional repository."))  # left out of the report, to show that happening
PAPERS_B = [PAPERS_A[0]]  # the second index also returns paper 1, so it is cross-verified


FEATURES = ["photo leaf diagnosis", "step-by-step care plan", "care reminders", "recovery journal", "before-and-after photos"]
PROFILE = {
    "core_problem": "New plant owners can't tell overwatering from pests or disease, and generic advice contradicts itself.",
    "proposed_solution": "Photo diagnosis of leaf symptoms, a care plan with reminders, and a recovery journal.",
    "target_audience": "first-time houseplant owners in small city apartments", "main_functionality": "Diagnoses a houseplant from a leaf photo and tracks its recovery.",
    "key_features": FEATURES, "technical_requirements": ["leaf image classification", "photo storage", "push notifications"],
    "keywords": ["houseplant", "leaf disease", "plant care"], "alternative_terms": ["plant doctor app"], "competing_categories": ["plant care apps"],
    "idea_type": "software",
    "search_queries": {"web": ["houseplant diagnosis app", "plant care reminder app", "plant doctor app", "plant care app alternatives"],
                       "github": ["plant disease classification", "plant care journal"],
                       "academic": ["houseplant leaf disease photo diagnosis", "plant care journal novice owners", "leaf image classification"]},
}


def answers(ids: dict[str, str]) -> dict:
    """Hand-written model answers about the fictional sources. `ids` maps a word in a source's address to its id."""
    def feature(name: str, quote: str) -> dict:
        return {"feature": name, "quote": quote}

    lens, notes, sprout, shed = (ids[k] for k in ("leaflens", "greenhousenotes", "sproutcheck", "pottingshed"))
    classifier, journal, dataset, paper, study = (ids[k] for k in ("leaf-disease-classifier", "plant-care-journal", "plant-symptom-dataset", "demo.0001", "demo.0002"))

    def claim(text: str, *sources: str, label: str = "INFERRED", quote: str = "") -> dict:
        return {"text": text, "label": label, "source_ids": list(sources), "quote": quote}

    return {
        "LLMProfile": PROFILE,
        "LLMInterpretation": {
            "competitors": [
                {"source_id": lens, "name": "LeafLens", "kind": "direct",
                 "description": "LeafLens is a mobile app that diagnoses houseplant disease from a photo of a leaf and suggests treatments.",
                 "features": [feature(FEATURES[0], "diagnoses houseplant disease from a photo of a leaf"), feature(FEATURES[1], "suggests treatments")]},
                {"source_id": notes, "name": "Greenhouse Notes", "kind": "indirect",
                 "description": "Greenhouse Notes is a plant care journal for houseplant owners with watering reminders and photo timelines.",
                 "features": [feature(FEATURES[2], "watering reminders"), feature(FEATURES[3], "plant care journal for houseplant owners"), feature(FEATURES[4], "photo timelines")]},
                {"source_id": sprout, "name": "SproutCheck", "kind": "adjacent",
                 "description": "SproutCheck identifies plants from a photo for gardeners and houseplant owners.", "features": []},
                {"source_id": shed, "name": "The Potting Shed Helpline", "kind": "alternative",
                 "description": "The Potting Shed Helpline is a subscription service where horticulturists answer houseplant care questions by chat.", "features": []},
            ],
            "papers": [{"source_id": paper, "relationship": "direct", "explanation": "Tests the same method on photos taken by owners, and reports how lighting affects accuracy."},
                       {"source_id": study, "relationship": "background", "explanation": "Looks at whether keeping a photo journal helps new owners."}],
            "repositories": [{"source_id": classifier, "role": "building_block", "functions": [FEATURES[0]]}, {"source_id": journal, "role": "similar", "functions": [FEATURES[3]]},
                             {"source_id": dataset, "role": "building_block", "functions": [FEATURES[0]]}],
            "needs": [{"source_id": paper, "quote": "First-time houseplant owners struggle to tell overwatering from pests using photos alone",
                       "meaning": "Asking about watering habits as well as taking a photo could make the diagnosis more useful."},
                      {"source_id": shed, "quote": "Most plant apps lack a follow-up after the first diagnosis of a sick houseplant",
                       "meaning": "The recovery journal could be the follow-up."}],
            "irrelevant_web": [],
        },
        "LLMSynthesis": {
            "executive_summary": [
                claim("LeafLens already diagnoses houseplant disease from a photo of a leaf, so photo diagnosis alone is not new.", lens),
                claim("Greenhouse Notes is a plant care journal for houseplant owners with watering reminders.", notes, label="VERIFIED", quote="plant care journal for houseplant owners with watering reminders"),
                claim("Petal Clinic's clearest angle is joining the diagnosis to a journal that shows whether the plant recovered.", lens, notes),
                claim("How many apartment plant owners would pay for this is not answered by the sources.", label="UNVERIFIED"),
            ],
            "problem_audience": [
                claim("First-time houseplant owners struggle to tell overwatering from pests using photos alone.", paper, label="VERIFIED", quote="houseplant owners struggle to tell overwatering from pests using photos alone"),
                claim("City apartment owners may be hardest to serve, because home lighting makes photos less reliable.", paper),
            ],
            "novelty_statement": claim("Both halves of the idea exist in separate products; the combination may be what sets it apart.", lens, notes),
            "feasibility_factors": [
                {"name": "Diagnosis accuracy", "level": "high", "note": "Overwatering, pests and disease can look alike, and home lighting hurts photo quality."},
                {"name": "Training photos", "level": "moderate", "note": "An open labelled dataset exists, but its coverage needs checking."},
                {"name": "Journal and reminders", "level": "low", "note": "Standard app features with open-source examples."},
            ],
            "external_apis": ["Push notification service"], "data_dependencies": ["Labelled leaf photos"], "bottlenecks": ["Diagnosis accuracy on home photos"],
            "security": ["Photos can show the inside of a home: strip location data and let owners delete them"],
            "effort_estimate": claim("A small team could build a first version in about three months, most of it on diagnosis."),
            "stack": [{"layer": "App", "choice": "React Native", "reason": "Your stated preference; one codebase for both phones"},
                      {"layer": "Diagnosis", "choice": "Python image model", "reason": "Your stated preference, with open-source starting points"}],
            "gaps": [{"text": "Joining a diagnosis to a record of recovery could help owners see what worked.", "source_ids": [lens, notes], "quote": "", "how_to_test": "Ask ten plant owners what they did after their last diagnosis."},
                     {"text": "Apartment owners would pay for a care plan.", "source_ids": [], "quote": "", "how_to_test": "Offer a paid plan to the first fifty users."}],
            "differentiation": [
                {"title": "Follow the plant until it recovers", "rationale": claim("The journal can show whether the advice worked, which a one-off diagnosis cannot.", lens, notes), "how_to_test": "Compare return visits with and without the journal."},
                {"title": "Ask before answering", "rationale": claim("Questions about watering and light could separate problems that look alike in a photo.", paper), "how_to_test": "Compare accuracy with and without the questions."},
            ],
            "mvp_summary": "Photo diagnosis for ten common houseplants, a short care plan, and a recovery journal.",
            "mvp_features": ["Leaf photo diagnosis for ten houseplants", "Step-by-step care plan", "Care reminders", "Before-and-after photo journal"],
            "mvp_out_of_scope": ["Garden and crop plants", "Plant shop"], "mvp_architecture": ["React Native app", "Python diagnosis service", "Photo storage"],
            "roadmap": [{"phase": "Test the diagnosis", "duration": "3 weeks", "items": ["Try the open model on 200 home photos", "Interview ten new plant owners"]},
                        {"phase": "Build the first version", "duration": "6 weeks", "items": ["Photo diagnosis and care plan", "Journal and reminders"]},
                        {"phase": "Beta", "duration": "4 weeks", "items": ["Fifty apartment plant owners", "Measure how many plants recover"]}],
            "risks": [{"risk": "A wrong diagnosis kills a plant and loses trust", "severity": "high", "mitigation": "Show how sure the app is and offer the next most likely cause", "label": "INFERRED"},
                      {"risk": "LeafLens adds a journal", "severity": "moderate", "mitigation": "Build a history people don't want to lose", "label": "UNVERIFIED"}],
            "final_assessment": [claim("Worth testing: start with whether home photos are good enough to diagnose from.", paper),
                                 claim("Do not compete on diagnosis alone, because LeafLens already does that.", lens)],
        },
    }


CONTRIBUTIONS = [
    {"text": "Diagnose houseplant problems from a photo of a leaf", "kind": "capability", "query": "", "supporting": []},
    {"text": "A step-by-step care plan with a recovery journal that tracks the plant over time", "kind": "integration", "query": "",
     "supporting": ["Before-and-after photos to show what treatment worked"]},
]


def v2_answers(ids: dict[str, str]) -> dict:
    """Evaluation Engine V2 fields for the demo, written by hand about the same fictional sources."""
    base = answers(ids)
    lens, notes, sprout, shed = (ids[k] for k in ("leaflens", "greenhousenotes", "sproutcheck", "pottingshed"))
    classifier, journal, paper, study = (ids[k] for k in ("leaf-disease-classifier", "plant-care-journal", "demo.0001", "demo.0002"))
    ov = {lens: ({"problem": 4, "contribution": 2, "methodology": 3, "capability": 2, "outcomes": 2}, ["C1"]),
          notes: ({"problem": 2, "contribution": 2, "methodology": 1, "capability": 2, "outcomes": 2}, ["C2"]),
          sprout: ({"problem": 2, "contribution": 1, "methodology": 2, "capability": 1, "outcomes": 1}, []),
          shed: ({"problem": 3, "contribution": 1, "methodology": 0, "capability": 1, "outcomes": 2}, []),
          paper: ({"problem": 3, "contribution": 1, "methodology": 3, "capability": 1, "outcomes": 1}, ["C1"]),
          study: ({"problem": 2, "contribution": 1, "methodology": 1, "capability": 1, "outcomes": 2}, ["C2.1"]),
          classifier: ({"problem": 2, "contribution": 1, "methodology": 3, "capability": 1, "outcomes": 1}, ["C1"]),
          journal: ({"problem": 2, "contribution": 2, "methodology": 1, "capability": 2, "outcomes": 1}, ["C2"])}
    interp = {**base["LLMInterpretation"]}
    for group in ("competitors", "papers", "repositories"):
        interp[group] = [{**x, "overlap": ov[x["source_id"]][0], "covers": ov[x["source_id"]][1]} if x["source_id"] in ov
                         else {**x, "overlap": None, "covers": []} for x in interp[group]]

    def c(key, rating, status, ids_, why, quote="", full=None, benefit="n/a", applies=True, parts=()):
        return {"id": key, "rating": rating, "src": ids_ if status == "supported" else [], "quote": quote, "why": why,
                "against": [], "benefit": benefit, "full": full, "applies": applies, "parts": list(parts)}
    assessment = {
        "novelty_claim": {"contribution": "a care plan with a recovery journal that follows up a photo diagnosis",
                          "differs": "LeafLens diagnoses once and Greenhouse Notes only journals; neither follows a treatment",
                          "test": "compare plant recovery for owners with and without the journal over a month", "maturity": "n/a"},
        "novelty": [
            c("advance", 1, "supported", [lens, notes], "Diagnosis (LeafLens) and journals (Greenhouse Notes) exist; joining them is a small step.",
              full=2, parts=["C2"]),
            c("product", 2, "supported", [shed], "Follow-up after a diagnosis is missing in most apps; the journal adds it.",
              quote="Most plant apps lack a follow-up after the first diagnosis of a sick houseplant", full=2, parts=["C2"]),
            c("service", 1, "supported", [lens], "An app with a care plan, as other plant apps offer.", full=1, parts=["C1"]),
            c("business", None, "insufficient", [], "No business model is described as new.", applies=False)],
        "differentiation": [
            c("advantages", 3, "submission_only", [], "A record of what worked would help owners choose the next step.", benefit="proposed"),
            c("improvement", 3, "supported", [lens], "Better than LeafLens only if the journal changes what owners do.", benefit="proposed"),
            c("limitations", 3, "supported", [shed], "Addresses the missing follow-up.",
              quote="Most plant apps lack a follow-up after the first diagnosis of a sick houseplant"),
            c("distinctiveness", 2, "supported", [lens, notes], "Two familiar parts joined.")],
        "feasibility": [
            c("implementability", 3, "supported", [classifier], "An open classifier exists to start from.", full=2),
            c("data_resources", 2, "supported", [paper], "Home photos vary in light, which lowers accuracy.", full=2),
            c("complexity", 3, "submission_only", [], "A photo upload, a classifier call and a journal.", full=2),
            c("cost_time", 3, "submission_only", [], "A small team could build the MVP in weeks.", full=2),
            c("dependencies", 3, "submission_only", [], "Few outside services.", full=3),
            c("validation", 3, "submission_only", [], "Ten owners can test it.", full=2)],
        "potential": [
            c("usefulness", 3, "submission_only", [], "Helps owners save plants they would lose."),
            c("user_need", 3, "supported", [paper], "Owners struggle to tell problems apart.",
              quote="First-time houseplant owners struggle to tell overwatering from pests using photos alone"),
            c("workflow", 2, "submission_only", [], "Replaces guessing and contradictory advice."),
            c("adoption", 2, "supported", [lens, sprout], "Owners already use plant apps, so switching is the barrier."),
            c("extensibility", 2, "submission_only", [], "Could add more plant types.")],
    }
    return {**base, "LLMProfileV2": {**PROFILE, "contributions": CONTRIBUTIONS, "contribution_kind": "offering"}, "LLMInterpretationV2": interp,
            "LLMSynthesisV2": {**base["LLMSynthesis"], "assessment": assessment}}


def q_answers(ids: dict[str, str]) -> dict:
    """The qualitative report (methodology q1) for the demo: five written sections about the same fictional sources."""
    base = v2_answers(ids)
    lens, notes, sprout, shed = (ids[k] for k in ("leaflens", "greenhousenotes", "sproutcheck", "pottingshed"))
    classifier, paper = ids["leaf-disease-classifier"], ids["demo.0001"]
    gap = "Most plant apps lack a follow-up after the first diagnosis of a sick houseplant"
    need = "First-time houseplant owners struggle to tell overwatering from pests using photos alone"

    def ev(sid, role, shows, quote=""):
        return {"source_id": sid, "role": role, "shows": shows, "quote": quote}
    sections = {
        "originality": {
            "assessment": f"Photo diagnosis of houseplant problems already exists ({lens}), and so do plant care journals ({notes}). "
                          f"What this idea adds is the link between them: a care plan after the diagnosis and a journal that follows "
                          f"whether the treatment worked. The sources searched describe that follow-up as missing ({shed}), but a small "
                          "search cannot show that no app does it.",
            "proposed": "A photo diagnosis followed by a step-by-step care plan, with a recovery journal that tracks whether the plant improves.",
            "demonstrated": "Nothing demonstrated yet.",
            "evidence": [ev(lens, "direct competitor", "Diagnoses houseplant disease from a leaf photo and suggests treatments."),
                         ev(notes, "partial overlap", "A care journal with reminders and photo timelines, without diagnosis."),
                         ev(shed, "background", "Describes the missing follow-up after a first diagnosis.", gap)],
            "limitations": ["Only the descriptions of the apps were read, not the apps themselves, so a follow-up feature could exist without being described.",
                            "Absence from the sources searched is insufficient evidence, not proof that no app follows treatment."],
            "recommendations": ["Install LeafLens and Greenhouse Notes and note exactly what happens after a diagnosis.",
                                "State the contribution as the follow-up loop, not as diagnosis, which already exists."]},
        "existing_work": {
            "assessment": f"The closest existing work is LeafLens ({lens}), which does the same core job: diagnose a houseplant from a photo. "
                          f"Greenhouse Notes ({notes}) overlaps on the journal only. An open-source leaf classifier ({classifier}) and a study "
                          f"of photo diagnosis ({paper}) are research and tools the idea could reuse rather than competitors.",
            "evidence": [ev(lens, "direct competitor", "Same job for the same audience: diagnosis from a leaf photo."),
                         ev(notes, "partial overlap", "Shares the journal and reminders, not the diagnosis."),
                         ev(classifier, "transferable research", "An open leaf-disease classifier the MVP could start from."),
                         ev(paper, "transferable research", "Studies how well owners and models diagnose from photos.", need)],
            "limitations": ["Shared words such as 'diagnosis' or 'journal' were not taken as proof that two products do the same thing."],
            "recommendations": ["Compare LeafLens's treatment advice with your planned care plan on five real cases."]},
        "differentiation": {
            "assessment": f"The difference from LeafLens ({lens}) is the record of what happened after treatment, which could help an owner "
                          "choose the next step. It is a real difference only if owners keep the journal; a journal nobody opens adds nothing.",
            "evidence": [ev(lens, "direct competitor", "Diagnoses once and suggests treatments, with no follow-up described."),
                         ev(shed, "background", "Names the missing follow-up as a problem.", gap)],
            "limitations": ["No evidence yet that owners would keep a recovery journal."],
            "recommendations": ["Test with ten owners whether they log a second photo a week after treatment."]},
        "feasibility": {
            "assessment": f"The MVP is a photo upload, a classifier call and a journal. An open classifier ({classifier}) gives a starting point, "
                          f"but home photos vary in light and angle, which the study ({paper}) reports lowers accuracy.",
            "evidence": [ev(classifier, "transferable research", "An open model to start from instead of training one."),
                         ev(paper, "transferable research", "Reports that photo quality affects diagnosis.")],
            "limitations": ["The classifier's accuracy on home photos was not measured here."],
            "recommendations": ["Measure the classifier on 50 phone photos before building the care plan."]},
        "potential": {
            "assessment": f"First-time owners struggle to tell problems apart from photos ({paper}), so there is a real need. Owners already use "
                          f"plant apps ({lens}, {sprout}), so the barrier is switching, not discovering the category.",
            "evidence": [ev(paper, "transferable research", "Owners struggle to tell overwatering from pests.", need),
                         ev(sprout, "partial overlap", "Another plant app owners already use.")],
            "limitations": ["No source shows how many owners would pay, or how much."],
            "recommendations": ["Ask twenty owners what they do today when a plant looks sick, and what they would pay to save it."]},
    }
    return {**base, "LLMSynthesisQ": {**base["LLMSynthesis"], "sections": sections}}


def pipeline(llm) -> ResearchPipeline:
    adapters = [
        FakeAdapter("tavily", "web", WEB, label="Web search (Tavily)"),
        FakeAdapter("github", "github", REPOS, label="GitHub repositories"),
        FakeAdapter("openalex", "paper", PAPERS_A, label="OpenAlex (academic works)"),
        FakeAdapter("semantic_scholar", "paper", PAPERS_B, label="Semantic Scholar"),
    ]
    return ResearchPipeline(adapters=adapters, llm=llm, verify_urls=False)


async def main() -> None:
    # A first pass, only to learn which id each source gets.
    first = pipeline(FakeLLM({"LLMProfile": PROFILE, "LLMProfileV2": {**PROFILE, "contributions": CONTRIBUTIONS, "contribution_kind": "offering"}}))
    await first.run(IDEA)
    keys = [s.url.split("//")[1].split(".example")[0].split("/")[-1] for s in first.registry.all()]
    ids = dict(zip(keys, (s.id for s in first.registry.all()), strict=True))
    get_settings().evaluation_engine = "qualitative"  # the demo shows the current report format
    report = await pipeline(FakeLLM(q_answers(ids))).run(IDEA)
    report.is_demo = True
    report.mode = "demo"
    for s in report.sources:
        s.verification_note = "DEMO DATA: fictional source, not a real website, repository or paper."
    report.limitations.notes.insert(0, "DEMO DATA: this report was generated from fictional sources to show the format. "
                                       "None of the products, repositories or papers are real.")
    out = Path(__file__).resolve().parents[2] / "shared" / "demo-report.json"
    data = json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    out.write_text(data, encoding="utf-8", newline="\n")
    (Path(__file__).resolve().parents[1] / "app" / "assets" / "demo-report.json").write_text(data, encoding="utf-8", newline="\n")
    (Path(__file__).resolve().parents[2] / "frontend" / "src" / "data" / "demo-report.json").write_text(data, encoding="utf-8", newline="\n")
    print(f"wrote {out} ({len(report.sources)} sources, {len(report.competitors)} competitors)")


if __name__ == "__main__":
    asyncio.run(main())
