"""GPU sessions on RunPod Secure Cloud (ADR 0009): one pod, inside the cap, watched, deleted with proof.

    .venv\\Scripts\\python.exe scripts\\pod.py preflight
    .venv\\Scripts\\python.exe scripts\\pod.py estimate --hours 1
    .venv\\Scripts\\python.exe scripts\\pod.py up --task probe --session probe-1 --max-hours 1
    .venv\\Scripts\\python.exe scripts\\pod.py wait --session probe-1
    .venv\\Scripts\\python.exe scripts\\pod.py fetch --session probe-1
    .venv\\Scripts\\python.exe scripts\\pod.py selfdelete-test --session probe-1   # probe: test the in-pod deadline
    .venv\\Scripts\\python.exe scripts\\pod.py down --session probe-1
    .venv\\Scripts\\python.exe scripts\\pod.py proof
    # by hand only if `wait` says "PUSH INPUTS NOW": `up` pushes a session's inputs itself (owner decision M)
    .venv\\Scripts\\python.exe scripts\\pod.py push --session m5-1 --file results\\m4\\adapters\\c13.tgz

`up` refuses unless the preflight is READY; the task is allowed (m4 and m5 need amendment 002 pinned); the commit is
on the public main branch; no other Stage 15 pod exists; and the GPU spend so far, plus sessions still up, plus this
session's worst case (listed Secure Cloud price x maximum hours) fits the $20 cap. It then checks the pod is Secure
Cloud (deleting it if it cannot show that) and starts a detached watchdog that keeps the laptop awake and deletes the
pod at the deadline whatever happens. For a session with an inputs step (m4s3, m5), `up` first checks every recorded
adapter on the laptop against its SHA-256, and after the create waits for the pod and pushes them all (owner
decision M). `down` deletes by id and by name, writes the session's estimated cost to the spend ledger and saves a
teardown proof (`pod list --all` and `network-volume list`: both must be empty).

Keys come from `.env` and reach `runpodctl` through its environment only; raw `runpodctl` output is never printed or
stored. No GPU session runs until the owner approves it and sets a new RunPod key.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15.ledger import LEDGER_RELPATH, CapError, Ledger  # noqa: E402
from s15.pod import http as podhttp  # noqa: E402
from s15.pod import job, preflight  # noqa: E402
from s15.pod import runpod as rp  # noqa: E402
from s15.pod import steps as st  # noqa: E402
from s15.pod.steps import ADAPTER_PACK, B_ARMS, INPUT_NAME  # noqa: E402

EXE = ROOT / "tools" / "bin" / "runpodctl.exe"
# Proposed pin (Stage 11 D-013, ran on RunPod in Stage 11); confirmed or replaced in amendment 002 after the probe.
IMAGE = "vllm/vllm-openai@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1"  # tag v0.34.0
MIN_CUDA = "13.0"  # the image needs CUDA >= 13.0 (Stage 11 D-016)
TASKS_NEEDING_AMENDMENT_002 = ("m4", "m4s1", "m4s2a", "m4s2b", "m4s3", "m4s3d", "m5")
MEDIAN_SEED_RECORD = Path("results") / "m4" / "median_seed.json"  # arm D's seed, read by the pod in m4s3d and m5
# Trained adapters (owner decision H, ADR 0019): each is fetched as soon as the pod packs it, checked against the
# SHA-256 the pod reports, kept in the git-ignored folder below (matched by `adapters/` in .gitignore), and its
# SHA-256 is recorded in the committed file below. Later sessions and M5 push it back; both ends check it again.
ADAPTER_DIR = Path("results") / "m4" / "adapters"
ADAPTER_RECORD = Path("results") / "m4" / "adapters.json"
IN_POD_MARGIN_MIN = 5  # the pod deletes itself this long before the laptop watchdog would (ADR 0015)
REACH_AFTER_BOOT_S = 300  # reachability gate (owner, 2026-12-05): an answer through the proxy within 5 min of boot
BOOT_WITHIN_S = 900  # a container that has not started 15 min after the create is torn down too
# Owner decision J (2026-12-08): session 2b's watchdog left an empty log, so `up` now creates nothing until the
# watchdog has written its "started" line; it then logs "alive" every 30 minutes, so a death can be dated.
WATCHDOG_START_S = 30
WATCHDOG_ALIVE_EVERY_S = 1800


@dataclass
class Context:
    root: Path
    ctl: rp.Ctl
    values: dict[str, str]
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    # (method, url, file token, body, timeout) -> Reply, or None when nothing answered; httpx (s15.pod.http)
    http: Callable[[str, str, str, bytes | None, float], podhttp.Reply | None] = podhttp.request
    sleep: Callable[[float], None] = time.sleep

    @property
    def gpu_dir(self) -> Path:
        return self.root / "results" / "gpu"

    def record_path(self, session: str) -> Path:
        rp.check_session_name(session)
        return self.gpu_dir / f"{session}.json"

    def stamp(self) -> str:
        return self.now().isoformat(timespec="seconds")

    def ledger(self) -> Ledger:
        return Ledger(self.root / LEDGER_RELPATH)

    def env(self) -> dict[str, str]:
        return dict(os.environ)


def real_context() -> Context:
    values = preflight.read_env_file(ROOT / ".env")
    lines, ready = preflight.check(
        values, preflight.env_is_ignored(ROOT), preflight.runpodctl_ok(EXE, EXE.with_suffix(".exe.sha256"))
    )
    if not ready:
        raise rp.Refused("preflight is NOT READY:\n  " + "\n  ".join(lines))
    return Context(ROOT, rp.Ctl([str(EXE)], values["RUNPOD_API_KEY"], [values["S15_POD_TOKEN"]]), values)


def _write(path: Path, data: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _records(ctx: Context) -> list[dict[str, Any]]:
    if not ctx.gpu_dir.exists():
        return []
    return [_read(p) for p in sorted(ctx.gpu_dir.glob("*.json"))]


def amendment_002_pinned(root: Path) -> bool:
    pins = root / "prereg" / "pins.sha256"
    return pins.exists() and "amendment-002" in pins.read_text(encoding="utf-8")


def commit_on_main(root: Path, commit: str) -> bool:
    done = subprocess.run(
        ["git", "merge-base", "--is-ancestor", commit, "origin/main"], cwd=root, check=False, capture_output=True
    )
    return done.returncode == 0


# ---------- commands ----------


def cmd_estimate(args: argparse.Namespace, ctx: Context) -> int:
    price = rp.find_price(ctx.ctl.gpus(ctx.env()), args.gpu)
    worst = rp.check_cap(ctx.ledger(), rp.open_worst_case(_records(ctx)), price, args.hours)
    print(f"{args.gpu} Secure Cloud ${price:.2f}/h; {args.hours} h worst case ${worst:.2f}")
    return 0


def cmd_up(args: argparse.Namespace, ctx: Context) -> int:
    _warn_if_on_battery()
    if args.task in TASKS_NEEDING_AMENDMENT_002 and not amendment_002_pinned(ctx.root):
        raise rp.Refused(f"task {args.task} needs amendment 002 (image, llama.cpp and training pins) pinned first")
    if args.task == "m5" and args.b_star not in B_ARMS:
        raise rp.Refused("m5 needs --b-star B0 or B5, chosen on dev")
    if args.task in (st.M4_ARM_D_ONLY, "m5") and not (ctx.root / MEDIAN_SEED_RECORD).exists():
        raise rp.Refused(f"task {args.task} merges the median seed: {MEDIAN_SEED_RECORD.as_posix()} must be on main "
                         "first (scripts/median_seed.py)")  # fmt: skip
    inputs: dict[str, Path] = {}
    if _takes_inputs(args.task, args.b_star):
        missing = sorted(f"c{s}.tgz" for s in st.SEEDS if f"c{s}.tgz" not in _adapter_record(ctx))
        if missing:
            raise rp.Refused(f"task {args.task} needs every adapter's SHA-256 in {ADAPTER_RECORD.as_posix()} on main "
                             f"first; missing {missing}")  # fmt: skip
        inputs = _local_inputs(ctx)  # before anything is created: every file here and matching its record
    if not commit_on_main(ctx.root, args.commit):
        raise rp.Refused(f"commit {args.commit[:12]} is not on the public main branch: the pod could not clone it")
    path = ctx.record_path(args.session)
    if path.exists():
        raise rp.Refused(f"{path.name} exists: sessions are written once")
    env = ctx.env()
    mine = rp.ours(ctx.ctl.pods(env))
    if mine:
        raise rp.Refused(f"a Stage 15 pod already exists ({[rp.safe(p) for p in mine]}): tear it down first")
    price = rp.find_price(ctx.ctl.gpus(env), args.gpu)
    worst = rp.check_cap(ctx.ledger(), rp.open_worst_case(_records(ctx)), price, args.max_hours)
    if args.max_hours * 60 <= 2 * IN_POD_MARGIN_MIN:
        raise rp.Refused(f"--max-hours must leave more than {2 * IN_POD_MARGIN_MIN} minutes")
    job_args = ["--b-star", args.b_star] if args.task == "m5" else []
    started = ctx.stamp()
    in_pod = datetime.fromisoformat(started) + timedelta(hours=args.max_hours, minutes=-IN_POD_MARGIN_MIN)
    pod_env = job.pod_env(args.commit, args.task, ctx.values["S15_POD_TOKEN"], int(in_pod.timestamp()), job_args)
    command = rp.create_args(args.session, args.gpu, IMAGE, MIN_CUDA, job.docker_args(), pod_env)
    record: dict[str, Any] = {
        "session": args.session, "task": args.task, "commit": args.commit, "image": IMAGE, "gpu": args.gpu,
        "cloud_type_requested": "SECURE", "price_per_h_listed": price, "max_hours": args.max_hours,
        "worst_case_usd": worst, "create_started_utc": started, "pod": None, "ended_utc": None,
        "in_pod_deadline_utc": in_pod.isoformat(timespec="seconds"),
        "deadline_utc": (datetime.fromisoformat(started) + timedelta(hours=args.max_hours)).isoformat(
            timespec="seconds"),
    }  # fmt: skip
    _write(path, record)
    if args.watchdog:  # before the create: a create that hangs is still deleted (by name) at the deadline
        log = _watchdog_log(ctx, args.session)
        offset = log.stat().st_size if log.exists() else 0
        _start_watchdog(ctx, args.session)
        line = _watchdog_started(ctx, args.session, offset)
        if not line:  # nothing created yet: refuse, and close the record so a late watchdog exits at once
            record["ended_utc"] = ctx.stamp()
            record["note"] = f"refused before the create: no watchdog 'started' line within {WATCHDOG_START_S} s"
            _write(path, record)
            raise rp.Refused(f"the watchdog wrote no 'started' line in {log.name} within {WATCHDOG_START_S} s; "
                             "no pod was created")  # fmt: skip
        print(f"watchdog: {line}")
    try:
        pod = ctx.ctl.run(command, env)
    except rp.Refused:
        # a create can fail or hang after the pod exists: find it by name, delete it, prove it
        record["note"] = "create failed; any pod found by name was deleted"
        _write(path, record)
        _down(ctx, args.session)
        raise
    record["pod"] = rp.safe(pod if isinstance(pod, dict) else {})
    record["base_url"] = f"https://{record['pod'].get('id', '')}-{rp.PORT}.proxy.runpod.net"
    _write(path, record)
    try:
        detail = ctx.ctl.get(record["pod"]["id"], env) if record["pod"].get("id") else {}
        record["secure_evidence"] = rp.secure_evidence({**record["pod"], **rp.safe(detail)}, price)
    except rp.Refused as exc:
        record["note"] = f"deleted at once: {exc}"
        _write(path, record)
        _down(ctx, args.session)
        raise
    _write(path, record)
    print(f"up {args.session}: pod {record['pod'].get('id')} ({args.gpu}, Secure Cloud, ${price:.2f}/h)")
    print(f"in-pod deadline {record['in_pod_deadline_utc']}; laptop watchdog {record['deadline_utc']}; "
          f"worst case ${worst:.2f}", flush=True)  # fmt: skip
    if inputs:  # owner decision M (2026-12-09): no manual step between `up` and `wait`
        return _push_inputs_when_up(ctx, args.session, record, inputs)
    return 0


# Owner decision M (2026-12-09): the session 3 re-run failed because its adapters were never pushed by hand. `up`
# now waits for the pod and pushes them itself; `wait` says "PUSH INPUTS NOW" and fails loudly if any is missing.
UP_POLL_S = 10
PUSH_TRIES = 3
UP_INPUTS_NOT_PUSHED = 16  # exit code: `up` could not push the inputs; logs saved, torn down with proof
INPUTS_MISSING_AFTER_S = 300
WAIT_INPUTS_MISSING = 15  # exit code: the pod's inputs step waited 5 minutes for inputs never pushed; torn down


def _local_inputs(ctx: Context) -> dict[str, Path]:
    """Every recorded adapter, here on the laptop and matching its recorded SHA-256; refuses otherwise ($0: nothing
    has been created yet)."""
    files: dict[str, Path] = {}
    for name, digest in sorted(_adapter_record(ctx).items()):
        path = ctx.root / ADAPTER_DIR / name
        if not path.is_file():
            raise rp.Refused(f"input {name} is not in {ADAPTER_DIR.as_posix()}/: nothing created")
        if _sha256(path) != digest:
            raise rp.Refused(f"input {name} does not match the SHA-256 recorded when it was fetched: nothing created")
        files[name] = path
    return files


def _push_one(ctx: Context, record: Mapping[str, Any], name: str, body: bytes) -> podhttp.Reply | None:
    return ctx.http("PUT", f"{record['base_url']}/in/{name}", ctx.values["S15_POD_TOKEN"], body, 900)


def _push_inputs_when_up(ctx: Context, session: str, record: dict[str, Any], inputs: Mapping[str, Path]) -> int:
    """Waits until the pod answers, then pushes every input (checked again just before sending), each tried
    PUSH_TRIES times. If the pod never answers or a push keeps failing: logs saved, torn down with proof, loud exit."""
    created = datetime.fromisoformat(record["create_started_utc"])
    token = ctx.values["S15_POD_TOKEN"]
    while True:
        reply = ctx.http("GET", f"{record['base_url']}/status", token, None, 30)
        if reply is not None and reply.status == 200:
            break
        if ctx.now() - created > timedelta(seconds=BOOT_WITHIN_S + REACH_AFTER_BOOT_S):
            print(f"INPUTS NOT PUSHED: the pod did not answer within {BOOT_WITHIN_S + REACH_AFTER_BOOT_S} s of the "
                  "create", flush=True)  # fmt: skip
            return _unreachable(ctx, session, record, "no answer before the inputs could be pushed", _code(reply),
                                UP_INPUTS_NOT_PUSHED)  # fmt: skip
        ctx.sleep(UP_POLL_S)
    print(f"{ctx.stamp()} the pod answers: pushing {len(inputs)} inputs", flush=True)
    known = _adapter_record(ctx)
    for name, path in sorted(inputs.items()):
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != known[name]:  # checked again here, and on the pod (decision H, b)
            print(f"INPUTS NOT PUSHED: {name} changed on the laptop since the check; tearing down", flush=True)
            return _save_fetch_down(ctx, session, record, UP_INPUTS_NOT_PUSHED)
        reply = None
        for attempt in range(1, PUSH_TRIES + 1):
            reply = _push_one(ctx, record, name, body)
            if reply is not None and reply.status == 201:
                break
            print(f"{ctx.stamp()} push {name} answered {_code(reply)} (try {attempt} of {PUSH_TRIES})", flush=True)
            if attempt < PUSH_TRIES:
                ctx.sleep(CTL_RETRY_S)
        if reply is None or reply.status != 201:
            print(f"INPUTS NOT PUSHED: {name} failed {PUSH_TRIES} times; saving logs, then tearing down", flush=True)
            return _save_fetch_down(ctx, session, record, UP_INPUTS_NOT_PUSHED)
        record.setdefault("inputs_pushed", {})[name] = {"sha256": known[name], "bytes": len(body),
                                                        "at_utc": ctx.stamp()}  # fmt: skip
        _write(ctx.record_path(session), record)
        print(f"{ctx.stamp()} pushed {name} ({len(body)} bytes, SHA-256 {known[name][:12]})", flush=True)
    print(f"all {len(inputs)} inputs pushed; now run: pod.py wait --session {session}", flush=True)
    return 0


def cmd_selfdelete_test(args: argparse.Namespace, ctx: Context) -> int:
    """Run the in-pod deadline's delete path now (after `fetch`), and record whether the pod deleted itself."""
    path = ctx.record_path(args.session)
    record = _read(path)
    if record.get("ended_utc"):
        raise rp.Refused(f"{args.session} is already down")
    token = ctx.values["S15_POD_TOKEN"]
    reply = ctx.http("POST", f"{record['base_url']}/selfdelete", token, b"", 30)
    if reply is None or reply.status != 202:
        raise rp.Refused(f"self-delete trigger answered {_code(reply)}")
    pod_id = record["pod"]["id"]
    gone = False
    for _ in range(max(1, int(args.timeout_s / 15))):
        ctx.sleep(15)
        if not any(p.get("id") == pod_id for p in ctx.ctl.pods(ctx.env())):
            gone = True
            break
    log = b"" if gone else (_get(ctx, f"{record['base_url']}/selfdelete.log", token) or b"")
    record["self_delete_test"] = {
        "at_utc": ctx.stamp(), "pod_deleted_itself": gone,
        "log": job.redact(log.decode("utf-8", "replace"), [token, ctx.values.get("RUNPOD_API_KEY", "")])[-2000:],
    }  # fmt: skip
    _write(path, record)
    print(f"self-delete test: {'the pod deleted itself' if gone else 'the pod is still up'}")
    for line in record["self_delete_test"]["log"].splitlines()[-6:]:
        print("  pod:", line)
    print("now run: pod.py down --session", args.session)
    return 0 if gone else 1


