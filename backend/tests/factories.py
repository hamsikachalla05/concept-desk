"""Shared fixtures: an idea, sources, and fake adapters."""

from app.http import UpstreamError
from app.research.adapters.base import RawResult
from app.research.fakes import FakeAdapter
from app.schemas import IdeaIn

IDEA = IdeaIn(
    title="Study Buddy Planner",
    description="An app that builds a personalised study schedule for university students from their exam dates "
                "and sends spaced repetition reminders, with a shared planner for study groups.",
    audience="university students",
    category="software",
)

WEB = [
    RawResult("StudyGrid - study schedule planner for students", "https://studygrid.example/",
              "StudyGrid builds a study schedule for university students from exam dates and sends reminders."),
    RawResult("RecallBox: spaced repetition flashcards", "https://recallbox.example/",
              "RecallBox is a spaced repetition flashcard app with daily study reminders for students."),
    RawResult("Top 10 study planner apps for students", "https://blog.example.com/top-planners",
              "A list of study planner apps with schedule and reminder features for university students."),
]
REPOS = [
    RawResult("acme/study-planner", "https://github.com/acme/study-planner", "Open-source study schedule planner for students",
              {"full_name": "acme/study-planner", "owner": "acme", "name": "study-planner",
               "description": "Open-source study schedule planner for students", "stars": 230, "language": "TypeScript",
               "updated_at": "2026-05-01T00:00:00Z", "topics": ["study", "planner"]}, "verified", "GitHub API"),
]
PAPER = RawResult("Spaced repetition scheduling for university students", "https://doi.org/10.5555/test.1",
                  "We study spaced repetition study schedule reminders for university students preparing for exams.",
                  {"doi": "10.5555/test.1", "year": 2022, "authors": ["A. Author"], "citation_count": 10,
                   "abstract": "We study spaced repetition study schedule reminders for university students preparing for exams."},
                  "verified", "API")


def adapters(web=True, web_available=True, github_error=None, papers=True):
    return [
        FakeAdapter("tavily", "web", WEB if web else [], available=web_available,
                    reason=None if web_available else "TAVILY_API_KEY is not set", label="Web search (Tavily)"),
        FakeAdapter("github", "github", REPOS, error=github_error, label="GitHub repositories"),
        FakeAdapter("openalex", "paper", [PAPER] if papers else [], label="OpenAlex"),
        FakeAdapter("semantic_scholar", "paper", [PAPER] if papers else [], label="Semantic Scholar"),
    ]


def failing(provider="github", status=503):
    return UpstreamError(provider, f"HTTP {status}", status)


def desk_cookie(token: str | None = None) -> dict[str, str]:
    """Request headers for one browser: its session cookie."""
    import secrets
    return {"Cookie": f"cd_session={token or secrets.token_urlsafe(32)}"}
