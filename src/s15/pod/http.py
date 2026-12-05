"""The laptop's HTTP client to the pod, through RunPod's HTTPS proxy (owner decision, 2026-12-05).

`httpx`, as Stage 11 used to reach the same proxy, with an honest User-Agent that names this project. Probe-2 sent
Python's default `urllib` client and every request got HTTP 403 from Cloudflare. Nothing here imitates a browser or
works around the proxy in any other way: if this client is refused too, the reachability gate tears the pod down and
the owner decides.

The pod's file token goes only in the Authorization header. A transport error returns None and its text (which can
name the URL, never the header) is not printed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from s15 import __version__

USER_AGENT = f"stage15-model-customization/{__version__}"


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes
    server: str = ""  # the answering server's own name (e.g. "cloudflare"), for the reachability record


def request(
    method: str, url: str, token: str, body: bytes | None = None, timeout: float = 30.0, transport: Any = None
) -> Reply | None:
    """One request to the pod. None when nothing answered (connection error or timeout)."""
    import httpx

    headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
    try:
        with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False, transport=transport) as client:
            r = client.request(method, url, headers=headers, content=body)
    except httpx.HTTPError:
        return None
    return Reply(r.status_code, r.content, r.headers.get("server", ""))
