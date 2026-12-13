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
SCHEMA_VERSION = 3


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
    # Novelty innovation axis: rated like any criterion, but only the strongest (and one additional,
    # independent) axis counts; see Rubric.aggregate.
    axis: bool = False


@dataclass(frozen=True)
class Rubric:
    key: str
    name: str
    criteria: tuple[Criterion, ...]
    higher_is: str  # what a high score means, shown next to the number
    rated_in: Literal["interpret", "synthesise"] = "synthesise"
    notes: tuple[str, ...] = field(default_factory=tuple)
    # (essential criterion, strongest axis, additional independent axis) weights, for the novelty rubrics.
    aggregate: tuple[float, float, float] | None = None

    def criterion(self, key: str) -> Criterion | None:
        return next((c for c in self.criteria if c.key == key), None)

    @property
    def essential(self) -> list[Criterion]:
        return [c for c in self.criteria if c.essential]


# ------------------------------------------------------------------ novelty: two families
#
# Novelty is judged against the kind of contribution the idea intends to make. A research idea
# contributes knowledge (a method, a result, a theory, a resource); a commercial or social idea
# contributes an offering (a product, a service, a way of delivering or paying for it). Each family
# has one essential criterion, the advance over the closest existing work, and innovation axes. Only
# the strongest axis (45%) and one additional, independent axis (15%) count, next to the advance
# (40%): a focused contribution is not penalised for lacking unrelated ones, and a bundle of
# middling parts does not add up. If no additional contribution applies, its 15% is shared
# proportionally between the other two; if one applies but could not be rated, it is not.
# These weights are an initial, unvalidated design choice.
#
# Every rating is made twice: the evidence-supported rating (what the retrieved comparisons
# support) and the proposed rating (the originality of the contribution if its claims hold).
# Neither rewards technical complexity, terminology or the size of the claims; both need a
# concrete contribution, a meaningful difference from existing approaches and a way to test it.

NOVELTY_AGGREGATE = (0.40, 0.45, 0.15)
NOT_NOVELTY = ("Technical complexity, specialist terminology and ambitious claims are not novelty. An exact combination not "
               "found in the sources is not evidence of originality. Serving a different audience is not originality by "
               "itself; it counts only through a substantive change to the product, service, delivery or method. An "
               "unresolved question or a significant problem makes an idea important, not new: that belongs to potential.")

NOVELTY_RESEARCH = Rubric("novelty", "Novelty (research)", (
    Criterion("advance", "Advance over the closest existing work", 0.40, "comparison",
              "How far does the intended contribution go beyond the closest existing work, judged by what it does differently "
              "and not by how hard or important the problem is?", (
                  "The closest work already makes this contribution.",
                  "A routine extension: known methods applied to new data, a new setting or new parameters.",
                  "A clear but modest step: a known approach made to work where the closest work does not, or a synthesis "
                  "with partial precedent.",
                  "A substantive advance: the closest work has a specific limitation and the idea states how it goes beyond it.",
                  "Opens a direction: the closest work treats the problem as out of reach, and the idea gives a concrete, "
                  "testable way in.",
              ), essential=True),
    Criterion("method", "Methodological contribution", 0.0, "comparison",
              "Is there a new method, estimator, algorithm or procedure?", (
                  "Established methods used as they are.",
                  "A routine adaptation of a known method.",
                  "A non-routine modification of a known method, with a stated reason.",
                  "A new method or procedure with properties the closest methods lack, stated precisely.",
                  "A method that changes how the problem can be approached, with the closest methods shown to be more limited.",
              ), axis=True),
    Criterion("theory", "Theoretical or mathematical contribution", 0.0, "comparison",
              "Is there a new formal result, model or framing?", (
                  "Known theory restated.",
                  "Known results applied with small changes.",
                  "A new formal model or framing of the problem.",
                  "New guarantees, bounds, identifiability or impossibility results, stated precisely with a route to proof.",
                  "A general result that reaches beyond this problem.",
              ), axis=True),
    Criterion("resource", "Data, benchmark or tool contribution", 0.0, "comparison",
              "Is there a new dataset, benchmark, instrument or research tool others could use?", (
                  "None beyond existing resources.",
                  "A small resource of a familiar kind (a new sample of a common data type).",
                  "A resource that measures or records something existing resources do not.",
                  "A benchmark or instrument with ground truth or controls the field lacks, stated concretely.",
                  "A resource likely to change how the problem is evaluated.",
              ), axis=True),
    Criterion("integration", "Non-trivial methodological integration", 0.0, "comparison",
              "Does combining methods require solving a specific technical problem, and give a property none of them has alone?", (
                  "Methods used separately.",
                  "Methods chained one after another (plumbing), with no interaction.",
                  "Methods connected with some adaptation; no specific obstacle named.",
                  "A specific obstacle in combining them is named (validity, identifiability, compatibility) with a way through it.",
                  "The combination yields a property none of the parts has, and why it needs the combination is argued against the closest work.",
              ), axis=True),
), higher_is="more original than the work found", aggregate=NOVELTY_AGGREGATE,
    notes=(NOT_NOVELTY,
           "Failed or missing searches never raise novelty: without on-topic sources the comparison criteria are insufficient evidence.",
           "Evidence-supported ratings above 1 need cited sources; above 2 they also need compared work showing what exists and the "
           "new element named against it."))