def _watchdog_log(ctx: Context, session: str) -> Path:
    return ctx.gpu_dir / f"{session}.watchdog.log"


def _watchdog_started(ctx: Context, session: str, offset: int) -> str:
    """The watchdog's "started" line written after `offset` in its log, waiting up to WATCHDOG_START_S; else ""."""
    log, marker, waited = _watchdog_log(ctx, session), f" {session} watchdog started", 0.0
    while True:
        if log.exists():
            with log.open("rb") as f:
                f.seek(offset)
                for line in f.read().decode("utf-8", "replace").splitlines():
                    if marker in line:
                        return line.strip()
        if waited >= WATCHDOG_START_S:
            return ""
        ctx.sleep(1)
        waited += 1


def _start_watchdog(ctx: Context, session: str) -> None:
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB
    log = _watchdog_log(ctx, session).open("a", encoding="utf-8")
    command = [sys.executable, str(Path(__file__).resolve()), "watchdog", "--session", session]
    try:
        subprocess.Popen(command, cwd=ctx.root, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=flags)  # fmt: skip
    except OSError:  # the job object does not allow breakaway: still detached, but tied to the job
        subprocess.Popen(command, cwd=ctx.root, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=flags & ~getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0))  # fmt: skip


def keep_awake(on: bool, display: bool = False) -> None:
    """Hold the laptop awake while a pod bills (Stage 11 D-023). Windows only; elsewhere nothing happens.
    `display` also keeps the screen on, so an idle screen-off does not start Modern Standby (session 3, 2026-12-09).
    No request stops a closed lid, the power button or a hibernate on an empty battery."""
    if sys.platform == "win32":
        import ctypes

        es_continuous, es_system_required, es_display_required = 0x80000000, 0x00000001, 0x00000002
        flags = (es_system_required | (es_display_required if display else 0)) if on else 0
        ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | flags)


