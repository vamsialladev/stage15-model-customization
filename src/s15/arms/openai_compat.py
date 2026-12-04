"""Arms B, C and D: an OpenAI-compatible chat endpoint (vLLM on the GPU pod, llama.cpp's server on CPU).

Uses the standard library only. Self-hosted calls cost $0 per token; their cost is the hardware's time, counted
per session in the ledger and per request in the cost model. Greedy decoding (temperature 0).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from s15.arms import Completion

Opener = Callable[[urllib.request.Request, float], Any]


def _default_open(req: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - the URL is a configured local or pod endpoint


class OpenAICompatArm:
    def __init__(
        self,
        name: str,
        model: str,
        provider: str,
        base_url: str,
        api_key: str = "",
        timeout: float = 60.0,
        opener: Opener = _default_open,
        extra: dict[str, Any] | None = None,
    ) -> None:
        if not base_url.startswith(("http://127.0.0.1", "http://localhost", "https://")):
            raise ValueError("base_url must be local or https")
        self.name = name
        self.model = model
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.opener = opener
        self.extra = extra or {}

    def worst_case_usd(self, messages: list[dict[str, str]], max_tokens: int) -> float:
        return 0.0

    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> Completion:
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens, "temperature": 0, **self.extra}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        url = f"{self.base_url}/v1/chat/completions"  # scheme checked in __init__: local http or https only
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")  # noqa: S310
        start = time.perf_counter()
        try:
            with self.opener(req, self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return Completion("", 0, 0, time.perf_counter() - start, "error", f"http_{exc.code}")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return Completion("", 0, 0, time.perf_counter() - start, "error", type(exc).__name__)
        latency = time.perf_counter() - start
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        return Completion(
            str(choice["message"].get("content") or ""),
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
            latency,
            str(choice.get("finish_reason") or ""),
        )

    def cost(self, c: Completion) -> float:
        return 0.0