NOVELTY_COMMERCIAL = Rubric("novelty", "Novelty (commercial and social)", (
    Criterion("advance", "Advance over the closest alternatives", 0.40, "comparison",
              "How far does the offering go beyond the closest existing alternatives for the people it serves?", (
                  "An existing offering already does this for the same kind of user.",
                  "The same as existing offerings with minor differences: price, interface, packaging, language or audience alone.",
                  "A noticeably different offering, but each difference has precedent elsewhere.",
                  "A difference users would notice that the closest alternatives lack, with the new element named.",
                  "A new kind of offering: no comparable alternative, although the searches worked and found the field.",
              ), essential=True),
    Criterion("product", "Product or capability innovation", 0.0, "comparison",
              "Does the product do something the alternatives cannot, through a mechanism that is itself new?", (
                  "Standard features.",
                  "Familiar features in a new mix.",
                  "An incremental capability beyond the alternatives.",
                  "A capability the alternatives lack, through a named new mechanism (complexity alone does not count).",
                  "A capability the alternatives describe as not currently possible.",
              ), axis=True),
    Criterion("service", "Service or delivery innovation", 0.0, "comparison",
              "Is the way it reaches and serves people new, in a way that changes what they can do?", (
                  "A standard channel and format.",
                  "A familiar format with small changes (shorter lessons, another language, another audience).",
                  "A different delivery design with precedent elsewhere (outcome-based programmes, cohorts, assisted onboarding).",
                  "A delivery model that removes a documented barrier in a way the alternatives do not.",
                  "A delivery model that changes who can be served at all.",
              ), axis=True),
    Criterion("business", "Business-model innovation", 0.0, "comparison",
              "Is the way value is created, paid for or shared new?", (
                  "A standard model (subscription, advertising, commission, a one-off price).",
                  "A known model with different prices or splits.",
                  "A known mechanism (deposit and refund, revenue share, shared savings) used in a market where it is uncommon.",
                  "A new way of capturing or sharing value, with incentives that fit together, that the alternatives lack.",
                  "A model that makes a previously uneconomic offering viable, argued against the alternatives.",
              ), axis=True),
), higher_is="more original than the alternatives found", aggregate=NOVELTY_AGGREGATE,
    notes=(NOT_NOVELTY,
           "Failed or missing searches never raise novelty: without on-topic sources the comparison criteria are insufficient evidence.",
           "Evidence-supported ratings above 1 need cited sources; above 2 they also need compared alternatives showing what exists "
           "and the new element named against them."))

NOVELTY_RUBRICS = {"research": NOVELTY_RESEARCH, "commercial": NOVELTY_COMMERCIAL}
NOVELTY = NOVELTY_COMMERCIAL  # the default when nothing says otherwise

# Categories that already say what kind of contribution is intended. Generic ones (software, AI/ML,
# other) say how it is built, not what it contributes: there the understand call's reading decides.
CATEGORY_FAMILY = {"research": "research", "saas": "commercial", "consumer": "commercial",
                   "social_impact": "commercial", "hardware": "commercial"}
FAMILY_NAME = {"research": "research", "commercial": "commercial and social"}

RESEARCH_MATURITY = {
    "concept": "Concept: a question and a motivation; no method design or results yet",
    "design": "Design: methods and an evaluation plan, no results yet",
    "preliminary": "Preliminary: early results, a prototype or a proof sketch",
    "validated": "Validated: results or complete proofs reported by the submitter (not checked here)",
}
PUBLICATION_READINESS = {
    "concept": "not ready for publication: it would need a method, results and validation",
    "design": "not ready for publication: it would need results that test its claims",
    "preliminary": "not yet ready for publication: the results or proofs would need to be completed and checked",
    "validated": "possibly close to publication, but this report has not reviewed the results or proofs",
}


CATEGORY_LABEL = {"ai_ml": "AI/ML", "saas": "SaaS", "social_impact": "social impact"}


def novelty_family(category: str, contribution_kind: str | None, idea_type: str | None) -> tuple[str, str]:
    """(family, why). The person's category decides where it names the kind of contribution."""
    label = CATEGORY_LABEL.get(category, category)
    fam = CATEGORY_FAMILY.get(category)
    if fam:
        return fam, f"your category is {label}"
    if contribution_kind in ("knowledge", "offering"):
        fam = "research" if contribution_kind == "knowledge" else "commercial"
        what = ("new knowledge (a method, result or research resource)" if fam == "research"
                else "an offering for users or customers (a product, service or programme)")
        return fam, f"your category ({label}) does not say, and the submission's intended contribution reads as {what}"
    fam = "research" if idea_type == "research" else "commercial"
    return fam, f"your category ({label}) does not say, so the idea type worked out from the submission ({idea_type or 'software'}) decided"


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
RUBRIC_VERSION = "2026-12-13"  # novelty in two families (research, commercial and social)
ORDER = ["novelty", "similarity", "differentiation", "feasibility", "potential"]


def all_rubrics() -> list[Rubric]:
    return [NOVELTY_RESEARCH, NOVELTY_COMMERCIAL, SIMILARITY, DIFFERENTIATION, FEASIBILITY, *POTENTIAL.values()]


def prompt_text(rubric: Rubric) -> str:
    """The rubric as the model sees it: one line per criterion with its anchors."""
    lines = [f"{rubric.key} ({rubric.name}):" if rubric.aggregate else f"{rubric.key}:"]
    for c in rubric.criteria:
        weight = "innovation axis" if c.axis else f"{round(c.weight * 100)}%"
        lines.append(f"- {c.key} ({weight}, basis {c.basis}{', essential' if c.essential else ''}): {c.question} "
                     + " | ".join(f"{i}: {a}" for i, a in enumerate(c.anchors)))
    if rubric.aggregate:
        lines.append(f"  Rules: {rubric.notes[0]}")
    return "\n".join(lines)
