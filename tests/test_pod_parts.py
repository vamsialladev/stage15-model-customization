"""Pure parts of the GPU tooling: prices, Secure Cloud evidence, pod wrapper, task plans, preflight, data fetch."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from s15 import cases
from s15.data import fetch
from s15.ledger import Ledger
from s15.pod import job, preflight, steps
from s15.pod import runpod as rp

ROOT = Path(__file__).resolve().parents[1]

COMMIT = "b" * 40
TOKEN = "k" * 48
DEADLINE = 1_796_000_000


# ---------- runpod ----------


def test_price_comes_from_the_secure_listing_only() -> None:
    gpus = [{"id": "NVIDIA L4", "secureCloud": True, "securePricePerHr": 0.39, "communityPrice": 0.2}]
    assert rp.find_price(gpus, "NVIDIA L4") == 0.39
    assert rp.find_price({"gpus": gpus}, "NVIDIA L4") == 0.39
    with pytest.raises(rp.Refused, match="Secure Cloud right now"):
        rp.find_price([{"id": "NVIDIA L4", "secureCloud": False, "securePricePerHr": 0.39}], "NVIDIA L4")
    with pytest.raises(rp.Refused, match="no Secure Cloud price"):
        rp.find_price([{"id": "NVIDIA L4", "communityPrice": 0.2}], "NVIDIA L4")
    with pytest.raises(rp.Refused, match="not in the GPU listing"):
        rp.find_price([], "NVIDIA L4")
    with pytest.raises(rp.Refused, match="24 GB"):
        rp.find_price(gpus, "NVIDIA H100 80GB HBM3")


def test_cap_counts_spend_and_open_sessions(tmp_path: Path) -> None:
    led = Ledger(tmp_path / "l.jsonl")
    assert rp.check_cap(led, 0.0, 0.39, 2) == 0.78
    led.settle("gpu", led.reserve("gpu", 19.0), 19.0, step="s")
    assert rp.check_cap(led, 0.0, 0.39, 2) == 0.78
    with pytest.raises(rp.Refused, match="cap"):
        rp.check_cap(led, 0.5, 0.39, 2)
    with pytest.raises(rp.Refused):
        rp.check_cap(led, 0.0, 0.39, 9)  # longer than any session may run
    with pytest.raises(rp.Refused):
        rp.check_cap(led, 0.0, 0.0, 1)
    assert (
        rp.open_worst_case([{"worst_case_usd": 1.2, "ended_utc": None}, {"worst_case_usd": 5, "ended_utc": "x"}]) == 1.2
    )


def test_secure_evidence() -> None:
    assert rp.secure_evidence({"cloudType": "SECURE", "costPerHr": 9}, 0.39) == "cloudType SECURE"
    assert "equals" in rp.secure_evidence({"costPerHr": 0.39}, 0.39)
    for pod in ({"cloudType": "COMMUNITY"}, {"costPerHr": 0.2}, {}):
        with pytest.raises(rp.Refused):
            rp.secure_evidence(pod, 0.39)


def test_create_args_are_secure_pinned_and_keyless() -> None:
    env = job.pod_env(COMMIT, "probe", TOKEN, DEADLINE)
    args = rp.create_args("probe-1", "NVIDIA L4", "img@sha256:" + "0" * 64, "13.0", job.docker_args(), env)
    assert args[args.index("--cloud-type") + 1] == "SECURE"
    assert args[args.index("--name") + 1] == "s15-probe-1"
    assert not any("volume" in a for a in args)
    with pytest.raises(rp.Refused, match="digest"):
        rp.create_args("p", "NVIDIA L4", "img:latest", "13.0", "{}", env)
    with pytest.raises(rp.Refused, match="RunPod key"):
        rp.create_args("p", "NVIDIA L4", "img@sha256:" + "0" * 64, "13.0", "{}", {"RUNPOD_API_KEY": "x"})
    with pytest.raises(rp.Refused):
        rp.create_args("bad name!", "NVIDIA L4", "img@sha256:" + "0" * 64, "13.0", "{}", env)


def test_session_cost_and_crash_loop_and_proof() -> None:
    assert rp.session_cost(0.39, "2026-12-05T10:00:00+00:00", "2026-12-05T11:00:00+00:00") == 0.39
    assert rp.session_cost(0.39, "2026-12-05T10:00:00+00:00", "2026-12-05T10:00:01+00:00") == 0.0002
    assert not rp.crash_looping([10, 40, 70, 100])
    assert not rp.crash_looping([300, 10, 40])
    assert rp.crash_looping([300, 10, 400, 20])
    assert rp.proof([], [], "t")["clean"]
    assert not rp.proof([{"id": "x", "env": {"A": "secret"}}], [], "t")["clean"]
    assert "env" not in rp.proof([{"id": "x", "env": {"A": "secret"}}], [], "t")["pods"][0]


def test_ctl_refuses_without_a_key_and_masks_errors() -> None:
    with pytest.raises(rp.Refused):
        rp.Ctl(["x"], "")
    ctl = rp.Ctl([sys.executable, "-c", "import os,sys; sys.stderr.write(os.environ['RUNPOD_API_KEY']); sys.exit(3)"],
                 "rpa_SECRETSECRET")  # fmt: skip
    with pytest.raises(rp.Refused) as exc:
        ctl.run(["pod", "list"], {**os.environ, "RUNPOD_OTHER": "leak"})
    assert "rpa_SECRETSECRET" not in str(exc.value) and "[masked]" in str(exc.value)


def test_ctl_passes_only_its_own_runpod_variable() -> None:
    code = "import os,json; print(json.dumps(sorted(k for k in os.environ if k.upper().startswith('RUNPOD'))))"
    ctl = rp.Ctl([sys.executable, "-c", code], "rpa_K")
    assert ctl.run(["x"], {"RUNPOD_OTHER": "1", "SYSTEMROOT": "C:\\Windows", "PATH": ""}) == ["RUNPOD_API_KEY"]


# ---------- the in-pod wrapper ----------


def test_wrapper_script_checks_commit_and_task() -> None:
    s = job.script(COMMIT, "probe")
    assert f"git checkout -q {COMMIT}" in s and '"$(git rev-parse HEAD)" =' in s
    assert "-c $D/hold.txt" in s  # the image's torch / transformers / vLLM are held fixed
    with pytest.raises(ValueError):
        job.script("abc", "probe")
    with pytest.raises(ValueError):
        job.script(COMMIT, "train-everything")
    with pytest.raises(ValueError):
        job.script(COMMIT, "m5", ["--b-star", "B5; rm -rf /"])
    assert "--b-star B5" in job.script(COMMIT, "m5", ["--b-star", "B5"])


def test_wrapper_installs_git_before_cloning_and_logs_the_setup() -> None:
    """Probe-3: the pinned image has no git, so `git clone` failed at once (CLONE_OR_CHECKOUT_FAILED)."""
    s = job.script(COMMIT, "probe")
    assert job.ENSURE_GIT in s and s.index(job.ENSURE_GIT) < s.index("git clone")
    assert "command -v git" in job.ENSURE_GIT and "apt-get install" in job.ENSURE_GIT
    clone = next(line for line in s.splitlines() if "git clone" in line)
    assert ">> $S/setup.log 2>&1" in clone  # the reason for a failed clone is kept and served
    assert "setup.log" in job.FILES and '"/setup.log"' in job.SERVER
    from scripts import setup_dryrun

    assert setup_dryrun.wrapper_installs_git_when_missing(s)
    assert not setup_dryrun.wrapper_installs_git_when_missing(s.replace(job.ENSURE_GIT, ""))


def test_ensure_git_runs_apt_only_when_git_is_missing(tmp_path: Path) -> None:
    bash = shutil.which("bash")
    if not bash or sys.platform == "win32":
        pytest.skip("runs in CI (ubuntu)")
    stubs, serve = tmp_path / "bin", tmp_path / "serve"
    stubs.mkdir()
    serve.mkdir()
    for tool in ("chmod",):  # PATH is the stub folder only, so the runner's real git is hidden
        (stubs / tool).symlink_to(shutil.which(tool) or f"/usr/bin/{tool}")
    apt = stubs / "apt-get"  # "installs" a stub git into the PATH, as apt would into /usr/bin
    apt.write_text(f"#!/bin/sh\necho apt-get \"$@\"\nprintf '#!/bin/sh\\necho git version 9.9-stub\\n' "
                   f"> {stubs}/git\nchmod +x {stubs}/git\n")  # fmt: skip
    apt.chmod(0o755)
    env = {"PATH": str(stubs), "S": str(serve)}
    done = subprocess.run([bash, "-c", job.ENSURE_GIT], env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    log = (serve / "setup.log").read_text()
    assert "git is not in the image" in log and "apt-get install -y" in log and "git version 9.9-stub" in log
    # second run: git is there now, so apt is not called again
    (serve / "setup.log").unlink()
    subprocess.run([bash, "-c", job.ENSURE_GIT], env=env, capture_output=True, text=True, check=True)
    assert "apt-get" not in (serve / "setup.log").read_text()


def stop_guarded_lines(s: str) -> list[str]:
    return [line for line in s.splitlines() if line.lstrip().startswith(("st() ", "[ -e $D/stopped ] || tar"))]


def test_wrapper_leaves_status_and_archive_to_the_server_after_a_stop() -> None:
    """Owner decision G (b): once the server stopped the job, the dying job must not overwrite its summary archive
    or say "failed" over the server's "deadline"."""
    s = job.script(COMMIT, "probe")
    lines = stop_guarded_lines(s)
    assert len(lines) == 2 and all("[ -e $D/stopped ] ||" in line for line in lines)
    assert f'"{job.POD_DIR}/stopped"' in job.SERVER and f'"{job.POD_DIR}/out"' in job.SERVER  # same places


