"""Evaluation Engine V2: the rubrics.

Every dimension is a list of criteria with a weight, a basis and five anchored rating levels
(0 to 4). The anchors describe what can be observed at each level for that criterion, so a
rating can be checked against the evidence instead of meaning "weak" or "strong".

Bases (what a rating may rest on):
    comparison     needs retrieved solutions that were compared with the idea; without them the
                   criterion is insufficient evidence
    evidence       retrieved sources should back it; a rating from the submission alone is
                   accepted but keeps the dimension provisional
    evidence_only  needs retrieved sources; a submission-only rating is not accepted
    judgement      a reasoned judgement of the submission itself is a legitimate basis

The weights are the ones given in the specification. Nothing here has been validated: the
ratings are judgements against written anchors, not measurements.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Basis = Literal["comparison", "evidence", "evidence_only", "judgement"]

ENGINE = "v2"
SCHEMA_VERSION = 2


@dataclass(frozen=True)
class Criterion:
    key: str
    name: str
    weight: float
    basis: Basis
    question: str
    anchors: tuple[str, str, str, str, str]
    essential: bool = False
    # A rating above this needs a demonstrated (not only proposed) benefit.
    proposed_cap: int | None = None


@dataclass(frozen=True)
class Rubric:
    key: str
    name: str
    criteria: tuple[Criterion, ...]
    higher_is: str  # what a high score means, shown next to the number
    rated_in: Literal["interpret", "synthesise"] = "synthesise"
    notes: tuple[str, ...] = field(default_factory=tuple)

    def criterion(self, key: str) -> Criterion | None:
        return next((c for c in self.criteria if c.key == key), None)

    @property
    def essential(self) -> list[Criterion]:
        return [c for c in self.criteria if c.essential]


NOVELTY = Rubric("novelty", "Novelty", (
    Criterion("core_contribution", "Core contribution originality", 0.35, "comparison",
              "What does the core contribution add beyond the closest retrieved work? An exact combination not found in the "
              "sources is not by itself evidence of originality.", (
                  "A retrieved source already delivers the same core contribution for the same problem.",
                  "The core contribution is an existing model applied to a new audience, market or place, or with minor variations "
                  "(parameters, interface, pricing, packaging).",
                  "An incremental improvement of known approaches, or a combination of established features whose parts all exist "
                  "in the sources; the combination may be unseen, but nothing new works differently.",
                  "A new mechanism, method or capability: the closest cited sources show what exists, and the idea works in a "
                  "specific way they do not (named in the reasoning).",
                  "A new mechanism or problem formulation with no close precedent: the cited closest sources are clearly more "
                  "limited, and the searches worked and returned on-topic sources.",
              ), essential=True),
    Criterion("methodological", "Methodological originality", 0.25, "comparison",
              "How does the method differ from the methods in the closest retrieved sources?", (
                  "The same method is established practice for this problem in the retrieved sources.",
                  "An established method with a routine adaptation (new data, audience or setting).",
                  "Known methods transferred from a neighbouring field or used together as they are; precedent exists in the sources.",
                  "A substantive change to how a known method works, named against the cited closest methods.",
                  "A method not represented in the retrieved sources in any form, with the cited sources showing the closest ones.",
              )),
    Criterion("integration", "Non-trivial integration", 0.20, "comparison",
              "Does combining the components need real design work for a stated technical or organisational reason, and give "
              "more than the parts? Putting known features in one product is not enough.", (
                  "No integration: the components are used separately, as they are.",
                  "Components bundled side by side in one product or service with no interaction between them.",
                  "Components connected in the ordinary way (one feeds the next), as retrieved solutions do; an unseen bundle of "
                  "familiar features belongs here.",
                  "The components must be adapted to each other for a named reason (a constraint, a conflict, a dependency), and "
                  "the result does something the parts alone cannot.",
                  "The integration creates a new capability through a specific interaction the cited sources do not have.",
              )),
    Criterion("application", "Application originality", 0.10, "comparison",
              "How new is the application domain or audience for this kind of solution?", (
                  "The same domain and audience are already served by retrieved solutions.",
                  "A closely related domain or audience is served.",
                  "An existing model brought to a new audience or region, where the sources show it is rarely used.",
                  "A domain where the retrieved sources show no use of the approach, and applying it needs real changes.",
                  "An application the retrieved sources explicitly describe as open.",
              )),
    Criterion("capability", "Capability originality", 0.10, "comparison",
              "Does the idea offer a capability the retrieved solutions do not, beyond a different feature mix?", (
                  "Every capability is offered by retrieved solutions.",
                  "Existing capabilities in a different mix, or one minor capability not seen.",
                  "An incremental capability beyond retrieved solutions.",
                  "A capability that cited sources show is missing or limited today.",
                  "A capability cited sources describe as not currently possible.",
              )),
), higher_is="more original than the solutions found",
    notes=("Failed or missing searches never raise novelty: without on-topic sources the comparison criteria are insufficient evidence.",
           "An exact combination not found in the sources is not evidence of originality.",
           "Ratings of 3 or 4 need a new mechanism, method or capability and cited sources showing the baseline it goes beyond.",
           "A rating is capped when a compared solution already overlaps the core contribution (see similarity)."))

# Novelty types the model names for each novelty criterion, and the highest rating each allows there.
# Ratings of 3 and 4 need a new mechanism, method or capability; the other types match the anchors at 1-2:
# an existing model for a new audience is application originality (up to 2) but little else; a mix of
# existing capabilities is anchor 1 of capability originality.
NOVELTY_TYPES = ("new_mechanism", "incremental", "combination", "adaptation", "unclear")
NOVELTY_TYPE_CAP = {
    "core_contribution": {"new_mechanism": 4, "incremental": 2, "combination": 2, "adaptation": 1, "unclear": 2},
    "methodological": {"new_mechanism": 4, "incremental": 2, "combination": 2, "adaptation": 1, "unclear": 2},
    "integration": {"new_mechanism": 4, "incremental": 2, "combination": 2, "adaptation": 1, "unclear": 2},
    "application": {"new_mechanism": 4, "incremental": 2, "combination": 2, "adaptation": 2, "unclear": 2},
    "capability": {"new_mechanism": 4, "incremental": 2, "combination": 1, "adaptation": 1, "unclear": 2},
}

SIMILARITY = Rubric("similarity", "Similarity", (
    Criterion("problem", "Core problem overlap", 0.15, "comparison", "Does the solution address the same problem?", (
        "A different problem.", "A neighbouring problem.", "The same problem area, but a different specific problem.",
        "The same problem in a different setting or for a different audience.", "The same problem for the same audience.")),
    Criterion("contribution", "Core contribution overlap", 0.30, "comparison", "Does the solution deliver the idea's core contribution?", (
        "None of the core contribution.", "Touches one minor component of it.", "Delivers a significant part of it.",
        "Delivers most of it, differing in one significant aspect.", "Delivers the same core contribution."), essential=True),
    Criterion("methodology", "Methodology overlap", 0.25, "comparison", "Does it use the same method or approach?", (
        "A different approach.", "The same broad family of techniques.", "The same main technique, with different key steps.",
        "The same method with minor variations.", "The same method.")),
    Criterion("capability", "Functional capability overlap", 0.20, "comparison", "Does it offer the idea's key capabilities?", (
        "None of the key capabilities.", "One key capability.", "Some key capabilities (under half).",
        "Most key capabilities.", "All key capabilities.")),
    Criterion("outcomes", "Intended outcomes overlap", 0.10, "comparison", "Does it aim at the same outcomes?", (
        "Different outcomes.", "Related outcomes.", "Partly the same outcomes.",
        "The same outcomes, measured differently or at another scale.", "The same intended outcomes.")),
), higher_is="closer to an existing solution", rated_in="interpret",
    notes=("Each retrieved solution is rated on its own. The score is the closest supported match, so finding more solutions never raises it.",
           "Distributed overlap (different solutions covering different components) is reported separately and does not change the score."))

DIFFERENTIATION = Rubric("differentiation", "Differentiation", (
    Criterion("advantages", "Meaningfulness of proposed advantages", 0.30, "judgement",
              "How much do the idea's stated advantages matter to its audience?", (
                  "No advantage is stated beyond what alternatives offer.",
                  "Cosmetic advantages only (branding, layout, small conveniences).",
                  "A convenience or efficiency gain of modest consequence.",
                  "An advantage that changes an important outcome for the audience.",
                  "An advantage that removes a key barrier that sources describe.",
              ), essential=True),
    Criterion("improvement", "Improvement over closest alternatives", 0.25, "comparison",
              "How much better than the closest retrieved alternative is the idea on what matters?", (
                  "No better, or worse, than the closest alternative on the stated dimension.",
                  "A marginal improvement is claimed.",
                  "A proposed improvement on a dimension that matters, not yet demonstrated.",
                  "An improvement demonstrated (measured results or source evidence) on one dimension.",
                  "Demonstrated improvement on several dimensions, or a large demonstrated improvement.",
              ), proposed_cap=2),
    Criterion("limitations", "Addressing existing limitations", 0.25, "evidence",
              "Does the idea address limitations that sources document in existing solutions?", (
                  "It addresses no limitation of existing solutions.",
                  "It addresses a limitation that no retrieved source documents.",
                  "It addresses a limitation one retrieved source states.",
                  "It addresses a limitation independent sources state.",
                  "It directly addresses a central limitation independent sources call unresolved.",
              )),
    Criterion("distinctiveness", "Distinctiveness of approach", 0.20, "comparison",
              "How different is the approach from the closest alternatives?", (
                  "The same approach as the closest alternative.",
                  "A minor variation of it.",
                  "Different in one significant design choice.",
                  "A different approach to the same problem.",
                  "A fundamentally different approach.",
              )),
), higher_is="more clearly set apart from the alternatives found",
    notes=("Proposed benefits are capped below demonstrated ones: 'improvement over closest alternatives' cannot exceed 2 unless the benefit is demonstrated.",))

FEASIBILITY = Rubric("feasibility", "Feasibility", (
    Criterion("implementability", "Technical implementability", 0.30, "judgement",
              "Can it be built with known techniques?", (
                  "It depends on something not known to be possible.",
                  "It requires unsolved research problems to be solved first.",
                  "Possible, but needs significant R&D or rare specialist expertise.",
                  "Buildable with known techniques and moderate effort.",
                  "Buildable with standard tools and components.",
              ), essential=True),
    Criterion("data_resources", "Data and resource availability", 0.20, "evidence",
              "Are the data, materials and resources it needs available?", (
                  "Essential data or resources are unavailable.",
                  "They must be created at high cost.",
                  "Obtainable with significant effort or partnerships.",
                  "Mostly available; some collection needed.",
                  "Readily available.",
              )),
    Criterion("complexity", "Implementation complexity", 0.15, "judgement",
              "How many hard, interacting parts does it have? (4 = simplest)", (
                  "Many tightly coupled parts that are each hard.",
                  "Several hard parts.",
                  "Moderate complexity.",
                  "A few well-understood parts.",
                  "Simple.",
              )),
    Criterion("cost_time", "Cost and time", 0.15, "judgement",
              "What would it take in money and time? (4 = cheapest and fastest)", (
                  "Far beyond a small team's means.",
                  "Large funding or years of work.",
                  "Months of a small team, with some spending.",
                  "Weeks to a few months, little spending.",
                  "Days to weeks, almost no cost.",
              )),
    Criterion("dependencies", "External dependencies", 0.10, "evidence",
              "How much does it rely on outside parties, platforms or approvals? (4 = least)", (
                  "It depends on parties unlikely to cooperate, or on rules that block it.",
                  "Critically dependent on a single provider or approval.",
                  "Several external dependencies, with alternatives.",
                  "Few dependencies, all replaceable.",
                  "No significant external dependency.",
              )),
    Criterion("validation", "Validation feasibility", 0.10, "judgement",
              "Can it be tested whether it works?", (
                  "No feasible way to test whether it works.",
                  "Testing needs a large-scale deployment.",
                  "Testable with significant effort.",
                  "Straightforward tests or pilots.",
                  "Can be validated quickly with existing benchmarks or users.",
              )),
), higher_is="easier to carry out",
    notes=("Rated twice: for a minimal first version (MVP) and for the full vision. The headline number is the MVP.",
           "Keyword triggers no longer change this score; difficulties are judged per criterion."))

POTENTIAL: dict[str, Rubric] = {
    "research": Rubric("potential", "Potential (research)", (
        Criterion("significance", "Problem significance", 0.30, "evidence", "How significant is the research problem?", (
            "Not recognised as relevant.", "A niche, minor concern.", "A recognised problem in a subfield.",
            "An important problem cited by independent works.", "A central problem the field or practitioners name as major."), essential=True),
        Criterion("contribution_value", "Proposed contribution value", 0.25, "judgement", "What would the contribution add?", (
            "Nothing beyond existing work.", "An incremental confirmation.", "A useful extension of existing work.",
            "A substantive advance on a recognised question.", "A contribution that would change practice or open a direction.")),
        Criterion("unresolved", "Unresolved limitations", 0.20, "evidence_only", "Do sources show the problem is still open?", (
            "The sources show it solved.", "Mostly solved, minor gaps.", "Partly solved; one source acknowledges gaps.",
            "Open, according to independent sources.", "Widely described as open and important.")),
        Criterion("impact", "Scientific or practical impact", 0.15, "judgement", "Who would benefit if it succeeds?", (
            "No one beyond the authors.", "A narrow group.", "A subfield or a group of practitioners.",
            "A field or sector broadly.", "Several fields or sectors, transformatively.")),
        Criterion("experimental_value", "Experimental validation value", 0.10, "judgement", "How informative would the planned tests be?", (
            "Untestable.", "Results would be hard to interpret.", "Testable with a clear outcome.",
            "Well-designed tests that inform either way.", "Decisive tests that also leave reusable artefacts (benchmarks, datasets).")),
    ), higher_is="more worth pursuing as research", notes=("Commercial demand is not part of research potential.",)),
    "startup": Rubric("potential", "Potential (startup)", (
        Criterion("severity", "Problem severity", 0.25, "evidence", "How painful is the problem for the audience?", (
            "Not a real problem for them.", "A mild annoyance.", "A recurring inconvenience with some cost.",
            "A costly problem, documented by sources.", "A severe, frequent problem independent sources document."), essential=True),
        Criterion("customer_need", "Evidence of customer need", 0.25, "evidence_only", "Do sources show people want this?", (
            "Sources show people do not want it.", "Indirect hints only.", "One source states the need.",
            "Independent sources state the need.", "Independent sources show people paying for or actively seeking a solution.")),
        Criterion("value_proposition", "Value proposition", 0.20, "judgement", "How clear and strong is the offer?", (
            "No clear value.", "Vague value.", "Clear value, modest gain.", "Clear value with a significant gain.",
            "Compelling value that is hard to get elsewhere.")),
        Criterion("adoption", "Adoption potential", 0.15, "evidence", "How easily would the audience take it up?", (
            "Major barriers to adoption.", "Significant switching costs.", "Some barriers.", "Few barriers.",
            "Fits existing behaviour with almost no barrier.")),
        Criterion("economics", "Economic sustainability", 0.15, "judgement", "Can it sustain itself on the submitter's own figures?", (
            "Loses money per sale on the submitter's figures.", "Unclear path to revenue.", "Plausible revenue, unproven margins.",
            "Positive margins on the submitter's figures.", "Strong margins with recurring revenue on the submitter's figures.")),
    ), higher_is="more promising as a venture", notes=("It does not forecast demand or success.",)),
    "software": Rubric("potential", "Potential (software)", (
        Criterion("usefulness", "Usefulness", 0.30, "judgement", "How useful is it to its users?", (
            "Not useful.", "Rarely useful.", "Useful for occasional tasks.", "Useful for frequent, important tasks.",
            "Essential for its users' core work."), essential=True),
        Criterion("user_need", "Evidence of user need", 0.25, "evidence_only", "Do sources show users need this?", (
            "Sources show users do not need it.", "Indirect hints only.", "One source states the need.",
            "Independent sources state the need.", "Independent sources show strong, active demand.")),
        Criterion("workflow", "Workflow improvement", 0.20, "judgement", "How much does it improve how users work?", (
            "No improvement.", "A minor convenience.", "Saves noticeable time or effort.", "Removes a significant step or failure.",
            "Changes the workflow substantially for the better.")),
        Criterion("adoption", "Adoption potential", 0.15, "evidence", "How easily would users take it up?", (
            "Major barriers.", "Significant switching costs.", "Some barriers.", "Few barriers.", "Almost none.")),
        Criterion("extensibility", "Extensibility", 0.10, "judgement", "Can it grow beyond the first version?", (
            "A dead end.", "Little room to grow.", "Some extensions.", "Clear extensions.", "A platform others could build on.")),
    ), higher_is="more useful and wanted"),
    "social": Rubric("potential", "Potential (social impact)", (
        Criterion("severity", "Problem severity", 0.30, "evidence", "How serious is the problem for those affected?", (
            "Not serious.", "Minor.", "Moderate harm to some people.", "Serious harm, documented by sources.",
            "Severe, widespread harm independent sources document."), essential=True),
        Criterion("beneficiary_impact", "Beneficiary impact", 0.25, "judgement", "How much would it improve beneficiaries' lives?", (
            "No improvement.", "Marginal.", "Noticeable for some.", "Significant for many.", "Transformative for many.")),
        Criterion("accessibility", "Accessibility", 0.20, "judgement", "Can the people who need it actually reach and use it?", (
            "Out of reach for them.", "Reachable by few.", "Reachable with effort.", "Readily reachable.",
            "Designed around their constraints (cost, language, connectivity, ability).")),
        Criterion("unmet_need", "Evidence of unmet need", 0.15, "evidence_only", "Do sources show the need is unmet?", (
            "Sources show it is met.", "Indirect hints only.", "One source states it.", "Independent sources state it.",
            "Independent sources show it is unmet at scale.")),
        Criterion("sustainability", "Sustainability", 0.10, "judgement", "Could it keep running?", (
            "Cannot continue.", "Depends on one-off effort.", "Needs continuing support.", "A plausible funding or operating model.",
            "A self-sustaining model.")),
    ), higher_is="more likely to do good"),
    "hardware": Rubric("potential", "Potential (hardware)", (
        Criterion("significance", "Problem significance", 0.25, "evidence", "How significant is the problem?", (
            "Not significant.", "Minor.", "Recognised by some users.", "Important, documented by sources.",
            "Major, documented by independent sources."), essential=True),
        Criterion("performance", "Performance benefits", 0.25, "evidence", "How much better would it perform than what exists?", (
            "No better.", "Marginal.", "A proposed, plausible gain.", "A demonstrated gain on one measure.",
            "Demonstrated gains on several measures."), proposed_cap=2),
        Criterion("deployment", "Deployment usefulness", 0.20, "judgement", "How useful would it be once deployed in the field?", (
            "Not usable in practice.", "Usable in narrow conditions.", "Usable with support.", "Usable widely.",
            "Robust across intended conditions.")),
        Criterion("adoption", "Adoption potential", 0.15, "evidence", "How easily would users take it up?", (
            "Major barriers.", "Significant barriers (cost, certification).", "Some barriers.", "Few barriers.", "Almost none.")),
        Criterion("lifecycle", "Lifecycle sustainability", 0.15, "judgement", "Maintenance, repair, energy and end of life?", (
            "Unsustainable.", "Costly to maintain.", "Manageable.", "Designed for maintenance.", "Designed for repair, low energy and reuse.")),
    ), higher_is="more worth building"),
}

# Category -> potential rubric. The person's own category decides wherever it is specific; only
# "other" falls back to the idea type worked out from the submission.
CATEGORY_RUBRIC = {"research": "research", "hardware": "hardware", "social_impact": "social", "saas": "startup",
                   "consumer": "startup", "software": "software", "ai_ml": "software"}
KIND_RUBRIC = {"research": "research", "hardware": "hardware", "service": "startup", "consumer_product": "startup",
               "consumer": "startup", "software": "software"}


def potential_rubric(category: str, kind: str | None) -> tuple[str, Rubric]:
    name = CATEGORY_RUBRIC.get(category) or KIND_RUBRIC.get(kind or "", "software")
    return name, POTENTIAL[name]


ASSESSED = {"novelty": NOVELTY, "differentiation": DIFFERENTIATION, "feasibility": FEASIBILITY}
ORDER = ["novelty", "similarity", "differentiation", "feasibility", "potential"]


def all_rubrics() -> list[Rubric]:
    return [NOVELTY, SIMILARITY, DIFFERENTIATION, FEASIBILITY, *POTENTIAL.values()]


def prompt_text(rubric: Rubric) -> str:
    """The rubric as the model sees it: one line per criterion with its anchors."""
    lines = [f"{rubric.key}:"]
    for c in rubric.criteria:
        lines.append(f"- {c.key} ({round(c.weight * 100)}%, basis {c.basis}{', essential' if c.essential else ''}): {c.question} "
                     + " | ".join(f"{i}: {a}" for i, a in enumerate(c.anchors)))
    return "\n".join(lines)
