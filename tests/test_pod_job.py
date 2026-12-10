"""The in-pod job's bookkeeping with a fake endpoint (no GPU, no network): answers, spans, run records, guards."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import ClassVar

import pytest

from s15.arms import Completion
from s15.pod import steps as st
from s15.tracing import check_no_text, read_spans
from scripts import pod_job
from tests.fixtures import SERVICES, SLOTS, unique_text


class FakeArm:
    provider = "fake"

    def __init__(self, name: str) -> None:
        self.name = name
        self.model = "fake"

    def worst_case_usd(self, messages, max_tokens) -> float:
        return 0.0

    def complete(self, messages, max_tokens) -> Completion:
        return Completion('{"service": "restaurant", "slots": {}}', 10, 5, 0.01, "stop")

    def cost(self, c) -> float:
        return 0.0


def write_cases(folder: Path) -> list[dict]:
    folder.mkdir(parents=True)
    rows = [{"id": f"dm{i}", "text": unique_text(i, "dm"), "service": SERVICES[i % 5],
             "slots": {SLOTS[SERVICES[i % 5]][0]: ["x"]} if i % 5 else {}} for i in range(10)]  # fmt: skip
    (folder / "dev_main.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (folder / "fewshot.jsonl").write_text("\n".join(json.dumps(r) for r in rows[:5]) + "\n", encoding="utf-8")
    return rows


def test_evaluate_writes_answers_spans_and_run_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = write_cases(tmp_path / "work" / "cases")
    monkeypatch.setattr(pod_job, "arm_for", lambda arm: (FakeArm(arm), 5 if arm == "B5" else 0))
    data = pod_job.Data(tmp_path / "work")
    summary = pod_job.evaluate("B5", ("dev_main",), 2, data, tmp_path / "out", "m4")
    exact = sum(1 for r in rows if r["service"] == "restaurant" and not r["slots"])
    assert exact == 2  # rows 0 and 5: the count below is not vacuous
    assert summary == {f"dev_main/{k}": {"n": 10, "valid": 10, "errors": 0, "joint_exact": 2} for k in (0, 1)}
    folder = tmp_path / "out" / "runs" / "m4-B5"
    assert len((folder / "answers.jsonl").read_text(encoding="utf-8").splitlines()) == 20
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    assert run["params"]["shots"] == 5 and run["arm"] == "B5"
    check_no_text(read_spans(folder / "spans.jsonl"), [r["text"] for r in rows])


def test_job_refuses_heldout_outside_m5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sneaky = [st.Step("data"), st.Step("eval", "B0", ("heldout_main",))]
    monkeypatch.setattr(st, "plan", lambda task, b_star="": sneaky)
    with pytest.raises(RuntimeError, match="held-out"):
        pod_job.run_task("m4", tmp_path, tmp_path / "out", tmp_path / "in", "")


class FakeResp(io.BytesIO):
    def __enter__(self) -> FakeResp:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def test_release_files_must_match_their_pins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = b"llama" * 1000
    seen: list[str] = []

    def fake_open(req, timeout):
        seen.append(req.full_url)
        return FakeResp(payload)

    monkeypatch.setattr(pod_job.urllib.request, "urlopen", fake_open)
    good = tmp_path / "ok.tgz"
    pod_job.download_to("https://example.invalid/ok.tgz", good, len(payload), hashlib.sha256(payload).hexdigest())
    assert good.read_bytes() == payload
    bad = tmp_path / "bad.tgz"
    with pytest.raises(RuntimeError, match="not the pinned file"):
        pod_job.download_to("https://example.invalid/bad.tgz", bad, len(payload), "0" * 64)
    assert not bad.exists()  # a file that fails its pin is not left for anything to use
    with pytest.raises(RuntimeError, match="not the pinned file"):
        pod_job.download_to("https://example.invalid/b.tgz", bad, len(payload) + 1, hashlib.sha256(payload).hexdigest())


def test_builds_are_found_with_their_own_libraries(tmp_path: Path) -> None:
    (tmp_path / "cuda" / "build" / "bin").mkdir(parents=True)
    (tmp_path / "cuda" / "build" / "bin" / "llama-server").write_bytes(b"")
    (tmp_path / "cuda" / "build" / "bin" / "libggml-cuda.so").write_bytes(b"")
    (tmp_path / "cuda" / "lib").mkdir()
    (tmp_path / "cuda" / "lib" / "libcudart.so.13").write_bytes(b"")
    assert pod_job.find_binary(tmp_path / "cuda", "llama-server").name == "llama-server"
    with pytest.raises(RuntimeError, match="not in the cuda build"):
        pod_job.find_binary(tmp_path / "cuda", "llama-quantize")
    path = pod_job.lib_env(tmp_path / "cuda")["LD_LIBRARY_PATH"]  # ':'-joined (on Linux, the pod)
    assert path.startswith(str(tmp_path / "cuda" / "build" / "bin")) and str(tmp_path / "cuda" / "lib") in path


class FakeServer:
    """Logs as llama.cpp b13006 does: the load lines only with `--verbosity 4` (verification row 99)."""

    started: ClassVar[list[list[str]]] = []
    kept: ClassVar[list[Path | None]] = []
    cuda_layers = "37/37"

    def __init__(self, command, health_url, log_path, timeout_s=1500, env=None, keep=None) -> None:
        FakeServer.started.append(command)
        FakeServer.kept.append(keep)
        self.log_path, self.load_s, self.stopped = log_path, 1.0, False
        log_path.parent.mkdir(parents=True, exist_ok=True)
        text = "main: server is listening\n"
        if "--verbosity" in command and int(command[command.index("--verbosity") + 1]) >= 4:
            layers = FakeServer.cuda_layers if "99" in command else "0/37"
            text += f"load_tensors: offloaded {layers} layers to GPU\n"
            text += "load_tensors:        CUDA0 model buffer size =  2103.45 MiB\n"
        log_path.write_text(text, encoding="utf-8")

    def stop(self) -> None:
        self.stopped = True


def fake_tools(tmp_path: Path) -> pod_job.Llama:
    return pod_job.Llama(tmp_path, tmp_path / "q", tmp_path / "cpu-server", {}, tmp_path / "cuda-server", {})


def test_arm_d_servers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeServer.started, FakeServer.kept, FakeServer.cuda_layers = [], [], "37/37"
    monkeypatch.setattr(pod_job, "Server", FakeServer)
    monkeypatch.setattr(pod_job, "llama", lambda work: fake_tools(tmp_path))
    monkeypatch.setattr(pod_job, "pod_cpus", lambda: list(range(16)))
    monkeypatch.setattr(pod_job, "pod_cpu_share", lambda: 16)
    out = tmp_path / "out"
    _, backend = pod_job.d_quality_server(tmp_path, out, "d")
    assert backend == "cuda" and FakeServer.started[-1][0] == str(tmp_path / "cuda-server")
    assert FakeServer.kept[-1] == out / "logs" / "d.log"  # the server's log comes back with the results
    pod_job.llama_server(tmp_path, out, "lat", "cpu4")
    cmd = FakeServer.started[-1]
    assert cmd[:3] == ["taskset", "-c", "0,1,2,3"] and cmd[cmd.index("-t") + 1] == "4"
    assert cmd[3] == str(tmp_path / "cpu-server") and cmd[cmd.index("-ngl") + 1] == "0"


def test_arm_d_falls_back_to_the_cpu_build_when_cuda_misses_the_gpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    FakeServer.started, FakeServer.kept, FakeServer.cuda_layers = [], [], "0/37"  # started, no layer on the GPU
    monkeypatch.setattr(pod_job, "Server", FakeServer)
    monkeypatch.setattr(pod_job, "llama", lambda work: fake_tools(tmp_path))
    monkeypatch.setattr(pod_job, "pod_cpus", lambda: list(range(48)))
    monkeypatch.setattr(pod_job, "pod_cpu_share", lambda: 8)  # 48 visible, a quota of 8 (session m4s3r2's guess)
    _, backend = pod_job.d_quality_server(tmp_path, tmp_path / "out", "d")
    assert backend == "cpu-all" and len(FakeServer.started) == 2
    cmd = FakeServer.started[-1]
    assert cmd[0] == str(tmp_path / "cpu-server") and cmd[cmd.index("-t") + 1] == "8"


def test_arm_d_latency_refuses_a_pod_with_fewer_than_four_cpus_in_its_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    FakeServer.started = []
    monkeypatch.setattr(pod_job, "Server", FakeServer)
    monkeypatch.setattr(pod_job, "llama", lambda work: fake_tools(tmp_path))
    monkeypatch.setattr(pod_job, "pod_cpus", lambda: list(range(48)))
    monkeypatch.setattr(pod_job, "pod_cpu_share", lambda: 3)
    with pytest.raises(RuntimeError, match="needs 4 CPUs; the pod's share is 3"):
        pod_job.llama_server(tmp_path, tmp_path / "out", "lat", "cpu4")
    assert FakeServer.started == []


def test_pod_cpu_share_without_cgroup_files_is_the_visible_count(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pod_job, "pod_cpus", lambda: list(range(12)))
    monkeypatch.setattr(pod_job, "_read_or_none", lambda path: None)
    assert pod_job.pod_cpu_share() == 12
    files = {"/sys/fs/cgroup/cpu.max": "600000 100000"}
    monkeypatch.setattr(pod_job, "_read_or_none", lambda path: files.get(path))
    assert pod_job.pod_cpu_share() == 6


def test_a_paced_endpoint_stops_before_a_request_that_cannot_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    class Slow(FakeArm):
        def complete(self, messages, max_tokens) -> Completion:
            return Completion("{}", 1, 1, 400.0, "stop")

    paced = pod_job.Paced(Slow("D"), total=3, stop_at=1000.0)
    paced.clock = lambda: 0.0
    assert paced.name == "D" and paced.provider == "fake"  # everything else passes through
    paced.complete([], 8)  # nothing measured yet: the first request goes
    paced.complete([], 8)  # 2 left x 400 s = 800 s <= 1000 s
    with pytest.raises(st.WontFinish, match="1 requests left"):
        paced.clock = lambda: 700.0  # 1 x 400 s > 300 s left
        paced.complete([], 8)

    class WarmsUp(FakeArm):  # a slow first request (loading), then fast ones: the fastest decides, not the first
        times: ClassVar[list[float]] = [400.0, 1.0, 1.0]

        def complete(self, messages, max_tokens) -> Completion:
            return Completion("{}", 1, 1, WarmsUp.times.pop(0), "stop")

    warm = pod_job.Paced(WarmsUp("D"), total=3, stop_at=1000.0)
    warm.clock = lambda: 0.0
    warm.complete([], 8)
    warm.complete([], 8)
    warm.clock = lambda: 990.0  # 1 left x 1 s fits in 10 s; at the slowest (400 s) it would not
    warm.complete([], 8)
    monkeypatch.setenv("S15_DEADLINE_EPOCH", "5000")
    assert pod_job.job_stop_at() == 5000 - pod_job.STOP_BEFORE_S
    monkeypatch.delenv("S15_DEADLINE_EPOCH")
    assert pod_job.job_stop_at() is None


def test_arm_endpoints_stay_on_the_pod() -> None:
    for arm in ("B0", "B5", "C13", "D"):
        endpoint, _ = pod_job.arm_for(arm)
        assert endpoint.base_url.startswith("http://127.0.0.1:")
    assert pod_job.arm_for("B5")[1] == 5 and pod_job.arm_for("C42")[0].model == "c42"
    with pytest.raises(ValueError):
        pod_job.arm_for("Z")
