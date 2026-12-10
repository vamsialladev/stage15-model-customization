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

# Pinned in amendment 002 (prereg/amendment-002-llama-cpp-and-d-latency.md), before M4 and before probe-3.
LLAMA_CPP = {
    "repo": "https://github.com/ggml-org/llama.cpp",
    "tag": "b13006",
    "commit": "0379ee269bce6accf30c7f09a2eb81d1ecf21ddf",  # source for convert_hf_to_gguf.py and its gguf-py
}
# kind -> (release file, bytes, SHA-256). cpu: quantize + arm D latency; cuda + cudart: arm D quality on the GPU.
LLAMA_CPP_BUILDS: dict[str, tuple[str, int, str]] = {
    "cpu": ("llama-b13006-bin-ubuntu-x64.tar.gz", 23_788_317,
            "f7e7c9f669995948247a9031e495bc512159739440597e2ade05d54ec90893d7"),
    "cuda": ("llama-b13006-bin-ubuntu-cuda-13.5-x64.tar.gz", 233_712_766,
             "20c989dc54d679e94149d0dcb8527176be42d73c90533fdef3692bbc34df0181"),
    "cudart": ("cudart-llama-b13006-bin-ubuntu-cuda-13.5-x64.tar.gz", 444_079_702,
               "610cd23efa929549a8f005cd884f0701bfda871f6fe07131e194d09ee1044745"),
}  # fmt: skip
# Probe slice (owner decision G, declared before probe-3c): the registered LoRA config on the full training set,
# 50 optimizer steps or 10 minutes, whichever comes first, then one timed dev-loss pass over 160 train-dev rows.
SLICE_STEPS = 50
SLICE_SECONDS = 600
SLICE_DEV_ROWS = 160
D_LATENCY_THREADS = 4  # arm D latency: 4 CPU threads pinned to 4 cores (amendment 002)
D_LATENCY_CASES = 100  # the first 100 dev main cases, one request at a time (M4 only)
GGUF_QUANT = "Q4_K_M"

DEV_SETS = ("dev_main", "dev_injection", "pii", "safety")
HELDOUT_SETS = ("heldout_main", "heldout_injection")
B_ARMS = ("B0", "B5")
ARG_TOKEN = re.compile(r"[A-Za-z0-9_.=-]{1,64}")
INPUT_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,80}")
ADAPTER_PACK = re.compile(r"c[0-9]{1,4}\.tgz")  # one trained LoRA adapter, packed: c13.tgz


@dataclass(frozen=True)
class Step:
    name: str
    arm: str = ""
    case_sets: tuple[str, ...] = ()
    repeats: int = 1


def plan(task: str, b_star: str = "") -> list[Step]:
    """The registered order. M4 runs B before any training (baseline first); M5 is the only task with held-out."""
    if task == "probe":  # a measurement, not the job (owner decision G): data, then a timed slice of training
        return [Step("data"), Step("train_slice", f"C{SEEDS[0]}")]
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
            Step("latency", "D", ("dev_main",)),  # amendment 002: pod CPU, 4 pinned cores, 100 cases
        ]
    if task in M4_SESSIONS:
        return m4_session(task)
    if task == M4_ARM_D_ONLY:  # owner decision N: session 3 from the merge on (C dev and throughput done in m4s3r2)
        body = plan("m4")
        start = next(i for i, s in enumerate(body) if s.name == "merge_quantize")
        return [Step("data"), Step("inputs"), *body[start:]]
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


# M4 in four sessions of at most 4 h each with the margin (owner decision H, ADR 0019), cut from the m4 plan so the
# registered order cannot drift: 1 = B0/B5 dev, B throughput, train the first seed; 2a and 2b = train one more seed
# each (owner, 2026-12-06: two seeds did not fit 4 h); 3 = the rest. Each session rebuilds and checks the data first;
# session 3 takes the three adapters as inputs, checked by SHA-256.
M4_SESSIONS = ("m4s1", "m4s2a", "m4s2b", "m4s3")
# Session 3's arm D only (owner decision N, 2026-12-10). Its merge takes the median seed from
# results/m4/median_seed.json, written on the laptop from C's scored dev runs (scripts/median_seed.py).
M4_ARM_D_ONLY = "m4s3d"


