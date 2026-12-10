"""GPU session tooling against a fake runpodctl (no network, no account, $0): cap, Secure Cloud, teardown, watchdog."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import s15
from s15.ledger import LEDGER_RELPATH, Ledger
from s15.pod import http as podhttp
from s15.pod import runpod as rp
from s15.pod.http import Reply
from scripts import pod

FAKE = Path(__file__).with_name("fake_runpodctl.py")
KEY = "rpa_FAKEKEY0123456789abcdef"
TOKEN = "t" * 48
COMMIT = "a" * 40
GPUS = [{"id": "NVIDIA L4", "secureCloud": True, "securePricePerHr": 0.39}]


class Clock:
    def __init__(self) -> None:
        self.t = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += timedelta(seconds=s)


@pytest.fixture(autouse=True)
def no_power_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never ask Windows to hold the laptop awake, nor read its battery; the tests that check those patch in
    their own recorders."""
    monkeypatch.setattr(pod, "keep_awake", lambda on, display=False: None)
    monkeypatch.setattr(pod, "on_battery", lambda: None)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"gpus": GPUS, "pods": [], "volumes": [], "create_cloud": None}), encoding="utf-8")
    monkeypatch.setenv("FAKE_RUNPOD_STATE", str(state))
    monkeypatch.setattr(pod, "commit_on_main", lambda root, commit: True)
    clock = Clock()
    root = tmp_path / "repo"
    (root / "prereg").mkdir(parents=True)
    ctx = pod.Context(
        root,
        rp.Ctl([sys.executable, str(FAKE)], KEY, [TOKEN]),
        {"RUNPOD_API_KEY": KEY, "S15_POD_TOKEN": TOKEN},
        now=clock.now,
        sleep=clock.sleep,
    )

    def read_state() -> dict:
        return json.loads(state.read_text(encoding="utf-8"))

    def set_state(**kw: object) -> None:
        s = read_state()
        s.update(kw)
        state.write_text(json.dumps(s), encoding="utf-8")

    return ctx, clock, read_state, set_state


def up(ctx: pod.Context, *extra: str, session: str = "probe-1", task: str = "probe") -> int:
    argv = ["up", "--task", task, "--session", session, "--max-hours", "1", "--commit", COMMIT, "--no-watchdog"]
    return pod.main([*argv, *extra], ctx)


def all_written_text(root: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file())


def test_session_up_then_down_leaves_proof_ledger_and_no_secret(world, capsys) -> None:
    ctx, clock, read_state, _ = world
    assert up(ctx) == 0
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["worst_case_usd"] == 0.39 and record["cloud_type_requested"] == "SECURE"
    assert "equals the listed Secure Cloud price" in record["secure_evidence"]
    assert "env" not in record["pod"]  # the pod's JSON carries its environment: never stored
    assert all(c["key_present"] for c in read_state()["calls"])
    create = next(c["argv"] for c in read_state()["calls"] if c["argv"][:2] == ["pod", "create"])
    assert KEY not in " ".join(create)  # the RunPod key is never in the pod or on the command line
    clock.sleep(1800)
    assert pod.main(["down", "--session", "probe-1"], ctx) == 0
    assert read_state()["pods"] == []
    entries = Ledger(ctx.root / LEDGER_RELPATH).entries()
    assert [(e.kind, e.step, e.micros) for e in entries] == [("gpu", "probe-1", 195000)]  # 0.5 h x $0.39
    proof = json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert proof["clean"] and proof["pods"] == [] and proof["network_volumes"] == 0
    out = capsys.readouterr().out
    assert KEY not in out and TOKEN not in out
    assert KEY not in all_written_text(ctx.root) and TOKEN not in all_written_text(ctx.root)


def test_pod_reporting_another_cloud_is_deleted_at_once(world) -> None:
    ctx, _, read_state, set_state = world
    set_state(create_cloud="COMMUNITY")
    assert up(ctx) == 2
    assert read_state()["pods"] == []
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["ended_utc"] and "not SECURE" in record["note"]
    assert [e.step for e in Ledger(ctx.root / LEDGER_RELPATH).entries()] == ["probe-1"]  # recorded, even when tiny


def test_pod_without_secure_evidence_is_deleted(world) -> None:
    ctx, _, read_state, set_state = world
    set_state(create_price=0.22)  # no cloudType and a price that is not the Secure listing
    assert up(ctx) == 2
    assert read_state()["pods"] == []


def test_failed_create_deletes_any_pod_it_left(world) -> None:
    ctx, _, read_state, set_state = world
    set_state(fail_create="after")
    assert up(ctx) == 2
    assert read_state()["pods"] == []
    assert json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))["ended_utc"]


def test_failed_create_error_text_is_masked(world, capsys) -> None:
    ctx, _, _, set_state = world
    set_state(fail_create="before")
    assert up(ctx) == 2
    out = capsys.readouterr().out
    assert "[masked]" in out and KEY not in out


def test_second_pod_refused(world) -> None:
    ctx, _, _, _ = world
    assert up(ctx) == 0
    assert up(ctx, session="probe-2") == 2


def test_session_names_are_written_once(world) -> None:
    ctx, _, _, _ = world
    assert up(ctx) == 0
    assert pod.main(["down", "--session", "probe-1"], ctx) == 0
    assert up(ctx) == 2


def test_cap_refuses_a_session_that_could_pass_it(world) -> None:
    ctx, _, _, _ = world
    led = Ledger(ctx.root / LEDGER_RELPATH)
    led.settle("gpu", led.reserve("gpu", 19.80), 19.80, step="earlier")
    assert up(ctx) == 2  # $19.80 spent + $0.39 worst case > $20
    assert pod.main(["estimate", "--hours", "0.5"], ctx) == 0


def test_open_sessions_count_against_the_cap(world) -> None:
    ctx, _, _, _ = world
    led = Ledger(ctx.root / LEDGER_RELPATH)
    led.settle("gpu", led.reserve("gpu", 19.50), 19.50, step="earlier")
    ctx.gpu_dir.mkdir(parents=True)
    (ctx.gpu_dir / "other.json").write_text(json.dumps({"worst_case_usd": 0.30, "ended_utc": None}), encoding="utf-8")
    assert up(ctx) == 2


def test_training_tasks_need_amendment_002(world) -> None:
    ctx, _, _, _ = world
    assert up(ctx, task="m4", session="m4-1") == 2
    (ctx.root / "prereg" / "pins.sha256").write_text(f"{'0' * 64}  prereg/amendment-002-pins.md\n", encoding="utf-8")
    assert up(ctx, task="m4", session="m4-1") == 0


def pin_amendment_002(ctx: pod.Context) -> None:
    (ctx.root / "prereg" / "pins.sha256").write_text(f"{'0' * 64}  prereg/amendment-002-pins.md\n", encoding="utf-8")


def record_adapters(ctx: pod.Context, digests: dict[str, str] | None = None) -> dict[str, str]:
    digests = digests or {f"c{s}.tgz": f"{i}" * 64 for i, s in enumerate((13, 42, 1234))}
    path = ctx.root / pod.ADAPTER_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(digests), encoding="utf-8")
    return digests


