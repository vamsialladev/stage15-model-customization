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
    def __init__(self, command: list[str], health_url: str, log_path: Path, timeout_s: float = 1500) -> None:
        self.log_path = log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = log_path.open("w", encoding="utf-8")
        started = time.perf_counter()
        self.proc = subprocess.Popen(command, stdout=self._log, stderr=subprocess.STDOUT, cwd=log_path.parent)
        while time.perf_counter() - started < timeout_s:
            if self.proc.poll() is not None:
                self._tail()
                raise RuntimeError(f"{command[0]} exited with {self.proc.returncode} before it was ready")
            try:
                with urllib.request.urlopen(health_url, timeout=5):  # noqa: S310 (127.0.0.1)
                    self.load_s = round(time.perf_counter() - started, 1)
                    log(f"{command[0]} ready after {self.load_s} s")
                    return
            except OSError:
                time.sleep(5)
        self.stop()
        raise RuntimeError(f"{command[0]} not ready after {timeout_s} s")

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
        time.sleep(5)  # let the GPU memory go


def vllm(work: Path, name: str, adapters: dict[str, str] | None = None) -> Server:
    return Server(st.vllm_command(adapters), f"http://127.0.0.1:{st.VLLM_PORT}/health", work / "logs" / f"{name}.log")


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


def evaluate(arm: str, sets: tuple[str, ...], repeats: int, data: Data, out: Path, task: str) -> dict[str, Any]:
    endpoint, shots = arm_for(arm)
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


def throughput(arm: str, data: Data, in_flight: int, n: int = 120) -> dict[str, Any]:
    endpoint, shots = arm_for(arm)
    examples = cs.examples(data.get("fewshot"))[:shots]
    msgs = [messages_for("dev_main", c, examples) for c in data.get("dev_main")[:n]]
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=in_flight) as pool:
        done = list(pool.map(lambda m: endpoint.complete(m, 128), msgs))
    wall = time.perf_counter() - started
    ok = sum(1 for c in done if not c.error)
    return {"arm": arm, "in_flight": in_flight, "requests": len(done), "ok": ok, "wall_s": round(wall, 2),
            "requests_per_hour": round(st.requests_per_hour(ok, wall), 1),
            "latency": st.latency_summary([c.latency_s for c in done])}  # fmt: skip


# ---------- training ----------


