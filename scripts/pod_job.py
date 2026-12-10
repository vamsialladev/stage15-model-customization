"""Runs inside the GPU pod (started by `s15.pod.job`'s wrapper). Prints counts, timings and file hashes only.

    python3 scripts/pod_job.py --task probe|m4|m5 --work /s15/work --out /s15/out --inbox /s15/in [--b-star B5]

Every task first fetches the pinned public data, rebuilds the case sets and refuses unless the rebuild equals the
committed manifest and seal byte for byte. Then the task's steps (`s15.pod.steps.plan`) run in the registered order.
Everything that comes back to the laptop is in `--out`: answers (JSON lines), spans without text, run records,
training metrics and adapters. Large weights (merged model, GGUF) stay on the pod; their SHA-256 come back.
Held-out answers (m5) are not scored here: scoring is on the laptop, once.
"""

from __future__ import annotations

import argparse
import dataclasses
import gc
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import cases as cs  # noqa: E402
from s15.arms.openai_compat import OpenAICompatArm  # noqa: E402
from s15.data.fetch import fetch_all  # noqa: E402
from s15.pod import steps as st  # noqa: E402
from s15.pod.job import STOP_BEFORE_S, TASKS  # noqa: E402
from s15.runner import MAIN_SETS, messages_for, run_set, score_record  # noqa: E402
from s15.tracing import tracer_to_file  # noqa: E402
from s15.tracking import Run  # noqa: E402

LORA_CONFIG = ROOT / "configs" / "lora.toml"


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S', time.gmtime())} {msg}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "stage15-pod/1"})  # noqa: S310 (pinned https sources)
    with urllib.request.urlopen(req, timeout=300) as resp:  # noqa: S310
        return resp.read()


# ---------- data ----------


class Data:
    def __init__(self, work: Path) -> None:
        self.cases = work / "cases"
        self.store = work / "heldout"
        self._cache: dict[str, list[dict[str, Any]]] = {}

    def get(self, case_set: str) -> list[dict[str, Any]]:
        if case_set not in self._cache:
            self._cache[case_set] = cs.load(case_set, self.cases, self.store, ROOT)
        return self._cache[case_set]

    def eval_texts(self) -> list[str]:
        sets = ("dev_main", "dev_injection", "pii", "safety", *st.HELDOUT_SETS)
        return [c["text"] for s in sets for c in self.get(s)]


def step_data(work: Path) -> Data:
    raw = work / "raw"
    fetched = fetch_all(raw, download)
    log(f"data: {len(fetched)} pinned files fetched and checked")
    manifest, sealed = work / "manifest.json", work / "sealed.sha256"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_data.py"), "--raw", str(raw), "--store", str(work / "heldout"),
         "--cases", str(work / "cases"), "--manifest", str(manifest), "--sealed-pins", str(sealed)],
        check=True, cwd=ROOT,
    )  # fmt: skip
    st.same_bytes(manifest.read_bytes(), (ROOT / "results/provenance/data-manifest.json").read_bytes(), "manifest")
    st.same_bytes(sealed.read_bytes(), (ROOT / "prereg/sealed.sha256").read_bytes(), "seal")
    log("data: rebuild equals the committed manifest and seal")
    return Data(work)


# ---------- servers ----------