def m4_session(task: str) -> list[Step]:
    body = plan("m4")[1:]  # without the data step, which every session runs first
    t = [i for i, s in enumerate(body) if s.name == "train"]
    cuts = {"m4s1": (0, t[0] + 1), "m4s2a": (t[0] + 1, t[1] + 1), "m4s2b": (t[1] + 1, t[2] + 1),
            "m4s3": (t[2] + 1, len(body))}  # fmt: skip
    start, end = cuts[task]
    inputs = [Step("inputs")] if any(s.arm.startswith("C") and s.name != "train" for s in body[start:end]) else []
    return [Step("data"), *inputs, *body[start:end]]


def trained_in(task: str) -> list[str]:
    """Adapters a task trains (each is fetched to the laptop as soon as it is packed, before any teardown)."""
    return [s.arm for s in plan(task, B_ARMS[0]) if s.name == "train"]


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


def llama_release_url(name: str) -> str:
    if name not in {b[0] for b in LLAMA_CPP_BUILDS.values()}:
        raise ValueError(f"{name} is not a pinned llama.cpp release file")
    return f"{LLAMA_CPP['repo']}/releases/download/{LLAMA_CPP['tag']}/{name}"


# llama.cpp b13006 (common/log.h, common/log.cpp, common/common.h at the pinned commit): the log threshold defaults to
# 3 (`params.verbosity = 3`), and the library's INFO messages count as level 4 (`common_log_get_verbosity`: INFO ->
# TRACE), so they are dropped. "offloaded N/M layers to GPU" and the model buffer sizes are such messages: the GPU
# server must run with the threshold at 4 or the load log never says where the layers went (verification row 99).
LLAMA_LOAD_LOG_VERBOSITY = 4


def llama_server_command(
    gguf: str, threads: int, binary: str = "llama-server", gpu_layers: int = 0, verbosity: int | None = None
) -> list[str]:
    """One llama.cpp server on 127.0.0.1 with greedy-equivalent requests (temperature 0 is set per request)."""
    if threads < 1 or gpu_layers < 0:
        raise ValueError("threads >= 1 and gpu_layers >= 0")
    cmd = [binary, "-m", gguf, "--host", "127.0.0.1", "--port", str(LLAMA_PORT), "-t", str(threads),
           "-ngl", str(gpu_layers), "-c", str(MAX_MODEL_LEN), "--jinja", "--seed", "0"]  # fmt: skip
    return cmd + (["--verbosity", str(verbosity)] if verbosity is not None else [])


def pin_cpus(command: Sequence[str], available: Sequence[int], n: int = D_LATENCY_THREADS) -> list[str]:
    """`taskset` to the first n CPUs this process may use; refuses with fewer (D latency is stated on n cores)."""
    cpus = sorted(set(available))[:n]
    if len(cpus) < n:
        raise ValueError(f"arm D latency needs {n} CPUs; only {len(cpus)} available")
    return ["taskset", "-c", ",".join(str(c) for c in cpus), *command]


def convert_command(python: str, source: str, model_dir: str, outfile: str) -> list[str]:
    """HF -> GGUF (bf16) with convert_hf_to_gguf.py at the pinned commit (it imports the gguf-py next to it)."""
    return [python, f"{source}/convert_hf_to_gguf.py", model_dir, "--outtype", "bf16", "--outfile", outfile]


_OFFLOAD = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")


def gpu_offload(server_log: str) -> tuple[int, int] | None:
    """(layers on the GPU, layers in all) from llama.cpp's load log; None if it never said."""
    found = _OFFLOAD.findall(server_log)
    return (int(found[-1][0]), int(found[-1][1])) if found else None


# b13006 src/llama-model.cpp `load_tensors`: "%s: %12s model buffer size = %8.2f MiB", one line per buffer; a CUDA
# device buffer is named CUDA<n> (ggml-cuda.cu: GGML_CUDA_NAME + device), its pinned host buffer CUDA_Host.
_BUFFER = re.compile(r"(\S+) model buffer size =\s*([0-9.]+) MiB")
_GPU_BUFFER = re.compile(r"CUDA[0-9]+")
GPU_SHARE_MIN = 0.5  # the input layer always stays on the CPU (b13006); the GPU buffers must hold most of the model