INPUT_FILES = {f"c{s}.tgz": f"adapter c{s} ".encode() * 400 for s in (13, 42, 1234)}


def keep_adapters(ctx: pod.Context) -> dict[str, str]:
    """The three trained adapters on the laptop, recorded with their real SHA-256 (as sessions 1, 2a and 2b left
    them)."""
    folder = ctx.root / pod.ADAPTER_DIR
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in INPUT_FILES.items():
        (folder / name).write_bytes(body)
    return record_adapters(ctx, {n: hashlib.sha256(b).hexdigest() for n, b in INPUT_FILES.items()})


class FakePod:
    """The pod's side of a session with an inputs step, in process and on the test clock ($0, no network). It
    answers nothing until it has booted; then it serves `status`, the live `summary.json` and the logs, takes
    `PUT /in/<name>` at any time (as the real server does), runs the data step, then the inputs step (the real job's
    check, `steps.check_inputs`, on the files it received, and the real job's 1-hour wait), then the work, then
    serves `results.tgz`."""

    def __init__(self, clock: Clock, inbox: Path, boot_s: float = 60, work_s: float = 1800) -> None:
        self.clock, self.inbox, self.boot_s, self.work_s = clock, inbox, boot_s, work_s
        self.t0 = clock.now()
        self.step: str | None = "data"
        self.since = clock.now()
        self.done: list[str] = []
        self.phase = "job"
        self.calls: list[tuple[str, str]] = []
        self.put_ok = True
        self.all_in_at: datetime | None = None
        self.summary_reads_in_inputs = 0

    def _next(self, step: str | None) -> None:
        self.done.append(str(self.step))
        self.step, self.since = step, self.clock.now()

    def _advance(self, expected: dict[str, str]) -> None:
        held = (self.clock.now() - self.since).total_seconds()
        if self.phase != "job":
            return
        if self.step == "data" and held >= 25:
            self._next("inputs")
        elif self.step == "inputs":
            if all((self.inbox / n).exists() for n in expected):
                self.all_in_at = self.all_in_at or self.clock.now()
                if (self.clock.now() - self.all_in_at).total_seconds() < 10:
                    return  # the real job looks every 10 s
                try:
                    pod.st.check_inputs(self.inbox, expected)
                except ValueError:
                    self.phase = "failed"
                    return
                self._next("eval")
            elif held >= 3600:
                self.phase = "failed"  # the real job: "input ... was not uploaded"
        elif self.step == "eval" and held >= self.work_s:
            self._next(None)
            self.phase = "done"

    def http(self, ctx: pod.Context):
        def handler(method, url, token, body, timeout):
            name = url.rsplit("/", 1)[-1]
            self.calls.append((method, name))
            assert token == TOKEN
            if (self.clock.now() - self.t0).total_seconds() < self.boot_s:
                return None
            if method == "PUT":
                if not self.put_ok:
                    return ok(b"", 500)
                self.inbox.mkdir(parents=True, exist_ok=True)
                (self.inbox / name).write_bytes(body)
                return ok(status=201)
            self._advance(pod._adapter_record(ctx))
            if name == "status":
                return ok(f"phase {self.phase}; now".encode())
            if name == "summary.json":
                current = {"step": self.step} if self.step else None
                return ok(json.dumps({"current": current, "steps": [{"step": s} for s in self.done],
                                      "adapters": {}}).encode())  # fmt: skip
            if name == "results.tgz":
                return ok(tgz({"m4s3.json": b'{"steps": "done"}'})) if self.phase == "done" else ok(b"")
            if name in pod.POD_LOGS:
                return ok(f"{name} at {self.clock.now().isoformat()}\n".encode())
            return ok(b"", 404)

        return handler


def record_median_seed(ctx: pod.Context) -> None:
    path = ctx.root / pod.MEDIAN_SEED_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"seed": 13}), encoding="utf-8")


def test_m5_needs_b_star(world, tmp_path: Path) -> None:
    ctx, clock, _, _ = world
    pin_amendment_002(ctx)
    keep_adapters(ctx)
    record_median_seed(ctx)
    ctx.http = FakePod(clock, tmp_path / "inbox").http(ctx)
    assert up(ctx, task="m5", session="m5-1") == 2
    assert up(ctx, "--b-star", "B5", task="m5", session="m5-1") == 0


def test_commit_must_be_on_public_main(world, monkeypatch) -> None:
    ctx, _, _, _ = world
    monkeypatch.setattr(pod, "commit_on_main", lambda root, commit: False)
    assert up(ctx) == 2


def test_watchdog_deletes_the_pod_at_the_deadline(world, monkeypatch) -> None:
    ctx, _, read_state, _ = world
    monkeypatch.setattr(pod, "keep_awake", lambda on: None)
    assert up(ctx) == 0
    assert pod.main(["watchdog", "--session", "probe-1"], ctx) == 0
    assert read_state()["pods"] == []
    assert json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))["ended_utc"]


def test_watchdog_exits_when_the_session_is_already_down(world, monkeypatch) -> None:
    ctx, _, _, _ = world
    monkeypatch.setattr(pod, "keep_awake", lambda on: None)
    assert up(ctx) == 0
    assert pod.main(["down", "--session", "probe-1"], ctx) == 0
    entries_before = len(Ledger(ctx.root / LEDGER_RELPATH).entries())
    assert pod.main(["watchdog", "--session", "probe-1"], ctx) == 0
    assert len(Ledger(ctx.root / LEDGER_RELPATH).entries()) == entries_before


def test_proof_fails_while_anything_is_left(world) -> None:
    ctx, _, _, set_state = world
    set_state(pods=[{"id": "x", "name": "someone-else"}])
    assert pod.main(["proof"], ctx) == 8
    set_state(pods=[], volumes=[{"id": "v"}])
    assert pod.main(["proof"], ctx) == 8
    set_state(volumes=[])
    assert pod.main(["proof"], ctx) == 0


def ok(body: bytes = b"", status: int = 200) -> Reply:
    return Reply(status, body, "fake")


def test_wait_saves_redacted_logs_and_stops_when_done(world) -> None:
    ctx, _, _, _ = world
    assert up(ctx) == 0
    seen = []

    def http(method, url, token, body, timeout):
        seen.append((method, token))
        name = url.rsplit("/", 1)[-1]
        text = {"status": "phase done; now", "job.log": f"ok\nToken={TOKEN}\nJOB_EXIT 0"}.get(name, "facts")
        return ok(text.encode())

    ctx.http = http
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "1", "--timeout-s", "5"], ctx) == 0
    saved = (ctx.gpu_dir / "probe-1" / "job.log").read_text(encoding="utf-8")
    assert TOKEN not in saved and "[masked]" in saved
    assert all(s == ("GET", TOKEN) for s in seen)
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["reachability"]["reached"] is True


