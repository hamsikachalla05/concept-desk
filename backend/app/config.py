"""Runtime configuration, read from environment variables (see .env.example).

Every integration key is optional. When a key is missing the matching adapter
reports itself as unavailable and the pipeline records that as a search
limitation instead of inventing replacement data.
"""

from functools import lru_cache

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from .llm.budgets import Capability, defaults


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field("development", description="development | production | test")
    database_url: str = Field("sqlite:///./concept_desk.db")
    cors_origins: str = Field("http://localhost:5173,http://127.0.0.1:5173")

    # LLM
    llm_provider: str = Field("gemini", description="none switches every language model off")
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash"
    # Model ids verified 11 Dec 2026 (see docs/ARCHITECTURE.md). "fast" reads and classifies, "strong" writes the report.
    gemini_model_fast: str | None = "gemini-3.5-flash-lite"
    gemini_model_strong: str | None = None  # defaults to GEMINI_MODEL
    groq_api_key: str | None = None
    groq_model_fast: str = "openai/gpt-oss-20b"
    groq_model_strong: str = "openai/gpt-oss-120b"
    openrouter_api_key: str | None = None
    openrouter_model_fast: str = "google/gemma-4-26b-a4b-it:free"
    openrouter_model_strong: str = "meta/muse-ember-1.1:free"
    openrouter_allow_data_collection: bool = False  # ideas can be confidential, so this is opt-in
    llm_provider_order: str = "gemini,groq,openrouter"
    llm_json_schema_models: str = Field("", description="extra model ids that support strict JSON schema output")
    llm_request_timeout_seconds: float = 60.0
    # Per task, "task=value" pairs. A task not listed uses the general value above.
    llm_task_timeouts: str = Field("understand=30,interpret=45,synthesise=60,repair=25", description="seconds per request, per task")
    llm_max_output_tokens: str = Field("understand=2048,interpret=8192,synthesise=8192,pdf_draft=4096",
                                       description="most output tokens a model may write per task, thinking included where the provider counts it")
    llm_expected_output_tokens: str = Field("understand=900,interpret=2500,synthesise=5000,pdf_draft=1500",
                                            description="typical answer size, used to tell whether a request fits a model's limit before sending it")
    llm_capabilities: dict[str, Capability] = Field(default_factory=dict)
    llm_strong_interpretation: bool = True
    llm_max_evidence_batches: int = Field(8, ge=1, le=24)

    def capability(self, provider: str, model: str) -> Capability:
        key = f"{provider}:{model}"
        base = defaults().get(key, Capability())
        override = self.llm_capabilities.get(key)
        return base.model_copy(update=override.model_dump(exclude_unset=True)) if override else base

    # Optional legacy per-request ceiling is independent of rolling TPM.
    llm_request_token_limits: str = Field("",
                                          description="provider:model=tokens; requests estimated above this are not sent to that model")
    gemini_thinking_level: str = Field("low", description="Gemini thinking level for structured answers; empty sends none")
    openrouter_reasoning_effort: str = Field("low", description="OpenRouter reasoning effort; empty sends none")
    llm_run_budget_seconds: float = 240.0
    llm_max_rate_limit_retries: int = 2
    llm_max_retry_wait_seconds: float = 10.0
    # A transient error (5xx) is retried once only if it came back within this many seconds; a slow
    # failure moves straight to the next provider.
    llm_quick_retry_seconds: float = 10.0
    # PDF export: renders at once (CPU-bound), how long a request waits for a slot, and the in-memory cache size
    pdf_render_slots: int = 1
    pdf_render_wait_seconds: float = 20.0
    pdf_cache_mb: int = 16

    # Limits on one report
    report_max_seconds: float = 420.0
    search_stage_max_seconds: float = 120.0

    # Reading
    read_full_pages: bool = True  # check important claims against the whole page, not just the search excerpt
    max_full_pages: int = 8
    max_official_site_lookups: int = 3  # extra web searches to find the official sites of products named in articles

    # Saved results
    cache_enabled: bool = True
    llm_cache_ttl_days: float = 7.0
    search_cache_ttl_hours: float = 24.0

    # Research integrations
    tavily_api_key: str | None = None
    github_token: str | None = Field(None, alias="CONCEPT_DESK_GITHUB_TOKEN")
    semantic_scholar_enabled: bool = False
    semantic_scholar_api_key: str | None = Field(None, repr=False)

    def scholar_key(self) -> str | None:
        """Opt-in only. The service checks credential validity on the first real query."""
        key = (self.semantic_scholar_api_key or "").strip()
        if not self.semantic_scholar_enabled or not key or not key.isascii() or not key.isprintable():
            return None
        if " " in key or key.lower() in {"none", "null", "changeme", "your_api_key", "placeholder"} or key.startswith("<"):
            return None
        return key

    openalex_mailto: str | None = None
    openalex_api_key: str | None = None

    # Behaviour
    http_timeout_seconds: float = 20.0
    http_connect_timeout_seconds: float = 10.0
    http_max_retries: int = 2
    http_max_backoff_seconds: float = 10.0
    # Trust the OS certificate store as well as certifi (needed behind antivirus HTTPS scanning).
    http_trust_os_store: bool = True
    # Stop querying a provider after this many consecutive "cannot reach the host" failures.
    provider_max_connectivity_failures: int = 2
    verify_urls: bool = True
    max_competitor_queries: int = 4
    max_github_queries: int = 3
    max_paper_queries: int = 3
    rate_limit_analyses_per_hour: int = Field(6, ge=0)

    # Public limits, per day (UTC). 0 switches one off.
    public_limits: bool | None = Field(None, description="unset: on unless APP_ENV is development or test")
    limit_reports_per_desk_per_day: int = 3
    limit_reports_per_ip_per_day: int = 15  # generous: a college network can share one address
    limit_reports_total_per_day: int = 20
    # Evaluation engine (docs/EVALUATION_V2_DESIGN.md). v1 = the count-based scores; v2 = rubric criteria.
    evaluation_engine: Literal["v1", "v2", "qualitative"] = "qualitative"  # qualitative: written sections, no scores
    eval_min_coverage: float = 0.6  # weighted criteria coverage for a full score: an unvalidated heuristic
    eval_provisional_coverage: float = 0.4  # below this a score is withheld: an unvalidated heuristic
    limit_llm_tokens_per_day: int = 250_000  # after this, reports are evidence-only until midnight UTC
    # All language-model tokens in a calendar month (reports and PDF drafts, retries and fallbacks included).
    # After this, reports are evidence-only and AI drafts of PDFs are refused until the month ends.
    limit_llm_tokens_per_month: int = 5_000_000
    # Reports researched at the same time on this server; more get "busy, try again in a minute" (512 MB hosts: 2).
    max_concurrent_reports: int = 2
    # Refuse any language model that is not on a free tier (OpenRouter ids must end in ":free").
    llm_free_models_only: bool = True
    # Secret for GET /api/admin/stats (header X-Admin-Token). Unset: the endpoint does not exist.
    admin_token: str | None = None
    beta_password: str | None = Field(None, repr=False)
    trusted_proxy_hops: int = 0  # how many of our own proxies add to X-Forwarded-For
    # The website forwards /api to this server (vercel.json). Every request then arrives from the
    # forwarder's addresses, so limits per network would count all visitors as one and are skipped.
    behind_vercel_forward: bool = False

    # PDF uploads (app/uploads). Nothing from a PDF is stored; see docs/PDF_UPLOADS.md.
    pdf_max_bytes: int = 10 * 1024 * 1024
    pdf_max_pages: int = 30
    pdf_timeout_seconds: float = 90.0  # the whole extraction; the worker process is killed after this
    pdf_ocr_timeout_seconds: float = 20.0  # one OCR run (a page or a figure)
    pdf_max_workers: int = 1  # extraction processes at once, for the whole server
    pdf_queue_wait_seconds: float = 20.0  # how long an upload waits for a free worker before "busy"
    pdf_max_ocr_regions: int = 40  # figures and scanned pages read by OCR in one document
    pdf_max_previews: int = 24  # pictures of visuals sent back for review
    pdf_max_vision_images: int = 6  # visuals sent to an image-capable model in one draft
    pdf_max_prompt_chars: int = 60_000  # document text sent to a model in one draft
    pdf_max_image_pixels: int = 40_000_000  # an embedded image larger than this is not decoded
    pdf_render_max_side: int = 2400  # pixels, for OCR renders
    pdf_ticket_minutes: int = 30  # how long the extracted text can be sent for an AI draft
    tesseract_cmd: str | None = None  # path to tesseract; found on PATH or in the usual Windows folder when unset
    llm_vision_models: str = Field("", description="extra model ids (Groq/OpenRouter) that accept images; Gemini models always do")
    limit_uploads_per_desk_per_day: int = 3
    limit_uploads_per_ip_per_day: int = 10
    limit_uploads_total_per_day: int = 20
    limit_pdf_tokens_per_day: int = 100_000  # language-model tokens for AI drafts from PDFs, apart from reports

    # Anonymous sessions and keeping data
    session_cookie_secure: bool | None = Field(None, description="unset: on unless APP_ENV is development or test")
    data_retention_days: int = 180  # ideas and reports older than this are deleted; 0 keeps them
    cleanup_interval_hours: float = 6.0
    # One-time move of a desk from the old browser-made X-Desk-Id to a cookie. Off in production.
    allow_desk_migration: bool | None = Field(None, description="unset: on only when APP_ENV is development or test")

    @property
    def is_local(self) -> bool:
        return self.app_env.strip().lower() in ("development", "test")

    @property
    def session_cookie_secure_on(self) -> bool:
        return not self.is_local if self.session_cookie_secure is None else self.session_cookie_secure

    @property
    def desk_migration_on(self) -> bool:
        return self.is_local if self.allow_desk_migration is None else self.allow_desk_migration

    @property
    def session_max_age_seconds(self) -> int:
        return (self.data_retention_days if self.data_retention_days > 0 else 180) * 86400

    @property
    def network_limits_on(self) -> bool:
        return not self.behind_vercel_forward

    @property
    def limits_on(self) -> bool:
        # Anything that is not plainly a developer's machine counts as public, so a typo in APP_ENV is safe.
        return not self.is_local if self.public_limits is None else self.public_limits

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        from .llm.providers import configured_providers

        return bool(configured_providers(self))


@lru_cache
def get_settings() -> Settings:
    return Settings()