def train_seed(seed: int, data: Data, out: Path, work: Path, limit: int | None = None) -> dict[str, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from s15.train.config import load
    from s15.train.examples import build
    from s15.train.lora import train

    cfg = load(LORA_CONFIG)
    if (cfg.model_id, cfg.revision) != (st.MODEL_ID, st.REVISION):
        raise RuntimeError("configs/lora.toml names a different model than the registration")
    train_rows, dev_rows = data.get("train"), data.get("train_dev")
    if limit:  # probe only: a few steps to measure speed and memory; never a reported result
        train_rows, dev_rows = train_rows[:limit], dev_rows[: max(8, limit // 4)]
        cfg = dataclasses.replace(cfg, epochs=1)
    texts = data.eval_texts()
    train_ex, dev_ex = build(train_rows, texts), build(dev_rows, texts)
    tok = AutoTokenizer.from_pretrained(st.MODEL_ID, revision=st.REVISION)
    model = AutoModelForCausalLM.from_pretrained(st.MODEL_ID, revision=st.REVISION, dtype=torch.bfloat16)
    name = f"c{seed}" if not limit else "cprobe"
    tracer, provider = tracer_to_file(out / "train" / name / "spans.jsonl")
    metrics = train(model, tok, cfg, seed, train_ex, dev_ex, work / "adapters" / name, tracer, f"train-{name}")
    provider.shutdown()
    del model
    gc.collect()
    torch.cuda.empty_cache()
    run = Run(f"train-{name}", "C", "train", params=cfg.as_dict() | {"seed": seed, "limit": limit or 0},
              metrics={k: v for k, v in metrics.items() if k != "loss_curve"})  # fmt: skip
    run.artifacts["adapter_sha256"] = metrics["adapter_sha256"]
    run.finish(out / "train" / name, ROOT)
    (out / "train" / name / "loss_curve.json").write_text(json.dumps(metrics["loss_curve"]) + "\n", encoding="utf-8")
    if not limit:  # adapters come back (about 130 MB each); M5 pushes them to its pod
        pack = out / "adapters" / f"{name}.tgz"
        pack.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(pack, "w:gz") as tar:
            tar.add(work / "adapters" / name, arcname=name)
    log(f"train {name}: {metrics['optimizer_steps']} steps, loss {metrics['loss_first']} -> {metrics['loss_last']}, "
        f"{metrics['train_seconds']} s, peak {metrics['peak_gpu_mem_gb']} GB")  # fmt: skip
    return metrics


def merge_quantize(seed_name: str, work: Path, out: Path, required: bool) -> dict[str, Any]:
    import torch
    from transformers import AutoModelForCausalLM

    from s15.train.inprocess import merge

    base = AutoModelForCausalLM.from_pretrained(st.MODEL_ID, revision=st.REVISION, dtype=torch.bfloat16)
    merged = merge(base, work / "adapters" / seed_name, work / "merged")
    del base
    gc.collect()
    info: dict[str, Any] = {"adapter": seed_name, "merged": str(merged.name)}
    if not all(st.LLAMA_CPP.values()):
        if required:
            raise RuntimeError("llama.cpp is not pinned (amendment 002)")
        info["gguf"] = "skipped: llama.cpp not pinned yet (amendment 002)"
        log("merge: done; GGUF skipped until llama.cpp is pinned")
        return info
    raise RuntimeError("GGUF build is wired in with the llama.cpp pins (amendment 002)")


# ---------- tasks ----------


def run_task(task: str, work: Path, out: Path, inbox: Path, b_star: str) -> dict[str, Any]:
    plan = st.plan(task, b_star)
    if task != "m5" and any(s in st.HELDOUT_SETS for p in plan for s in p.case_sets):
        raise RuntimeError("held-out appears outside m5")
    report: dict[str, Any] = {"task": task, "steps": [], "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ")}
    data: Data | None = None
    dev_joint: dict[int, float] = {}
    for p in plan:
        t0 = time.perf_counter()
        entry: dict[str, Any] = {"step": p.name, "arm": p.arm}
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
        elif p.name == "serve_base_smoke":
            srv = vllm(work, "vllm-base")
            entry["load_s"] = srv.load_s
            try:
                entry["eval"] = evaluate_subset("B0", data, out, task, 5)
            finally:
                srv.stop()
        elif p.name == "train_tiny":
            entry["train"] = {k: v for k, v in train_seed(13, data, out, work, limit=32).items() if k != "loss_curve"}
        elif p.name == "serve_lora_smoke":
            srv = vllm(work, "vllm-lora", {"cprobe": str(work / "adapters" / "cprobe")})
            entry["load_s"] = srv.load_s
            try:
                entry["eval"] = evaluate_subset("Cprobe", data, out, task, 5)
            finally:
                srv.stop()
        elif p.name == "merge_quantize_smoke":
            entry["merge"] = merge_quantize("cprobe", work, out, required=False)
        elif p.name == "train":
            seed = int(p.arm[1:])
            entry["train"] = {k: v for k, v in train_seed(seed, data, out, work).items() if k != "loss_curve"}
        elif p.name == "eval" and p.arm in st.B_ARMS:
            srv = vllm(work, f"vllm-{p.arm}")
            try:
                entry["eval"] = evaluate(p.arm, p.case_sets, p.repeats, data, out, task)
            finally:
                srv.stop()
        elif p.name == "eval" and p.arm.startswith("C"):
            adapters = {f"c{s}": str(work / "adapters" / f"c{s}") for s in st.SEEDS}
            srv = vllm(work, f"vllm-{p.arm}", adapters)
            try:
                entry["eval"] = evaluate(p.arm, p.case_sets, p.repeats, data, out, task)
            finally:
                srv.stop()
            if task == "m4":
                n = len(data.get("dev_main"))
                dev_joint[int(p.arm[1:])] = entry["eval"]["dev_main/0"]["joint_exact"] / n
        elif p.name == "throughput":
            tp_adapters = (
                {f"c{s}": str(work / "adapters" / f"c{s}") for s in st.SEEDS} if p.arm.startswith("C") else None
            )
            srv = vllm(work, f"vllm-tp-{p.arm}", tp_adapters)
            try:
                entry["throughput"] = [throughput(p.arm, data, k) for k in (1, 8)]
            finally:
                srv.stop()
        elif p.name == "merge_quantize":
            seed = st.median_seed(dev_joint) if task == "m4" else json.loads(
                (ROOT / "results" / "m4" / "median_seed.json").read_text(encoding="utf-8"))["seed"]  # fmt: skip
            entry["median_seed"] = seed
            entry["merge"] = merge_quantize(f"c{seed}", work, out, required=True)
        elif p.name == "eval" and p.arm == "D":
            raise RuntimeError("arm D's server is wired in with the llama.cpp pins (amendment 002)")
        else:
            raise RuntimeError(f"no handler for step {p}")
        entry["seconds"] = round(time.perf_counter() - t0, 1)
        report["steps"].append(entry)
        (out / f"{task}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if task == "m4":
        adapters = {f"c{s}.tgz": sha256_file(out / "adapters" / f"c{s}.tgz") for s in st.SEEDS}
        (out / "adapters.json").write_text(json.dumps(adapters, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["ended_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / f"{task}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def evaluate_subset(arm: str, data: Data, out: Path, task: str, n: int) -> dict[str, Any]:
    """Probe only: a handful of dev requests to prove the endpoint answers in the contract. Never reported."""
    endpoint = (
        OpenAICompatArm(arm, "cprobe", "vllm", f"http://127.0.0.1:{st.VLLM_PORT}", timeout=120)
        if arm == "Cprobe"
        else arm_for(arm)[0]
    )
    folder = out / "runs" / f"{task}-{arm}"
    tracer, provider = tracer_to_file(folder / "spans.jsonl")
    recs = run_set(endpoint, "dev_main", data.get("dev_main")[:n], f"{task}-{arm}", 0, tracer, folder / "answers.jsonl")
    provider.shutdown()
    return {"n": len(recs), "valid": sum(r.valid for r in recs), "errors": sum(bool(r.error) for r in recs),
            "latency": st.latency_summary([r.latency_s for r in recs])}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--task", choices=("probe", "m4", "m5"), required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--inbox", type=Path, required=True)
    parser.add_argument("--b-star", default="")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    if set(MAIN_SETS) - {"dev_main", "dev_injection", "pii", *st.HELDOUT_SETS}:
        raise SystemExit("runner sets changed; check the plan")
    report = run_task(args.task, args.work, args.out, args.inbox, args.b_star)
    log(f"done: {len(report['steps'])} steps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