def test_client_sends_an_honest_user_agent_and_the_token_only_in_its_header() -> None:
    import httpx

    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(403, headers={"server": "cloudflare"}, content=b"blocked")

    reply = podhttp.request("GET", "https://pod1-8000.proxy.runpod.net/status", TOKEN,
                            transport=httpx.MockTransport(handler))  # fmt: skip
    assert reply == Reply(403, b"blocked", "cloudflare")
    ua = seen[0].headers["user-agent"]
    assert ua == f"stage15-model-customization/{s15.__version__}" == podhttp.USER_AGENT
    assert "Mozilla" not in ua and "python-urllib" not in ua.lower()
    assert seen[0].headers["authorization"] == f"Bearer {TOKEN}" and TOKEN not in str(seen[0].url)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    assert podhttp.request("GET", "https://x/status", TOKEN, transport=httpx.MockTransport(down)) is None


def test_reachability_gate_tears_down_when_the_proxy_answers_403(world, capsys) -> None:
    """Probe-2 billed 45 minutes against a 403; the gate stops at 5 minutes after boot and tears down at once."""
    ctx, clock, read_state, _ = world
    assert up(ctx) == 0
    start = clock.now()
    ctx.http = lambda method, url, token, body, timeout: Reply(403, b"", "cloudflare")
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 10
    assert read_state()["pods"] == []  # torn down by the gate
    elapsed = (clock.now() - start).total_seconds()
    assert pod.REACH_AFTER_BOOT_S - 60 <= elapsed <= pod.REACH_AFTER_BOOT_S + 30  # fake pod booted 60 s before
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert (
        record["reachability"]["reached"] is False and "HTTP 403 (cloudflare)" in record["reachability"]["last_answer"]
    )
    assert record["ended_utc"]
    proof = json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert proof["clean"]
    assert "UNREACHABLE" in capsys.readouterr().out


def test_reachability_gate_when_the_container_never_starts(world) -> None:
    ctx, _, read_state, set_state = world
    assert up(ctx) == 0
    set_state(uptime=0)
    ctx.http = lambda method, url, token, body, timeout: None
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 11
    assert read_state()["pods"] == []


def test_a_hanging_create_is_refused_cleaned_up_and_prints_no_token(world, capsys) -> None:
    """2026-12-05, probe-1: `pod create` never returned; the timeout escaped with the whole command line in it."""
    ctx, _, read_state, set_state = world
    # 10 s, not 3: on a loaded Windows laptop the fake's own start-up took most of 3 s, the kill landed while it was
    # still writing its state file, and the next write failed (verification row 83). The fake hangs for 30 s.
    ctx.ctl.timeout_s = 10
    set_state(fail_create="hang")
    assert up(ctx) == 2
    out = capsys.readouterr().out
    assert "did not answer within 10 s" in out and TOKEN not in out and KEY not in out
    set_state(fail_create=None)
    assert read_state()["pods"] == []  # the pod the hung create left was found by name and deleted
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["ended_utc"] and [p["name"] for p in record["deleted_at_down"]] == ["s15-probe-1"]
    assert TOKEN not in all_written_text(ctx.root)


def write_started(ctx: pod.Context, session: str) -> None:
    """What the real watchdog writes first (format checked against cmd_watchdog's own output below)."""
    with pod._watchdog_log(ctx, session).open("a", encoding="utf-8") as f:
        f.write(f"2026-12-05T10:00:00+00:00 {session} watchdog started (pid 1; deadline x)\n")


def test_watchdog_starts_before_the_create(world, monkeypatch) -> None:
    ctx, _, read_state, _ = world
    seen: list[list[str]] = []

    def start(c: pod.Context, s: str) -> None:
        seen.append([x["argv"][1] for x in read_state()["calls"]])
        write_started(c, s)

    monkeypatch.setattr(pod, "_start_watchdog", start)
    argv = ["up", "--task", "probe", "--session", "probe-1", "--max-hours", "1", "--commit", COMMIT]
    assert pod.main(argv, ctx) == 0
    assert len(seen) == 1 and "create" not in seen[0]
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["deadline_utc"]


def test_up_creates_nothing_until_the_watchdog_says_started(world, monkeypatch, capsys) -> None:
    """Owner decision J: session 2b's watchdog left an empty log. No "started" line within 30 s: no pod, refused."""
    ctx, clock, read_state, _ = world
    monkeypatch.setattr(pod, "_start_watchdog", lambda c, s: None)  # a watchdog that never comes up
    t0 = clock.t
    argv = ["up", "--task", "probe", "--session", "probe-1", "--max-hours", "1", "--commit", COMMIT]
    assert pod.main(argv, ctx) == 2
    assert "no 'started' line" in capsys.readouterr().out
    assert "create" not in [x["argv"][1] for x in read_state().get("calls", [])] and read_state()["pods"] == []
    assert (clock.t - t0).total_seconds() == pod.WATCHDOG_START_S  # it waited the full 30 s, no longer
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["ended_utc"] and "refused before the create" in record["note"] and record["pod"] is None
    assert rp.open_worst_case([record]) == 0  # a refused session holds no part of the cap


def test_up_ignores_an_old_started_line_and_shows_the_new_one(world, monkeypatch, capsys) -> None:
    ctx, _, read_state, _ = world
    ctx.gpu_dir.mkdir(parents=True, exist_ok=True)
    write_started(ctx, "probe-1")  # left by an earlier watchdog: must not count
    monkeypatch.setattr(pod, "_start_watchdog", lambda c, s: None)
    argv = ["up", "--task", "probe", "--session", "probe-1", "--max-hours", "1", "--commit", COMMIT]
    assert pod.main(argv, ctx) == 2 and read_state()["pods"] == []
    (ctx.gpu_dir / "probe-1.json").unlink()  # test only: sessions are written once
    monkeypatch.setattr(pod, "_start_watchdog", write_started)
    assert pod.main(argv, ctx) == 0
    assert "watchdog: 2026-12-05T10:00:00+00:00 probe-1 watchdog started" in capsys.readouterr().out


def test_the_real_watchdog_writes_started_first_then_alive(world, monkeypatch, capsys) -> None:
    ctx, _, _, _ = world
    monkeypatch.setattr(pod, "keep_awake", lambda on: None)
    assert up(ctx) == 0
    capsys.readouterr()
    assert pod.main(["watchdog", "--session", "probe-1"], ctx) == 0  # runs to the 1 h deadline on the fake clock
    lines = capsys.readouterr().out.splitlines()
    assert " probe-1 watchdog started (pid " in lines[0]
    assert sum(" probe-1 watchdog alive" in x for x in lines) == 1  # at 30 minutes; the deadline came at 60
    assert any("deadline reached: deleting probe-1" in x for x in lines)
    ctx.gpu_dir.joinpath("probe-1.watchdog.log").write_text(lines[0] + "\n", encoding="utf-8")
    assert pod._watchdog_started(ctx, "probe-1", 0) == lines[0]  # the gate reads exactly what the watchdog writes


def test_up_gives_the_pod_a_deadline_before_the_watchdog(world) -> None:
    ctx, _, read_state, _ = world
    assert up(ctx) == 0
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    in_pod = datetime.fromisoformat(record["in_pod_deadline_utc"])
    laptop = datetime.fromisoformat(record["deadline_utc"])
    assert laptop - in_pod == timedelta(minutes=pod.IN_POD_MARGIN_MIN)
    create = next(c["argv"] for c in read_state()["calls"] if c["argv"][:2] == ["pod", "create"])
    pod_env = json.loads(create[create.index("--env") + 1])
    assert pod_env["S15_DEADLINE_EPOCH"] == str(int(in_pod.timestamp()))
    assert not any(k.startswith("RUNPOD") for k in pod_env)  # RunPod sets the pod-scoped key itself
    argv = ["up", "--task", "probe", "--session", "short", "--max-hours", "0.1", "--commit", COMMIT, "--no-watchdog"]
    assert pod.main(argv, ctx) == 2  # 6 minutes leaves no room for the in-pod deadline


