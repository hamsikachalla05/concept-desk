"""What kind of idea this is, and what useful advice looks like for that kind.

The report's sections have fixed names, so each kind of idea maps its own advice onto them:
"technology stack" holds methods and equipment for a study, "MVP" a pilot for a service.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..schemas import IdeaIn, RoadmapPhase, StackItem

SOFTWARE, HARDWARE, RESEARCH, CONSUMER, SERVICE = "software", "hardware", "research", "consumer_product", "service"
KINDS = (SOFTWARE, HARDWARE, RESEARCH, CONSUMER, SERVICE)

_BY_CATEGORY = {"software": SOFTWARE, "ai_ml": SOFTWARE, "saas": SOFTWARE, "research": RESEARCH, "hardware": HARDWARE}
_SIGNS = [
    (SOFTWARE, r"\b(apps?|software|website|web platform|online platform|dashboard|browser|chatbot|api|saas|ai.powered)\b"),
    (RESEARCH, r"\b(study|hypothesis|investigate whether|research question|experiment|measure (whether|how))\b"),
    (HARDWARE, r"\b(sensors?|device|wearable|robot\w*|drone|electronics|microcontroller|arduino|firmware)\b"),
    (SERVICE, r"\b(services?|subscription|customers? (send|post|book|mail)|we (collect|deliver|visit|compost|clean|repair)|agency|consult\w+|rental|delivery)\b"),
]


def kind_of(idea: IdeaIn, model_says: str | None = None) -> str:
    """The submitter's own category decides where it is specific; then the model; then keywords."""
    if idea.category in _BY_CATEGORY:
        return _BY_CATEGORY[idea.category]
    if idea.category == "consumer" and re.search(r"\bservice\b", f"{idea.title} {idea.description}", re.I):
        return SERVICE
    if model_says in KINDS:
        return model_says
    text = " ".join(filter(None, [idea.title, idea.description, idea.solution])).lower()
    best = max(_SIGNS, key=lambda s: len(re.findall(s[1], text)))
    if re.search(best[1], text):
        return best[0]
    return CONSUMER if idea.category == "consumer" else SOFTWARE


@dataclass(frozen=True)
class Kind:
    noun: str
    searches: str  # how to plan searches
    guide: str  # how to write the recommendations
    stack: tuple[tuple[str, str, str], ...]
    features: tuple[str, ...]
    not_yet: tuple[str, ...]
    steps: tuple[tuple[str, tuple[str, ...]], ...]
    effort: str


