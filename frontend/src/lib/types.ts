// Mirrors backend/app/schemas.py. Keep in step.

export type EvidenceLabel = 'VERIFIED' | 'INFERRED' | 'UNVERIFIED' | 'NOT_FOUND'
export type Confidence = 'high' | 'medium' | 'low'
export type Level = 'low' | 'moderate' | 'high'
export type Category = 'software' | 'ai_ml' | 'saas' | 'research' | 'hardware' | 'social_impact' | 'consumer' | 'other'
export type AnalysisStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface IdeaIn {
  title: string
  description: string
  problem?: string | null
  audience?: string | null
  solution?: string | null
  category: Category
  tech_preferences?: string | null
  pdf_notes?: string | null
}

export interface Source {
  id: string
  type: 'web' | 'github' | 'paper'
  provider: string
  title: string
  url: string
  retrieved_at: string
  query?: string | null
  metadata: Record<string, unknown>
  verification: 'verified' | 'reachable' | 'unreachable' | 'unchecked' | 'failed'
  verification_note?: string | null
  excerpt: string
  relevance: number
}

export interface Claim { text: string; label: EvidenceLabel; source_ids: string[]; note?: string | null }
export interface ValidationFlag { severity: 'info' | 'warning' | 'error'; message: string; claim?: string | null }
export interface SearchRecord { provider: string; query: string; status: 'ok' | 'failed' | 'skipped'; result_count: number; error?: string | null; duration_ms: number; cached?: boolean }
export interface ProviderStatus { provider: string; label: string; available: boolean; reason?: string | null; queries_ok: number; queries_failed: number; results: number }

export interface IdeaProfile {
  core_problem: string
  proposed_solution: string
  target_audience: string
  main_functionality: string
  key_features: string[]
  technical_requirements: string[]
  keywords: string[]
  alternative_terms: string[]
  competing_categories: string[]
  search_queries: { web: string[]; github: string[]; academic: string[] }
  generated_by: 'llm' | 'heuristic'
}

export interface Competitor {
  name: string
  url: string
  source_ids: string[]
  description: Claim
  kind: 'direct' | 'indirect' | 'alternative'
  features_matched: string[]
  relevance: number
  label: EvidenceLabel
}

export interface FeatureComparison {
  features: string[]
  rows: { competitor: string; source_id: string; cells: Record<string, 'mentioned' | 'not_found'> }[]
  method: string
}

export interface Repo {
  relevance_note?: string | null
  full_name: string; owner: string; name: string; description?: string | null; url: string
  stars?: number | null; language?: string | null; updated_at?: string | null; source_id: string; relevance: number; label: EvidenceLabel
}

export interface Paper {
  title: string; authors: string[]; year?: number | null; abstract?: string | null; doi?: string | null; url: string
  citation_count?: number | null; venue?: string | null; source_id: string; relationship: 'direct' | 'background'
  relevance: number; cross_verified: boolean; explanation: Claim
}

export type ScoreState = 'scored' | 'provisional' | 'withheld'

export interface EvidenceRef { source_id: string; exists: string; quote: string; quote_checked: boolean }

export interface CriterionResult {
  key: string; name: string; weight: number; essential: boolean; basis: string
  /** 0-4; null = insufficient evidence, never counted as 0 */
  rating: number | null
  status: 'supported' | 'submission_only' | 'insufficient'
  anchor?: string | null; reasoning: string; evidence: EvidenceRef[]; adjustments: string[]
  benefit?: 'proposed' | 'demonstrated' | 'n/a' | null; contradicted_by: string[]
  /** Novelty innovation axes (from 13 Dec 2026): whether the idea makes this kind of contribution, and how the axis counted. */
  applicable?: boolean; role?: string | null
}

export interface ScoreVariant { key: string; label: string; value: number | null; state: ScoreState; coverage: number; criteria_detail: CriterionResult[] }

export interface Score {
  key: string; name: string; value: number | null; band: Level | 'insufficient'; criteria: string[]; method: string
  inputs: Record<string, unknown>; explanation: string; source_ids: string[]; confidence: Confidence; disclaimer: string
  /** Evaluation engine V2 fields; absent on older reports. */
  engine?: 'v1' | 'v2'; state?: ScoreState | null; coverage?: number | null; higher_is?: string | null; rubric?: string | null
  criteria_detail?: CriterionResult[]; confidence_parts?: Record<string, number>; confidence_caps?: string[]
  limitations?: string[]; next_action?: string | null; variants?: ScoreVariant[]
  /** Descriptive labels: the rubric used and why, research maturity. */
  notes?: string[]
}

export interface Feasibility {
  complexity: Level | null
  factors: { name: string; level: Level; note: string }[]
  external_apis: string[]; data_dependencies: string[]; bottlenecks: string[]; security: string[]
  effort_estimate: Claim
  building_blocks: string[]
}

export type SourceRole = 'direct competitor' | 'partial overlap' | 'transferable research' | 'background'

export interface SectionEvidence {
  source_id: string
  role: SourceRole
  shows: string
  quote: string
  quote_checked: boolean
  role_note?: string | null
}

/** One dimension of the analysis in words: reasoning, cited evidence, limits and next steps. No rating. */
export interface QualitativeSection {
  key: 'originality' | 'existing_work' | 'differentiation' | 'feasibility' | 'potential'
  title: string
  assessment: string
  proposed?: string | null
  demonstrated?: string | null
  evidence: SectionEvidence[]
  limitations: string[]
  recommendations: string[]
  written_by: 'model' | 'evidence'
}

