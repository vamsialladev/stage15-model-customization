"""Arm A: Claude Haiku 5.5 through the Anthropic SDK (preregistration §3).

`max_retries=0` and a 30 s timeout (Stage 12's choice: a silent SDK retry could bill twice against one reservation);
rate-limit and overload answers are waited out here, at most five times, and counted. Thinking off, effort low,
the same request fields as Stage 12's live adapter; no sampling parameters (amendment 001).
The worst case reserved before each call counts one token per UTF-8 byte of input plus the answer limit, so the cap
check errs towards refusing.
"""

from __future__ import annotations

import time
from typing import Any

from s15.arms import Completion
from s15.costs import ApiPrice, api_cost

MODEL = "claude-haiku-5-5"
PRICE = ApiPrice(input_per_mtok=0.10, output_per_mtok=0.50)  # Stage 12 config, owner-checked 2026-11-29
RETRYABLE = {429, 529}


class AnthropicArm:
    name = "A"
    model = MODEL
    provider = "anthropic"

    def __init__(self, client: Any, price: ApiPrice = PRICE, max_waits: int = 5, sleep: Any = time.sleep) -> None:
        self.client = client
        self.price = price
        self.max_waits = max_waits
        self.sleep = sleep
        self.waits = 0

    def worst_case_usd(self, messages: list[dict[str, str]], max_tokens: int) -> float:
        in_bytes = sum(len(m["content"].encode("utf-8")) for m in messages) + 50 * len(messages)
        return api_cost(in_bytes, max_tokens, self.price)

    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> Completion:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        chat = [m for m in messages if m["role"] != "system"]
        attempt = 0
        while True:
            start = time.perf_counter()
            try:
                resp = self.client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    # No temperature: Claude Haiku 5.5 rejects sampling parameters (Project 3's judge finding).
                    system=system,
                    messages=chat,
                    thinking={"type": "disabled"},
                    output_config={"effort": "low"},
                )
            except Exception as exc:  # noqa: BLE001 - classified and returned, never swallowed silently
                status = getattr(exc, "status_code", None)
                if status in RETRYABLE and attempt < self.max_waits:
                    attempt += 1
                    self.waits += 1
                    self.sleep(min(30.0, 2.0**attempt))
                    continue
                kind = f"http_{status}" if status else type(exc).__name__
                return Completion("", 0, 0, time.perf_counter() - start, "error", kind)
            latency = time.perf_counter() - start
            text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
            usage = resp.usage
            return Completion(
                text, int(usage.input_tokens), int(usage.output_tokens), latency, str(resp.stop_reason or "")
            )

    def cost(self, c: Completion) -> float:
        return api_cost(c.input_tokens, c.output_tokens, self.price)