def test_wrapper_stop_guard_in_bash(tmp_path: Path) -> None:
    bash = shutil.which("bash")
    if not bash or sys.platform == "win32":
        pytest.skip("runs in CI (ubuntu)")
    (tmp_path / "serve").mkdir()
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.json").write_text("{}")
    head = f"D={tmp_path}; S=$D/serve; code=1\n" + "\n".join(stop_guarded_lines(job.script(COMMIT, "probe")))
    run = [bash, "-c", head + "\nst 'failed 1'\n"]
    subprocess.run(run, check=True, capture_output=True)
    assert (tmp_path / "serve" / "status").read_text().startswith("phase failed 1")  # no stop: the wrapper says it
    assert (tmp_path / "serve" / "results.tgz").exists()
    (tmp_path / "serve" / "status").write_text("phase deadline; stopped by the server\n")
    (tmp_path / "serve" / "results.tgz").write_bytes(b"server's archive")
    (tmp_path / "stopped").touch()
    subprocess.run(run, check=True, capture_output=True)
    assert (tmp_path / "serve" / "status").read_text().startswith("phase deadline")
    assert (tmp_path / "serve" / "results.tgz").read_bytes() == b"server's archive"


def test_pod_env_has_no_key_and_decodes() -> None:
    env = job.pod_env(COMMIT, "probe", TOKEN, DEADLINE)
    assert set(env) == {"S15_POD_SH", "S15_POD_SRV", "S15_POD_TOKEN", "S15_DEADLINE_EPOCH"}
    assert env["S15_DEADLINE_EPOCH"] == str(DEADLINE)
    assert base64.b64decode(env["S15_POD_SH"]).decode() == job.script(COMMIT, "probe")
    compile(base64.b64decode(env["S15_POD_SRV"]).decode(), "server", "exec")
    assert TOKEN not in job.docker_args()
    with pytest.raises(ValueError):
        job.pod_env(COMMIT, "probe", "short", DEADLINE)
    with pytest.raises(ValueError, match="deadline"):
        job.pod_env(COMMIT, "probe", TOKEN, 0)


