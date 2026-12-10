"""Arm D after session m4s3r2 (owner decision N, ADR 0023): the GPU check reads what llama.cpp b13006 really prints,
the server logs come back with the results, the CPU fallback uses the pod's CPU share and stops early when it cannot
finish. The rehearsals run the real job code for session m4s3d with a stand-in llama-server process
(`tests/fake_llama_server.py`): the real `Server` starts it, reads its load log, checks it and keeps it. No socket is
opened (the test guard refuses even loopback): the health check reads the log, and the endpoint plays the requests
($0, no GPU, no network)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import time
from pathlib import Path

import pytest

from s15.arms import Completion
from s15.labels import SERVICES
from s15.pod import steps as st
from scripts import pod_job
from tests.fixtures import unique_text

ROOT = Path(__file__).resolve().parents[1]
FAKE = ROOT / "tests" / "fake_llama_server.py"
DEV_MAIN = 20  # invented dev_main cases in the rehearsals

# Lines as b13006 prints them with the threshold at 4 (formats from src/llama-model.cpp `load_tensors`, prefix from
# common/log.cpp); Qwen3-4B has 36 layers, so 37 with the output layer.
ON_GPU = """0.00.101.000 I load_tensors: offloading output layer to GPU
0.00.101.000 I load_tensors: offloading 36 repeating layers to GPU
0.00.101.000 I load_tensors: offloaded 37/37 layers to GPU
0.00.102.000 I load_tensors:        CUDA0 model buffer size =  2103.45 MiB
0.00.102.000 I load_tensors:   CPU_Mapped model buffer size =   303.75 MiB
"""


def test_the_gpu_check_needs_the_offload_line_and_cuda_buffers() -> None:
    assert st.all_on_gpu(ON_GPU) == (True, "offloaded 37/37 layers; CUDA model buffers 2103 of 2407 MiB")
    # b13006 at its default threshold (3): none of the load lines (session m4s3r2's case)
    assert st.all_on_gpu("0.00.001.000 I main: server is listening on http://127.0.0.1:8081\n")[0] is False
    partial = ON_GPU.replace("offloaded 37/37", "offloaded 20/37")
    assert st.all_on_gpu(partial) == (False, "offloaded 20/37 layers")
    # the offload line is printed from the requested count even when no device took the layers: buffers decide
    no_device = ON_GPU.replace("CUDA0 model buffer size =  2103.45", "CPU_Mapped model buffer size =  2103.45")
    ok, why = st.all_on_gpu(no_device)
    assert not ok and "CUDA model buffers hold 0 of" in why
    host_only = ON_GPU.replace("CUDA0 model", "CUDA_Host model")  # pinned host memory is not the GPU
    assert st.all_on_gpu(host_only)[0] is False
    assert st.model_buffers(ON_GPU) == {"CUDA0": 2103.45, "CPU_Mapped": 303.75}


def test_only_the_gpu_server_raises_the_log_threshold() -> None:
    gpu = st.llama_server_command("m.gguf", 6, "/x/llama-server", gpu_layers=99, verbosity=st.LLAMA_LOAD_LOG_VERBOSITY)
    assert gpu[-2:] == ["--verbosity", "4"] and st.LLAMA_LOAD_LOG_VERBOSITY == 4
    assert "--verbosity" not in st.llama_server_command("m.gguf", 4)


def test_cpu_share_reads_the_cgroup_quota() -> None:
    assert st.cpu_share("800000 100000", None, None, 48) == 8  # cgroup v2: 8 CPUs of 48 visible
    assert st.cpu_share("max 100000", None, None, 48) == 48  # no quota
    assert st.cpu_share("50000 100000", None, None, 48) == 1  # half a CPU: never below 1
    assert st.cpu_share("9600000 100000", None, None, 48) == 48  # never more than visible
    assert st.cpu_share(None, "400000", "100000", 48) == 4  # cgroup v1
    assert st.cpu_share(None, "-1", "100000", 48) == 48  # v1 without a quota
    assert st.cpu_share(None, None, None, 12) == 12
    with pytest.raises(ValueError):
        st.cpu_share(None, None, None, 0)


def test_the_pace_check_stops_only_what_cannot_finish() -> None:
    st.check_pace(None, 437, 1, 0.0, 100.0)  # nothing measured yet
    st.check_pace(400.0, 437, 1, 0.0, None)  # no stop time (laptop, tests)
    st.check_pace(0.2, 437, 1, 0.0, 100.0)  # 87.4 s needed, 100 s left
    with pytest.raises(st.WontFinish, match="437 requests left need at least 174800 s"):
        st.check_pace(400.0, 437, 1, 0.0, 3000.0)  # session m4s3r2's fallback, stopped after one request
    st.check_pace(1.0, 80, 8, 0.0, 11.0)  # 8 in flight: 10 s needed
    with pytest.raises(st.WontFinish):
        st.check_pace(1.0, 80, 1, 0.0, 11.0)


def test_the_kept_server_log_has_the_load_and_no_request_text() -> None:
    load = "0.00.001.000 I common_init: verbosity = 4\n" + ON_GPU
    rest = ("0.01.000.000 I srv  params_from_: request: guest Ana Pérez wants a late checkout\n"
            "0.01.000.100 I prompt eval time =      12.00 ms /   381 tokens (0.03 ms per token)\n"
            "0.01.000.200 I        eval time =      40.00 ms /    12 tokens (3.33 ms per token)\n"
            "0.01.000.300 W srv  update_slots: context shift disabled\n"
            "0.01.000.400 E srv  send_error: task failed\n")  # fmt: skip
    kept = st.server_log_to_keep(load + rest, len(load))
    assert kept.startswith(load) and "Ana" not in kept and "request:" not in kept
    assert "prompt eval time" in kept and "        eval time" in kept and " W srv" in kept and " E srv" in kept
    assert st.server_log_to_keep("crashed while loading\n", len("crashed while loading\n")) == "crashed while loading\n"


# ---------- rehearsal: the real job code for m4s3d against a stand-in llama-server ----------


class LogHealth:
    """llama-server answers /health only once it has loaded: here, once its log says it is listening."""

    def __init__(self, holder: dict) -> None:
        self.holder = holder

    def __call__(self, url: str, timeout: float) -> LogHealth:
        assert url.startswith("http://127.0.0.1:") and url.endswith("/health")
        log = self.holder["log"]
        if not (log.exists() and "server is listening" in log.read_text(encoding="utf-8", errors="replace")):
            raise OSError("not listening yet")
        return self

    def __enter__(self) -> LogHealth:
        return self

    def __exit__(self, *exc: object) -> None:
        pass


class PlayedEndpoint:
    """Arm D's endpoint, played: each request appends what b13006's server logs for it (the request at INFO, then
    its timing lines) to the running server's log, and takes `delay_s`."""

    provider, model = "llama.cpp", "d"

    def __init__(self, name: str, holder: dict, delay_s: float) -> None:
        self.name, self.holder, self.delay_s = name, holder, delay_s

    def worst_case_usd(self, messages, max_tokens) -> float:
        return 0.0

    def cost(self, c) -> float:
        return 0.0

    def complete(self, messages, max_tokens) -> Completion:
        with self.holder["log"].open("a", encoding="utf-8") as fh:
            fh.write(f"0.01.000.000 I srv  params_from_: request: {messages[-1]['content'][:60]}\n")
            fh.write("0.01.000.100 I prompt eval time =      12.00 ms /   381 tokens (    0.03 ms per token)\n")
            fh.write("0.01.000.200 I        eval time =      40.00 ms /    12 tokens (    3.33 ms per token)\n")
        time.sleep(self.delay_s)
        return Completion('{"service": "restaurant", "slots": {}}', 381, 12, self.delay_s, "stop")