export interface Report {
  version: number
  /** Which scoring and labelling rules made this report. Older reports have none. */
  methodology?: string | null
  is_demo: boolean
  mode: 'live' | 'evidence_only' | 'demo'
  generated_at: string
  llm_used: boolean
  idea: IdeaIn
  executive_summary: Claim[]
  profile: IdeaProfile
  problem_audience: Claim[]
  competitors: Competitor[]
  comparison: FeatureComparison
  open_source: Repo[]
  research: Paper[]
  novelty: { statement: Claim; closest_source_ids: string[] }
  feasibility: Feasibility
  stack: { layer: string; choice: string; reason: string }[]
  gaps: Claim[]
  differentiation: { title: string; rationale: Claim }[]
  mvp: { summary: string; features: string[]; out_of_scope: string[]; architecture: string[] }
  roadmap: { phase: string; duration: string; items: string[] }[]
  risks: { risk: string; severity: Level; mitigation: string; label: EvidenceLabel }[]
  final_assessment: Claim[]
  /** Only reports made with the earlier score-based method have scores. */
  scores: Score[]
  /** The qualitative analysis (from methodology 2026-12-13.q1). */
  sections?: QualitativeSection[]
  /** Made from this report by fixed rules when it is read; no AI is involved. Missing on very old cached copies. */
  brief?: Brief | null
  sources: Source[]
  limitations: { retrieved_at: string; providers: ProviderStatus[]; searches: SearchRecord[]; notes: string[] }
  validation: ValidationFlag[]
  /** Technical metadata (models, tokens). Not shown in the report. */
  generation?: Generation | null
}

export interface Generation {
  prompt_version: string
  calls: {
    task: string; provider: string; model: string; outcome: 'ok' | 'cached' | 'shared' | 'failed' | 'skipped'; reason?: string | null
    input_tokens: number; output_tokens: number; total_tokens: number; latency_ms: number
  }[]
  input_tokens: number; output_tokens: number; total_tokens: number; cache_hits: number
}

export interface ProgressEvent { stage: string; status: 'running' | 'done' | 'failed' | 'skipped'; message: string; at: string }

export interface AnalysisSummary {
  id: string; idea_id: string; title: string; category: Category; status: AnalysisStatus; stage?: string | null
  mode?: string | null; bookmarked: boolean; created_at: string; completed_at?: string | null; headline?: string | null
}

export interface AnalysisOut extends AnalysisSummary {
  idea: IdeaIn; progress: ProgressEvent[]; error?: string | null; report: Report | null
}

export interface Capability { provider: string; label: string; available: boolean; reason?: string | null; required_env?: string | null }
export interface Health { status: string; version: string; capabilities: Capability[]; llm_providers?: Capability[] }

export const CATEGORIES: { value: Category; label: string }[] = [
  { value: 'software', label: 'Software' },
  { value: 'ai_ml', label: 'AI / ML' },
  { value: 'saas', label: 'SaaS' },
  { value: 'research', label: 'Research' },
  { value: 'hardware', label: 'Hardware' },
  { value: 'social_impact', label: 'Social impact' },
  { value: 'consumer', label: 'Consumer product' },
  { value: 'other', label: 'Other' },
]
export const categoryLabel = (c: string) => CATEGORIES.find((x) => x.value === c)?.label ?? c

// ------------------------------------------------------------------ PDF upload

export type VisualStatus = 'read_by_ocr' | 'read_from_text_layer' | 'decorative_skipped' | 'needs_ai' | 'not_interpreted' | 'interpreted_by_ai' | 'not_processed'
export interface PdfVisual {
  id: string; page: number; kind: 'image' | 'drawing' | 'page_scan'; area_pct: number; status: VisualStatus; reason: string
  ocr_text: string; ocr_words: number; ai_candidate: boolean; preview: string | null; preview_note?: string | null; ai_reading?: string | null
}
export interface PdfPage { page: number; kind: 'text' | 'scanned' | 'mixed' | 'visual' | 'blank' | 'not_processed'; text: string; notes: string[] }
export interface FieldDraft { value: string; pages: number[]; flags: string[]; alternatives?: string[] }
export interface PdfDraft {
  method: 'local' | 'ai'; fields: Partial<Record<DraftField, FieldDraft>>; category?: Category | null
  omitted: string[]; flags: string[]; provider?: string | null
}
export type DraftField = 'title' | 'description' | 'problem' | 'audience' | 'solution' | 'tech_preferences' | 'pdf_notes'
export interface PdfUpload {
  ticket: string | null; ticket_expires_minutes: number; filename: string; page_count: number; pages: PdfPage[]; visuals: PdfVisual[]
  draft: PdfDraft; limitations: string[]; ocr_available: boolean; seconds: number
}
export interface ProviderPolicy { provider: string; label: string; receives: 'text and images' | 'text only'; policy: string; url: string }
export interface UploadInfo {
  max_bytes: number; max_pages: number; ocr_available: boolean; ocr_languages: string[]; vision_available: boolean
  max_vision_images: number; providers: ProviderPolicy[]; consent_version: string; retention: string
}
export interface PdfDraftResult { draft: PdfDraft; visuals: PdfVisual[]; limitations: string[] }

// ------------------------------------------------------------------ Quick Brief

export type BriefKind = 'evidence' | 'inference' | 'assumption' | 'missing' | 'action'
export interface BriefItem { text: string; kind: BriefKind; source_ids: string[] }
export interface BriefMatch { name: string; url: string; type: 'product' | 'paper' | 'repository'; closeness: string; what: string; source_id: string }
export interface Brief {
  lens: 'research' | 'commercial' | 'hardware' | 'impact'
  conclusion: BriefItem[]
  similar: BriefItem | null
  closest: BriefMatch[]
  differentiation: BriefItem | null
  feasibility: BriefItem[]
  challenge: BriefItem | null
  gaps: BriefItem[]
  next_steps: BriefItem[]
  coverage: string
  coverage_notes: string[]
  from_older_fields: boolean
}