class Server:
    def __init__(
        self,
        command: list[str],
        health_url: str,
        log_path: Path,
        timeout_s: float = 1500,
        env: dict[str, str] | None = None,
        keep: Path | None = None,
    ) -> None:
        """keep: where a copy of the server's log goes in `out` (so it comes back with the results): the load
        section as soon as the server answers, then on stop the load section plus warning, error and timing lines."""
        self.log_path, self.keep, self._load_chars = log_path, keep, -1
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = log_path.open("w", encoding="utf-8")
        started = time.perf_counter()
        self.proc = subprocess.Popen(command, stdout=self._log, stderr=subprocess.STDOUT, cwd=log_path.parent, env=env)
        while time.perf_counter() - started < timeout_s:
            if self.proc.poll() is not None:
                self._tail()
                self._keep_log()
                raise RuntimeError(f"{command[0]} exited with {self.proc.returncode} before it was ready")
            try:
                with urllib.request.urlopen(health_url, timeout=5):  # noqa: S310 (127.0.0.1)
                    self.load_s = round(time.perf_counter() - started, 1)
                    self._log.flush()
                    self._load_chars = len(self._read_log())
                    self._keep_log()
                    log(f"{command[0]} ready after {self.load_s} s")
                    return
            except OSError:
                time.sleep(5)
        self.stop()
        raise RuntimeError(f"{command[0]} not ready after {timeout_s} s")

    def _read_log(self) -> str:
        return self.log_path.read_text(encoding="utf-8", errors="replace")

    def _keep_log(self) -> None:
        """Never fails the step: a log copy that cannot be written is reported in job.log instead."""
        if self.keep is None:
            return
        try:
            full = self._read_log()
            load = len(full) if self._load_chars < 0 else self._load_chars  # never answered: all of it is the load
            self.keep.parent.mkdir(parents=True, exist_ok=True)
            self.keep.write_text(st.server_log_to_keep(full, load), encoding="utf-8")
        except OSError as exc:
            log(f"  could not keep {self.log_path.name}: {type(exc).__name__}")

    def _tail(self) -> None:
        # the server's own log stays on the pod (it may echo requests); only error lines reach job.log
        self._log.flush()
        keys = ("error", "traceback", "exception", "out of memory", "cuda")
        for line in self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-400:]:
            if any(k in line.lower() for k in keys):
                log(f"  server: {line.strip()[:300]}")

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self._log.close()
        self._keep_log()
        time.sleep(5)  # let the GPU memory go


def vllm(work: Path, name: str, adapters: dict[str, str] | None = None) -> Server:
    return Server(st.vllm_command(adapters), f"http://127.0.0.1:{st.VLLM_PORT}/health", work / "logs" / f"{name}.log")


# ---------- llama.cpp (amendment 002) ----------


def download_to(url: str, path: Path, size: int, digest: str) -> None:
    """Streams a pinned release file to disk; refuses (and deletes it) unless size and SHA-256 match the pin."""
    h, n = hashlib.sha256(), 0
    path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "stage15-pod/1"})  # noqa: S310 (pinned https source)
    with urllib.request.urlopen(req, timeout=300) as resp, path.open("wb") as fh:  # noqa: S310
        for chunk in iter(lambda: resp.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
            fh.write(chunk)
    if n != size or h.hexdigest() != digest:
        path.unlink()
        raise RuntimeError(f"{path.name}: {n} bytes, SHA-256 {h.hexdigest()[:12]}: not the pinned file")


@dataclasses.dataclass(frozen=True)
class Llama:
    source: Path
    quantize: Path
    cpu_server: Path
    cpu_env: dict[str, str]
    cuda_server: Path
    cuda_env: dict[str, str]


def find_binary(folder: Path, name: str) -> Path:
    found = sorted(p for p in folder.rglob(name) if p.is_file())
    if not found:
        raise RuntimeError(f"{name} is not in the {folder.name} build")
    found[0].chmod(0o755)
    return found[0]


def lib_env(folder: Path) -> dict[str, str]:
    """The build's own shared libraries first (the CUDA build also needs the cudart files beside it)."""
    dirs = sorted({str(p.parent) for p in folder.rglob("*.so*")})
    return dict(os.environ) | {"LD_LIBRARY_PATH": ":".join([*dirs, os.environ.get("LD_LIBRARY_PATH", "")]).rstrip(":")}


_LLAMA: dict[str, Llama] = {}


def llama(work: Path) -> Llama:
    """The three pinned release files (size + SHA-256) and the source at the pinned commit, once per job."""
    if "tools" in _LLAMA:
        return _LLAMA["tools"]
    base, t0 = work / "llama", time.perf_counter()
    for kind, (name, size, digest) in st.LLAMA_CPP_BUILDS.items():
        tgz = base / "download" / name
        download_to(st.llama_release_url(name), tgz, size, digest)
        target = base / ("cuda" if kind == "cudart" else kind)  # cudart's libraries sit beside the CUDA build
        target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tgz) as tar:
            tar.extractall(target, filter="data")
        tgz.unlink()
    src, commit = base / "src", st.LLAMA_CPP["commit"]
    subprocess.run(["git", "init", "-q", str(src)], check=True)
    subprocess.run(["git", "-C", str(src), "fetch", "-q", "--depth", "1", st.LLAMA_CPP["repo"] + ".git", commit],
                   check=True)  # fmt: skip
    subprocess.run(["git", "-C", str(src), "checkout", "-q", "FETCH_HEAD"], check=True)
    head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], check=True, capture_output=True, text=True)
    if head.stdout.strip() != commit:
        raise RuntimeError("the llama.cpp source is not the pinned commit")
    cpu, cuda = base / "cpu", base / "cuda"
    _LLAMA["tools"] = Llama(src, find_binary(cpu, "llama-quantize"), find_binary(cpu, "llama-server"), lib_env(cpu),
                            find_binary(cuda, "llama-server"), lib_env(cuda))  # fmt: skip
    log(f"llama.cpp {st.LLAMA_CPP['tag']}: 3 release files match their pins, source at {commit[:12]}, "
        f"{round(time.perf_counter() - t0, 1)} s")  # fmt: skip
    return _LLAMA["tools"]


