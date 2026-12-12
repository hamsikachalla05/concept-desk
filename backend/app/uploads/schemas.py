"""What the PDF endpoints send and accept. Nothing here is stored."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..schemas import Category

FieldName = Literal["title", "description", "problem", "audience", "solution", "tech_preferences", "pdf_notes"]
FIELD_LIMITS: dict[str, tuple[int, int]] = {
    "title": (3, 120), "description": (20, 2000), "problem": (0, 1000), "audience": (0, 500), "solution": (0, 1000),
    "tech_preferences": (0, 300), "pdf_notes": (0, 3000),
}
VisualStatus = Literal["read_by_ocr", "read_from_text_layer", "decorative_skipped", "needs_ai", "not_interpreted",
                       "interpreted_by_ai", "not_processed"]


class VisualOut(BaseModel):
    id: str
    page: int
    kind: Literal["image", "drawing", "page_scan"]
    area_pct: int
    status: VisualStatus
    reason: str
    ocr_text: str = ""
    ocr_words: int = 0
    ai_candidate: bool = False
    preview: str | None = Field(None, description="data:image/jpeg;base64 picture of the visual, for review")
    preview_note: str | None = None
    ai_reading: str | None = None


class PageOut(BaseModel):
    page: int
    kind: Literal["text", "scanned", "mixed", "visual", "blank", "not_processed"]
    text: str
    notes: list[str] = []


class FieldDraft(BaseModel):
    value: str
    pages: list[int] = []
    flags: list[str] = []  # anything the person should check: shortened, unsupported wording, bad page reference
    alternatives: list[str] = []  # other likely values (the title), for the person to pick from


class DraftOut(BaseModel):
    method: Literal["local", "ai"]
    fields: dict[str, FieldDraft]
    category: Category | None = None
    omitted: list[str] = []  # what was condensed or left out, by page
    flags: list[str] = []
    provider: str | None = None  # which model wrote it, for an AI draft


class ProviderPolicy(BaseModel):
    provider: str
    label: str
    receives: Literal["text and images", "text only"]
    policy: str
    url: str


class UploadInfo(BaseModel):
    max_bytes: int
    max_pages: int
    ocr_available: bool
    ocr_languages: list[str]
    vision_available: bool
    max_vision_images: int
    providers: list[ProviderPolicy]
    consent_version: str
    retention: str


class UploadOut(BaseModel):
    ticket: str | None = Field(None, description="lets this browser ask for one AI draft of this extraction, for a short time")
    ticket_expires_minutes: int
    filename: str
    page_count: int
    pages: list[PageOut]
    visuals: list[VisualOut]
    draft: DraftOut
    limitations: list[str]
    ocr_available: bool
    seconds: float


class DraftPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(ge=1, le=1000)
    text: str = Field(max_length=200_000)


class DraftVisual(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(max_length=20)
    page: int = Field(ge=1, le=1000)
    kind: str = Field(max_length=20)
    ocr_text: str = Field("", max_length=20_000)
    preview: str | None = Field(None, max_length=3_000_000)


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(min_length=10, max_length=64)
    consent: bool = Field(description="the person agreed to send this text and these pictures to the AI providers listed")
    consent_version: str = Field(max_length=20)
    pages: list[DraftPage] = Field(max_length=1000)
    visuals: list[DraftVisual] = Field(default_factory=list, max_length=200)
    include_visuals: list[str] = Field(default_factory=list, max_length=200, description="visual ids to send as pictures")


class DraftResult(BaseModel):
    draft: DraftOut
    visuals: list[VisualOut]  # with AI readings and final statuses for the visuals that were sent
    limitations: list[str]
