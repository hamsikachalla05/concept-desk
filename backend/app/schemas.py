"""Typed API contracts and the research report model.

The frontend mirrors these types in frontend/src/lib/types.ts. Keep them in step.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

# How reports are scored and labelled. Change it whenever the rules change: saved reports
# made another way are then marked as outdated, and saved model answers are not reused.
METHODOLOGY_V1 = "2026-12-12.2"
METHODOLOGY_V2 = "2026-12-13.v2"  # novelty in two families, proposed and evidence-supported
METHODOLOGY_Q = "2026-12-13.q1"  # qualitative sections instead of numerical scores
METHODOLOGY = METHODOLOGY_Q  # the default engine's; see current_methodology()


def current_methodology() -> str:
    """The method new reports are made with, which depends on the EVALUATION_ENGINE setting."""
    from .config import get_settings

    return {"qualitative": METHODOLOGY_Q, "v2": METHODOLOGY_V2}.get(get_settings().evaluation_engine, METHODOLOGY_V1)

EvidenceLabel = Literal["VERIFIED", "INFERRED", "UNVERIFIED", "NOT_FOUND"]
Confidence = Literal["high", "medium", "low"]
SourceType = Literal["web", "github", "paper"]
Verification = Literal["verified", "reachable", "unreachable", "unchecked", "failed"]
Category = Literal[
    "software", "ai_ml", "saas", "research", "hardware", "social_impact", "consumer", "other"
]
AnalysisStatus = Literal["queued", "running", "completed", "failed"]


# --------------------------------------------------------------------------- input


class IdeaIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    description: str = Field(..., min_length=20, max_length=2000)
    problem: str | None = Field(None, max_length=1000)
    audience: str | None = Field(None, max_length=500)
    solution: str | None = Field(None, max_length=1000)
    category: Category = "other"
    tech_preferences: str | None = Field(None, max_length=300)
    pdf_notes: str | None = Field(None, max_length=3000, description="notes taken from the submitter's own PDF, reviewed by them")

    @field_validator("title", "description", "problem", "audience", "solution", "tech_preferences", "pdf_notes")
    @classmethod
    def strip(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("title", "description")
    @classmethod
    def not_blank(cls, v: str | None) -> str:
        if not v or not v.strip():
            raise ValueError("must not be blank")
        return v


# --------------------------------------------------------------------------- evidence


class Source(BaseModel):
    id: str  # S1, S2, ...
    type: SourceType
    provider: str  # tavily | github | openalex | semantic_scholar
    title: str
    url: str
    retrieved_at: datetime
    query: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    verification: Verification = "unchecked"
    verification_note: str | None = None
    excerpt: str = ""
    relevance: float = 0.0  # 0..1 lexical overlap with the idea profile


class Claim(BaseModel):
    text: str
    label: EvidenceLabel
    source_ids: list[str] = Field(default_factory=list)
    note: str | None = None  # set by the validator when a claim was downgraded


class ValidationFlag(BaseModel):
    severity: Literal["info", "warning", "error"]
    message: str
    claim: str | None = None


class SearchRecord(BaseModel):
    provider: str
    query: str
    status: Literal["ok", "failed", "skipped"]
    result_count: int = 0
    error: str | None = None
    duration_ms: int = 0
    cached: bool = False


class ProviderStatus(BaseModel):
    provider: str
    label: str
    available: bool
    reason: str | None = None
    queries_ok: int = 0
    queries_failed: int = 0
    results: int = 0  # results kept as evidence after relevance filtering
    retrieved: int = 0  # results the API returned before filtering
    last_error: str | None = None  # sanitized reason for the most recent failed query


# --------------------------------------------------------------------------- report parts


class SearchQueries(BaseModel):
    web: list[str] = Field(default_factory=list)
    github: list[str] = Field(default_factory=list)
    academic: list[str] = Field(default_factory=list)


class Contribution(BaseModel):
    """C1, C2 ... are core contributions (essential); C1.1, C1.2 ... are components that support C1."""

    id: str
    text: str
    kind: str = "capability"
    essential: bool = False
    parent: str | None = None  # the core contribution a supporting component serves


class IdeaProfile(BaseModel):
    mechanisms: list[str] = Field(default_factory=list)
    research_methods: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    validation_requirements: list[str] = Field(default_factory=list)
    core_problem: str
    proposed_solution: str
    target_audience: str
    main_functionality: str
    key_features: list[str] = Field(default_factory=list)
    technical_requirements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    alternative_terms: list[str] = Field(default_factory=list)
    contributions: list[Contribution] = Field(default_factory=list)  # evaluation engine v2: what the idea adds, C1..Cn
    competing_categories: list[str] = Field(default_factory=list)
    search_queries: SearchQueries = Field(default_factory=SearchQueries)
    generated_by: Literal["llm", "heuristic"] = "heuristic"
    idea_type: str | None = None  # software | hardware | research | consumer_product | service
    contribution_kind: str | None = None  # knowledge | offering: what the idea intends to contribute (engine v2)


class Competitor(BaseModel):
    name: str
    url: str
    source_ids: list[str]
    description: Claim
    kind: Literal["direct", "indirect", "alternative"]
    features_matched: list[str] = Field(default_factory=list)
    relevance: float
    label: EvidenceLabel


class ComparisonRow(BaseModel):
    competitor: str
    source_id: str
    cells: dict[str, Literal["mentioned", "not_found"]]


class FeatureComparison(BaseModel):
    features: list[str] = Field(default_factory=list)
    rows: list[ComparisonRow] = Field(default_factory=list)
    method: str = (
        "A cell reads 'mentioned' only when the terms of that feature appear in the text "
        "retrieved for that competitor. 'Not found' means the retrieved text did not mention "
        "it, not that the product lacks it."
    )


class Repo(BaseModel):
    relevance_note: str | None = None
    full_name: str
    owner: str
    name: str
    description: str | None
    url: str
    stars: int | None
    language: str | None
    updated_at: str | None
    source_id: str
    relevance: float
    label: EvidenceLabel


class Paper(BaseModel):
    research_role: Literal["direct", "related", "transferable", "background"] | None = None
    title: str
    authors: list[str]
    year: int | None
    abstract: str | None
    doi: str | None
    url: str
    citation_count: int | None
    venue: str | None
    source_id: str
    relationship: Literal["direct", "background"]
    relevance: float
    cross_verified: bool
    explanation: Claim


class EvidenceRef(BaseModel):
    """One source behind a criterion rating. `exists` is whether the source itself was retrieved and
    reachable; `quote_checked` is whether the words quoted for this claim were found in it."""

    source_id: str
    exists: str = "retrieved"
    quote: str = ""
    quote_checked: bool = False


class CriterionResult(BaseModel):
    key: str
    name: str
    weight: float
    essential: bool = False
    basis: str = "judgement"
    rating: int | None = None  # 0-4; None = insufficient evidence (never counted as 0)
    status: Literal["supported", "submission_only", "insufficient"] = "insufficient"
    anchor: str | None = None  # the written description of the level given
    reasoning: str = ""
    evidence: list[EvidenceRef] = Field(default_factory=list)
    adjustments: list[str] = Field(default_factory=list)  # caps and corrections Python applied, and why
    benefit: Literal["proposed", "demonstrated", "n/a"] | None = None
    contradicted_by: list[str] = Field(default_factory=list)
    novelty_type: str | None = None  # reports of 13 Dec 2026 (2026-12-12.v2) only; no longer set
    # novelty innovation axes: whether the idea makes this kind of contribution at all, and how the axis counted
    applicable: bool = True
    role: str | None = None
    parts: list[str] = Field(default_factory=list)  # contribution ids a novelty rating is about


class ScoreVariant(BaseModel):
    """Another reading of the same dimension (feasibility of the full vision)."""

    key: str
    label: str
    value: int | None
    state: Literal["scored", "provisional", "withheld"]
    coverage: float
    criteria_detail: list[CriterionResult] = Field(default_factory=list)


class Score(BaseModel):
    key: str
    name: str
    value: int | None  # 0-100; None when the evidence needed to compute it was not retrieved
    band: Literal["low", "moderate", "high", "insufficient"]
    criteria: list[str]
    method: str
    inputs: dict[str, Any]
    explanation: str
    source_ids: list[str] = Field(default_factory=list)
    confidence: Confidence
    disclaimer: str = "A transparent heuristic over the sources retrieved. Not a probability or a prediction of success."
    # Evaluation engine v2 (empty for v1 scores)
    engine: Literal["v1", "v2"] = "v1"
    state: Literal["scored", "provisional", "withheld"] | None = None
    coverage: float | None = None  # share of the criteria weight that could be rated
    higher_is: str | None = None
    rubric: str | None = None
    criteria_detail: list[CriterionResult] = Field(default_factory=list)
    confidence_parts: dict[str, float] = Field(default_factory=dict)
    confidence_caps: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    next_action: str | None = None
    variants: list[ScoreVariant] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # descriptive labels shown with the score (rubric used, research maturity)


class FeasibilityFactor(BaseModel):
    name: str
    level: Literal["low", "moderate", "high"]
    note: str


class Feasibility(BaseModel):
    complexity: Literal["low", "moderate", "high"] | None
    factors: list[FeasibilityFactor] = Field(default_factory=list)
    external_apis: list[str] = Field(default_factory=list)
    data_dependencies: list[str] = Field(default_factory=list)
    bottlenecks: list[str] = Field(default_factory=list)
    security: list[str] = Field(default_factory=list)
    effort_estimate: Claim
    building_blocks: list[str] = Field(default_factory=list)  # repo source ids usable as components


class StackItem(BaseModel):
    layer: str
    choice: str
    reason: str


class Strategy(BaseModel):
    title: str
    rationale: Claim


class MVP(BaseModel):
    summary: str
    features: list[str]
    out_of_scope: list[str]
    architecture: list[str]


class RoadmapPhase(BaseModel):
    phase: str
    duration: str
    items: list[str]


class Risk(BaseModel):
    risk: str
    severity: Literal["low", "moderate", "high"]
    mitigation: str
    label: EvidenceLabel


class Novelty(BaseModel):
    statement: Claim
    closest_source_ids: list[str] = Field(default_factory=list)


class Limitations(BaseModel):
    retrieved_at: datetime
    providers: list[ProviderStatus]
    searches: list[SearchRecord]
    notes: list[str]


class LLMCall(BaseModel):
    task: str  # understand | interpret | synthesise
    provider: str
    model: str
    outcome: Literal["ok", "cached", "shared", "failed", "skipped"]
    reason: str | None = None  # why it failed or was skipped, or why the previous provider was
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0


class Generation(BaseModel):
    """Technical metadata: which models worked on the report. Not shown in the report itself."""

    prompt_version: str
    calls: list[LLMCall] = Field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cache_hits: int = 0


class SolutionComparison(BaseModel):
    """One retrieved solution compared with the idea on the similarity criteria."""

    source_id: str
    name: str
    type: str
    overlap: dict[str, int | None] = Field(default_factory=dict)
    covers: list[str] = Field(default_factory=list)  # contribution ids
    whole_overlap: int | None = None  # 0-100 over the rated similarity criteria
    coverage: float = 0.0
    named_components: list[str] = Field(default_factory=list)  # the idea's key components named in the source's own text
    notes: list[str] = Field(default_factory=list)  # deterministic corrections to the model's overlap ratings


class ContributionCoverage(BaseModel):
    id: str
    text: str
    essential: bool
    parent: str | None = None
    covered_by: list[str] = Field(default_factory=list)


class Evaluation(BaseModel):
    engine: Literal["v2"] = "v2"
    schema_version: int = 2  # 3 from 13 Dec 2026: novelty families
    rubric: str  # which potential rubric was used
    novelty_family: str | None = None  # research | commercial
    novelty_family_reason: str | None = None
    research_maturity: str | None = None  # concept | design | preliminary | validated (research family only; descriptive)
    contributions: list[Contribution] = Field(default_factory=list)
    comparisons: list[SolutionComparison] = Field(default_factory=list)
    distributed: list[ContributionCoverage] = Field(default_factory=list)
    closest_match: str | None = None
    searches_worked: dict[str, float] = Field(default_factory=dict)
    literature: dict[str, int] = Field(default_factory=dict)  # relevance and coverage, no longer a score
    notes: list[str] = Field(default_factory=list)


SectionKey = Literal["originality", "existing_work", "differentiation", "feasibility", "potential"]
SourceRole = Literal["direct competitor", "partial overlap", "transferable research", "background"]


class SectionEvidence(BaseModel):
    support: Literal["excerpt", "paraphrase", "uncertain"] | None = None
    provenance: str | None = None
    source_id: str
    role: SourceRole
    shows: str
    quote: str = ""
    quote_checked: bool = False  # the quote was found in the source's own text
    role_note: str | None = None  # why the role differs from the one the model gave


class QualitativeSection(BaseModel):
    """One dimension of the analysis, in words: reasoning, cited evidence, limits and next steps. No rating."""

    key: SectionKey
    title: str
    assessment: str
    proposed: str | None = None  # originality: what the submission plans or claims
    demonstrated: str | None = None  # originality: what it has shown already
    evidence: list[SectionEvidence] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    written_by: Literal["model", "evidence"] = "model"  # evidence: no language model answered; written from the retrieved data


class ResearchQuality(BaseModel):
    status: Literal["fully_ai", "partial", "degraded", "evidence_only"]
    candidates: list[str]
    interpreted: list[str]
    missing: list[str]
    repaired: list[str]
    # The source set sent on each successful interpretation request, before filtering.
    batches: list[list[str]]


# --------------------------------------------------------------------------- quick brief
# Made from a saved report by fixed rules when it is read (app/report/brief.py); never stored, never by AI.

BriefKind = Literal["evidence", "inference", "assumption", "missing", "action"]
BriefLens = Literal["research", "commercial", "hardware", "impact"]


class BriefItem(BaseModel):
    text: str
    kind: BriefKind
    source_ids: list[str] = Field(default_factory=list)


class BriefMatch(BaseModel):
    name: str
    url: str
    type: Literal["product", "paper", "repository"]
    closeness: str  # "direct competitor", "partial overlap", "directly related paper", ...
    what: str
    source_id: str


class Brief(BaseModel):
    lens: BriefLens
    conclusion: list[BriefItem]
    similar: BriefItem | None = None
    closest: list[BriefMatch] = Field(default_factory=list)
    differentiation: BriefItem | None = None
    feasibility: list[BriefItem] = Field(default_factory=list)
    challenge: BriefItem | None = None
    gaps: list[BriefItem] = Field(default_factory=list)
    next_steps: list[BriefItem] = Field(default_factory=list)
    coverage: str
    coverage_notes: list[str] = Field(default_factory=list)
    from_older_fields: bool = False



class Report(BaseModel):
    quality: ResearchQuality | None = None  # historical coverage is unknown
    version: int = 1
    methodology: str | None = None  # None: made before this was recorded
    is_demo: bool = False
    mode: Literal["live", "evidence_only", "demo"]
    generated_at: datetime
    llm_used: bool
    idea: IdeaIn
    executive_summary: list[Claim]
    profile: IdeaProfile
    problem_audience: list[Claim]
    competitors: list[Competitor]
    comparison: FeatureComparison
    open_source: list[Repo]
    research: list[Paper]
    novelty: Novelty
    feasibility: Feasibility
    stack: list[StackItem]
    gaps: list[Claim]
    differentiation: list[Strategy]
    mvp: MVP
    roadmap: list[RoadmapPhase]
    risks: list[Risk]
    final_assessment: list[Claim]
    scores: list[Score]
    sources: list[Source]
    limitations: Limitations
    validation: list[ValidationFlag] = Field(default_factory=list)
    generation: Generation | None = None
    evaluation: Evaluation | None = None
    sections: list[QualitativeSection] = Field(default_factory=list)  # from METHODOLOGY_Q; older reports have scores instead
    brief: Brief | None = None  # added when the report is read; not stored


# --------------------------------------------------------------------------- API out


class ProgressEvent(BaseModel):
    stage: str
    status: Literal["running", "done", "failed", "skipped"]
    message: str
    at: datetime


class AnalysisIn(IdeaIn):
    force_refresh: bool = Field(False, description="ignore saved search results and model answers")


class RerunIn(BaseModel):
    force_refresh: bool = False


class IdeaOut(IdeaIn):
    id: str
    bookmarked: bool
    created_at: datetime


class AnalysisSummary(BaseModel):
    id: str
    idea_id: str
    title: str
    category: str
    status: AnalysisStatus
    stage: str | None
    mode: str | None
    bookmarked: bool
    created_at: datetime
    completed_at: datetime | None
    headline: str | None = None


class AnalysisOut(AnalysisSummary):
    idea: IdeaIn
    progress: list[ProgressEvent]
    error: str | None
    report: Report | None


class BookmarkIn(BaseModel):
    bookmarked: bool


class SessionOut(BaseModel):
    migrated: int = Field(0, description="analyses moved here from an old browser-made desk id (development only)")
    retention_days: int = Field(description="ideas and reports are deleted this many days after they were made; 0 means never")


class DeskDeletedOut(BaseModel):
    ideas: int
    analyses: int


class CapabilityOut(BaseModel):
    provider: str
    label: str
    available: bool
    reason: str | None
    required_env: str | None


class HealthOut(BaseModel):
    status: str
    version: str
    capabilities: list[CapabilityOut]
    llm_providers: list[CapabilityOut] = Field(default_factory=list)  # every language model provider, in fallback order