def on_battery() -> bool | None:
    """True on battery, False on mains power, None when unknown (not Windows, or Windows cannot tell)."""
    if sys.platform != "win32":
        return None
    import ctypes

    class PowerStatus(ctypes.Structure):
        _fields_ = [("ac_line", ctypes.c_ubyte), ("battery_flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                    ("saver", ctypes.c_ubyte), ("life_s", ctypes.c_ulong), ("full_life_s", ctypes.c_ulong)]  # fmt: skip

    status = PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return None
    return {0: True, 1: False}.get(status.ac_line)


def _warn_if_on_battery() -> None:
    """Owner, 2026-12-09: session 3 was lost when the laptop, on battery, went to standby and then hibernated."""
    if on_battery():
        print("WARNING: the laptop is on battery. Windows can put it to sleep or hibernate it, which stops `wait` "
              "and the watchdog while the pod bills (session 3, 2026-12-09). Plug it in.", flush=True)  # fmt: skip


def cmd_watchdog(args: argparse.Namespace, ctx: Context) -> int:
    path = ctx.record_path(args.session)
    deadline = datetime.fromisoformat(_read(path)["deadline_utc"])
    # first, and flushed: `up` creates no pod until it reads this line (owner decision J)
    print(f"{ctx.stamp()} {args.session} watchdog started (pid {os.getpid()}; deadline {deadline.isoformat()})",
          flush=True)  # fmt: skip
    keep_awake(True)
    try:
        last_alive = ctx.now()
        while ctx.now() < deadline:
            if _read(path).get("ended_utc"):
                print(f"{ctx.stamp()} {args.session} already down; watchdog exits", flush=True)
                return 0
            if (ctx.now() - last_alive).total_seconds() >= WATCHDOG_ALIVE_EVERY_S:
                print(f"{ctx.stamp()} {args.session} watchdog alive", flush=True)
                last_alive = ctx.now()
            ctx.sleep(30)
        print(f"{ctx.stamp()} deadline reached: deleting {args.session}", flush=True)
        return _down(ctx, args.session)
    finally:
        keep_awake(False)


def _code(reply: podhttp.Reply | None) -> str:
    return "nothing (no connection)" if reply is None else f"HTTP {reply.status} ({reply.server or 'no server name'})"


def _get(ctx: Context, url: str, token: str, timeout: float = 30) -> bytes | None:
    """The body of a 200 answer, else None (any other status or no connection)."""
    reply = ctx.http("GET", url, token, None, timeout)
    return reply.body if reply is not None and reply.status == 200 else None


POD_LOGS = ("info.txt", "setup.log", "pip.log", "job.log", "summary.json")
LOGS_EVERY_S = 300  # `wait` keeps a masked copy at most 5 minutes old, in case the pod goes (owner decision G)
WAIT_GONE = 13  # exit code: the pod disappeared while `wait` watched it (the in-pod deadline deleted it)
# Owner, 2026-12-09 (session 3): `wait` re-raised any runpodctl error but "not found" and left without saving,
# fetching or tearing down. Now any error is tried again, then `wait` saves, fetches and tears down, with proof.
CTL_TRIES = 3
CTL_RETRY_S = 30
WAIT_CTL_ERROR = 14  # exit code: runpodctl kept failing; logs and results saved, torn down with proof


def _pod_gone(exc: Exception) -> bool:
    """runpodctl's answer for a pod that no longer exists (probe-3b: `pod get exit 1: ... pod not found`)."""
    return isinstance(exc, rp.Refused) and "not found" in str(exc).lower()


def _ctl_retry(ctx: Context, what: str, call: Callable[[], Any]) -> Any:
    """Runs a runpodctl call. Any error but "pod not found" (a timeout, the network, a crash) is reported and tried
    again, CTL_RETRY_S apart, CTL_TRIES times in all; the last error is raised. "Not found" is raised at once."""
    secrets = [ctx.values.get("S15_POD_TOKEN", ""), ctx.values.get("RUNPOD_API_KEY", "")]
    for attempt in range(1, CTL_TRIES + 1):
        try:
            return call()
        except Exception as exc:
            if _pod_gone(exc):
                raise
            said = job.redact(f"{type(exc).__name__}: {str(exc)[:200]}", secrets)
            print(f"{ctx.stamp()} runpodctl {what} failed (try {attempt} of {CTL_TRIES}): {said}", flush=True)
            if attempt == CTL_TRIES:
                raise
            ctx.sleep(CTL_RETRY_S)
    raise AssertionError("unreachable")  # pragma: no cover


def _down_retrying(ctx: Context, session: str) -> int:
    """`down` with retries. If it still fails, says so loudly and refuses: never a silent exit (owner, 2026-12-09)."""
    try:
        return int(_ctl_retry(ctx, "teardown", lambda: _down(ctx, session)))
    except Exception as exc:  # noqa: BLE001 (any failure here must end in the loud refusal below)
        record = _read(ctx.record_path(session))
        raise rp.Refused(
            f"TEARDOWN NOT PROVEN for {session} ({type(exc).__name__}). Still guarding: the in-pod deadline "
            f"{record.get('in_pod_deadline_utc')} and the laptop watchdog {record.get('deadline_utc')}. Run "
            f"`pod.py down --session {session}`, then `pod.py proof`"
        ) from None


def _save_logs(ctx: Context, session: str, record: Mapping[str, Any], quiet: bool = False) -> list[str]:
    """Saves the job's logs, masked, into the git-ignored `results/gpu/<session>/`. Never raises: a failure here is
    reported and the teardown that follows still runs (owner, 2026-12-05). `quiet`: the 5-minute copy, one line."""
    saved: list[str] = []
    try:
        token = ctx.values["S15_POD_TOKEN"]
        secrets = [token, ctx.values.get("RUNPOD_API_KEY", "")]
        logs = ctx.gpu_dir / session
        for name in POD_LOGS:
            data = _get(ctx, f"{record['base_url']}/{name}", token)
            if data:
                logs.mkdir(parents=True, exist_ok=True)
                (logs / name).write_text(job.redact(data.decode("utf-8", "replace"), secrets), encoding="utf-8",
                                         newline="\n")  # fmt: skip
                saved.append(name)
        print(f"logs saved ({', '.join(saved) or 'none answered'}) in results/gpu/{session}/", flush=True)
        if quiet:
            return saved
        for name in ("setup.log", "pip.log", "job.log"):
            text = (logs / name).read_text(encoding="utf-8") if name in saved else ""
            for line in job.error_lines(text):
                print(f"  {name}:", line[:300])
    except Exception as exc:  # noqa: BLE001 (never let log saving block a teardown)
        print(f"saving the logs failed ({type(exc).__name__}); the teardown goes ahead", flush=True)
    return saved


def _takes_inputs(task: str, b_star: str = "") -> bool:
    return any(s.name == "inputs" for s in st.plan(task, b_star or B_ARMS[0]))


def _adapter_record(ctx: Context) -> dict[str, str]:
    path = ctx.root / ADAPTER_RECORD
    return {str(k): str(v) for k, v in _read(path).items()} if path.exists() else {}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _fetch_adapters(ctx: Context, session: str, record: dict[str, Any]) -> list[str]:
    """Owner decision H (b): every adapter the pod reports as packed (in its live summary.json) comes to the laptop
    before any teardown, checked against the SHA-256 and size the pod reports, and is recorded. An adapter already
    here and recorded is skipped; one whose SHA-256 differs from the record is never overwritten. Never raises: a
    failure is reported, tried again at the next poll, and the teardown still runs. Returns the names fetched now."""
    got: list[str] = []
    if not any(s.name == "train" for s in st.plan(record["task"], B_ARMS[0])):
        return got
    try:
        token = ctx.values["S15_POD_TOKEN"]
        raw = _get(ctx, f"{record['base_url']}/summary.json", token)
        packed = (json.loads(raw).get("adapters") or {}) if raw else {}
        known = _adapter_record(ctx)
        for name, meta in sorted(packed.items()):
            digest, size = str(meta.get("sha256", "")), int(meta.get("bytes", -1))
            dest = ctx.root / ADAPTER_DIR / name
            if not ADAPTER_PACK.fullmatch(name) or len(digest) != 64:
                print(f"adapter entry {name[:40]!r} is not a packed adapter; ignored", flush=True)
                continue
            if name in known and known[name] != digest:
                print(f"REFUSED: {name} on the pod has SHA-256 {digest[:12]}, but {known[name][:12]} is recorded; "
                      "the recorded file is kept", flush=True)  # fmt: skip
                continue
            if name in known and dest.exists() and _sha256(dest) == digest:
                continue  # here and checked already
            body = _get(ctx, f"{record['base_url']}/adapters/{name}", token, timeout=900)
            if body is None or len(body) != size or hashlib.sha256(body).hexdigest() != digest:
                print(f"adapter {name}: not fetched or not the bytes the pod reported "
                      f"({0 if body is None else len(body)} of {size} bytes); tried again", flush=True)  # fmt: skip
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(".part")
            part.write_bytes(body)
            part.replace(dest)
            known[name] = digest
            _write(ctx.root / ADAPTER_RECORD, known)
            record.setdefault("adapters_fetched", {})[name] = {"sha256": digest, "bytes": size, "at_utc": ctx.stamp()}
            _write(ctx.record_path(session), record)
            got.append(name)
            print(f"adapter {name}: {size / 1e6:.1f} MB fetched, SHA-256 {digest[:12]} matches; kept in "
                  f"{ADAPTER_DIR.as_posix()}/, recorded in {ADAPTER_RECORD.as_posix()}", flush=True)  # fmt: skip
    except Exception as exc:  # noqa: BLE001 (never let a fetch block a teardown)
        print(f"fetching adapters failed ({type(exc).__name__}); the teardown goes ahead", flush=True)
    return got


def _current_step(ctx: Context, record: Mapping[str, Any]) -> str:
    """The step the job is in, from its live summary.json ("" while it has none, or if it cannot be read)."""
    try:
        raw = _get(ctx, f"{record['base_url']}/summary.json", ctx.values["S15_POD_TOKEN"])
        return str(((json.loads(raw) if raw else {}).get("current") or {}).get("step") or "")
    except (ValueError, AttributeError):
        return ""


def _inputs_not_pushed(ctx: Context, session: str, record: dict[str, Any]) -> list[str]:
    """Recorded adapters the pod expects that the session record on disk does not show as pushed (read from disk,
    so a `push` run by hand while `wait` runs counts, and is kept when `wait` writes the record)."""
    pushed = _read(ctx.record_path(session)).get("inputs_pushed") or {}
    record["inputs_pushed"] = {**(record.get("inputs_pushed") or {}), **pushed}
    return [n for n in sorted(_adapter_record(ctx)) if n not in record["inputs_pushed"]]


def _missing_adapters(record: Mapping[str, Any]) -> list[str]:
    """Adapters this session trains that have not reached the laptop."""
    done = set((record.get("adapters_fetched") or {}).keys())
    return [f"c{a[1:]}.tgz" for a in st.trained_in(record["task"]) if f"c{a[1:]}.tgz" not in done]


def _save_fetch_down(ctx: Context, session: str, record: dict[str, Any], code: int) -> int:
    """Every way out of `wait` except success: keep what the pod can still give, then tear down whatever happens."""
    try:
        _save_logs(ctx, session, record)
        _fetch_adapters(ctx, session, record)
        try:
            _fetch(ctx, session, record)
        except Exception as exc:  # noqa: BLE001
            print(f"no results archive fetched ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
    finally:
        _down_retrying(ctx, session)
    return code


def _unreachable(ctx: Context, session: str, record: dict[str, Any], reason: str, last: str, code: int) -> int:
    """The reachability gate's abort path: record why, tear down at once (with proof), report."""
    record["reachability"] = {"reached": False, "at_utc": ctx.stamp(), "reason": reason, "last_answer": last}
    _write(ctx.record_path(session), record)
    print(f"UNREACHABLE: {reason}; last answer {last}. Tearing down now.", flush=True)
    return _save_fetch_down(ctx, session, record, code)


def cmd_wait(args: argparse.Namespace, ctx: Context) -> int:
    """Watches the session. Owner, 2026-12-09 (session 3, lost while the laptop slept): warns on battery and holds
    the laptop and its screen awake for as long as it runs, released on every way out."""
    _warn_if_on_battery()
    keep_awake(True, display=True)
    try:
        return _wait(args, ctx)
    finally:
        keep_awake(False)


def _wait(args: argparse.Namespace, ctx: Context) -> int:
    path = ctx.record_path(args.session)
    record = _read(path)
    token = ctx.values["S15_POD_TOKEN"]
    uptimes: list[int] = []
    state = ""
    created = datetime.fromisoformat(record["create_started_utc"])
    booted: datetime | None = None
    reached = False
    last_saved: datetime | None = None
    watch_inputs = _takes_inputs(record["task"], record.get("b_star", ""))
    inputs_waiting_since: datetime | None = None
    for _ in range(max(1, int(args.timeout_s / args.every_s))):
        try:
            pod = _ctl_retry(ctx, "pod get", lambda: ctx.ctl.get(record["pod"]["id"], ctx.env()))
        except Exception as exc:  # noqa: BLE001 (owner, 2026-12-09: any runpodctl error, not only Refused)
            if not _pod_gone(exc):  # a timeout or network error, tried CTL_TRIES times: never read as gone
                print(f"runpodctl kept failing ({CTL_TRIES} tries): saving logs and results, then tearing down",
                      flush=True)  # fmt: skip
                return _save_fetch_down(ctx, args.session, record, WAIT_CTL_ERROR)
            # probe-3b: the pod deleted itself and `wait` crashed here with nothing saved (owner decision G, a)
            when = last_saved.isoformat(timespec="seconds") if last_saved else "never"
            print(f"the pod is gone ({str(exc)[:160]}); logs last saved {when}. Proving the teardown.", flush=True)
            record["gone_at_wait_utc"] = ctx.stamp()
            _write(path, record)
            proof = _down(ctx, args.session)
            return WAIT_GONE if proof == 0 else proof
        uptimes.append(int(pod.get("uptimeSeconds") or 0))
        if rp.crash_looping(uptimes):
            print(f"crash loop: the container's uptime reset twice ({uptimes[-6:]}); tearing down now")
            return _save_fetch_down(ctx, args.session, record, 9)
        if booted is None and uptimes[-1] > 0:
            booted = ctx.now() - timedelta(seconds=uptimes[-1])
        reply = ctx.http("GET", f"{record['base_url']}/status", token, None, 30)
        if reply is not None and reply.status == 200:
            if not reached:
                reached = True
                record["reachability"] = {"reached": True, "at_utc": ctx.stamp(), "after_boot_s":
                                          round((ctx.now() - (booted or created)).total_seconds())}  # fmt: skip
                _write(path, record)
            state = job.phase(reply.body.decode("utf-8", "replace"))
        else:
            state = ""
            # the reachability gate (owner, 2026-12-05): no answer through the proxy within 5 minutes of boot
            if booted is not None and ctx.now() - booted > timedelta(seconds=REACH_AFTER_BOOT_S):
                return _unreachable(ctx, args.session, record, f"no answer through the proxy within "
                                    f"{REACH_AFTER_BOOT_S} s of boot", _code(reply), 10)  # fmt: skip
            if booted is None and ctx.now() - created > timedelta(seconds=BOOT_WITHIN_S):
                return _unreachable(ctx, args.session, record, f"the container did not start within "
                                    f"{BOOT_WITHIN_S} s of the create", _code(reply), 11)  # fmt: skip
        shown = state or ("no answer yet: " + _code(reply))
        print(f"{ctx.stamp()} uptime {uptimes[-1]} s; phase {shown}", flush=True)
        if reached and state not in ("failed", "deadline"):  # those two fetch on their way out, below
            _fetch_adapters(ctx, args.session, record)  # each adapter as soon as it is packed (decision H, b)
        if watch_inputs and reached and state == "job":
            step = _current_step(ctx, record)
            if step == "inputs":
                missing = _inputs_not_pushed(ctx, args.session, record)
                if missing:
                    inputs_waiting_since = inputs_waiting_since or ctx.now()
                    waited = round((ctx.now() - inputs_waiting_since).total_seconds())
                    print(
                        f"PUSH INPUTS NOW: the pod's inputs step is waiting for {missing} ({waited} s); "
                        f"pod.py push --session {args.session} --file {ADAPTER_DIR.as_posix()}/<name>",
                        flush=True,
                    )
                    if waited >= INPUTS_MISSING_AFTER_S:
                        print(f"INPUTS MISSING after {INPUTS_MISSING_AFTER_S} s: {missing}. Saving logs and "
                              "results, then tearing down", flush=True)  # fmt: skip
                        return _save_fetch_down(ctx, args.session, record, WAIT_INPUTS_MISSING)
            elif step:  # past the inputs step: nothing more to watch
                watch_inputs = False
        if (
            reached
            and state not in ("done", "failed", "deadline")
            and (last_saved is None or ctx.now() - last_saved >= timedelta(seconds=LOGS_EVERY_S))
        ):
            _save_logs(ctx, args.session, record, quiet=True)
            last_saved = ctx.now()
        if state == "done":
            _save_logs(ctx, args.session, record)  # results, the self-delete test and `down` follow by hand
            missing = _missing_adapters(record)
            if missing:
                print(f"WARNING: adapters not on the laptop yet: {missing}; `down` tries once more first", flush=True)
            return 0
        if state in ("failed", "deadline"):
            print(f"the job reports phase {state}: saving logs and results, then tearing down", flush=True)
            return _save_fetch_down(ctx, args.session, record, 1)
        ctx.sleep(args.every_s)
    print(f"wait timed out after {args.timeout_s:g} s: saving logs and results, then tearing down", flush=True)
    return _save_fetch_down(ctx, args.session, record, 12)


def safe_extract(archive: bytes, dest: Path) -> list[str]:
    """Extract a results archive: regular files and folders only, nothing outside `dest`."""
    import io

    dest.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        members = tar.getmembers()
        for m in members:
            if not (m.isfile() or m.isdir()):
                raise rp.Refused(f"archive member {m.name!r} is not a plain file or folder")
            target = (dest / m.name).resolve()
            if not target.is_relative_to(dest.resolve()):
                raise rp.Refused(f"archive member {m.name!r} points outside the destination")
            if m.isfile():
                names.append(m.name)
        tar.extractall(dest, members=members, filter="data")
    return sorted(names)


def _fetch(ctx: Context, session: str, record: Mapping[str, Any]) -> list[str]:
    data = _get(ctx, f"{record['base_url']}/results.tgz", ctx.values["S15_POD_TOKEN"], timeout=600)
    if not data:
        raise rp.Refused("no results archive yet")
    # held-out answers go to the private store, never to the public tree
    dest = (ctx.root / "heldout" / "answers" if record["task"] == "m5" else ctx.root / "results" / "pod") / session
    names = safe_extract(data, dest)
    print(f"fetched {len(names)} files into {dest.relative_to(ctx.root).as_posix()}")
    return names


def cmd_fetch(args: argparse.Namespace, ctx: Context) -> int:
    _fetch(ctx, args.session, _read(ctx.record_path(args.session)))
    return 0


def cmd_push(args: argparse.Namespace, ctx: Context) -> int:
    record = _read(ctx.record_path(args.session))
    if not _takes_inputs(record.get("task", ""), record.get("b_star", "")):
        raise rp.Refused("only a session with an inputs step (m4s3, m5) takes inputs")
    name = args.name or args.file.name
    if not INPUT_NAME.fullmatch(name):
        raise rp.Refused(f"input name {name!r} is not allowed")
    known = _adapter_record(ctx)
    if name not in known:
        raise rp.Refused(f"{name} is not recorded in {ADAPTER_RECORD.as_posix()}")
    body = args.file.read_bytes()
    if hashlib.sha256(body).hexdigest() != known[name]:  # checked here and again on the pod (decision H, b)
        raise rp.Refused(f"{name} does not match the SHA-256 recorded when it was fetched; not sent")
    reply = _push_one(ctx, record, name, body)
    if reply is None or reply.status != 201:
        raise rp.Refused(f"upload of {name} answered {_code(reply)}")
    record.setdefault("inputs_pushed", {})[name] = {"sha256": known[name], "bytes": len(body), "at_utc": ctx.stamp()}
    _write(ctx.record_path(args.session), record)
    print(f"pushed {name} ({len(body)} bytes)")
    return 0


def _finish(ctx: Context, session: str) -> float:
    path = ctx.record_path(session)
    record = _read(path)
    record["ended_utc"] = ctx.stamp()
    cost = rp.session_cost(record["price_per_h_listed"], record["create_started_utc"], record["ended_utc"])
    record["estimated_cost_usd"] = cost
    ledger = ctx.ledger()
    try:
        reserved = ledger.reserve("gpu", max(cost, 1e-6))
    except CapError:
        reserved = 0  # already over the cap: recorded anyway (the ledger never hides spend)
    ledger.settle("gpu", reserved, cost, step=session, note=f"{record['gpu']} {record['price_per_h_listed']}/h")
    _write(path, record)
    return cost


def _down(ctx: Context, session: str) -> int:
    path = ctx.record_path(session)
    record = _read(path)
    if record.get("ended_utc"):
        print(f"{session} is already down ({record['ended_utc']})")
        return cmd_proof(argparse.Namespace(), ctx)
    env = ctx.env()
    pod_id = (record.get("pod") or {}).get("id")
    deleted = []
    for p in ctx.ctl.pods(env):  # by id and by name, so nothing of this session survives
        if (pod_id and p.get("id") == pod_id) or p.get("name") == f"{rp.NAME_PREFIX}{session}":
            try:
                ctx.ctl.delete(p["id"], env)
            except rp.Refused as exc:
                if not _pod_gone(exc):
                    raise
                print(f"pod {p.get('id')} went by itself while `down` ran (in-pod delete); the proof decides")
                continue
            deleted.append(rp.safe(p))
    record["deleted_at_down"] = deleted
    _write(path, record)
    cost = _finish(ctx, session)
    print(f"down {session}: deleted {len(deleted)} pod(s); estimated ${cost:.4f}")
    return cmd_proof(argparse.Namespace(), ctx)


def cmd_down(args: argparse.Namespace, ctx: Context) -> int:
    """The manual teardown tries once more for any adapter not yet on the laptop (the watchdog does not: at its
    deadline only the delete matters)."""
    record = _read(ctx.record_path(args.session))
    if not record.get("ended_utc") and record.get("base_url") and _missing_adapters(record):
        _fetch_adapters(ctx, args.session, record)
    return _down(ctx, args.session)


def cmd_proof(_args: argparse.Namespace, ctx: Context) -> int:
    env = ctx.env()
    record = rp.proof(ctx.ctl.pods(env), ctx.ctl.volumes(env), ctx.stamp())
    ctx.gpu_dir.mkdir(parents=True, exist_ok=True)
    with (ctx.gpu_dir / "teardown-proof.jsonl").open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(record, sort_keys=True) + "\n")
    print(f"proof {record['at_utc']}: {len(record['pods'])} pods, {record['network_volumes']} network volumes")
    return 0 if record["clean"] else 8


def cmd_preflight(_args: argparse.Namespace, _ctx: Context | None = None) -> int:
    values = preflight.read_env_file(ROOT / ".env")
    lines, ready = preflight.check(
        values, preflight.env_is_ignored(ROOT), preflight.runpodctl_ok(EXE, EXE.with_suffix(".exe.sha256"))
    )
    print("\n".join(lines))
    return 0 if ready else 1


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight")
    s = sub.add_parser("estimate")
    s.add_argument("--hours", type=float, required=True)
    s.add_argument("--gpu", choices=rp.GPU_IDS, default=rp.GPU_IDS[0])
    s = sub.add_parser("up")
    s.add_argument("--task", choices=job.TASKS, required=True)
    s.add_argument("--session", required=True)
    s.add_argument("--max-hours", type=float, required=True)
    s.add_argument("--gpu", choices=rp.GPU_IDS, default=rp.GPU_IDS[0])
    s.add_argument("--commit", help="defaults to origin/main")
    s.add_argument("--b-star", choices=B_ARMS, default="")
    s.add_argument("--no-watchdog", dest="watchdog", action="store_false", help="tests only")
    for name in ("down", "watchdog", "fetch"):
        sub.add_parser(name).add_argument("--session", required=True)
    s = sub.add_parser("wait")
    s.add_argument("--session", required=True)
    s.add_argument("--timeout-s", type=float, default=4 * 3600)
    s.add_argument("--every-s", type=float, default=30)
    s = sub.add_parser("push")
    s.add_argument("--session", required=True)
    s.add_argument("--file", type=Path, required=True)
    s.add_argument("--name")
    s = sub.add_parser("selfdelete-test")
    s.add_argument("--session", required=True)
    s.add_argument("--timeout-s", type=float, default=180)
    sub.add_parser("proof")
    return p


HANDLERS: dict[str, Callable[[argparse.Namespace, Context], int]] = {
    "estimate": cmd_estimate, "up": cmd_up, "down": cmd_down, "watchdog": cmd_watchdog, "wait": cmd_wait,
    "fetch": cmd_fetch, "push": cmd_push, "proof": cmd_proof, "selfdelete-test": cmd_selfdelete_test,
}  # fmt: skip


def main(argv: list[str] | None = None, ctx: Context | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.cmd == "preflight":
            return cmd_preflight(args)
        ctx = ctx or real_context()
        if args.cmd == "up" and not args.commit:
            done = subprocess.run(["git", "rev-parse", "origin/main"], cwd=ctx.root, capture_output=True, text=True,
                                  check=True)  # fmt: skip
            args.commit = done.stdout.strip()
        return HANDLERS[args.cmd](args, ctx)
    except rp.Refused as exc:
        print(f"REFUSED: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
