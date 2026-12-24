"""Evaluation-only pacing around real Groq requests."""

import re
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from time import monotonic
from unittest.mock import patch

from anyio import sleep
from groq import AsyncGroq
from httpx import AsyncClient, Response

from app import genie, genie_provider
from app.genie_provider import ChatError

SECONDS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}
RESET = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h|d)")


def reset_seconds(value: str) -> float:
    parts = RESET.findall(value)
    if not value or "".join(number + unit for number, unit in parts) != value:
        return 0
    return sum(float(number) * SECONDS[unit] for number, unit in parts)


class GroqPacer:
    interval_s = 6
    token_reserve = 3500
    max_wait_s = 60

    def __init__(self, previous: dict | None = None):
        previous = previous or {}
        self.wait_s = previous.get("wait_s", 0)
        self.waits = previous.get("waits", 0)
        self.header_responses = previous.get("header_responses", 0)
        self.statuses = Counter(previous.get("provider_http_statuses", {}))
        self.cooldown_reason = previous.get("cooldown_reason")
        resume = previous.get("resume_after_utc")
        self.resume_after = datetime.fromisoformat(resume) if resume else None
        self.next_round = (
            monotonic() + max(0.0, (self.resume_after - datetime.now(timezone.utc)).total_seconds())
            if self.resume_after else 0.0
        )

    async def observe(self, response: Response):
        self.record(response.status_code, response.headers, monotonic())

    def record(self, status: int, headers, now: float) -> None:
        self.statuses[str(status)] += 1
        remaining_tokens = headers.get("x-ratelimit-remaining-tokens", "")
        limit_tokens = headers.get("x-ratelimit-limit-tokens", "")
        remaining_requests = headers.get("x-ratelimit-remaining-requests", "")
        token_reset = reset_seconds(headers.get("x-ratelimit-reset-tokens", ""))
        delay = self.interval_s
        self.cooldown_reason = None
        if remaining_tokens.isdecimal() or remaining_requests.isdecimal():
            self.header_responses += 1
        if remaining_tokens.isdecimal():
            deficit = min(self.token_reserve, int(limit_tokens) if limit_tokens.isdecimal() else self.token_reserve)
            deficit -= int(remaining_tokens)
            if deficit > 0 and token_reset:
                refill = deficit * 60 / int(limit_tokens) if limit_tokens.isdecimal() and int(limit_tokens) else token_reset
                delay = max(delay, min(token_reset, refill))
        if remaining_requests == "0":
            requests_reset = reset_seconds(headers.get("x-ratelimit-reset-requests", ""))
            if requests_reset > delay:
                delay = requests_reset
                self.cooldown_reason = "daily_request_quota"
        retry_after = headers.get("retry-after", "")
        if status == 429 and re.fullmatch(r"\d+(?:\.\d+)?", retry_after):
            if float(retry_after) > delay:
                delay = float(retry_after)
                self.cooldown_reason = "provider_retry_after"
        self.next_round = now + delay
        self.resume_after = (datetime.now(timezone.utc) + timedelta(seconds=delay)
                             if delay > self.max_wait_s else None)

    def deferred(self) -> bool:
        return self.next_round - monotonic() > self.max_wait_s

    def client(self, **kwargs):
        # Only observe response metadata. The regular provider client still makes all requests.
        http = AsyncClient(timeout=kwargs["timeout"], event_hooks={"response": [self.observe]})
        return AsyncGroq(http_client=http, **kwargs)

    @contextmanager
    def active(self):
        complete = genie_provider.complete

        async def paced_complete(client, messages, tools):
            delay = self.next_round - monotonic()
            if delay > self.max_wait_s:
                raise ChatError("evaluation_rate_pause", "Groq requested a longer cooldown. Resume the saved evaluation later.")
            if delay > 0:
                self.waits += 1
                start = monotonic()
                try:
                    await sleep(delay)
                finally:
                    self.wait_s += monotonic() - start
            return await complete(client, messages, tools)

        # Scope scheduling and header observation to the evaluator's isolated backend.
        with patch.object(genie, "AsyncGroq", self.client), patch.object(genie_provider, "complete", paced_complete):
            yield

    def report(self) -> dict:
        resume = self.resume_after if self.deferred() else None
        return {
            "minimum_round_interval_s": self.interval_s,
            "token_reserve": self.token_reserve,
            "wait_s": round(self.wait_s, 3), "waits": self.waits,
            "header_responses": self.header_responses, "provider_http_statuses": dict(self.statuses),
            "resume_after_utc": resume.isoformat() if resume else None,
            "cooldown_reason": self.cooldown_reason if resume else None,
        }