def test_selfdelete_test_records_whether_the_pod_deleted_itself(world, capsys) -> None:
    ctx, _, read_state, set_state = world
    assert up(ctx) == 0
    posts = []

    def gone(method, url, token, body, timeout):
        posts.append((method, url.rsplit("/", 1)[-1], token))
        set_state(pods=[])  # RunPod removed it
        return ok(status=202)

    ctx.http = gone
    assert pod.main(["selfdelete-test", "--session", "probe-1", "--timeout-s", "60"], ctx) == 0
    assert posts == [("POST", "selfdelete", TOKEN)]
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["self_delete_test"]["pod_deleted_itself"] is True
    assert pod.main(["down", "--session", "probe-1"], ctx) == 0  # down still runs: ledger and proof
    assert read_state()["pods"] == []


def test_selfdelete_test_when_the_pod_cannot_delete_itself(world, capsys) -> None:
    ctx, _, read_state, _ = world
    assert up(ctx, session="probe-2") == 0

    def stays(method, url, token, body, timeout):
        if method == "POST":
            return ok(status=202)
        return ok(f"DELETE api.runpod.io -> 403 key={KEY}\n".encode())

    ctx.http = stays
    assert pod.main(["selfdelete-test", "--session", "probe-2", "--timeout-s", "30"], ctx) == 1
    record = json.loads((ctx.gpu_dir / "probe-2.json").read_text(encoding="utf-8"))
    test = record["self_delete_test"]
    assert test["pod_deleted_itself"] is False and "-> 403" in test["log"] and KEY not in test["log"]
    assert len(read_state()["pods"]) == 1  # still up: the laptop's down is the teardown
    assert pod.main(["down", "--session", "probe-2"], ctx) == 0
    assert read_state()["pods"] == []


def test_wait_stops_on_a_crash_loop(world) -> None:
    ctx = world[0]
    assert up(ctx) == 0
    uptimes = iter([300, 20, 400, 10, 500])

    def get(pod_id, env):
        return {"uptimeSeconds": next(uptimes)}

    ctx.ctl.get = get
    ctx.http = lambda method, url, token, body, timeout: ok(b"phase job; now")
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "1", "--timeout-s", "10"], ctx) == 9
    assert world[2]()["pods"] == []  # a crash loop is torn down too


def test_failed_phase_saves_logs_and_results_then_tears_down(world, capsys) -> None:
    """Probe-3: the job failed at once. Logs and any results are kept, masked, and the pod goes at once."""
    ctx, _, read_state, _ = world
    assert up(ctx) == 0
    pages = {"status": b"phase failed 98; now", "job.log": b"CLONE_OR_CHECKOUT_FAILED\n",
             "setup.log": f"fatal: could not read Token={TOKEN}\n".encode(), "info.txt": b"facts",
             "results.tgz": tgz({"probe.json": b"{}"})}  # fmt: skip
    order: list[str] = []

    def http(method, url, token, body, timeout):
        order.append(url.rsplit("/", 1)[-1])
        page = pages.get(url.rsplit("/", 1)[-1])
        return ok(page) if page is not None else ok(b"", 404)

    ctx.http = http
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 1
    logs = ctx.gpu_dir / "probe-1"
    assert (logs / "job.log").read_text(encoding="utf-8") == "CLONE_OR_CHECKOUT_FAILED\n"
    setup = (logs / "setup.log").read_text(encoding="utf-8")
    assert TOKEN not in setup and "[masked]" in setup
    assert (ctx.root / "results" / "pod" / "probe-1" / "probe.json").exists()
    assert order.index("job.log") < order.index("results.tgz")  # logs first, then results, then teardown
    assert read_state()["pods"] == []
    assert json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])["clean"]
    out = capsys.readouterr().out
    assert "CLONE_OR_CHECKOUT_FAILED" in out and TOKEN not in out


def test_teardown_runs_even_when_saving_logs_fails(world, capsys) -> None:
    ctx, _, read_state, _ = world
    assert up(ctx) == 0

    def http(method, url, token, body, timeout):
        if url.endswith("/status"):
            return ok(b"phase failed 97; now")
        raise OSError("disk full")  # anything at all while saving logs or results

    ctx.http = http
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 1
    assert read_state()["pods"] == []
    out = capsys.readouterr().out
    assert "saving the logs failed (OSError)" in out and "no results archive fetched" in out


def test_teardown_runs_even_when_the_log_folder_cannot_be_written(world, monkeypatch) -> None:
    ctx, _, read_state, _ = world
    assert up(ctx) == 0
    ctx.http = lambda method, url, token, body, timeout: ok(b"phase failed 1; now")

    original = Path.write_text
    logs = ctx.gpu_dir / "probe-1"

    def refuse(self, *args, **kwargs):
        if self.parent == logs:  # only the log folder is read-only; the session record still writes
            raise PermissionError("read-only")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", refuse)
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 1
    assert read_state()["pods"] == []


def test_wait_timeout_tears_down(world) -> None:
    ctx, _, read_state, _ = world
    assert up(ctx) == 0
    ctx.http = lambda method, url, token, body, timeout: ok(b"phase job; now")
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "120"], ctx) == 12
    assert read_state()["pods"] == []


def job_pages(clock: Clock, served: list[str]):
    """A pod still in phase job whose log changes with the time, so each saved copy shows when it was taken."""

    def http(method, url, token, body, timeout):
        name = url.rsplit("/", 1)[-1]
        served.append(name)
        if name == "status":
            return ok(b"phase job; now")
        if name == "job.log":
            return ok(f"step at {clock.now().isoformat()} Token={TOKEN}\n".encode())
        return ok(b"", 404)

    return http


def test_wait_saves_masked_logs_every_five_minutes(world, capsys) -> None:
    """Owner decision G (a): a masked copy at most 5 minutes old, while the job runs."""
    ctx, clock, read_state, _ = world
    assert up(ctx) == 0
    assert pod.LOGS_EVERY_S == 300 and "summary.json" in pod.POD_LOGS
    served: list[str] = []
    ctx.http = job_pages(clock, served)
    start = clock.now()
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "1200"], ctx) == 12
    # copies at 0, 5, 10 and 15 minutes while it ran, then the one before the teardown
    assert served.count("job.log") == 5 and served.count("summary.json") == 5
    out = capsys.readouterr().out
    assert out.count("logs saved") == 5 and TOKEN not in out
    saved = (ctx.gpu_dir / "probe-1" / "job.log").read_text(encoding="utf-8")
    assert TOKEN not in saved and "[masked]" in saved
    assert saved.startswith(f"step at {(start + timedelta(seconds=1200)).isoformat()}")  # the last copy
    assert read_state()["pods"] == []


