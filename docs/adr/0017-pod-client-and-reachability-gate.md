# ADR 0017: The pod client is httpx with an honest name, and a pod must answer within 5 minutes of boot

- **Status:** Accepted (2026-12-05, owner decision after probe-2)
- **Context:** in probe-2 the pod ran for 46 minutes, but every request through RunPod's HTTPS proxy got HTTP 403
  from Cloudflare, on `/status` and on an unknown path alike. Nothing reached the pod. The laptop used Python's
  default `urllib` client. Stage 11 reached the same proxy with `httpx`. With no limit on waiting, probe-2 billed 45
  minutes for nothing.
- **Decision:**
  - The laptop's only HTTP client to the pod is `httpx` (`src/s15/pod/http.py`), as in Stage 11. It sends an honest
    User-Agent that names this project (`stage15-model-customization/<version>`). Nothing imitates a browser or works
    around Cloudflare in any other way: if this client is refused too, the owner decides what to do next.
  - **Reachability gate** in `pod.py wait`: boot is when the container's uptime first shows. If `/status` has not
    answered 200 through the proxy within **5 minutes of boot**, the session is torn down at once (normal `down`, with
    proof). The record keeps the reason and the last answer (status and server name, never the body); exit code 10.
    A container that has not started 15 minutes after the create is torn down the same way (exit code 11).
  - A failed attempt now costs about 5–6 minutes of an L4 (about $0.06) instead of up to an hour.
- **Trade-off:** a slow first start (image pull, imports) could trip the gate. In probe-2 the container started
  within 20 seconds of the create, and the server starts before the job's setup.
- **Proofs:** the client is tested against `httpx.MockTransport`: it sends the project's User-Agent, the token only
  in its header, and returns None when the connection fails. A mocked proxy that answers 403 drives the gate to tear
  down at 5 minutes after boot. Three planted bugs: a browser-like client name, no gate, and a gate that does not
  tear down.
