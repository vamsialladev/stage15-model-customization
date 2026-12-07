"""M4's time and cost, extrapolated from the probe slice (owner decision G, item 3). A plan, never a result.

Measured in the probe: boot and setup, the data step, model load, example build and encoding, the steady time per
optimizer step, and one dev-loss pass. Not measured (stated assumptions, changed by flag): vLLM start-up and time per
request, arm D's build, its evaluation and its CPU latency run. The formula is in `estimate`; the margin is 30%.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from s15.pod import steps as st

MARGIN = 0.30
EVAL_REQUESTS = 300 + 30 + 60 + 48  # one pass over the dev sets: dev_main, dev_injection, pii, safety


@dataclass(frozen=True)
class Assumptions:
    """Unmeasured times, in seconds. Defaults lean slow; each is labelled an assumption wherever it is shown."""

    vllm_start_s: float = 240.0  # load 8 GB of weights, CUDA graphs; per server start
    vllm_request_s: float = 0.6  # one request at a time, short JSON answer, L4
    throughput_step_s: float = 120.0  # 120 requests with several in flight
    adapter_save_s: float = 30.0
    merge_quantize_s: float = 1200.0  # llama.cpp downloads (~700 MB), merge, convert to bf16 GGUF, quantize
    d_request_s: float = 1.0  # arm D quality on the CUDA llama.cpp build
    d_server_start_s: float = 60.0
    d_latency_request_s: float = 5.0  # arm D latency: 4 pinned CPU cores, 100 cases
    upload_s: float = 360.0  # session 3: three 130 MB adapters pushed through the proxy


def vllm_starts(plan: list[st.Step]) -> int:
    """Each B eval, C eval and throughput step starts its own vLLM server (scripts/pod_job.py)."""
    return sum(1 for s in plan if (s.name == "eval" and s.arm != "D") or s.name == "throughput")


SESSION_LIMIT_H = 4.0  # decision 7: sessions of at most 4 h, margin included (owner decision H)


def train_seed_s(slice_: dict[str, Any], a: Assumptions) -> float:
    """Training one seed, from the slice (the formula in `estimate`'s docstring)."""
    steps_per_seed = slice_["epochs"] * slice_["steps_per_epoch"]
    return (
        slice_["build_s"] + slice_["model_load_s"] + slice_["encode_s"] + slice_["first_step_s"]
        + (steps_per_seed - 1) * slice_["mean_step_s"]
        + slice_["epochs"] * slice_["dev_eval_s"] * slice_["full_dev_rows"] / slice_["dev_rows"] + a.adapter_save_s
    )  # fmt: skip


def step_s(step: st.Step, train_s: float, a: Assumptions) -> float:
    """One plan step after the data step, in seconds; the same parts `estimate` adds up."""
    if step.name == "train":
        return train_s
    if step.name == "eval" and step.arm != "D":
        return a.vllm_start_s + step.repeats * EVAL_REQUESTS * a.vllm_request_s
    if step.name == "throughput":
        return a.vllm_start_s + a.throughput_step_s
    if step.name == "merge_quantize":
        return a.merge_quantize_s
    if step.name == "eval":
        return a.d_server_start_s + EVAL_REQUESTS * a.d_request_s
    if step.name == "latency":
        return a.d_server_start_s + st.D_LATENCY_CASES * a.d_latency_request_s
    if step.name == "inputs":
        return a.upload_s
    raise ValueError(f"no time for step {step}")


def sessions(slice_: dict[str, Any], boot_setup_s: float, data_s: float, a: Assumptions | None = None,
             price_per_h: float = 0.69, measured_train_s: float | None = None) -> dict[str, Any]:  # fmt: skip
    """M4 by session (owner decision H): each session = boot and setup + data + its steps; planned = x (1 + 30%).
    `fits` says whether a session's planned hours stay within the 4 h session limit. `measured_train_s`: one seed's
    whole training step as measured in a session (from session 1 on), in place of the slice's extrapolation."""
    a = a or Assumptions()
    train_s = measured_train_s if measured_train_s is not None else train_seed_s(slice_, a)
    out: dict[str, Any] = {}
    for task in st.M4_SESSIONS:
        seconds = boot_setup_s + data_s + sum(step_s(s, train_s, a) for s in st.plan(task) if s.name != "data")
        planned = seconds / 3600 * (1 + MARGIN)
        out[task] = {
            "hours": round(seconds / 3600, 2),
            "planned_hours": round(planned, 2),
            "planned_cost_usd": round(planned * price_per_h, 2),
            "fits": planned <= SESSION_LIMIT_H,
        }
    total = sum(v["hours"] for v in out.values())
    return {"sessions": out, "hours": round(total, 2), "planned_hours": round(total * (1 + MARGIN), 2),
            "planned_cost_usd": round(sum(v["planned_cost_usd"] for v in out.values()), 2), "margin": MARGIN,
            "price_per_h": price_per_h, "assumptions": asdict(a)}  # fmt: skip


def estimate(slice_: dict[str, Any], boot_setup_s: float, data_s: float, a: Assumptions | None = None,
             price_per_h: float = 0.69) -> dict[str, Any]:  # fmt: skip
    """train per seed = build + load + encode + first step + (epochs x steps per epoch - 1) x mean step
                        + epochs x dev pass x (full train-dev rows / slice dev rows) + adapter save
    M4 = boot and setup + data + 3 x train per seed + vLLM starts x start + B/C eval requests x time per request
         + throughput steps + merge and quantize + D eval + D latency;  planned hours = M4 x (1 + 30%)."""
    a = a or Assumptions()
    plan = st.plan("m4")
    steps_per_seed = slice_["epochs"] * slice_["steps_per_epoch"]
    train_seed = train_seed_s(slice_, a)
    eval_runs = sum(s.repeats for s in plan if s.name == "eval" and s.arm != "D")
    parts = {
        "boot_and_setup (measured)": boot_setup_s,
        "data (measured)": data_s,
        "train, 3 seeds (from the slice)": len(st.SEEDS) * train_seed,
        "vLLM starts (assumed)": vllm_starts(plan) * a.vllm_start_s,
        "B and C eval requests (assumed)": eval_runs * EVAL_REQUESTS * a.vllm_request_s,
        "throughput (assumed)": sum(1 for s in plan if s.name == "throughput") * a.throughput_step_s,
        "merge and quantize (assumed)": a.merge_quantize_s,
        "D eval (assumed)": a.d_server_start_s + EVAL_REQUESTS * a.d_request_s,
        "D latency (assumed)": a.d_server_start_s + st.D_LATENCY_CASES * a.d_latency_request_s,
    }
    total_s = sum(parts.values())
    hours = total_s / 3600
    planned = hours * (1 + MARGIN)
    return {
        "parts_h": {k: round(v / 3600, 3) for k, v in parts.items()},
        "train_per_seed_h": round(train_seed / 3600, 3),
        "steps_per_seed": steps_per_seed,
        "eval_runs": eval_runs,
        "eval_requests": eval_runs * EVAL_REQUESTS,
        "hours": round(hours, 2),
        "measured_share": round(sum(v for k, v in parts.items() if "assumed" not in k) / total_s, 3),
        "margin": MARGIN,
        "planned_hours": round(planned, 2),
        "price_per_h": price_per_h,
        "planned_cost_usd": round(planned * price_per_h, 2),
        "assumptions": asdict(a),
    }