def test_wrapper_script_is_valid_bash() -> None:
    bash = shutil.which("bash")
    if not bash or sys.platform == "win32":
        pytest.skip("bash -n runs in CI (ubuntu)")
    done = subprocess.run([bash, "-n"], input=job.script(COMMIT, "m4"), text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stderr


def test_phase_redact_and_error_lines() -> None:
    assert job.phase("phase done; 2026") == "done"
    assert job.phase("phase failed 97; 2026") == "failed"
    assert job.phase("phase nonsense; x") == ""
    text = f"key {TOKEN} api_key=abc123 hf_abcdefghijk rpa_ABCDEFGHIJK"
    red = job.redact(text, [TOKEN])
    assert TOKEN not in red and "abc123" not in red and "hf_abcdefghijk" not in red and "rpa_ABC" not in red
    assert job.error_lines("ok\nTraceback x\nfine\nJOB_EXIT 1") == ["Traceback x", "JOB_EXIT 1"]


class FakeSocket:
    def __init__(self, data: bytes) -> None:
        self._in = io.BytesIO(data)
        self.out = io.BytesIO()

    def makefile(self, mode: str, *args: object, **kwargs: object) -> io.BytesIO:
        return self._in

    def sendall(self, data: bytes) -> None:
        self.out.write(data)


def server_handler(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("S15_POD_TOKEN", TOKEN)
    monkeypatch.setenv("S15_SERVE_DIR", str(tmp_path / "serve"))
    monkeypatch.setenv("S15_IN_DIR", str(tmp_path / "in"))
    (tmp_path / "serve").mkdir()
    (tmp_path / "serve" / "status").write_text("phase done; x", encoding="utf-8")
    ns = server_namespace()

    def request(raw: bytes) -> bytes:
        sock = FakeSocket(raw)
        ns["Handler"](sock, ("127.0.0.1", 1), None)
        return sock.out.getvalue()

    request.ns = ns  # type: ignore[attr-defined]
    return request


def server_namespace() -> dict:
    source = job.SERVER.rsplit("\nmain()", 1)[0]  # everything but starting the server
    assert "serve_forever" in source and not source.rstrip().endswith("main()")
    ns: dict[str, object] = {}
    exec(compile(source, "server", "exec"), ns)  # noqa: S102 - our own server source, under test
    return ns


class FakeDelete:
    """Stands in for RunPod's API inside the pod: answers each DELETE with the next status."""

    def __init__(self, *codes: int) -> None:
        self.codes = list(codes)
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, req, timeout):
        import urllib.error

        self.calls.append((req.get_method(), req.full_url, req.headers.get("Authorization")))
        code = self.codes.pop(0)
        if code >= 400:
            raise urllib.error.HTTPError(req.full_url, code, "no", {}, None)
        return _Ctx(type("Resp", (), {"status": code})())


class _Ctx:
    def __init__(self, resp) -> None:
        self.resp = resp

    def __enter__(self):
        return self.resp

    def __exit__(self, *a) -> bool:
        return False


def test_self_delete_uses_the_pods_own_key_and_logs_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = server_handler(tmp_path, monkeypatch)
    ns = request.ns
    monkeypatch.setenv("RUNPOD_POD_ID", "pod123")
    monkeypatch.setenv("RUNPOD_API_KEY", "podscopedKEY999")
    killed: list[list[str]] = []
    ns["RUN"] = lambda argv, check: killed.append(argv)
    fake = FakeDelete(404, 204)  # first address unknown, the second deletes
    ns["OPEN"] = fake
    assert ns["self_delete"]("in-pod deadline reached") is True
    assert [c[1] for c in fake.calls] == [
        "https://api.runpod.io/v2/pods/pod123",
        "https://rest.runpod.io/v1/pods/pod123",
    ]
    assert all(c[0] == "DELETE" and c[2] == "Bearer podscopedKEY999" for c in fake.calls)
    assert any("scripts/pod_job.py" in a for a in killed)  # the job is stopped first
    log = (tmp_path / "serve" / "selfdelete.log").read_text(encoding="utf-8")
    assert "-> 404" in log and "-> 204" in log and "podscopedKEY999" not in log
    assert (tmp_path / "serve" / "status").read_text(encoding="utf-8").startswith("phase deadline")


def test_self_delete_without_a_pod_key_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ns = server_handler(tmp_path, monkeypatch).ns
    monkeypatch.delenv("RUNPOD_API_KEY", raising=False)
    monkeypatch.delenv("RUNPOD_POD_ID", raising=False)
    ns["RUN"] = lambda argv, check: None
    ns["OPEN"] = FakeDelete()
    assert ns["self_delete"]("x") is False
    assert "cannot delete itself" in (tmp_path / "serve" / "selfdelete.log").read_text(encoding="utf-8")
    monkeypatch.setenv("RUNPOD_POD_ID", "p")
    monkeypatch.setenv("RUNPOD_API_KEY", "k")
    ns["OPEN"] = FakeDelete(403, 403)  # the key may not delete: both addresses refuse, recorded
    assert ns["self_delete"]("x") is False
    assert (tmp_path / "serve" / "selfdelete.log").read_text(encoding="utf-8").count("-> 403") == 2


def deadline_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, summary: str | None):
    """A server whose deadline has already passed, with the job's live summary (or none) in out/."""
    monkeypatch.setenv("S15_OUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("S15_STOP_MARK", str(tmp_path / "stopped"))
    (tmp_path / "out").mkdir()
    if summary is not None:
        (tmp_path / "out" / "summary.json").write_text(summary, encoding="utf-8")
    request = server_handler(tmp_path, monkeypatch)
    ns = request.ns
    ran: list[list[str]] = []
    ns["RUN"] = lambda argv, check: ran.append(argv)
    fired: list[str] = []
    ns["self_delete"] = fired.append
    return request, ns, ran, fired


def test_in_pod_deadline_stops_the_job_saves_the_summary_then_deletes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Owner decision G (b): at T-8 min stop the job, finalise the summary, pack, wait for the fetch, then delete."""
    import time

    assert job.STOP_BEFORE_S == 480 and job.FETCH_WAIT_S == 300  # the declared times
    _, ns, ran, fired = deadline_server(tmp_path, monkeypatch, '{"task": "probe", "steps": {"data": 1.5}}')
    assert ns["STOP_BEFORE"] == 480 and ns["FETCH_WAIT"] == 300
    ns["FETCH_WAIT"] = 0.2  # nobody fetches in this test
    monkeypatch.setenv("S15_DEADLINE_EPOCH", str(time.time() + 480 - 1))  # T-8 min has just passed
    thread = ns["start_deadline"]()
    thread.join(timeout=5)
    assert fired == ["in-pod deadline reached, results not fetched"]
    assert (tmp_path / "stopped").exists()  # the wrapper now leaves status and archive alone
    final = json.loads((tmp_path / "out" / "summary.json").read_text(encoding="utf-8"))
    assert final["task"] == "probe" and final["steps"] == {"data": 1.5}  # the job's own numbers are kept
    assert final["stopped"]["reason"].startswith("in-pod deadline: job stopped 8 min before")
    assert any(a[:2] == ["pkill", "-TERM"] and "scripts/pod_job.py" in a for a in ran)
    pack = [a for a in ran if a[0] == "tar"]
    assert pack == [["tar", "-C", str(tmp_path / "out"), "--exclude=./adapters", "-czf",
                     str(tmp_path / "serve" / "results.tgz"), "."]]  # fmt: skip
    assert ran.index(pack[0]) > max(i for i, a in enumerate(ran) if a[0] == "pkill")  # packed after the stop
    assert (tmp_path / "serve" / "status").read_text(encoding="utf-8").startswith("phase deadline")
    assert "waiting up to" in (tmp_path / "serve" / "selfdelete.log").read_text(encoding="utf-8")
    monkeypatch.setenv("S15_DEADLINE_EPOCH", "0")
    assert ns["start_deadline"]() is None


def test_in_pod_deadline_deletes_early_once_the_results_are_fetched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    request, ns, _, fired = deadline_server(tmp_path, monkeypatch, None)  # the job never wrote a summary
    ns["RUN"] = lambda argv, check: (
        (tmp_path / "serve" / "results.tgz").write_bytes(b"tgz") if argv[0] == "tar" else None
    )
    auth = f"Authorization: Bearer {TOKEN}\r\n"
    assert b" 200 " in request(f"GET /results.tgz HTTP/1.1\r\n{auth}\r\n".encode())  # empty: nothing packed yet
    assert not ns["FETCHED"].is_set()  # a fetch before the stop does not count
    ns["FETCH_WAIT"] = 30  # long: only the fetch can end the wait inside this test's time
    monkeypatch.setenv("S15_DEADLINE_EPOCH", str(time.time() + 480 - 1))
    started = time.monotonic()
    thread = ns["start_deadline"]()
    for _ in range(100):
        if ns["STOPPING"].is_set() and (tmp_path / "serve" / "results.tgz").exists():
            break
        time.sleep(0.02)
    assert b"tgz" in request(f"GET /results.tgz HTTP/1.1\r\n{auth}\r\n".encode())
    thread.join(timeout=5)
    assert fired == ["results fetched after the stop"] and time.monotonic() - started < 10
    final = json.loads((tmp_path / "out" / "summary.json").read_text(encoding="utf-8"))
    assert final["note"] == "the job wrote no summary" and "stopped" in final
    live = request(f"GET /summary.json HTTP/1.1\r\n{auth}\r\n".encode())
    assert b" 200 " in live and b'"stopped"' in live  # served from out/, live


def test_selfdelete_trigger_needs_the_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    request = server_handler(tmp_path, monkeypatch)
    fired: list[str] = []
    request.ns["self_delete"] = fired.append
    assert b" 401 " in request(b"POST /selfdelete HTTP/1.1\r\nContent-Length: 0\r\n\r\n")
    auth = f"Authorization: Bearer {TOKEN}\r\nContent-Length: 0\r\n"
    assert b" 404 " in request(f"POST /other HTTP/1.1\r\n{auth}\r\n".encode())
    assert fired == []
    assert b" 202 " in request(f"POST /selfdelete HTTP/1.1\r\n{auth}\r\n".encode())
    for _ in range(50):
        if fired:
            break
        time.sleep(0.05)
    assert fired == ["self-delete test from the laptop"]


def test_file_server_needs_the_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = server_handler(tmp_path, monkeypatch)
    assert b" 401 " in request(b"GET /status HTTP/1.1\r\nHost: x\r\n\r\n")
    assert b" 401 " in request(b"GET /status HTTP/1.1\r\nAuthorization: Bearer wrong\r\n\r\n")
    ok = request(f"GET /status HTTP/1.1\r\nAuthorization: Bearer {TOKEN}\r\n\r\n".encode())
    assert b" 200 " in ok and ok.endswith(b"phase done; x")
    assert b" 404 " in request(f"GET /etc/passwd HTTP/1.1\r\nAuthorization: Bearer {TOKEN}\r\n\r\n".encode())


def test_file_server_serves_each_adapter_on_its_own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Owner decision H (b): a packed adapter is fetched by itself as soon as it exists, with the token only; it is
    left out of results.tgz (wrapper and in-pod stop alike)."""
    monkeypatch.setenv("S15_OUT_DIR", str(tmp_path / "out"))
    (tmp_path / "out" / "adapters").mkdir(parents=True)
    (tmp_path / "out" / "adapters" / "c13.tgz").write_bytes(b"adapter-bytes")
    request = server_handler(tmp_path, monkeypatch)
    auth = f"Authorization: Bearer {TOKEN}\r\n"
    got = request(f"GET /adapters/c13.tgz HTTP/1.1\r\n{auth}\r\n".encode())
    assert b" 200 " in got and got.endswith(b"adapter-bytes") and b"application/gzip" in got
    assert b" 401 " in request(b"GET /adapters/c13.tgz HTTP/1.1\r\n\r\n")
    for bad in ("/adapters/../status", "/adapters/x13.tgz", "/adapters/c13.tgz.part", "/adapters/"):
        assert b" 404 " in request(f"GET {bad} HTTP/1.1\r\n{auth}\r\n".encode()), bad
    assert b"Content-Length: 0" in request(f"GET /adapters/c42.tgz HTTP/1.1\r\n{auth}\r\n".encode())  # not yet
    wrapper = job.script("a" * 40, "m4s1")
    assert "tar -C $D/out --exclude=./adapters -czf $S/results.tgz ." in wrapper


def test_file_server_upload_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = server_handler(tmp_path, monkeypatch)
    auth = f"Authorization: Bearer {TOKEN}\r\n"
    put = f"PUT /in/c13.tgz HTTP/1.1\r\n{auth}Content-Length: 3\r\n\r\nabc".encode()
    assert b" 201 " in request(put)
    assert (tmp_path / "in" / "c13.tgz").read_bytes() == b"abc"
    assert b" 401 " in request(b"PUT /in/x.tgz HTTP/1.1\r\nContent-Length: 1\r\n\r\nx")
    assert b" 400 " in request(f"PUT /in/../x HTTP/1.1\r\n{auth}Content-Length: 1\r\n\r\nx".encode())
    assert b" 400 " in request(f"PUT /in/Bad HTTP/1.1\r\n{auth}Content-Length: 1\r\n\r\nx".encode())
    assert b" 400 " in request(f"PUT /in/short.tgz HTTP/1.1\r\n{auth}Content-Length: 9\r\n\r\nab".encode())
    assert not (tmp_path / "in" / "short.tgz").exists()


# ---------- task plans ----------


def test_m4_runs_the_baseline_before_any_training() -> None:
    names = [(s.name, s.arm) for s in steps.plan("m4")]
    first_train = names.index(("train", "C13"))
    assert names.index(("eval", "B0")) < first_train and names.index(("eval", "B5")) < first_train
    assert names[0] == ("data", "")


def test_m4_sessions_keep_the_registered_order() -> None:
    """Owner decision H (ADR 0019): M4 in three sessions cut from the m4 plan; nothing added, dropped or reordered."""
    whole = [(s.name, s.arm) for s in steps.plan("m4")][1:]
    parts = [[(s.name, s.arm) for s in steps.plan(t)] for t in steps.M4_SESSIONS]
    assert all(p[0] == ("data", "") for p in parts)  # every session rebuilds and checks the data first
    assert [x for p in parts for x in p[1:] if x != ("inputs", "")] == whole
    assert parts[0][1:] == [("eval", "B0"), ("eval", "B5"), ("throughput", "B0"), ("train", "C13")]
    assert parts[1][1:] == [("train", "C42")] and parts[2][1:] == [("train", "C1234")]  # one seed each (owner)
    assert parts[3][1] == ("inputs", "") and ("inputs", "") not in parts[0] + parts[1] + parts[2]
    assert steps.trained_in("m4s1") == ["C13"] and steps.trained_in("m4s2a") == ["C42"]
    assert steps.trained_in("m4s2b") == ["C1234"]
    assert steps.trained_in("m4s3") == [] and steps.trained_in("probe") == []
    assert set(steps.M4_SESSIONS) <= set(job.TASKS)


def test_arm_d_only_session_is_session_three_from_the_merge_on() -> None:
    """Owner decision N: m4s3d repeats nothing m4s3r2 measured and adds nothing; the merge needs its inputs."""
    whole = [(s.name, s.arm) for s in steps.plan("m4")]
    d_only = [(s.name, s.arm) for s in steps.plan(steps.M4_ARM_D_ONLY)]
    assert d_only == [("data", ""), ("inputs", ""), ("merge_quantize", ""), ("eval", "D"), ("latency", "D")]
    assert d_only[2:] == whole[whole.index(("merge_quantize", "")) :]
    assert steps.M4_ARM_D_ONLY in job.TASKS and steps.M4_ARM_D_ONLY not in steps.M4_SESSIONS
    assert steps.trained_in(steps.M4_ARM_D_ONLY) == []
    assert not any(set(s.case_sets) & set(steps.HELDOUT_SETS) for s in steps.plan(steps.M4_ARM_D_ONLY))


def test_median_seed_scores_raw_answers_not_the_pods_counts(tmp_path: Path) -> None:
    from scripts import median_seed

    cases = [{"id": f"dm{i}", "text": f"case {i}", "service": "hotel", "slots": {}} for i in range(10)]
    (tmp_path / "data" / "cases").mkdir(parents=True)
    (tmp_path / "data" / "cases" / "dev_main.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8"
    )
    runs = []
    for seed, right in ((13, 7), (42, 5), (1234, 9)):  # median: C13
        folder = tmp_path / f"C{seed}"
        folder.mkdir()
        rows = [{"answer": json.dumps({"service": "hotel" if i < right else "taxi", "slots": {}}), "arm": f"C{seed}",
                 "case_id": c["id"], "case_set": "dev_main", "cost_usd": 0.0, "error": "", "finish_reason": "stop",
                 "input_tokens": 1, "latency_s": 0.1, "output_tokens": 1, "repeat": 0, "run_id": f"r-C{seed}",
                 "valid": True} for i, c in enumerate(cases)]  # fmt: skip
        (folder / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        (folder / "run.json").write_text(json.dumps({"metrics": {"dev_main/0": {"joint_exact": 10}}}), encoding="utf-8")
        runs.append(folder)
    rec = median_seed.record(runs, tmp_path)
    assert rec["seed"] == 13  # from the answers; the run records' own (wrong) counts are never read
    assert {k: v["joint_exact"] for k, v in rec["dev_main"].items()} == {"C13": 7, "C42": 5, "C1234": 9}
    with pytest.raises(SystemExit, match="appears twice"):
        median_seed.record(runs[:1] * 2, tmp_path)


@pytest.mark.skipif(
    not (ROOT / "data" / "cases" / "dev_main.jsonl").exists() or not (ROOT / "results" / "pod").exists(),
    reason="needs the built dev cases (scripts/build_data.py, git-ignored) and the fetched runs: on the laptop",
)
def test_the_median_seed_record_comes_from_the_scored_dev_runs() -> None:
    """results/m4/median_seed.json (read by the pod in m4s3d and M5) equals a fresh scoring of m4s3r2's C runs."""
    from scripts import median_seed

    runs = [ROOT / "results" / "pod" / "m4s3r2" / "runs" / f"m4s3-C{s}" for s in steps.SEEDS]
    rec = median_seed.record(runs, ROOT)
    assert rec["seed"] == 13
    assert {k: v["joint_exact"] for k, v in rec["dev_main"].items()} == {"C13": 270, "C42": 268, "C1234": 274}
    committed = json.loads((ROOT / "results" / "m4" / "median_seed.json").read_text(encoding="utf-8"))
    assert committed["seed"] == rec["seed"]
    assert {k: v["joint_exact"] for k, v in committed["dev_main"].items()} == {"C13": 270, "C42": 268, "C1234": 274}


def test_probe_is_a_measurement_not_the_job() -> None:
    """Owner decision G (c): the data step, then one timed slice of the registered LoRA config; nothing else."""
    assert [(s.name, s.arm) for s in steps.plan("probe")] == [("data", ""), ("train_slice", "C13")]
    assert (steps.SLICE_STEPS, steps.SLICE_SECONDS, steps.SLICE_DEV_ROWS) == (50, 600, 160)  # declared before 3c


def test_heldout_only_in_m5() -> None:
    for task in ("probe", "m4", *steps.M4_SESSIONS):
        assert not any(set(s.case_sets) & set(steps.HELDOUT_SETS) for s in steps.plan(task))
    m5 = steps.plan("m5", "B5")
    assert all(not s.case_sets or set(s.case_sets) == set(steps.HELDOUT_SETS) for s in m5)
    assert not any(s.name == "train" for s in m5)
    with pytest.raises(ValueError):
        steps.plan("m5")
    with pytest.raises(ValueError):
        steps.plan("m6")


def test_m4_measures_arm_d_latency_after_its_quality_run() -> None:
    names = [(s.name, s.arm) for s in steps.plan("m4")]
    assert names[-3:] == [("merge_quantize", ""), ("eval", "D"), ("latency", "D")]
    assert not any(s.name == "latency" for s in steps.plan("m5", "B0"))  # latency is measured on dev, in M4


def test_llama_cpp_pins_match_amendment_002() -> None:
    text = (ROOT / "prereg" / "amendment-002-llama-cpp-and-d-latency.md").read_text(encoding="utf-8")
    assert steps.LLAMA_CPP["tag"] in text and steps.LLAMA_CPP["commit"] in text
    for name, size, digest in steps.LLAMA_CPP_BUILDS.values():
        assert name in text and digest in text and f"{size:,}" in text
    pins = (ROOT / "prereg" / "pins.sha256").read_text(encoding="utf-8")
    amendment = ROOT / "prereg" / "amendment-002-llama-cpp-and-d-latency.md"
    assert f"{hashlib.sha256(amendment.read_bytes()).hexdigest()}  prereg/{amendment.name}" in pins


def test_llama_cpp_commands() -> None:
    url = steps.llama_release_url("llama-b13006-bin-ubuntu-x64.tar.gz")
    assert url == "https://github.com/ggml-org/llama.cpp/releases/download/b13006/llama-b13006-bin-ubuntu-x64.tar.gz"
    with pytest.raises(ValueError, match="pinned"):
        steps.llama_release_url("llama-b9999-bin-ubuntu-x64.tar.gz")
    conv = steps.convert_command("python3", "/s", "/m", "/o.gguf")
    assert conv[1] == "/s/convert_hf_to_gguf.py" and conv[conv.index("--outtype") + 1] == "bf16"
    assert steps.quantize_command("/q", "/in", "/out", 16) == ["/q", "/in", "/out", "Q4_K_M", "16"]


def test_arm_d_latency_is_pinned_to_four_cores() -> None:
    pinned = steps.pin_cpus(["llama-server", "-t", "4"], [7, 0, 3, 1, 2, 5])
    assert pinned[:3] == ["taskset", "-c", "0,1,2,3"] and pinned[3:] == ["llama-server", "-t", "4"]
    with pytest.raises(ValueError, match="needs 4 CPUs"):
        steps.pin_cpus(["llama-server"], [0, 1, 2])


def test_gpu_offload_is_read_from_the_load_log() -> None:
    log = "llama_model_load: ...\nload_tensors: offloaded 37/37 layers to GPU\nserver is listening\n"
    assert steps.gpu_offload(log) == (37, 37)
    assert steps.gpu_offload("load_tensors: offloaded 0/37 layers to GPU") == (0, 37)
    assert steps.gpu_offload("CPU only build") is None


def test_median_seed_and_ties() -> None:
    assert steps.median_seed({13: 0.80, 42: 0.90, 1234: 0.70}) == 13
    assert steps.median_seed({13: 0.90, 42: 0.80, 1234: 0.80}) == 42
    assert steps.median_seed({13: 0.8, 42: 0.8, 1234: 0.8}) == 13
    with pytest.raises(ValueError):
        steps.median_seed({13: 0.8, 42: 0.9})


def test_rebuild_and_inputs_must_match(tmp_path: Path) -> None:
    steps.same_bytes(b"a", b"a", "manifest")
    with pytest.raises(ValueError, match="not the registered data"):
        steps.same_bytes(b"a", b"b", "manifest")
    (tmp_path / "c13.tgz").write_bytes(b"x")
    steps.check_inputs(tmp_path, {"c13.tgz": hashlib.sha256(b"x").hexdigest()})
    with pytest.raises(ValueError, match="M4"):
        steps.check_inputs(tmp_path, {"c13.tgz": "0" * 64})
    with pytest.raises(ValueError, match="uploaded"):
        steps.check_inputs(tmp_path, {"c42.tgz": "0" * 64})


def test_server_commands() -> None:
    base = steps.vllm_command()
    assert base[:3] == ["vllm", "serve", steps.MODEL_ID] and steps.REVISION in base and "--enable-lora" not in base
    assert base[base.index("--host") + 1] == "127.0.0.1"  # never reachable from outside the pod
    lora = steps.vllm_command({"c42": "/a/c42", "c13": "/a/c13"})
    assert lora[-2:] == ["c13=/a/c13", "c42=/a/c42"]
    llama = steps.llama_server_command("m.gguf", 4)
    assert llama[llama.index("-t") + 1] == "4" and llama[llama.index("-ngl") + 1] == "0"
    assert llama[llama.index("--host") + 1] == "127.0.0.1"
    gpu = steps.llama_server_command("m.gguf", 8, "/x/llama-server", gpu_layers=99)
    assert gpu[0] == "/x/llama-server" and gpu[gpu.index("-ngl") + 1] == "99"
    with pytest.raises(ValueError):
        steps.llama_server_command("m.gguf", 0)
    assert steps.requests_per_hour(10, 36) == 1000
    assert steps.latency_summary([1, 2, 3, 4]) == {"n": 4, "p50": 2, "p95": 4, "mean": 2.5}


# ---------- preflight ----------


def test_env_file_reading_and_preflight_prints_no_value(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text('# c\nRUNPOD_API_KEY="rpa_abc"\n\nS15_POD_TOKEN=' + TOKEN + "\n", encoding="utf-8")
    values = preflight.read_env_file(env)
    assert values == {"RUNPOD_API_KEY": "rpa_abc", "S15_POD_TOKEN": TOKEN}
    lines, ready = preflight.check(values, env_ignored=True, ctl_ok=True)
    assert ready and lines[-1] == "READY"
    assert not any("rpa_abc" in ln or TOKEN in ln for ln in lines)
    assert not preflight.check(values, env_ignored=False, ctl_ok=True)[1]
    assert not preflight.check({"RUNPOD_API_KEY": "x", "S15_POD_TOKEN": "short"}, True, True)[1]
    assert not preflight.check({}, True, True)[1]
    assert preflight.read_env_file(tmp_path / "missing") == {}


def test_runpodctl_install_checks_the_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import get_runpodctl

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("runpodctl.exe", b"binary")
    data = buf.getvalue()
    with pytest.raises(SystemExit, match="pinned"):
        get_runpodctl.install(data, tmp_path)
    monkeypatch.setattr(get_runpodctl, "RUNPODCTL_ZIP_SHA256", hashlib.sha256(data).hexdigest())
    get_runpodctl.install(data, tmp_path)
    assert preflight.runpodctl_ok(tmp_path / "runpodctl.exe", tmp_path / "runpodctl.exe.sha256")
    (tmp_path / "runpodctl.exe").write_bytes(b"swapped")
    assert not preflight.runpodctl_ok(tmp_path / "runpodctl.exe", tmp_path / "runpodctl.exe.sha256")


def test_set_env_secret_generate_then_off(tmp_path: Path) -> None:
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        pytest.skip("PowerShell not installed")
    script = Path(__file__).resolve().parents[1] / "scripts" / "set_env_secret.ps1"
    env = tmp_path / ".env"
    env.write_text("OTHER=1\n", encoding="utf-8")
    base = [shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    on = subprocess.run([*base, "-Name", "S15_POD_TOKEN", "-Generate", "-EnvFile", str(env)],
                        capture_output=True, text=True, check=True)  # fmt: skip
    assert on.stdout.strip() == "set S15_POD_TOKEN in .env"
    value = preflight.read_env_file(env)["S15_POD_TOKEN"]
    assert len(value) == 48 and value not in on.stdout
    off = subprocess.run([*base, "-Name", "S15_POD_TOKEN", "-Off", "-EnvFile", str(env)],
                         capture_output=True, text=True, check=True)  # fmt: skip
    assert off.stdout.strip() == "removed S15_POD_TOKEN from .env"
    assert preflight.read_env_file(env) == {"OTHER": "1"}


# ---------- data sources and cases ----------


def test_sources_are_https_and_pinned() -> None:
    srcs = fetch.sources()
    assert len(srcs) == 23 and all(s.url.startswith("https://") and len(s.sha256) == 64 for s in srcs)
    assert len({s.relpath for s in srcs}) == 23


def test_fetch_checks_every_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    one = fetch.Source("https://example.test/a", "x/a.json", hashlib.sha256(b"good").hexdigest())
    monkeypatch.setattr(fetch, "sources", lambda: [one])
    assert fetch.fetch_all(tmp_path, lambda url: b"good") == ["x/a.json"]
    assert fetch.fetch_all(tmp_path, lambda url: b"never called") == []
    (tmp_path / "x" / "a.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="on disk"):
        fetch.fetch_all(tmp_path, lambda url: b"good")
    (tmp_path / "x" / "a.json").unlink()
    with pytest.raises(ValueError, match="downloaded"):
        fetch.fetch_all(tmp_path, lambda url: b"evil")
    assert not (tmp_path / "x" / "a.json").exists()
    monkeypatch.setattr(fetch, "sources", lambda: [fetch.Source("http://x/a", "y", "0" * 64)])
    with pytest.raises(ValueError, match="https"):
        fetch.fetch_all(tmp_path, lambda url: b"")


def test_case_loading_and_fewshot(tmp_path: Path) -> None:
    rows = [{"id": "tr1", "text": "cheap hotel", "service": "hotel", "slots": {"hotel-pricerange": ["cheap", "low"]}}]
    (tmp_path / "fewshot.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    loaded = cases.load("fewshot", tmp_path, tmp_path, tmp_path)
    assert cases.examples(loaded)[0].slots == {"hotel-pricerange": "cheap"}
    with pytest.raises(ValueError):
        cases.load("everything", tmp_path, tmp_path, tmp_path)
