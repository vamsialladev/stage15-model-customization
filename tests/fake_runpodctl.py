"""A stand-in for `runpodctl` (tests only): keeps pods in a JSON state file named by FAKE_RUNPOD_STATE.

State keys: gpus, pods, volumes, next_id, create_cloud (None = field not reported, as Stage 11 saw), create_price,
fail_create ("before" = no pod made, "after" = pod made then an error, "hang" = pod made, never returns),
calls (every argv, and whether a key came in).
A created pod's JSON carries its `env`, as a real one can: the tooling must never store or print it.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    path = Path(os.environ["FAKE_RUNPOD_STATE"])
    state = json.loads(path.read_text(encoding="utf-8"))
    state.setdefault("calls", []).append({"argv": argv, "key_present": bool(os.environ.get("RUNPOD_API_KEY"))})
    out: object = None
    code = 0
    if argv[:2] == ["gpu", "list"]:
        out = state["gpus"]
    elif argv[:2] == ["pod", "list"]:
        out = state["pods"]
    elif argv[:2] == ["network-volume", "list"]:
        out = state.get("volumes", [])
    elif argv[:2] == ["pod", "get"]:
        pod = next((p for p in state["pods"] if p["id"] == argv[2]), None)
        if pod:
            out = dict(pod, uptimeSeconds=state.get("uptime", 60))
        else:  # what the real one said in probe-3b once the pod had deleted itself
            code = 1
            sys.stderr.write(f"Error: pod {argv[2]} not found\n")
    elif argv[:2] == ["pod", "delete"]:
        state["pods"] = [p for p in state["pods"] if p["id"] != argv[2]]
        out = {"deleted": argv[2]}
    elif argv[:2] == ["pod", "create"]:
        if state.get("fail_create") == "before":
            code = 1
            sys.stderr.write(f"create failed for key {os.environ.get('RUNPOD_API_KEY')}\n")
        else:
            name = argv[argv.index("--name") + 1]
            env = json.loads(argv[argv.index("--env") + 1])
            pod = {"id": f"pod{state.get('next_id', 1)}", "name": name, "desiredStatus": "RUNNING",
                   "costPerHr": state.get("create_price", 0.39), "gpuCount": 1, "env": env,
                   "imageName": argv[argv.index("--image") + 1]}  # fmt: skip
            if state.get("create_cloud") is not None:
                pod["cloudType"] = state["create_cloud"]
            state["next_id"] = state.get("next_id", 1) + 1
            state["pods"].append(pod)
            if state.get("fail_create") == "after":
                code = 1
                sys.stderr.write("wait timed out\n")
            elif state.get("fail_create") == "hang":  # 2026-12-05: create made the pod, then never returned
                path.write_text(json.dumps(state), encoding="utf-8")
                import time

                time.sleep(30)
            else:
                out = pod
    else:
        code = 2
        sys.stderr.write(f"unknown command {argv}\n")
    path.write_text(json.dumps(state), encoding="utf-8")
    if out is not None:
        print(json.dumps(out))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