def pod_cpus() -> list[int]:
    """The CPUs this process may run on (the pod's cgroup can allow fewer than the host has)."""
    if sys.platform == "linux":
        return sorted(os.sched_getaffinity(0))
    return list(range(os.cpu_count() or 1))


def _read_or_none(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def pod_cpu_share() -> int:
    """How many CPUs the pod may really use: its cgroup CPU quota, not the host's CPU count (`steps.cpu_share`).
    Session m4s3r2's CPU fallback ran 48 threads and took minutes a request (verification row 99)."""
    visible = len(pod_cpus())
    return st.cpu_share(_read_or_none("/sys/fs/cgroup/cpu.max"), _read_or_none("/sys/fs/cgroup/cpu/cpu.cfs_quota_us"),
                        _read_or_none("/sys/fs/cgroup/cpu/cpu.cfs_period_us"), visible)  # fmt: skip


def d_gguf(work: Path) -> Path:
    return work / "gguf" / f"d-{st.GGUF_QUANT}.gguf"


def llama_server(work: Path, out: Path, name: str, backend: str) -> Server:
    """backend: cuda (all layers on the GPU), cpu-all (every core of the pod's CPU share), cpu4 (4 threads pinned to
    4 cores: D latency). Each server's log comes back in out/logs/ (owner decision N)."""
    tools, gguf, cpus, share = llama(work), str(d_gguf(work)), pod_cpus(), pod_cpu_share()
    log(f"llama.cpp {backend}: {share} CPUs in the pod's share of {len(cpus)} visible")
    if backend == "cuda":
        cmd = st.llama_server_command(gguf, share, str(tools.cuda_server), gpu_layers=99,
                                      verbosity=st.LLAMA_LOAD_LOG_VERBOSITY)  # fmt: skip
        env = tools.cuda_env
    elif backend == "cpu-all":
        cmd, env = st.llama_server_command(gguf, share, str(tools.cpu_server)), tools.cpu_env
    elif backend == "cpu4":
        if share < st.D_LATENCY_THREADS:
            raise RuntimeError(f"arm D latency needs {st.D_LATENCY_THREADS} CPUs; the pod's share is {share}")
        cmd = st.pin_cpus(st.llama_server_command(gguf, st.D_LATENCY_THREADS, str(tools.cpu_server)), cpus)
        env = tools.cpu_env
    else:
        raise ValueError(backend)
    srv = Server(cmd, f"http://127.0.0.1:{st.LLAMA_PORT}/health", work / "logs" / f"{name}.log", 600, env,
                 keep=out / "logs" / f"{name}.log")  # fmt: skip
    if backend == "cuda":
        ok, why = st.all_on_gpu(srv.log_path.read_text(encoding="utf-8", errors="replace"))
        log(f"D: CUDA build load check: {why}")
        if not ok:
            srv.stop()  # a CUDA build that cannot reach the GPU runs on the CPU without failing: not arm D on a GPU
            raise RuntimeError(f"the CUDA build did not put every layer on the GPU ({why})")
    return srv


def d_quality_server(work: Path, out: Path, name: str) -> tuple[Server, str]:
    """Arm D's quality runs: the CUDA build first; the registered fallback is the CPU build on the pod's CPU share,
    stopped early by the pace check if it cannot finish before the job's stop time."""
    try:
        return llama_server(work, out, name, "cuda"), "cuda"
    except RuntimeError as exc:
        log(f"D: the CUDA build failed ({str(exc)[:200]}); registered fallback: the CPU build on the pod's CPU share")
        return llama_server(work, out, f"{name}-cpu", "cpu-all"), "cpu-all"


def run_logged(cmd: list[str], log_path: Path, env: dict[str, str] | None = None) -> float:
    """Runs a tool with its output in its own log on the pod; only error lines reach job.log."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    with log_path.open("w", encoding="utf-8") as fh:
        done = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, check=False, env=env)
    if done.returncode != 0:
        for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]:
            if any(k in line.lower() for k in ("error", "traceback", "exception")):
                log(f"  {log_path.stem}: {line.strip()[:300]}")
        raise RuntimeError(f"{log_path.stem} exited with {done.returncode}")
    return round(time.perf_counter() - t0, 1)


# ---------- evaluation ----------


def arm_for(arm: str) -> tuple[OpenAICompatArm, int]:
    """(endpoint, few-shot count) for an arm name: B0, B5, C<seed>, D."""
    if arm in ("B0", "B5"):
        return OpenAICompatArm(arm, "base", "vllm", f"http://127.0.0.1:{st.VLLM_PORT}", timeout=120), int(arm[1])
    if arm.startswith("C"):
        return OpenAICompatArm(arm, f"c{arm[1:]}", "vllm", f"http://127.0.0.1:{st.VLLM_PORT}", timeout=120), 0
    if arm == "D":
        return OpenAICompatArm(arm, "d", "llama.cpp", f"http://127.0.0.1:{st.LLAMA_PORT}", timeout=600), 0
    raise ValueError(arm)


def job_stop_at() -> float | None:
    """When the pod's server stops this job (the in-pod deadline minus `STOP_BEFORE_S`, ADR 0018); None if unset."""
    deadline = float(os.environ.get("S15_DEADLINE_EPOCH", "0") or 0)
    return deadline - STOP_BEFORE_S if deadline > 0 else None


class Paced:
    """An endpoint that checks, before each request, that the requests left can still end before the job's stop
    time at the fastest pace seen so far (`steps.check_pace`, owner decision N). Raises `steps.WontFinish`."""

    def __init__(self, endpoint: Any, total: int, in_flight: int = 1, stop_at: float | None = None) -> None:
        self.endpoint, self.left, self.in_flight = endpoint, total, in_flight
        self.stop_at = job_stop_at() if stop_at is None else stop_at
        self.fastest: float | None = None
        self.clock = time.time
        self._lock = threading.Lock()  # throughput sends requests from several threads

    def __getattr__(self, name: str) -> Any:
        return getattr(self.endpoint, name)

    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> Any:
        with self._lock:
            st.check_pace(self.fastest, self.left, self.in_flight, self.clock(), self.stop_at)
        done = self.endpoint.complete(messages, max_tokens)
        with self._lock:
            self.left -= 1
            self.fastest = done.latency_s if self.fastest is None else min(self.fastest, done.latency_s)
        return done


def evaluate(arm: str, sets: tuple[str, ...], repeats: int, data: Data, out: Path, task: str) -> dict[str, Any]:
    plain, shots = arm_for(arm)
    endpoint: Any = Paced(plain, sum(len(data.get(s)) for s in sets) * repeats)
    examples = cs.examples(data.get("fewshot"))[:shots]
    run_id = f"{task}-{arm}"
    folder = out / "runs" / run_id
    tracer, provider = tracer_to_file(folder / "spans.jsonl")
    summary: dict[str, Any] = {}
    for case_set in sets:
        cases = data.get(case_set)
        for repeat in range(repeats):
            recs = run_set(endpoint, case_set, cases, run_id, repeat, tracer, folder / "answers.jsonl", examples)
            valid = sum(r.valid for r in recs)
            errors = sum(bool(r.error) for r in recs)
            line = {"n": len(recs), "valid": valid, "errors": errors}
            if case_set in ("dev_main",):  # dev only: a score the M4 report needs (median seed); never held-out
                line["joint_exact"] = sum(score_record(case_set, c, r.answer)["joint_exact"] for c, r in
                                          zip(cases, recs, strict=True))  # fmt: skip
            summary[f"{case_set}/{repeat}"] = line
            log(f"eval {arm} {case_set} run {repeat}: {line}")
    provider.shutdown()
    run = Run(run_id, arm, "eval", params={"sets": list(sets), "repeats": repeats, "shots": shots,
                                          "endpoint": endpoint.provider}, metrics=summary)  # fmt: skip
    run.finish(folder, ROOT)
    return summary


def timed_eval(srv: Server, p: st.Step, data: Data, out: Path, task: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """An eval step with its timing for the M4 plan: server start, wall time, requests and seconds per request."""
    t0 = time.perf_counter()
    result = evaluate(p.arm, p.case_sets, p.repeats, data, out, task)
    wall = round(time.perf_counter() - t0, 1)
    requests = sum(int(v["n"]) for v in result.values())
    return result, {"server_start_s": srv.load_s, "eval_s": wall, "requests": requests,
                    "per_request_s": round(wall / requests, 3) if requests else None}  # fmt: skip


def throughput(arm: str, data: Data, in_flight: int, n: int = 120) -> dict[str, Any]:
    plain, shots = arm_for(arm)
    examples = cs.examples(data.get("fewshot"))[:shots]
    msgs = [messages_for("dev_main", c, examples) for c in data.get("dev_main")[:n]]
    paced = Paced(plain, len(msgs), in_flight)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=in_flight) as pool:
        done = list(pool.map(lambda m: paced.complete(m, 128), msgs))
    wall = time.perf_counter() - started
    ok = sum(1 for c in done if not c.error)
    return {"arm": arm, "in_flight": in_flight, "requests": len(done), "ok": ok, "wall_s": round(wall, 2),
            "requests_per_hour": round(st.requests_per_hour(ok, wall), 1),
            "latency": st.latency_summary([c.latency_s for c in done])}  # fmt: skip


# ---------- training ----------


class Summary:
    """`out/summary.json`, rewritten whole after every step and every slice step: step times, and the slice's step
    time, tokens per second and peak GPU memory. At the in-pod stop the server serves it and packs it (ADR 0018)."""

    def __init__(self, path: Path, task: str) -> None:
        self.path = path
        self.data: dict[str, Any] = {"task": task, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                     "current": None, "steps": [], "slice_steps": [], "slice": None,
                                     "adapters": {}}  # fmt: skip
        self.save()

    def adapter(self, name: str, digest: str, size: int) -> None:
        """A packed adapter is complete: the laptop's `wait` fetches it and checks it against this (ADR 0019)."""
        self.data["adapters"][name] = {"sha256": digest, "bytes": size}
        self.save()

    def save(self) -> None:
        self.data["updated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.path)  # whole file or none: the server may copy it at any moment

    def begin(self, step: str, arm: str) -> None:
        self.data["current"] = {"step": step, "arm": arm, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ")}
        self.save()

    def end(self, step: str, arm: str, seconds: float, timing: dict[str, Any] | None = None) -> None:
        self.data["steps"].append({"step": step, "arm": arm, "seconds": seconds, **(timing or {})})
        self.data["current"] = None
        self.save()

    def slice_step(self, rec: dict[str, Any]) -> None:
        self.data["slice_steps"].append(rec)
        self.save()

    def slice_result(self, result: dict[str, Any]) -> None:
        self.data["slice"] = result
        self.save()


def train_slice(seed: int, data: Data, summary: Summary) -> dict[str, Any]:
    """Probe (owner decision G): the registered LoRA config on the full training set for a declared slice
    (steps.SLICE_STEPS or SLICE_SECONDS, whichever first), then stop. A measurement for the M4 plan, never a result."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from s15.train.config import load
    from s15.train.examples import build
    from s15.train.lora import measure

    cfg = load(LORA_CONFIG)
    if (cfg.model_id, cfg.revision) != (st.MODEL_ID, st.REVISION):
        raise RuntimeError("configs/lora.toml names a different model than the registration")
    t0 = time.perf_counter()
    texts = data.eval_texts()
    train_ex = build(data.get("train"), texts)
    dev_ex = build(data.get("train_dev")[: st.SLICE_DEV_ROWS], texts)
    build_s = round(time.perf_counter() - t0, 1)
    t0 = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(st.MODEL_ID, revision=st.REVISION)
    model = AutoModelForCausalLM.from_pretrained(st.MODEL_ID, revision=st.REVISION, dtype=torch.bfloat16)
    load_s = round(time.perf_counter() - t0, 1)
    log(f"slice: {len(train_ex)} training examples built in {build_s} s; model loaded in {load_s} s")

    def on_step(rec: dict[str, Any]) -> None:
        summary.slice_step(rec)
        log(f"slice step {rec['step']}: {rec['seconds']} s, {rec['tokens']} tokens, peak {rec['peak_gpu_mem_gb']} GB")

    result = measure(model, tok, cfg, seed, train_ex, dev_ex, st.SLICE_STEPS, st.SLICE_SECONDS, on_step)
    result |= {"build_s": build_s, "model_load_s": load_s, "full_dev_rows": len(data.get("train_dev")),
               "epochs": cfg.epochs, "slice_steps_declared": st.SLICE_STEPS,
               "slice_seconds_declared": st.SLICE_SECONDS}  # fmt: skip
    summary.slice_result({k: v for k, v in result.items() if k != "step_seconds"})
    log(f"slice: {result['steps_measured']} steps (stopped by {result['stopped_by']}), mean {result['mean_step_s']} s, "
        f"{result['tokens_per_s']} tokens/s, peak {result['peak_gpu_mem_gb']} GB, dev pass {result['dev_eval_s']} s "
        f"for {result['dev_rows']} rows")  # fmt: skip
    del model
    gc.collect()
    torch.cuda.empty_cache()
    return result


def train_seed(seed: int, data: Data, out: Path, work: Path, summary: Summary) -> dict[str, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from s15.train.config import load
    from s15.train.examples import build
    from s15.train.lora import train

    cfg = load(LORA_CONFIG)
    if (cfg.model_id, cfg.revision) != (st.MODEL_ID, st.REVISION):
        raise RuntimeError("configs/lora.toml names a different model than the registration")
    texts = data.eval_texts()
    train_ex, dev_ex = build(data.get("train"), texts), build(data.get("train_dev"), texts)
    tok = AutoTokenizer.from_pretrained(st.MODEL_ID, revision=st.REVISION)
    model = AutoModelForCausalLM.from_pretrained(st.MODEL_ID, revision=st.REVISION, dtype=torch.bfloat16)
    name = f"c{seed}"
    tracer, provider = tracer_to_file(out / "train" / name / "spans.jsonl")
    metrics = train(model, tok, cfg, seed, train_ex, dev_ex, work / "adapters" / name, tracer, f"train-{name}")
    provider.shutdown()
    del model
    gc.collect()
    torch.cuda.empty_cache()
    run = Run(f"train-{name}", "C", "train", params=cfg.as_dict() | {"seed": seed},
              metrics={k: v for k, v in metrics.items() if k != "loss_curve"})  # fmt: skip
    run.artifacts["adapter_sha256"] = metrics["adapter_sha256"]
    run.finish(out / "train" / name, ROOT)
    (out / "train" / name / "loss_curve.json").write_text(json.dumps(metrics["loss_curve"]) + "\n", encoding="utf-8")
    # Each adapter goes to the laptop as soon as it is packed (owner decision H, ADR 0019): the server serves
    # /adapters/<name>.tgz, `pod.py wait` fetches it and checks it against the SHA-256 in summary.json. Later sessions
    # and M5 push it back and check it again. Not in results.tgz (about 130 MB each).
    pack = out / "adapters" / f"{name}.tgz"
    pack.parent.mkdir(parents=True, exist_ok=True)
    part = pack.with_suffix(".part")
    with tarfile.open(part, "w:gz") as tar:
        tar.add(work / "adapters" / name, arcname=name)
    part.replace(pack)  # whole file or none
    summary.adapter(pack.name, sha256_file(pack), pack.stat().st_size)
    log(f"train {name}: {metrics['optimizer_steps']} steps, loss {metrics['loss_first']} -> {metrics['loss_last']}, "
        f"{metrics['train_seconds']} s, peak {metrics['peak_gpu_mem_gb']} GB; {pack.name} "
        f"{pack.stat().st_size / 1e6:.1f} MB ready for the laptop")  # fmt: skip
    return metrics


def merge_quantize(seed_name: str, work: Path) -> dict[str, Any]:
    """Arm D's model (amendment 002): merge in bf16, convert to GGUF bf16, quantize to Q4_K_M with the CPU build."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from s15.train.inprocess import merge

    t0 = time.perf_counter()
    base = AutoModelForCausalLM.from_pretrained(st.MODEL_ID, revision=st.REVISION, dtype=torch.bfloat16)
    merged = merge(base, work / "adapters" / seed_name, work / "merged")
    # the converter reads the tokenizer and its chat template from the model folder
    AutoTokenizer.from_pretrained(st.MODEL_ID, revision=st.REVISION).save_pretrained(merged)
    del base
    gc.collect()
    info: dict[str, Any] = {"adapter": seed_name, "merge_s": round(time.perf_counter() - t0, 1)}
    tools = llama(work)
    bf16, q4 = work / "gguf" / "merged-bf16.gguf", d_gguf(work)
    bf16.parent.mkdir(parents=True, exist_ok=True)
    info["convert_s"] = run_logged(
        st.convert_command(sys.executable, str(tools.source), str(merged), str(bf16)), work / "logs" / "convert.log"
    )
    threads = len(pod_cpus())
    info["quantize_s"] = run_logged(
        st.quantize_command(str(tools.quantize), str(bf16), str(q4), threads), work / "logs" / "quantize.log",
        tools.cpu_env,
    )  # fmt: skip
    info |= {"gguf_bf16_bytes": bf16.stat().st_size, "gguf_bytes": q4.stat().st_size, "gguf_sha256": sha256_file(q4),
             "quant": st.GGUF_QUANT, "llama_cpp": st.LLAMA_CPP["tag"], "quantize_threads": threads}  # fmt: skip
    bf16.unlink()  # 8 GB; its size and the Q4_K_M file's SHA-256 are the record
    log(f"merge {seed_name}: GGUF {st.GGUF_QUANT} {info['gguf_bytes'] / 1e9:.2f} GB in "
        f"{info['merge_s'] + info['convert_s'] + info['quantize_s']:.0f} s")  # fmt: skip
    return info


# ---------- tasks ----------


def run_task(task: str, work: Path, out: Path, inbox: Path, b_star: str) -> dict[str, Any]:
    plan = st.plan(task, b_star)
    if task != "m5" and any(s in st.HELDOUT_SETS for p in plan for s in p.case_sets):
        raise RuntimeError("held-out appears outside m5")
    report: dict[str, Any] = {"task": task, "steps": [], "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ")}
    data: Data | None = None
    dev_joint: dict[int, float] = {}
    summary = Summary(out / "summary.json", task)
    for p in plan:
        t0 = time.perf_counter()
        entry: dict[str, Any] = {"step": p.name, "arm": p.arm}
        timing: dict[str, Any] = {}  # measured for the M4 plan: server start, time per request, training time
        summary.begin(p.name, p.arm)
        log(f"step {p.name} {p.arm}: started")
        if p.name == "data":
            data = step_data(work)
            entry["counts"] = {s: len(data.get(s)) for s in ("train", "train_dev", "dev_main", "dev_injection", "pii")}
        elif data is None:
            raise RuntimeError("data must come first")
        elif p.name == "inputs":
            expected = json.loads((ROOT / "results" / "m4" / "adapters.json").read_text(encoding="utf-8"))
            deadline = time.time() + 3600
            while not all((inbox / n).exists() for n in expected) and time.time() < deadline:
                time.sleep(10)
            st.check_inputs(inbox, expected)
            for name in expected:
                with tarfile.open(inbox / name) as tar:
                    tar.extractall(work / "adapters", filter="data")
            entry["inputs"] = sorted(expected)
        elif p.name == "train_slice":
            entry["slice"] = train_slice(int(p.arm[1:]), data, summary)
        elif p.name == "train":
            seed = int(p.arm[1:])
            metrics = train_seed(seed, data, out, work, summary)
            entry["train"] = {k: v for k, v in metrics.items() if k != "loss_curve"}
            timing = {"train_s": metrics["train_seconds"], "optimizer_steps": metrics["optimizer_steps"]}
        elif p.name == "eval" and p.arm in st.B_ARMS:
            srv = vllm(work, f"vllm-{p.arm}")
            try:
                entry["eval"], timing = timed_eval(srv, p, data, out, task)
            finally:
                srv.stop()
        elif p.name == "eval" and p.arm.startswith("C"):
            adapters = {f"c{s}": str(work / "adapters" / f"c{s}") for s in st.SEEDS}
            srv = vllm(work, f"vllm-{p.arm}", adapters)
            try:
                entry["eval"], timing = timed_eval(srv, p, data, out, task)
            finally:
                srv.stop()
            if task in ("m4", "m4s3"):
                n = len(data.get("dev_main"))
                dev_joint[int(p.arm[1:])] = entry["eval"]["dev_main/0"]["joint_exact"] / n
        elif p.name == "throughput":
            tp_adapters = (
                {f"c{s}": str(work / "adapters" / f"c{s}") for s in st.SEEDS} if p.arm.startswith("C") else None
            )
            srv = vllm(work, f"vllm-tp-{p.arm}", tp_adapters)
            timing = {"server_start_s": srv.load_s}
            try:
                entry["throughput"] = [throughput(p.arm, data, k) for k in (1, 8)]
            finally:
                srv.stop()
        elif p.name == "merge_quantize":
            seed = st.median_seed(dev_joint) if task in ("m4", "m4s3") else json.loads(
                (ROOT / "results" / "m4" / "median_seed.json").read_text(encoding="utf-8"))["seed"]  # fmt: skip
            entry["median_seed"] = seed
            entry["merge"] = merge_quantize(f"c{seed}", work)
        elif p.name == "eval" and p.arm == "D":
            srv, entry["backend"] = d_quality_server(work, out, "llama-d")
            try:
                entry["eval"], timing = timed_eval(srv, p, data, out, task)
            finally:
                srv.stop()
        elif p.name == "latency" and p.arm == "D":  # amendment 002: pod CPU, 4 threads pinned to 4 cores
            srv = llama_server(work, out, "llama-d-latency", "cpu4")
            try:
                entry["latency"] = throughput("D", data, 1, st.D_LATENCY_CASES)
                entry["cpus"] = st.D_LATENCY_THREADS
            finally:
                srv.stop()
        else:
            raise RuntimeError(f"no handler for step {p}")
        entry["seconds"] = round(time.perf_counter() - t0, 1)
        entry |= {"timing": timing} if timing else {}
        summary.end(p.name, p.arm, entry["seconds"], timing)
        log(f"step {p.name} {p.arm}: done in {entry['seconds']} s")
        report["steps"].append(entry)
        (out / f"{task}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if task == "m4":
        adapters = {f"c{s}.tgz": sha256_file(out / "adapters" / f"c{s}.tgz") for s in st.SEEDS}
        (out / "adapters.json").write_text(json.dumps(adapters, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["ended_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / f"{task}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--task", choices=TASKS, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--inbox", type=Path, required=True)
    parser.add_argument("--b-star", default="")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    if set(MAIN_SETS) - {"dev_main", "dev_injection", "pii", *st.HELDOUT_SETS}:
        raise SystemExit("runner sets changed; check the plan")
    try:
        report = run_task(args.task, args.work, args.out, args.inbox, args.b_star)
    except st.WontFinish as exc:  # owner decision N: stop a step that cannot finish rather than run into the deadline
        log(f"error: step stopped early, it cannot finish before the job's stop: {exc}")
        return 1
    log(f"done: {len(report['steps'])} steps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