def model_buffers(server_log: str) -> dict[str, float]:
    """Model buffer sizes in MiB by buffer name, from llama.cpp's load log (the last load if there are several)."""
    found: dict[str, float] = {}
    for name, mib in _BUFFER.findall(server_log):
        found[name] = float(mib)
    return found


def all_on_gpu(server_log: str) -> tuple[bool, str]:
    """Arm D on the GPU needs both: every layer offloaded, and CUDA device buffers holding most of the model's bytes.
    The offload line alone is not enough: b13006 prints it from the requested layer count, whatever the device did."""
    layers = gpu_offload(server_log)
    if layers is None:
        return False, "no 'offloaded N/M layers to GPU' line in the load log"
    if layers[0] != layers[1]:
        return False, f"offloaded {layers[0]}/{layers[1]} layers"
    buffers = model_buffers(server_log)
    gpu = sum(v for k, v in buffers.items() if _GPU_BUFFER.fullmatch(k))
    total = sum(buffers.values())
    if total <= 0 or gpu / total < GPU_SHARE_MIN:
        return False, (f"offloaded {layers[0]}/{layers[1]} layers but the CUDA model buffers hold {gpu:.0f} of "
                       f"{total:.0f} MiB")  # fmt: skip
    return True, f"offloaded {layers[0]}/{layers[1]} layers; CUDA model buffers {gpu:.0f} of {total:.0f} MiB"


def cpu_share(cpu_max: str | None, cfs_quota: str | None, cfs_period: str | None, visible: int) -> int:
    """CPUs this pod may really use: the cgroup's CPU quota (v2 `cpu.max`, else v1 cfs quota/period) rounded down,
    never more than the CPUs visible to the process and never less than 1. No quota: the visible count."""
    if visible < 1:
        raise ValueError("no visible CPUs")
    quota = period = None
    if cpu_max is not None:
        parts = cpu_max.split()
        if len(parts) == 2 and parts[0] != "max":
            quota, period = float(parts[0]), float(parts[1])
    elif cfs_quota is not None and cfs_period is not None and float(cfs_quota) > 0:
        quota, period = float(cfs_quota), float(cfs_period)
    if quota is None or not period:
        return visible
    return max(1, min(visible, int(quota // period)))


class WontFinish(RuntimeError):
    """A request loop that cannot end before the job's stop time, stopped early instead of running into it."""


def check_pace(fastest_s: float | None, left: int, in_flight: int, now: float, stop_at: float | None) -> None:
    """Even at the fastest time seen so far, the requests left must fit before the stop time; else stop now.
    The fastest request is a lower bound, so this never stops a loop that could have finished."""
    if stop_at is None or fastest_s is None or left <= 0:
        return
    needed = fastest_s * left / max(1, in_flight)
    if now + needed > stop_at:
        raise WontFinish(f"{left} requests left need at least {needed:.0f} s at the fastest seen ({fastest_s:.1f} s); "
                         f"{max(0.0, stop_at - now):.0f} s left before the job's stop")  # fmt: skip


# after the load: warning and error lines ("<time> W " / "<time> E ", common/log.cpp) and the timing lines; never
# info or trace lines, where a request's text could appear
_KEEP_AFTER_LOAD = re.compile(r"^\s*[0-9][0-9.]* [WE] |\b(?:prompt eval|eval|total) time =")


def server_log_to_keep(full_log: str, load_chars: int) -> str:
    """What comes back to the laptop from a llama.cpp server's log: the whole load section (written before the
    server answered its first request: devices, layers, buffers, no request text), then only error, warning and
    timing lines (the server may echo requests at a higher log level)."""
    load, rest = full_log[:load_chars], full_log[load_chars:]
    kept = [line for line in rest.splitlines() if _KEEP_AFTER_LOAD.search(line)]
    return load + ("" if load.endswith("\n") or not load else "\n") + "".join(f"{line}\n" for line in kept)


def quantize_command(binary: str, gguf_in: str, gguf_out: str, threads: int) -> list[str]:
    return [binary, gguf_in, gguf_out, GGUF_QUANT, str(threads)]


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