def test_pod_not_found_counts_as_gone_and_the_teardown_is_proved(world, capsys) -> None:
    """Probe-3b: the pod deleted itself and `wait` crashed with nothing saved. Now: gone, logs kept, proof."""
    ctx, clock, _, set_state = world
    assert up(ctx) == 0
    served: list[str] = []
    ctx.http = job_pages(clock, served)
    real_get = ctx.ctl.get
    calls = {"n": 0}

    def get(pod_id, env):
        calls["n"] += 1
        if calls["n"] == 25:  # 12 minutes in, the in-pod deadline deletes the pod
            set_state(pods=[])
        return real_get(pod_id, env)

    ctx.ctl.get = get
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == pod.WAIT_GONE
    out = capsys.readouterr().out
    assert "the pod is gone" in out and "not found" in out and TOKEN not in out
    assert (ctx.gpu_dir / "probe-1" / "job.log").exists() and served.count("job.log") == 3  # 0, 5, 10 min
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["gone_at_wait_utc"] and record["ended_utc"] and record["estimated_cost_usd"] > 0
    proof = json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert proof["clean"] and proof["pods"] == [] and proof["network_volumes"] == 0
    assert "proof" in out and "0 pods, 0 network volumes" in out


def test_pod_not_found_with_something_left_fails_the_proof(world) -> None:
    ctx, clock, _, set_state = world
    assert up(ctx) == 0
    ctx.http = job_pages(clock, [])
    set_state(pods=[], volumes=[{"id": "v1", "name": "left"}])  # the pod went, a volume did not
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"], ctx) == 8


def test_a_runpodctl_error_that_lasts_is_tried_again_then_saved_fetched_and_torn_down(world, capsys) -> None:
    """Session 3 (2026-12-09): `pod get` timed out and `wait` left without saving or tearing down. Owner, 2026-12-09:
    any runpodctl error is tried again; if it lasts, `wait` saves, fetches, tears down with proof; never "gone"."""
    ctx, clock, read_state, _ = world
    assert up(ctx) == 0
    served: list[str] = []
    ctx.http = job_pages(clock, served)
    tries = {"n": 0}

    def get(pod_id, env):
        tries["n"] += 1
        raise rp.Refused("runpodctl pod get did not answer within 180 s")

    ctx.ctl.get = get
    t0 = clock.t
    argv = ["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"]
    assert pod.main(argv, ctx) == pod.WAIT_CTL_ERROR
    out = capsys.readouterr().out
    assert tries["n"] == pod.CTL_TRIES == 3 and (clock.t - t0).total_seconds() == 2 * pod.CTL_RETRY_S
    assert "(try 3 of 3)" in out and "the pod is gone" not in out and TOKEN not in out
    assert "job.log" in served  # the logs were saved before the teardown
    assert read_state()["pods"] == []  # torn down
    record = json.loads((ctx.gpu_dir / "probe-1.json").read_text(encoding="utf-8"))
    assert record["ended_utc"] and "gone_at_wait_utc" not in record
    proof = json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert proof["clean"] and "0 pods, 0 network volumes" in out


def test_a_runpodctl_error_that_passes_is_retried_and_wait_goes_on(world, capsys) -> None:
    ctx, _, read_state, _ = world
    assert up(ctx) == 0
    ctx.http = lambda method, url, token, body, timeout: ok(b"phase done; now")
    real_get, tries = ctx.ctl.get, {"n": 0}

    def get(pod_id, env):
        tries["n"] += 1
        if tries["n"] == 1:
            raise OSError("the network went away")  # not only Refused: any error
        return real_get(pod_id, env)

    ctx.ctl.get = get
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"], ctx) == 0
    out = capsys.readouterr().out
    assert "runpodctl pod get failed (try 1 of 3): OSError: the network went away" in out
    assert read_state()["pods"]  # done: the pod stays for the results, the self-delete test and `down`


def test_a_teardown_that_keeps_failing_is_never_silent(world, capsys) -> None:
    ctx, clock, read_state, _ = world
    assert up(ctx) == 0
    ctx.http = job_pages(clock, [])

    def fail(*a, **k):
        raise rp.Refused("runpodctl pod list did not answer within 180 s")

    ctx.ctl.get = fail
    ctx.ctl.pods = fail
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"], ctx) == 2
    out = capsys.readouterr().out
    assert "REFUSED: TEARDOWN NOT PROVEN for probe-1" in out and "pod.py down --session probe-1" in out
    assert "runpodctl teardown failed (try 3 of 3)" in out and read_state()["pods"]  # still up: said so loudly


def test_wait_holds_the_laptop_and_screen_awake_and_warns_on_battery(world, monkeypatch, capsys) -> None:
    """Session 3: the laptop, on battery, went to Modern Standby, then hibernated (verification row 87)."""
    ctx, _, _, _ = world
    assert up(ctx) == 0
    calls: list[tuple[bool, bool]] = []
    monkeypatch.setattr(pod, "keep_awake", lambda on, display=False: calls.append((on, display)))
    monkeypatch.setattr(pod, "on_battery", lambda: True)
    ctx.http = lambda method, url, token, body, timeout: ok(b"phase done; now")
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"], ctx) == 0
    assert calls == [(True, True), (False, False)]
    assert "WARNING: the laptop is on battery" in capsys.readouterr().out
    calls.clear()

    def boom(pod_id, env):
        raise KeyboardInterrupt  # any way out releases the request

    ctx.ctl.get = boom
    with pytest.raises(KeyboardInterrupt):
        pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"], ctx)
    assert calls == [(True, True), (False, False)]
    capsys.readouterr()
    monkeypatch.setattr(pod, "on_battery", lambda: False)  # on mains power: no warning
    ctx.ctl.get = lambda pod_id, env: {"id": pod_id, "uptimeSeconds": 60}
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "600"], ctx) == 0
    assert "on battery" not in capsys.readouterr().out


def test_up_warns_on_battery(world, monkeypatch, capsys) -> None:
    ctx, _, _, _ = world
    monkeypatch.setattr(pod, "on_battery", lambda: True)
    assert up(ctx) == 0
    assert "WARNING: the laptop is on battery" in capsys.readouterr().out


def test_down_survives_the_pod_deleting_itself_meanwhile(world, capsys) -> None:
    """At the deadline the fetch lets the pod delete itself while `down` runs: a "not found" delete is not an error."""
    ctx, _, read_state, set_state = world
    assert up(ctx) == 0

    def delete(pod_id, env):
        set_state(pods=[])
        raise rp.Refused(f"runpodctl pod delete exit 1: Error: pod {pod_id} not found")

    ctx.ctl.delete = delete
    assert pod.main(["down", "--session", "probe-1"], ctx) == 0
    assert read_state()["pods"] == [] and "went by itself" in capsys.readouterr().out


