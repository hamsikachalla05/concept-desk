import os
import tempfile

import pytest

# Isolated settings for every test run: no real keys, temp database, no link checks.
_tmp = tempfile.mkdtemp(prefix="cd-test-")
os.environ.update({
    "APP_ENV": "test",
    "BETA_PASSWORD": "",
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "GEMINI_API_KEY": "",
    "TAVILY_API_KEY": "",
    "SEMANTIC_SCHOLAR_ENABLED": "false",
    "GROQ_API_KEY": "",
    "OPENROUTER_API_KEY": "",
    "LLM_PROVIDER": "gemini",
    "CACHE_ENABLED": "false",
    "VERIFY_URLS": "false",
    "HTTP_MAX_RETRIES": "1",
    "RATE_LIMIT_ANALYSES_PER_HOUR": "100",
    # The v1 tests pin the v1 engine; the v2 tests switch it on themselves (tests/test_evaluation_v2.py).
    "EVALUATION_ENGINE": "v1",
})
for k in ("CONCEPT_DESK_GITHUB_TOKEN", "SEMANTIC_SCHOLAR_API_KEY", "OPENALEX_API_KEY"):
    os.environ.pop(k, None)


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch):
    from app.config import get_settings
    from app.llm.router import health
    from app.report.exports import exports
    get_settings.cache_clear()
    health.reset()
    exports.clear()
    yield
    get_settings.cache_clear()
