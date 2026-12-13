"""Local admission estimates. A context window is not a rolling token allowance."""
from dataclasses import dataclass
import math
import threading
import time

from pydantic import BaseModel, Field


class Capability(BaseModel, extra="forbid"):
    context: int | None = Field(None, gt=0)
    completion: int | None = Field(None, gt=0)
    tpm: int | None = Field(None, gt=0)
    chars_per_token: float = Field(3.2, gt=0)
    image_tokens: int = Field(1200, gt=0)


@dataclass
class Reservation:
    at: float
    tokens: int


class Window:
    """One worker's rolling spend, including pending concurrent reservations."""
    def __init__(self):
        self._lock = threading.Lock()
        self._rows = {}

    def clear(self):
        with self._lock:
            self._rows.clear()

    def _active(self, key):
        now = time.monotonic()
        self._rows[key] = rows = [r for r in self._rows.get(key, ()) if now - r.at < 60]
        return rows

    def remaining(self, key, limit):
        with self._lock:
            return limit - sum(r.tokens for r in self._active(key))

    def reserve(self, key, limit, amount):
        with self._lock:
            rows = self._active(key)
            if sum(r.tokens for r in rows) + amount > limit:
                return None
            row = Reservation(time.monotonic(), amount)
            rows.append(row)
            return row

    def settle(self, row, actual):
        if row and actual is not None:
            with self._lock:
                row.tokens = actual


window = Window()


def estimate(provider, model, capability, system, turns, schema, images=None):
    # Count the schema as it is actually supplied (native vs embedded JSON),
    # without serialising credentials or base64 images into diagnostics.
    shape = provider.schema_text(model, schema)
    text = system + "".join(turns) + shape
    size = max(len(text), len(text.encode("utf-8")) / 1.5)
    return math.ceil(size / capability.chars_per_token) + 50 + len(images or []) * capability.image_tokens


def defaults():
    flash = Capability(context=1048576, completion=65536, chars_per_token=3.6)
    oss = Capability(context=131072, completion=65536, tpm=8000)
    return {
        "gemini:gemini-3.5-flash-lite": flash,
        "gemini:gemini-3.5-flash": flash,
        "groq:openai/gpt-oss-20b": oss,
        "groq:openai/gpt-oss-120b": oss,
        "openrouter:google/gemma-4-26b-a4b-it:free": Capability(context=262144, completion=32768),
        "openrouter:meta/muse-ember-1.1:free": Capability(context=1048576, completion=524288),
    }