def tgz(members: dict[str, bytes], link: str | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if link:
            info = tarfile.TarInfo(link)
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
    return buf.getvalue()


def test_safe_extract_refuses_escapes_and_links(tmp_path: Path) -> None:
    assert pod.safe_extract(tgz({"./m4.json": b"{}", "runs/a/answers.jsonl": b""}), tmp_path / "a") == [
        "./m4.json",
        "runs/a/answers.jsonl",
    ]
    with pytest.raises(rp.Refused, match="outside"):
        pod.safe_extract(tgz({"../evil": b"x"}), tmp_path / "b")
    with pytest.raises(rp.Refused, match="plain file"):
        pod.safe_extract(tgz({}, link="link"), tmp_path / "c")


def test_heldout_answers_go_to_the_private_store(world, tmp_path: Path) -> None:
    ctx, clock, _, _ = world
    pin_amendment_002(ctx)
    keep_adapters(ctx)
    record_median_seed(ctx)
    ctx.http = FakePod(clock, tmp_path / "inbox").http(ctx)
    assert up(ctx, "--b-star", "B5", task="m5", session="m5-1") == 0
    ctx.http = lambda method, url, token, body, timeout: ok(tgz({"m5.json": b"{}"}))
    assert pod.main(["fetch", "--session", "m5-1"], ctx) == 0
    assert (ctx.root / "heldout" / "answers" / "m5-1" / "m5.json").exists()
    assert not (ctx.root / "results" / "pod").exists()


def test_push_only_for_m5_and_only_plain_names(world, tmp_path: Path) -> None:
    ctx, _, _, _ = world
    assert up(ctx) == 0
    f = tmp_path / "c13.tgz"
    f.write_bytes(b"x")
    assert pod.main(["push", "--session", "probe-1", "--file", str(f)], ctx) == 2


# ---------- adapters reach the laptop before any teardown (owner decision H, b; ADR 0019) ----------

ADAPTER = b"lora-adapter-bytes" * 500


def adapter_pod(status: list[bytes], packed: dict, served: list[str], body: bytes = ADAPTER):
    """A pod whose status follows `status` poll by poll; `packed` is what its live summary.json reports."""
    polls = {"n": 0}

    def http(method, url, token, b, timeout):
        name = url.rsplit("/", 1)[-1]
        served.append(name)
        if name == "status":
            polls["n"] += 1
            return ok(status[min(polls["n"], len(status)) - 1])
        if name == "summary.json":
            return ok(json.dumps({"task": "m4s1", "adapters": packed}).encode())
        if name == "c13.tgz" and name in packed:
            return ok(body)
        if name == "results.tgz":
            return ok(tgz({"m4s1.json": b"{}"}))
        return ok(b"", 404)

    return http


def packed_c13(body: bytes = ADAPTER) -> dict:
    return {"c13.tgz": {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}}


def test_wait_fetches_each_adapter_as_soon_as_it_is_packed(world, capsys) -> None:
    ctx, _, read_state, _ = world
    pin_amendment_002(ctx)
    assert up(ctx, task="m4s1", session="m4s1-1") == 0
    packed: dict = {}
    served: list[str] = []
    job = adapter_pod([b"phase job; now"] * 4 + [b"phase done; now"], packed, served)

    def http(method, url, token, b, timeout):
        if served.count("status") == 2:  # training of the first seed ends between the 2nd and 3rd poll
            packed.update(packed_c13())
        return job(method, url, token, b, timeout)

    ctx.http = http
    assert pod.main(["wait", "--session", "m4s1-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 0
    assert served.count("c13.tgz") == 1  # fetched once, at the first poll after it was packed
    assert served.index("c13.tgz") < len(served) - 1 - served[::-1].index("status")  # before the job ended
    digest = hashlib.sha256(ADAPTER).hexdigest()
    assert (ctx.root / pod.ADAPTER_DIR / "c13.tgz").read_bytes() == ADAPTER
    assert json.loads((ctx.root / pod.ADAPTER_RECORD).read_text(encoding="utf-8")) == {"c13.tgz": digest}
    record = json.loads((ctx.gpu_dir / "m4s1-1.json").read_text(encoding="utf-8"))
    assert record["adapters_fetched"]["c13.tgz"]["sha256"] == digest
    assert read_state()["pods"]  # a finished job is torn down by hand, after the results
    out = capsys.readouterr().out
    assert "c13.tgz" in out and "matches" in out and "WARNING" not in out and TOKEN not in out
    assert pod.main(["down", "--session", "m4s1-1"], ctx) == 0
    assert read_state()["pods"] == []


def test_an_adapter_that_does_not_match_is_never_kept(world, capsys) -> None:
    ctx, _, _, _ = world
    pin_amendment_002(ctx)
    assert up(ctx, task="m4s1", session="m4s1-1") == 0
    served: list[str] = []
    ctx.http = adapter_pod([b"phase done; now"], packed_c13(), served, body=ADAPTER[:-1] + b"X")  # changed
    assert pod.main(["wait", "--session", "m4s1-1", "--every-s", "30", "--timeout-s", "60"], ctx) == 0
    assert not (ctx.root / pod.ADAPTER_DIR / "c13.tgz").exists() and not (ctx.root / pod.ADAPTER_RECORD).exists()
    out = capsys.readouterr().out
    assert "not the bytes the pod reported" in out and "WARNING: adapters not on the laptop yet" in out
    # a different adapter under a recorded name never replaces the recorded one
    ctx.http = adapter_pod([b"phase done; now"], packed_c13(), served)
    record_adapters(ctx, {"c13.tgz": "f" * 64})
    assert pod.main(["down", "--session", "m4s1-1"], ctx) == 0
    assert "REFUSED: c13.tgz on the pod" in capsys.readouterr().out
    assert json.loads((ctx.root / pod.ADAPTER_RECORD).read_text(encoding="utf-8")) == {"c13.tgz": "f" * 64}
    assert not (ctx.root / pod.ADAPTER_DIR / "c13.tgz").exists()


def test_a_failed_session_fetches_its_adapter_before_the_teardown(world) -> None:
    ctx, _, read_state, _ = world
    pin_amendment_002(ctx)
    assert up(ctx, task="m4s1", session="m4s1-1") == 0
    served: list[str] = []
    ctx.http = adapter_pod([b"phase deadline; in-pod deadline"], packed_c13(), served)
    assert pod.main(["wait", "--session", "m4s1-1", "--every-s", "30", "--timeout-s", "600"], ctx) == 1
    assert served.index("job.log") < served.index("c13.tgz") < served.index("results.tgz")
    assert (ctx.root / pod.ADAPTER_DIR / "c13.tgz").read_bytes() == ADAPTER
    assert read_state()["pods"] == []  # torn down only after the adapter was on the laptop


def test_down_fetches_an_adapter_still_on_the_pod_first(world) -> None:
    ctx, _, read_state, _ = world
    pin_amendment_002(ctx)
    assert up(ctx, task="m4s1", session="m4s1-1") == 0
    served: list[str] = []
    ctx.http = adapter_pod([b"phase done; now"], packed_c13(), served)
    assert pod.main(["down", "--session", "m4s1-1"], ctx) == 0
    assert served.count("c13.tgz") == 1 and read_state()["pods"] == []
    assert (ctx.root / pod.ADAPTER_DIR / "c13.tgz").exists()


def test_a_probe_or_eval_session_fetches_no_adapter(world) -> None:
    ctx, _, _, _ = world
    assert up(ctx) == 0
    served: list[str] = []
    ctx.http = adapter_pod([b"phase done; now"], packed_c13(), served)
    assert pod.main(["wait", "--session", "probe-1", "--every-s", "30", "--timeout-s", "60"], ctx) == 0
    assert "c13.tgz" not in served


def test_session_three_needs_every_adapter_recorded_and_push_checks_the_hash(world, tmp_path: Path) -> None:
    ctx, clock, _, _ = world
    pin_amendment_002(ctx)
    record_adapters(ctx, {"c13.tgz": hashlib.sha256(ADAPTER).hexdigest()})
    assert up(ctx, task="m4s3", session="m4s3-1") == 2  # c42 and c1234 are not recorded yet
    keep_adapters(ctx)
    ctx.http = FakePod(clock, tmp_path / "inbox").http(ctx)
    assert up(ctx, task="m4s3", session="m4s3-1") == 0
    sent: list[tuple[str, bytes]] = []
    ctx.http = lambda method, url, token, body, timeout: sent.append((url.rsplit("/", 1)[-1], body)) or ok(status=201)
    good, bad, other = tmp_path / "c13.tgz", tmp_path / "x" / "c42.tgz", tmp_path / "c7.tgz"
    good.write_bytes(INPUT_FILES["c13.tgz"])
    bad.parent.mkdir()
    bad.write_bytes(b"not the recorded adapter")
    other.write_bytes(ADAPTER)
    assert pod.main(["push", "--session", "m4s3-1", "--file", str(good)], ctx) == 0
    assert pod.main(["push", "--session", "m4s3-1", "--file", str(bad)], ctx) == 2  # hash differs: not sent
    assert pod.main(["push", "--session", "m4s3-1", "--file", str(other)], ctx) == 2  # not recorded: not sent
    assert sent == [("c13.tgz", INPUT_FILES["c13.tgz"])]
    for task in ("m4s1", "m4s2a", "m4s2b"):
        assert not pod._takes_inputs(task) and pod._takes_inputs("m4s3") and pod._takes_inputs("m5", "B5")


# ---------- owner decision M (2026-12-09): `up` pushes the inputs itself; `wait` says so loudly if any is missing ----


def session_three(ctx: pod.Context, clock: Clock, tmp_path: Path, **kw: float) -> FakePod:
    pin_amendment_002(ctx)
    keep_adapters(ctx)
    fake = FakePod(clock, tmp_path / "inbox", **kw)
    ctx.http = fake.http(ctx)
    return fake


def calls_of(read_state) -> list[list[str]]:
    return [c["argv"][:2] for c in read_state().get("calls", [])]


def test_up_refuses_before_any_create_if_an_input_is_missing_or_changed(world, tmp_path: Path, capsys) -> None:
    ctx, clock, read_state, _ = world
    session_three(ctx, clock, tmp_path)
    folder = ctx.root / pod.ADAPTER_DIR
    (folder / "c42.tgz").unlink()
    assert up(ctx, task="m4s3", session="m4s3-1") == 2
    assert "input c42.tgz is not in" in capsys.readouterr().out
    (folder / "c42.tgz").write_bytes(b"a different adapter")
    assert up(ctx, task="m4s3", session="m4s3-1") == 2
    assert "does not match the SHA-256" in capsys.readouterr().out
    assert ["pod", "create"] not in calls_of(read_state) and read_state()["pods"] == []
    assert not (ctx.gpu_dir / "m4s3-1.json").exists()  # nothing created, nothing recorded


def test_up_waits_for_the_pod_then_pushes_every_input(world, tmp_path: Path, capsys) -> None:
    ctx, clock, read_state, _ = world
    fake = session_three(ctx, clock, tmp_path, boot_s=95)
    start = clock.now()
    assert up(ctx, task="m4s3", session="m4s3-1") == 0
    assert (clock.now() - start).total_seconds() >= 95  # it waited for the pod to answer
    assert {p.name: p.read_bytes() for p in (tmp_path / "inbox").iterdir()} == INPUT_FILES
    record = json.loads((ctx.gpu_dir / "m4s3-1.json").read_text(encoding="utf-8"))
    digests = json.loads((ctx.root / pod.ADAPTER_RECORD).read_text(encoding="utf-8"))
    assert {n: v["sha256"] for n, v in record["inputs_pushed"].items()} == digests
    assert [c for c in fake.calls if c[0] == "PUT"] == [("PUT", n) for n in sorted(INPUT_FILES)]
    out = capsys.readouterr().out
    assert out.count("pushed c") == 3 and "all 3 inputs pushed" in out and TOKEN not in out
    assert read_state()["pods"]  # up leaves the pod running for `wait`


def test_up_tears_down_when_a_push_keeps_failing(world, tmp_path: Path, capsys) -> None:
    ctx, clock, read_state, _ = world
    fake = session_three(ctx, clock, tmp_path)
    fake.put_ok = False
    assert up(ctx, task="m4s3", session="m4s3-1") == pod.UP_INPUTS_NOT_PUSHED
    out = capsys.readouterr().out
    assert f"(try {pod.PUSH_TRIES} of {pod.PUSH_TRIES})" in out and "INPUTS NOT PUSHED: c1234.tgz" in out
    assert [c for c in fake.calls if c[0] == "PUT"] == [("PUT", "c1234.tgz")] * pod.PUSH_TRIES
    assert read_state()["pods"] == [] and "job.log" in [c[1] for c in fake.calls]  # logs saved, then torn down
    proof = json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert proof["clean"]


def test_up_tears_down_when_the_pod_never_answers(world, tmp_path: Path, capsys) -> None:
    ctx, clock, read_state, _ = world
    session_three(ctx, clock, tmp_path, boot_s=10**6)
    start = clock.now()
    assert up(ctx, task="m4s3", session="m4s3-1") == pod.UP_INPUTS_NOT_PUSHED
    assert (clock.now() - start).total_seconds() >= pod.BOOT_WITHIN_S + pod.REACH_AFTER_BOOT_S
    assert "INPUTS NOT PUSHED: the pod did not answer" in capsys.readouterr().out
    assert read_state()["pods"] == []


def test_wait_says_push_inputs_now_and_fails_loudly_after_five_minutes(world, tmp_path: Path, monkeypatch,
                                                                     capsys) -> None:  # fmt: skip
    """The session 3 re-run (2026-12-09): the inputs were never pushed and the pod waited an hour."""
    ctx, clock, read_state, _ = world
    fake = session_three(ctx, clock, tmp_path)
    monkeypatch.setattr(pod, "_push_inputs_when_up", lambda ctx, session, record, inputs: 0)  # the old, manual way
    assert up(ctx, task="m4s3", session="m4s3-1") == 0
    clock.sleep(60)
    argv = ["wait", "--session", "m4s3-1", "--every-s", "30", "--timeout-s", "7200"]
    assert pod.main(argv, ctx) == pod.WAIT_INPUTS_MISSING
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.startswith("PUSH INPUTS NOW")]
    assert lines and "c1234.tgz" in lines[0] and "pod.py push --session m4s3-1" in lines[0]
    assert f"INPUTS MISSING after {pod.INPUTS_MISSING_AFTER_S} s" in out
    assert fake.phase == "job" and fake.step == "inputs"  # caught 5 minutes in, not after the pod's hour
    assert read_state()["pods"] == []
    proof = json.loads((ctx.gpu_dir / "teardown-proof.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert proof["clean"]


def test_a_push_by_hand_while_waiting_counts(world, tmp_path: Path, monkeypatch, capsys) -> None:
    ctx, clock, read_state, _ = world
    fake = session_three(ctx, clock, tmp_path, work_s=60)
    monkeypatch.setattr(pod, "_push_inputs_when_up", lambda ctx, session, record, inputs: 0)
    assert up(ctx, task="m4s3", session="m4s3-1") == 0
    clock.sleep(60)
    inner = fake.http(ctx)
    hand = {"done": False}

    def http(method, url, token, body, timeout):
        if url.endswith("/summary.json") and fake.step == "inputs":
            fake.summary_reads_in_inputs += 1
        # at the next poll after "PUSH INPUTS NOW" (the status request comes first), someone pushes by hand elsewhere;
        # the pod looks every 10 s, so `wait` still sees the inputs step at that poll and must read the record on disk
        if url.endswith("/status") and fake.summary_reads_in_inputs and not fake.all_in_at and not hand["done"]:
            hand["done"] = True
            for name in sorted(INPUT_FILES):
                path = ctx.root / pod.ADAPTER_DIR / name
                assert pod.main(["push", "--session", "m4s3-1", "--file", str(path)], ctx) == 0
        return inner(method, url, token, body, timeout)

    ctx.http = http
    assert pod.main(["wait", "--session", "m4s3-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 0
    assert fake.phase == "done" and fake.done == ["data", "inputs", "eval"]
    out = capsys.readouterr().out
    assert out.count("PUSH INPUTS NOW") == 1  # the hand pushes were seen at the next look, from the record on disk
    assert "INPUTS MISSING" not in out
    record = json.loads((ctx.gpu_dir / "m4s3-1.json").read_text(encoding="utf-8"))
    assert sorted(record["inputs_pushed"]) == sorted(INPUT_FILES)
    assert pod.main(["down", "--session", "m4s3-1"], ctx) == 0 and read_state()["pods"] == []


def test_rehearsal_session_three_end_to_end_with_no_manual_step(world, tmp_path: Path, capsys) -> None:
    """Owner decision M (2): the whole flow, `up` -> inputs -> `wait` -> `fetch` -> `down` -> `proof`, against the
    fake runpodctl (a real subprocess) and a fake pod, with only the commands a session runs. No `push` by hand."""
    ctx, clock, read_state, _ = world
    fake = session_three(ctx, clock, tmp_path, boot_s=26, work_s=3000)
    assert up(ctx, task="m4s3", session="m4s3-1") == 0
    assert pod.main(["wait", "--session", "m4s3-1", "--every-s", "30", "--timeout-s", "9000"], ctx) == 0
    assert pod.main(["fetch", "--session", "m4s3-1"], ctx) == 0
    assert pod.main(["down", "--session", "m4s3-1"], ctx) == 0
    assert pod.main(["proof"], ctx) == 0
    # the pod got every input, byte for byte, and its own check passed; the job ran to the end
    assert {p.name: p.read_bytes() for p in (tmp_path / "inbox").iterdir()} == INPUT_FILES
    assert fake.done == ["data", "inputs", "eval"] and fake.phase == "done"
    puts = [i for i, c in enumerate(fake.calls) if c[0] == "PUT"]
    first_summary = fake.calls.index(("GET", "summary.json"))
    assert len(puts) == 3 and max(puts) < first_summary  # pushed once each, by `up`, before `wait` began
    assert json.loads((ctx.root / "results" / "pod" / "m4s3-1" / "m4s3.json").read_text(encoding="utf-8"))
    assert read_state()["pods"] == [] and read_state()["volumes"] == []
    assert calls_of(read_state).count(["pod", "create"]) == 1
    entries = Ledger(ctx.root / LEDGER_RELPATH).entries()
    assert [e.step for e in entries] == ["m4s3-1"]
    out = capsys.readouterr().out
    assert "PUSH INPUTS NOW" not in out and "INPUTS MISSING" not in out and "WARNING" not in out
    assert TOKEN not in out and KEY not in out and TOKEN not in all_written_text(ctx.root)
    print(out)  # the rehearsal's transcript (`pytest -rP` shows it; kept in the verification log's evidence)


def test_arm_d_only_session_needs_the_median_seed_record_before_any_create(world, tmp_path: Path, capsys) -> None:
    ctx, clock, read_state, _ = world
    session_three(ctx, clock, tmp_path)
    assert up(ctx, task="m4s3d", session="m4s3d-1") == 2
    assert "merges the median seed: results/m4/median_seed.json must be on main first" in capsys.readouterr().out
    assert ["pod", "create"] not in calls_of(read_state) and not (ctx.gpu_dir / "m4s3d-1.json").exists()


def test_rehearsal_arm_d_only_session_end_to_end_with_no_manual_step(world, tmp_path: Path, capsys) -> None:
    """Owner decision N (2, 3): session m4s3d's laptop side, `up` -> inputs -> `wait` -> `fetch` -> `down` -> `proof`,
    with the commands a session runs, against the fake runpodctl and a fake pod that hands back the server logs.
    The job's own side runs for real in tests/test_arm_d.py."""
    ctx, clock, read_state, _ = world
    fake = session_three(ctx, clock, tmp_path, boot_s=180, work_s=1500)
    record_median_seed(ctx)
    inner = fake.http(ctx)

    def http(method, url, token, body, timeout):
        if url.endswith("/results.tgz") and fake.phase == "done":
            return ok(tgz({"m4s3d.json": b'{"steps": "done"}', "logs/llama-d.log": b"load_tensors: offloaded 37/37"}))
        return inner(method, url, token, body, timeout)

    ctx.http = http
    assert up(ctx, task="m4s3d", session="m4s3d-1") == 0  # --max-hours 1, as approved
    assert pod.main(["wait", "--session", "m4s3d-1", "--every-s", "30", "--timeout-s", "3600"], ctx) == 0
    assert pod.main(["fetch", "--session", "m4s3d-1"], ctx) == 0
    assert pod.main(["down", "--session", "m4s3d-1"], ctx) == 0
    assert pod.main(["proof"], ctx) == 0
    assert fake.done == ["data", "inputs", "eval"] and fake.phase == "done"
    assert len([c for c in fake.calls if c[0] == "PUT"]) == 3
    fetched = ctx.root / "results" / "pod" / "m4s3d-1"
    assert (fetched / "logs" / "llama-d.log").read_text(encoding="utf-8").startswith("load_tensors")
    record = json.loads((ctx.gpu_dir / "m4s3d-1.json").read_text(encoding="utf-8"))
    assert record["task"] == "m4s3d" and record["max_hours"] == 1
    assert read_state()["pods"] == [] and read_state()["volumes"] == []
    out = capsys.readouterr().out
    assert "PUSH INPUTS NOW" not in out and "INPUTS MISSING" not in out and TOKEN not in out
    print(out)
