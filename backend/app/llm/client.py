"""The language model interface the pipeline uses. Providers are in providers.py, fallback in router.py.

The LLM is only ever asked to (1) restructure the user's own idea, (2) interpret sources
we already retrieved, and (3) write a synthesis that cites those sources by id. Its
output is parsed into Pydantic models and then checked by the evidence validator.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any, TypeVar

from pydantic import BaseModel

if TYPE_CHECKING:
    from ..schemas import Generation

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


def inline_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema with $refs inlined and unsupported keys removed."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def walk(node: Any, is_properties: bool = False) -> Any:
        if isinstance(node, dict):
            if "$ref" in node and not is_properties:
                return walk(defs[node["$ref"].split("/")[-1]])
            if is_properties:  # keys here are field names, which may be "title" or "default"
                return {k: walk(v) for k, v in node.items()}
            return {k: walk(v, is_properties=(k == "properties")) for k, v in node.items() if k not in ("title", "default")}
        if isinstance(node, list):
            return [walk(n) for n in node]
        return node

    return walk(schema)


def parse_json_text(text: str) -> Any:
    text = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


class LLMClient:
    """No language model. Also the base class for the router and for test doubles."""

    name = "none"
    force_refresh = False  # True: ignore saved answers
    cache_tag: str | None = None  # ties saved answers to an idea so they can be deleted with it
    deadline: float | None = None  # time.monotonic() after which no model may be called

    @property
    def enabled(self) -> bool:
        return False

    async def generate(self, system: str, prompt: str, model: type[T], *, task: str = "synthesise", evidence: Any = None) -> T:
        raise LLMError("No LLM provider is configured")

    def generation(self) -> Generation | None:
        """Which models were used for this report, for the report's technical metadata."""
        return None


def get_llm() -> LLMClient:
    from .providers import configured_providers
    from .router import FallbackLLM

    providers = configured_providers()
    return FallbackLLM(providers) if providers else LLMClient()