GUIDES: dict[str, Kind] = {
    SOFTWARE: Kind(
        "software product", "GitHub: code that performs the idea's functions.",
        "This is a SOFTWARE idea. Recommend architecture and implementation choices tied to its own features, and how to validate it with customers.",
        (), (), (), (), ""),
    HARDWARE: Kind(
        "physical device",
        "GitHub: firmware, sensor drivers, detection algorithms, simulations. Academic: testing and safety studies.",
        "This is a HARDWARE idea. stack = components (sensor, controller, radio, power, enclosure) and prototyping methods, with why each suits this device. "
        "mvp = a bench or field prototype; mvp_architecture = the main parts and how they connect. feasibility, risks and roadmap = safety, test protocol, "
        "false alarms, certification, cost per unit, manufacturing. No web or cloud software unless the device cannot work without it.",
        (("Prototype", "Development board plus breakout sensors", "Tests the sensing idea before any custom electronics."),
         ("Power", "Measure current draw, then size the battery", "Battery life sets the size and weight of a portable device."),
         ("Enclosure", "3D-printed, revised after handling tests", "Cheap to change while the shape is still uncertain."),
         ("Testing", "A written bench and field test protocol", "You need false-alarm and miss rates before making safety claims.")),
        ("A bench prototype that performs the main function", "A logged data set from realistic use", "Measured battery life and false-alarm rate"),
        ("Custom circuit board and tooling", "Certification", "Retail packaging"),
        (("Validate", ("Handle the closest products", "Interview likely users", "List the safety rules that apply")),
         ("Bench prototype", ("Build the sensing core", "Write the test protocol", "Record failures and false alarms")),
         ("Field test", ("Test with a few consenting users", "Measure reliability and comfort", "Estimate the cost per unit")),
         ("Decide", ("Compare results with your safety target", "Continue, redesign or stop"))),
        "Expect several prototype rounds over months; certification and tooling come after that."),
    RESEARCH: Kind(
        "research study",
        "Web: reports, datasets, protocols, instruments. GitHub: analysis code, simulations, data processing for this method. Academic: most queries go here.",
        "This is a RESEARCH proposal, not a product. Do not write about customers, markets, competitors, revenue or an app. "
        "Compare it with the papers given: what each measured, where, and how. gaps = open questions or limitations that papers state. differentiation = how the "
        "design could add to those papers. stack = method, instruments, sampling, controls and statistics. mvp = a pilot study; mvp_features = what the pilot "
        "measures; mvp_architecture = the study design (sites, samples, controls, blanks). roadmap = protocol, pilot, full study, write-up. risks = confounders, "
        "contamination, sample size, ethics and access. Methodology: for every method the submitter names, state the exact statistical guarantee it "
        "provides as the submitter or a source states it (for example Type I error control, anytime-valid validity under optional stopping, "
        "average run length, confidence-interval coverage, false discovery rate); these are different guarantees, so never present one as another. "
        "Cover experimental design (baselines, metrics, ablations, data) and gaps that papers themselves state.",
        (("Question", "One testable hypothesis with a named outcome", "Keeps the sampling and the analysis honest."),
         ("Design", "Exposed and control conditions, with repeats", "Separates the effect from background variation."),
         ("Measurement", "The method used by the closest papers", "Makes your results comparable with theirs."),
         ("Analysis", "A statistical plan written before data collection", "Avoids choosing the test after seeing the result.")),
        ("A small pilot at one exposed and one control site", "Blanks and repeat measurements", "A power estimate for the full study"),
        ("Multi-site sampling", "Long-term monitoring"),
        (("Protocol", ("Read the closest papers in full", "Write the hypothesis and outcome", "Plan controls and blanks")),
         ("Pilot", ("Collect a small set of samples", "Check repeatability", "Estimate the sample size needed")),
         ("Full study", ("Collect across sites and conditions", "Run the planned analysis")),
         ("Write-up", ("Report limits as well as results", "Share the data and the method"))),
        "Depends on sampling seasons and lab access; a pilot is the way to estimate it."),
    CONSUMER: Kind(
        "consumer product",
        "Web: products people can buy, prices, reviews, regulations. GitHub: only models, datasets or tools for making or testing the product. Academic: materials, safety, demand.",
        "This is a CONSUMER PRODUCT. Recommend how to test demand, make it, distribute it and price it. stack = materials, making process, "
        "packaging, sales channel. mvp = a small batch or pre-order test; mvp_architecture = how one unit gets made and delivered. No software stack.",
        (("Materials", "Small-batch suppliers, tested samples", "Quality and safety problems show up before you commit."),
         ("Making", "By hand or with a contract maker at first", "Keeps fixed costs low while demand is unknown."),
         ("Selling", "A simple pre-order page and local sellers", "Real orders are the best evidence of demand."),
         ("Pricing", "Cost per unit plus two or three test prices", "Shows whether the margin works.")),
        ("A small hand-made batch", "A pre-order test with a real price", "Safety and durability checks"),
        ("Large production runs", "Wide retail distribution"),
        (("Validate demand", ("Interview likely buyers", "Compare prices of the closest alternatives", "Run a pre-order test")),
         ("Make a small batch", ("Source materials", "Test safety and durability", "Work out cost per unit")),
         ("Sell and learn", ("Sell to the first customers", "Track returns and repeat orders")),
         ("Decide", ("Check the margin at a realistic price", "Scale, change or stop"))),
        "A small batch is plausibly weeks; regulated or living materials take longer."),
    SERVICE: Kind(
        "service",
        "Web: providers of this service, prices, reviews, rules and licences. GitHub: only datasets, models or tools for the operation. Academic: the process, safety, demand.",
        "This is a SERVICE. Recommend how to win the first customers, how to run the operation, and the unit economics (cost to serve one customer against price). "
        "stack = the operating steps, equipment, partners and channels. mvp = a hand-run pilot for a few customers; mvp_architecture = the steps from order to "
        "delivery. risks = licences, quality, trust, capacity. No software stack.",
        (("Finding customers", "Partners who already meet your audience", "Trust carries over, and it costs less than advertising."),
         ("Running it", "By hand, with a written checklist", "Shows where time and mistakes go before you automate."),
         ("Rules", "Check licences and insurance first", "Some services cannot be sold without them."),
         ("Unit economics", "A cost sheet for one customer", "Shows whether the price covers the work.")),
        ("A hand-run pilot for a few paying customers", "A written checklist for each step", "A cost sheet for one customer"),
        ("Several locations", "Automation and custom software"),
        (("Validate", ("Interview likely customers", "Check licences and rules", "Call the closest providers")),
         ("Pilot by hand", ("Serve a few customers", "Time every step", "Record every cost")),
         ("Price and partners", ("Test two or three prices", "Sign up one referral partner")),
         ("Decide", ("Check profit per customer", "Grow, change or stop"))),
        "A hand-run pilot is plausibly weeks, plus the time any licence takes."),
}


# Added to the guide for any idea that has to pay for itself: social-impact ventures, services, consumer
# products and anything with a price in it. The idea's type still decides the rest of the advice.
BUSINESS_LENS = (
    "This idea has to sustain itself financially. feasibility_factors must include, where relevant: financial sustainability, unit economics "
    "(what the business keeps from each payment after what it pays out), operational feasibility (who does the work and at what cost), "
    "accessibility for the stated audience (price, language, devices, time) and customer acquisition (how the first customers are reached and what that costs). "
    "Work from the submitter's own prices and splits; if they leave the business nothing per payment, say so. Do not change the business model; "
    "a different model may be suggested only as an extension, starting with \"Extension:\".")


def needs_business_lens(idea: IdeaIn, kind: str, states_money: bool) -> bool:
    return kind != RESEARCH and (idea.category in ("social_impact", "consumer", "saas", "other") or kind in (SERVICE, CONSUMER) or states_money)


def stack_for(kind: str, idea: IdeaIn) -> list[StackItem]:
    items = [StackItem(layer=a, choice=b, reason=c) for a, b, c in GUIDES[kind].stack]
    if idea.tech_preferences:
        items.append(StackItem(layer="Your preference", choice=idea.tech_preferences, reason="Listed in the submission."))
    return items


def roadmap_for(kind: str) -> list[RoadmapPhase]:
    return [RoadmapPhase(phase=p, duration="Set after the first step", items=list(items)) for p, items in GUIDES[kind].steps]