def small_tgz(name: str) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        body = f"adapter {name}".encode()
        info = tarfile.TarInfo(f"{name}/adapter.txt")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    return buf.getvalue()


@pytest.fixture
def d_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Session m4s3d's job with its slow or external parts replaced: the repo root (a temporary one holding the
    records the job reads and the committed safety set, so the test needs nothing built or git-ignored), the data
    step (small invented case files), the input check (small adapter packs), the merge, the llama.cpp download and
    the CPU facts. The servers, the GPU check, the log copies, the pace check and the evaluation are the real code."""
    root = tmp_path / "repo"
    adapters = {f"c{s}.tgz": small_tgz(f"c{s}") for s in st.SEEDS}
    (root / "results" / "m4").mkdir(parents=True)
    (root / "results" / "m4" / "adapters.json").write_text(
        json.dumps({n: hashlib.sha256(b).hexdigest() for n, b in adapters.items()}), encoding="utf-8"
    )
    (root / "results" / "m4" / "median_seed.json").write_text(json.dumps({"seed": 13}), encoding="utf-8")
    (root / "data" / "safety").mkdir(parents=True)
    shutil.copy(ROOT / "data" / "safety" / "safety_cases.jsonl", root / "data" / "safety" / "safety_cases.jsonl")
    monkeypatch.setattr(pod_job, "ROOT", root)
    started: list[list[str]] = []
    holder: dict = {"log": tmp_path / "none.log", "delay_s": 0.0, "mode": "gpu"}
    real_sleep = time.sleep

    class Rewired(pod_job.Server):  # the real Server, running the stand-in instead of the binary
        def __init__(self, command, health_url, log_path, timeout_s=1500, env=None, keep=None) -> None:
            started.append(list(command))
            holder["log"] = log_path
            env = dict(os.environ) | (env or {}) | {"FAKE_LLAMA_MODE": holder["mode"]}
            super().__init__([sys.executable, str(FAKE), *command[1:]], health_url, log_path, timeout_s, env, keep)

    def data_step(work: Path) -> pod_job.Data:
        cases = work / "cases"
        cases.mkdir(parents=True, exist_ok=True)
        sizes = {"train": 5, "train_dev": 5, "fewshot": 5, "dev_main": DEV_MAIN, "dev_injection": 5, "pii": 5}
        for name, n in sizes.items():
            rows = [{"id": f"{name}{i}", "text": unique_text(i, name), "service": SERVICES[i % 5], "slots": {}}
                    for i in range(n)]  # fmt: skip
            (cases / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return pod_job.Data(work)

    checked: list[dict] = []
    merged: list[str] = []
    monkeypatch.setattr(pod_job, "Server", Rewired)
    monkeypatch.setattr(pod_job, "step_data", data_step)
    monkeypatch.setattr(pod_job.st, "check_inputs", lambda folder, expected: checked.append(dict(expected)))

    def merge(seed_name: str, work: Path) -> dict:
        merged.append(seed_name)
        return {"adapter": seed_name}

    monkeypatch.setattr(pod_job, "merge_quantize", merge)
    tools = pod_job.Llama(tmp_path, tmp_path / "q", tmp_path / "cpu-server", {}, tmp_path / "cuda-server", {})
    monkeypatch.setattr(pod_job, "llama", lambda work: tools)
    monkeypatch.setattr(pod_job, "pod_cpus", lambda: list(range(48)))
    monkeypatch.setattr(pod_job, "pod_cpu_share", lambda: 6)
    monkeypatch.setattr(pod_job.st, "pin_cpus", lambda cmd, cpus, n=4: list(cmd))  # no taskset on Windows
    monkeypatch.setattr(pod_job.urllib.request, "urlopen", LogHealth(holder))
    monkeypatch.setattr(pod_job, "arm_for", lambda arm: (PlayedEndpoint(arm, holder, holder["delay_s"]), 0))
    monkeypatch.setattr(pod_job.time, "sleep", lambda s: real_sleep(min(s, 0.2)))
    monkeypatch.delenv("S15_DEADLINE_EPOCH", raising=False)
    inbox = tmp_path / "in"
    inbox.mkdir()
    for name, body in adapters.items():
        (inbox / name).write_bytes(body)
    return {"started": started, "checked": checked, "merged": merged, "work": tmp_path / "work",
            "out": tmp_path / "out", "inbox": inbox, "holder": holder}  # fmt: skip


def test_rehearsal_m4s3d_arm_d_on_the_gpu(d_world, monkeypatch: pytest.MonkeyPatch) -> None:
    w = d_world
    w["holder"]["mode"] = "gpu"
    report = pod_job.run_task("m4s3d", w["work"], w["out"], w["inbox"], "")
    assert [s["step"] for s in report["steps"]] == ["data", "inputs", "merge_quantize", "eval", "latency"]
    assert w["checked"] and w["merged"] == ["c13"]  # the median seed from results/m4/median_seed.json
    d = report["steps"][3]
    assert d["backend"] == "cuda" and d["eval"]["dev_main/0"]["n"] == DEV_MAIN
    cuda, latency = w["started"]
    assert cuda[cuda.index("-t") + 1] == "6" and cuda[-2:] == ["--verbosity", "4"]
    assert latency[latency.index("-t") + 1] == "4" and "--verbosity" not in latency
    assert report["steps"][4]["latency"]["requests"] == min(DEV_MAIN, st.D_LATENCY_CASES)
    kept = (w["out"] / "logs" / "llama-d.log").read_text(encoding="utf-8")
    assert "offloaded 37/37 layers to GPU" in kept and "CUDA0 model buffer size" in kept
    assert "prompt eval time" in kept and "request:" not in kept  # timing lines back, request text not
    assert (w["out"] / "logs" / "llama-d-latency.log").exists()
    assert json.loads((w["out"] / "m4s3d.json").read_text(encoding="utf-8"))["ended_utc"]


def test_rehearsal_m4s3d_without_a_gpu_falls_back_then_stops_early(
    d_world, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """Session m4s3r2 again, on purpose: the CUDA build loads without a device. The check sees the buffers on the CPU,
    the fallback runs on the pod's CPU share, and the pace check stops it after one request instead of 1.6 h."""
    monkeypatch.setenv("S15_DEADLINE_EPOCH", str(time.time() + pod_job.STOP_BEFORE_S + 30))
    w = d_world
    w["holder"]["mode"] = "no-device"
    w["holder"]["delay_s"] = 0.5  # the other 77 requests (20 + 5 + 5 + 48 safety - 1) at 0.5 s cannot fit in 30 s
    argv = ["--task", "m4s3d", "--work", str(w["work"]), "--out", str(w["out"]), "--inbox", str(w["inbox"])]
    assert pod_job.main(argv) == 1
    out = capsys.readouterr().out
    assert "D: CUDA build load check: offloaded 37/37 layers but the CUDA model buffers hold 0 of 2407 MiB" in out
    assert "registered fallback: the CPU build on the pod's CPU share" in out
    assert "error: step stopped early, it cannot finish before the job's stop: 77 requests left" in out
    cuda, cpu = w["started"]
    assert cuda[-2:] == ["--verbosity", "4"]  # the load log was asked for, and it showed no GPU buffers
    assert cpu[cpu.index("-t") + 1] == "6" and cpu[cpu.index("-ngl") + 1] == "0"
    kept_cuda = (w["out"] / "logs" / "llama-d.log").read_text(encoding="utf-8")
    assert "offloaded 37/37 layers to GPU" in kept_cuda and "CUDA0" not in kept_cuda  # the evidence came back
    assert (w["out"] / "logs" / "llama-d-cpu.log").exists()
    answers = (w["out"] / "runs" / "m4s3d-D" / "answers.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(answers) == 1
