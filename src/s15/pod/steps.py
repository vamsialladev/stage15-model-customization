"""What each GPU task does, as pure, testable pieces (ADR 0009, preregistration §4-§6).

`scripts/pod_job.py` runs these on the pod. Held-out sets appear only in the `m5` task, and only as answers sent back:
scoring happens on the laptop, once (`scripts/score_heldout.py`, `s15.seal.claim_single_scoring`).
"""

from __future__ import annotations

import hashlib
import math
import re
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

MODEL_ID = "Qwen/Qwen3-4B-Instruct-2507"
REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"
SEEDS = (13, 42, 1234)
VLLM_PORT = 8001  # local to the pod; the outside sees only the file server on 8000
LLAMA_PORT = 8002
MAX_MODEL_LEN = 4096

# Pinned in amendment 002 (before M4). Until then the tasks that need them refuse and the probe records a skip.
LLAMA_CPP: dict[str, str | None] = {"tag": None, "source_sha256": None, "bin_zip": None, "bin_sha256": None}

DEV_SETS = ("dev_main", "dev_injection", "pii", "safety")
HELDOUT_SETS = ("heldout_main", "heldout_injection")
B_ARMS = ("B0", "B5")
ARG_TOKEN = re.compile(r"[A-Za-z0-9_.=-]{1,64}")
INPUT_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,80}")


@dataclass(frozen=True)
class Step:
    name: str
    arm: str = ""
    case_sets: tuple[str, ...] = ()
    repeats: int = 1


def plan(task: str, b_star: str = "") -> list[Step]:
    """The registered order. M4 runs B before any training (baseline first); M5 is the only task with held-out."""
    if task == "probe":
        return [
            Step("data"),
            Step("serve_base_smoke", "B0", ("dev_main",)),
            Step("train_tiny"),
            Step("serve_lora_smoke", "C", ("dev_main",)),
            Step("merge_quantize_smoke"),
        ]
    if task == "m4":
        return [
            Step("data"),
            Step("eval", "B0", DEV_SETS, repeats=2),  # second run measures determinism (reported)
            Step("eval", "B5", DEV_SETS, repeats=2),
            Step("throughput", "B0", ("dev_main",)),
            *[Step("train", f"C{seed}") for seed in SEEDS],
            *[Step("eval", f"C{seed}", DEV_SETS) for seed in SEEDS],
            Step("throughput", f"C{SEEDS[0]}", ("dev_main",)),
            Step("merge_quantize"),
            Step("eval", "D", DEV_SETS),
        ]
    if task == "m5":
        if b_star not in B_ARMS:
            raise ValueError("m5 needs --b-star B0 or B5 (chosen on dev before held-out)")
        return [
            Step("data"),
            Step("inputs"),
            Step("eval", b_star, HELDOUT_SETS),
            *[Step("eval", f"C{seed}", HELDOUT_SETS) for seed in SEEDS],
            Step("merge_quantize"),
            Step("eval", "D", HELDOUT_SETS),
        ]
    raise ValueError(f"unknown task {task!r}")


def check_args(args: Sequence[str]) -> list[str]:
    """Extra job arguments travel in the pod's environment: plain tokens only."""
    for a in args:
        if not ARG_TOKEN.fullmatch(a):
            raise ValueError(f"job argument {a!r} is not a plain token")
    return list(args)


def median_seed(joint_exact: Mapping[int, float]) -> int:
    """Arm D's seed: the median of C's seeds on dev joint exact match; ties go to the lower seed (registration)."""
    if len(joint_exact) != len(SEEDS) or set(joint_exact) != set(SEEDS):
        raise ValueError(f"need a dev score for each seed {SEEDS}")
    ordered = sorted(joint_exact.items(), key=lambda kv: (kv[1], kv[0]))
    middle = ordered[len(ordered) // 2][1]
    return min(seed for seed, score in joint_exact.items() if score == middle)


def same_bytes(built: bytes, committed: bytes, what: str) -> None:
    if hashlib.sha256(built).digest() != hashlib.sha256(committed).digest():
        raise ValueError(
            f"the rebuilt {what} differs from the committed one: the pod's data is not the registered data"
        )


def check_inputs(folder: Path, expected: Mapping[str, str]) -> None:
    """M5's uploaded adapters must be byte for byte the ones M4 recorded."""
    if not expected:
        raise ValueError("no expected inputs")
    for name, digest in expected.items():
        if not INPUT_NAME.fullmatch(name):
            raise ValueError(f"bad input name {name!r}")
        path = folder / name
        if not path.exists():
            raise ValueError(f"input {name} was not uploaded")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"input {name} does not match M4's SHA-256")


def vllm_command(adapters: Mapping[str, str] | None = None) -> list[str]:
    cmd = [
        "vllm", "serve", MODEL_ID,
        "--revision", REVISION,
        "--served-model-name", "base",
        "--host", "127.0.0.1",
        "--port", str(VLLM_PORT),
        "--dtype", "bfloat16",
        "--max-model-len", str(MAX_MODEL_LEN),
        "--gpu-memory-utilization", "0.85",
        "--seed", "0",
        "--generation-config", "vllm",  # the model's own sampling defaults do not apply; requests set temperature 0
    ]  # fmt: skip
    if adapters:
        cmd += ["--enable-lora", "--max-lora-rank", "16", "--max-loras", str(len(adapters)), "--lora-modules"]
        cmd += [f"{name}={path}" for name, path in sorted(adapters.items())]
    return cmd


def llama_server_command(gguf: str, threads: int) -> list[str]:
    return ["llama-server", "-m", gguf, "--host", "127.0.0.1", "--port", str(LLAMA_PORT), "-t", str(threads),
            "-c", str(MAX_MODEL_LEN), "--jinja", "--seed", "0"]  # fmt: skip


def requests_per_hour(n_requests: int, wall_s: float) -> float:
    if n_requests <= 0 or wall_s <= 0:
        raise ValueError("throughput needs requests and time")
    return n_requests / wall_s * 3600


def latency_summary(latencies: Sequence[float]) -> dict[str, float]:
    xs = sorted(latencies)
    if not xs:
        raise ValueError("no latencies")

    def pct(p: float) -> float:
        k = max(0, math.ceil(p * len(xs)) - 1)
        return round(xs[k], 4)

    return {"n": len(xs), "p50": pct(0.50), "p95": pct(0.95), "mean": round(statistics.fmean(xs), 4)}
