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


def vllm_starts(plan: list[st.Step]) -> int:
    """Each B eval, C eval and throughput step starts its own vLLM server (scripts/pod_job.py)."""
    return sum(1 for s in plan if (s.name == "eval" and s.arm != "D") or s.name == "throughput")


def estimate(slice_: dict[str, Any], boot_setup_s: float, data_s: float, a: Assumptions | None = None,
             price_per_h: float = 0.69) -> dict[str, Any]:  # fmt: skip
    """train per seed = build + load + encode + first step + (epochs x steps per epoch - 1) x mean step
                        + epochs x dev pass x (full train-dev rows / slice dev rows) + adapter save
    M4 = boot and setup + data + 3 x train per seed + vLLM starts x start + B/C eval requests x time per request
         + throughput steps + merge and quantize + D eval + D latency;  planned hours = M4 x (1 + 30%)."""
    a = a or Assumptions()
    plan = st.plan("m4")
    steps_per_seed = slice_["epochs"] * slice_["steps_per_epoch"]
    dev_scale = slice_["full_dev_rows"] / slice_["dev_rows"]
    train_seed = (
        slice_["build_s"] + slice_["model_load_s"] + slice_["encode_s"] + slice_["first_step_s"]
        + (steps_per_seed - 1) * slice_["mean_step_s"]
        + slice_["epochs"] * slice_["dev_eval_s"] * dev_scale + a.adapter_save_s
    )  # fmt: skip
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
