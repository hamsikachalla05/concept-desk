"""Tries the configured providers in order, with caching, bounded retries and a time budget.

For each provider in turn: use a cached answer if there is one, skip it if its quota is
known to be used up, otherwise call it. Every answer, cached or live, from any provider,
must validate against the same Pydantic model; the evidence validator then checks the
claims exactly as before. If every provider fails, `LLMError` sends the pipeline to its
evidence-only templates. Nothing is ever made up to fill the gap.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .. import cache
from ..config import get_settings
from ..schemas import Generation, LLMCall
from .client import LLMClient, LLMError, parse_json_text
from .prompts import prompt_version
from .providers import Image, LLMProvider, ProviderError, Usage
from . import budgets

log = logging.getLogger("concept_desk.llm")
_clock = time.monotonic  # timing of one attempt; a name of its own so tests can move it

T = TypeVar("T", bound=BaseModel)

REPAIR = "Your previous output was not valid JSON for the schema. Return only valid JSON."


class ProviderHealth:
    """What this process has learned about each provider: used-up quotas and bad keys.

    Kept in memory, so a restart tries every provider again.
    """

    def __init__(self) -> None:
        self._until: dict[str, tuple[float, str]] = {}
        self._disabled: dict[str, str] = {}

    @staticmethod
    def _scope(p: LLMProvider, model: str) -> str:
        return f"{p.name}:{model}" if p.quota_per_model else p.name

    def block(self, p: LLMProvider, model: str, seconds: float, reason: str) -> None:
        self._until[self._scope(p, model)] = (time.time() + seconds, reason)

    def disable(self, p: LLMProvider, reason: str) -> None:
        self._disabled[p.name] = reason

    def blocked(self, p: LLMProvider, model: str) -> str | None:
        if p.name in self._disabled:
            return self._disabled[p.name]
        for key in (self._scope(p, model), f"{p.name}:{model}"):
            until, reason = self._until.get(key, (0.0, ""))
            if until > time.time():
                return reason
        return None

    def pause_endpoint(self, p, model, seconds, reason):
        self._until[f"{p.name}:{model}"] = (time.time() + seconds, reason)

    def reset(self) -> None:
        budgets.window.clear()
        self._until.clear()
        self._disabled.clear()


def _pairs(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for item in (text or "").split(","):
        k, _, v = item.strip().partition("=")
        try:
            out[k.strip()] = float(v)
        except ValueError:
            continue
    return out


def estimate_tokens(*texts: str) -> int:
    """A deliberately generous estimate (JSON and non-English text tokenise densely)."""
    return int(sum(len(t or "") for t in texts) / 3.2) + 50


health = ProviderHealth()
_flight = cache.SingleFlight()


class FallbackLLM(LLMClient):
    """One per report, so the time budget and usage totals belong to that report."""

    name = "router"

    def __init__(self, providers: list[LLMProvider]):
        s = get_settings()
        self.providers = providers
        self.budget = s.llm_run_budget_seconds
        self.request_timeout = s.llm_request_timeout_seconds
        self.task_timeouts = _pairs(s.llm_task_timeouts)
        self.max_output = {k: int(v) for k, v in _pairs(s.llm_max_output_tokens).items()}
        self.expected_output = {k: int(v) for k, v in _pairs(s.llm_expected_output_tokens).items()}
        self.max_output.setdefault("repair", 4096)
        self.task_timeouts.setdefault("repair", 25)
        self.settings = s
        self.max_rate_retries = s.llm_max_rate_limit_retries
        self.max_wait = s.llm_max_retry_wait_seconds
        self.quick_retry = s.llm_quick_retry_seconds
        self.spent = 0.0
        self._reserve = 0.0
        self.calls: list[LLMCall] = []
        self._started: float | None = None
        self.private = False  # True: no saved answers are read or written (PDF drafts)

    @property
    def enabled(self) -> bool:
        return bool(self.providers)

    def remaining(self) -> float:
        now = time.monotonic()
        left = self.budget - self.spent - (now - self._started if self._started is not None else 0.0)
        return (left if self.deadline is None else min(left, self.deadline - now)) - self._reserve

    async def generate(self, system: str, prompt: str, model: type[T], *, task: str = "synthesise", evidence: Any = None,
                       images: list[Image] | None = None) -> T:
        self._started = time.monotonic()
        if task == "interpret":
            # Recovery of missing batches cannot use the entire writing budget.
            self._reserve = min(self.budget / 3, self.task_timeouts.get("synthesise", self.request_timeout))
        try:
            return await self._generate(system, prompt, model, task, evidence, images or None)
        finally:
            self.spent += time.monotonic() - self._started
            self._started = None
            self._reserve = 0.0

    def _routes(self, task):
        seen = set()
        tiers = [task]
        if task == "interpret" and self.settings.llm_strong_interpretation:
            tiers.append("synthesise")
        for tier in tiers:
            for p in self.providers:
                name = p.model_for(tier)
                if not name or (p.name, name) in seen:
                    continue
                if p.name == "openrouter" and not name.endswith(":free"):
                    continue
                seen.add((p.name, name))
                yield p, name

    def _plan(self, p, model, task, system, turns, schema, images=None):
        spec = self.settings.capability(p.name, model)
        size = budgets.estimate(p, model, spec, system, turns, schema, images)
        expected = self.expected_output.get(task, 2000)
        if task == "interpret" and getattr(schema, "batch_reserve", None):
            expected = min(expected, schema.batch_reserve)
        maximum = self.max_output.get(task, 0) or spec.completion or expected
        if spec.completion:
            maximum = min(maximum, spec.completion)
        limit = p.request_limit(model)
        limits = [x for x in (spec.context, limit) if x is not None]
        if spec.tpm:
            limits.append(budgets.window.remaining((p.name, model), spec.tpm))
        room = min(limits) - size if limits else maximum
        cap = min(maximum, room)
        reason = None
        if cap < expected:
            reason = (f"request too large for available budget (estimated input {size}, "
                      f"expected output {expected}, available completion {max(0, cap)})")
        return size, cap, spec.tpm, reason

    def fits_interpretation(self, system, prompt, schema):
        return any(not health.blocked(p, name) and
                   not self._plan(p, name, "interpret", system, [prompt], schema)[3]
                   for p, name in self._routes("interpret"))

    async def _generate(self, system: str, prompt: str, schema: type[T], task: str, evidence: Any, images: list[Image] | None = None) -> T:
        reason: str | None = None  # why the previous provider was passed over
        tried: list[str] = []  # why each provider was passed over, for the reader
        for p, name in self._routes(task):
            key = cache.llm_key(provider=p.name, model=name, prompt_version=prompt_version(), schema=schema, system=system,
                                prompt=prompt, evidence=evidence)
            t0 = time.monotonic()
            if images and not p.supports_images(name):  # never send a picture to a model that cannot read it
                self._record(p, name, task, "skipped", t0, Usage(), "does not accept images")
                reason = f"{p.name}: does not accept images"
                tried.append(reason)
                continue
            if not self.force_refresh and not self.private:
                hit = self._from_cache(key, schema)
                if hit is not None:
                    self._record(p, name, task, "cached", t0, Usage(), reason)
                    return hit
            _, _, _, why = self._plan(p, name, task, system, [prompt], schema, images)
            if why:
                self._record(p, name, task, "skipped", t0, Usage(), why)
                reason = f"{p.name}: {why}"
                tried.append(reason)
                continue
            blocked = health.blocked(p, name)
            if blocked:
                self._record(p, name, task, "skipped", t0, Usage(), blocked)
                reason = f"{p.name}: {blocked}"
                tried.append(reason)
                continue
            if self.remaining() <= 0:
                self._record(p, name, task, "skipped", t0, Usage(), "time budget used up")
                raise LLMError("the time allowed for writing this report ran out")
            usage = Usage()
            try:
                call = (lambda p=p, name=name, key=key: self._call(p, name, system, prompt, schema, task, key, images))
                if self.private:  # a PDF draft: never shared with or saved for another request
                    (value, spent), shared = await asyncio.wait_for(call(), timeout=max(0.05, self.remaining())), False
                else:
                    (value, spent), shared = await asyncio.wait_for(_flight.run(key, call), timeout=max(0.05, self.remaining()))
                # Someone else's identical request was already running: its tokens are counted there.
                self._record(p, name, task, "shared" if shared else "ok", t0, Usage() if shared else spent, reason)
                return schema.model_validate(value)
            except TimeoutError:
                self._record(p, name, task, "failed", t0, usage, "time budget used up")
                raise LLMError("the time allowed for writing this report ran out") from None
            except ProviderError as exc:
                usage.add(exc.usage)
                self._record(p, name, task, "failed", t0, usage, str(exc))
                if task == "repair":
                    raise LLMError("targeted section repair unavailable") from None
                reason = f"{p.name}: {exc}"
                tried.append(reason)
        if not tried:
            raise LLMError("no language model is configured")
        raise LLMError("every configured language model failed (" + "; ".join(dict.fromkeys(tried)) + ")")

    @staticmethod
    def _from_cache(key: str, schema: type[T]) -> T | None:
        value = cache.get_llm_result(key)
        if value is None:
            return None
        try:
            return schema.model_validate(value)
        except ValidationError:
            return None

    async def _call(self, p: LLMProvider, model: str, system: str, prompt: str, schema: type[BaseModel], task: str,
                    key: str, images: list[Image] | None = None) -> tuple[dict, Usage]:
        """One provider, with bounded retries. Returns the validated answer as plain data."""
        usage = Usage()
        turns = [prompt]
        rate_retries = outages = repairs = 0
        while True:
            left = self.remaining()
            if left <= 0:
                raise ProviderError("unavailable", "time budget used up", usage=usage)
            timeout = min(self.task_timeouts.get(task, self.request_timeout), left)
            size, max_out, tpm, reason = self._plan(p, model, task, system, turns, schema, images)
            if reason:
                raise ProviderError("rejected", reason, usage=usage)
            reservation = budgets.window.reserve((p.name, model), tpm, size + max_out) if tpm else None
            if tpm and not reservation:
                raise ProviderError("rejected", "minute budget reserved by another request", usage=usage)
            started = _clock()
            try:
                done = await asyncio.wait_for(
                    p.complete(model, system, turns, schema, timeout, images, max_output=max_out) if images
                    else p.complete(model, system, turns, schema, timeout, max_output=max_out),
                    timeout)
                usage.add(done.usage)
                budgets.window.settle(reservation, done.usage.total_tokens or None)
                try:
                    value = schema.model_validate(parse_json_text(done.text))
                    if getattr(value, "skipped", False):
                        raise ValueError("the question was skipped")
                except ValueError:  # includes pydantic's ValidationError and bad JSON
                    raise ProviderError("invalid", "answer did not match the expected structure") from None
            except TimeoutError:
                err = ProviderError("unavailable", "request timed out", timed_out=True)
            except ProviderError as exc:
                if exc.status is not None:
                    budgets.window.settle(reservation, exc.usage.total_tokens if exc.usage else 0)
                usage.add(exc.usage)
                err = exc
            else:
                data = value.model_dump(mode="json")
                if not self.private:
                    cache.put_llm_result(key, data, provider=p.name, model=model, task=task, tag=self.cache_tag)
                return data, usage

            delay = self._retry_delay(p, model, err, rate_retries, outages, repairs, elapsed=_clock() - started)
            if task == "repair":
                delay = None
            log.warning("llm attempt failed provider=%s model=%s task=%s kind=%s status=%s reason=%s retry_in=%s", p.name, model, task,
                        err.kind, err.status, err, "no" if delay is None else f"{delay:.1f}s")
            if delay is None:
                raise ProviderError(err.kind, str(err), status=err.status, usage=usage)
            if err.kind == "rate_limit":
                rate_retries += 1
            elif err.kind == "unavailable":
                outages += 1
            else:
                repairs += 1
                turns = [prompt, REPAIR]
            await asyncio.sleep(delay)

    def _retry_delay(self, p: LLMProvider, model: str, err: ProviderError, rate_retries: int, outages: int, repairs: int,
                     elapsed: float = 0.0) -> float | None:
        """Seconds to wait before trying this provider again, or None to move on. elapsed: how long the failed attempt took."""
        if err.kind == "quota":
            health.block(p, model, err.retry_after or 3600.0, str(err))
        elif err.kind == "auth":
            health.disable(p, str(err))
        elif err.kind == "rate_limit":
            delay = err.retry_after if err.retry_after is not None else 2**rate_retries + random.uniform(0, 0.5)
            if rate_retries < self.max_rate_retries and delay <= self.max_wait and delay < self.remaining():
                return delay
            health.pause_endpoint(p, model, max(delay, 30.0), str(err))
        elif err.kind == "unavailable" and outages < 1 and not err.timed_out:
            # a quick 5xx is often momentary; a slow one, or one with too little time left for another try, is not worth waiting for
            if elapsed <= self.quick_retry and 1.0 + elapsed * 2 < self.remaining():
                return 1.0
        elif err.kind == "invalid" and repairs < 1:
            return 0.0
        if err.kind == "unavailable":
            health.pause_endpoint(p, model, 30.0, str(err))
        return None

    def _record(self, p: LLMProvider, model: str, task: str, outcome: str, t0: float, usage: Usage, reason: str | None) -> None:
        ms = int((time.monotonic() - t0) * 1000)
        self.calls.append(LLMCall(task=task, provider=p.name, model=model, outcome=outcome, reason=reason, latency_ms=ms,  # type: ignore[arg-type]
                                  input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, total_tokens=usage.total_tokens))
        log.info("llm call provider=%s model=%s task=%s prompt_version=%s cache=%s outcome=%s tokens_in=%d tokens_out=%d tokens_total=%d "
                 "latency_ms=%d reason=%s", p.name, model, task, prompt_version(), "hit" if outcome == "cached" else "miss", outcome,
                 usage.input_tokens, usage.output_tokens, usage.total_tokens, ms, reason or "-")

    def generation(self) -> Generation:
        return Generation(
            prompt_version=prompt_version(),
            calls=self.calls,
            input_tokens=sum(c.input_tokens for c in self.calls),
            output_tokens=sum(c.output_tokens for c in self.calls),
            total_tokens=sum(c.total_tokens for c in self.calls),
            cache_hits=sum(c.outcome == "cached" for c in self.calls),
        )
