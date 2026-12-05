"""The in-pod wrapper (ADR 0009; Stage 11 D-017): a self-diagnosing job whose results come back over one port.

The pod's entrypoint is replaced by a bash script that:

1. writes host facts to `info.txt` (GPU, driver, CUDA, torch, vLLM, memory, disk);
2. installs `git` with apt if the image has none (the pinned image has none: probe-3), clones this public repo at
   one commit and checks the commit (output in `setup.log`), then installs `requirements-pod.txt` with the
   image's own torch, transformers and vLLM held fixed (pip fails rather than replacing them);
3. runs `scripts/pod_job.py --task <task>`, which fetches the pinned public data, rebuilds the case sets, refuses
   unless the rebuild equals the committed manifest and seal, and does the task's work;
4. packs `out/` into `results.tgz`;
5. serves `status`, `info.txt`, `pip.log`, `job.log` and `results.tgz` on port 8000 to requests that carry
   `Authorization: Bearer <S15_POD_TOKEN>` only (anything else gets 401). The server stays up after the job ends,
   so the container does not restart and nothing is lost before the laptop fetches it and deletes the pod.
   It also accepts `PUT /in/<name>` with the same token (M5's adapters from M4: no volume, no published copy, no
   token in the pod); the job checks each file against M4's recorded SHA-256 before using it.

No RunPod key of ours and no API key reach the pod. The script and server travel base64-encoded in the pod's
environment.

In-pod deadline (ADR 0015): the server holds a deadline (`S15_DEADLINE_EPOCH`, a few minutes before the laptop
watchdog's). At the deadline it stops the job and deletes its own pod through RunPod's API with the pod-scoped key
RunPod sets inside every pod (`RUNPOD_API_KEY`, `RUNPOD_POD_ID`), so the pod stops billing even if the laptop is off.
That key's powers are not documented, so `POST /selfdelete` (same token) runs the same path on demand: the probe
tests it once its results are fetched, and `selfdelete.log` records each HTTP status (never the key).
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Sequence

from s15.pod.steps import check_args

REPO_URL = "https://github.com/vamsialladev/stage15-model-customization.git"
POD_DIR = "/s15"
TASKS = ("probe", "m4", "m5")
FILES = ("status", "info.txt", "setup.log", "pip.log", "job.log", "results.tgz", "selfdelete.log")
PHASES = ("info", "setup", "job", "pack", "done", "failed", "deadline")
# RunPod's terminate call (docs.runpod.io/api-reference-v2/pods/terminate-a-pod), then the older REST address
SELF_DELETE_URLS = ("https://api.runpod.io/v2/pods/{}", "https://rest.runpod.io/v1/pods/{}")

# Served on port 8000 inside the pod. Standard library only; the token is compared in constant time.
SERVER = r"""
import hmac, os, http.server, pathlib, re, subprocess, threading, time, urllib.error, urllib.request
TOKEN = ("Bearer " + os.environ["S15_POD_TOKEN"]).encode()
ROOT = pathlib.Path(os.environ.get("S15_SERVE_DIR", "/s15/serve"))
INBOX = pathlib.Path(os.environ.get("S15_IN_DIR", "/s15/in"))
FILES = {"/status", "/info.txt", "/setup.log", "/pip.log", "/job.log", "/results.tgz", "/selfdelete.log"}
NAME = re.compile(r"/in/([a-z0-9][a-z0-9_.-]{0,80})")
MAX_UPLOAD = 400_000_000
URLS = __URLS__
OPEN = urllib.request.urlopen
RUN = subprocess.run
def note(line):
    with (ROOT / "selfdelete.log").open("a") as fh:
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + line + "\n")
def self_delete(reason):
    note(reason)
    (ROOT / "status").write_text("phase deadline; " + reason + "\n")
    for pattern in ("scripts/pod_job.py", "vllm.entrypoints", "llama-server"):
        RUN(["pkill", "-TERM", "-f", pattern], check=False)
    pod, key = os.environ.get("RUNPOD_POD_ID", ""), os.environ.get("RUNPOD_API_KEY", "")
    if not pod or not key:
        note("no RUNPOD_POD_ID or pod-scoped RUNPOD_API_KEY in the pod: cannot delete itself")
        return False
    for url in URLS:
        host = url.split("/")[2]
        note("DELETE " + host + " ...")
        req = urllib.request.Request(url.format(pod), method="DELETE", headers={"Authorization": "Bearer " + key})
        try:
            with OPEN(req, timeout=30) as resp:
                code = str(resp.status)
        except urllib.error.HTTPError as exc:
            code = str(exc.code)
        except Exception as exc:
            code = type(exc).__name__
        note("DELETE " + host + " -> " + code)
        if code in ("200", "202", "204"):
            return True
    return False
def start_deadline():
    deadline = float(os.environ.get("S15_DEADLINE_EPOCH", "0"))
    if deadline <= 0:
        note("no deadline set")
        return None
    def run():
        time.sleep(max(0.0, deadline - time.time()))
        self_delete("in-pod deadline reached")
    t = threading.Thread(target=run, daemon=True); t.start(); return t
class Handler(http.server.BaseHTTPRequestHandler):
    def _authorised(self):
        if hmac.compare_digest(self.headers.get("Authorization", "").encode(), TOKEN):
            return True
        self.send_response(401); self.end_headers(); return False
    def do_POST(self):
        if not self._authorised():
            return
        if self.path.split("?")[0] != "/selfdelete":
            self.send_response(404); self.end_headers(); return
        self.send_response(202); self.end_headers()
        threading.Thread(target=self_delete, args=("self-delete test from the laptop",), daemon=True).start()
    def do_PUT(self):
        if not self._authorised():
            return
        m = NAME.fullmatch(self.path.split("?")[0])
        size = int(self.headers.get("Content-Length", "-1"))
        if not m or ".." in m.group(1) or not 0 < size <= MAX_UPLOAD:
            self.send_response(400); self.end_headers(); return
        INBOX.mkdir(parents=True, exist_ok=True)
        part = INBOX / (m.group(1) + ".part")
        with part.open("wb") as fh:
            left = size
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                fh.write(chunk); left -= len(chunk)
        if left:
            part.unlink(); self.send_response(400); self.end_headers(); return
        part.replace(INBOX / m.group(1))
        self.send_response(201); self.end_headers()
    def do_GET(self):
        if not self._authorised():
            return
        name = self.path.split("?")[0]
        if name not in FILES:
            self.send_response(404); self.end_headers(); return
        path = ROOT / name.lstrip("/")
        data = path.read_bytes() if path.exists() else b""
        if name.endswith(".log"):
            data = data[-2_000_000:]
        self.send_response(200)
        kind = "application/gzip" if name.endswith(".tgz") else "text/plain; charset=utf-8"
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *args):
        pass
def main():
    start_deadline()
    port = int(os.environ.get("S15_POD_PORT", "8000"))
    http.server.ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
main()
""".replace("__URLS__", repr(SELF_DELETE_URLS))


# The pinned vLLM image installs no git (probe-3; verification row 54). It runs as root, so apt can add it.
ENSURE_GIT = r"""  if ! command -v git > /dev/null 2>&1; then
    echo "== git is not in the image: apt-get install git" >> $S/setup.log
    { apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends git; } \
      >> $S/setup.log 2>&1
  fi
  echo "== $(git --version 2>&1)" >> $S/setup.log"""


def script(commit: str, task: str, args: Sequence[str] = ()) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("the commit must be a full 40-character SHA")
    if task not in TASKS:
        raise ValueError(f"unknown task {task!r}; one of {TASKS}")
    extra = " ".join(check_args(args))
    d = POD_DIR
    return f"""set -u
D={d}; S=$D/serve; mkdir -p $S $D/out $D/work
st() {{ echo "phase $1; $(date -u +%FT%TZ)" > $S/status; }}
st info
{{
  echo "== $(date -u +%FT%TZ)"
  echo "== nvidia-smi"; nvidia-smi 2>&1
  echo "== driver"; cat /proc/driver/nvidia/version 2>&1
  echo "== python"; python3 --version 2>&1
  echo "== torch"; python3 -c "import torch; print(torch.__version__, 'cuda', torch.version.cuda, \\
torch.cuda.is_available()); print(torch.cuda.get_device_name(0)); print('free,total', torch.cuda.mem_get_info())" 2>&1
  echo "== transformers"; python3 -c "import transformers; print(transformers.__version__)" 2>&1
  echo "== vllm"; python3 -c "import vllm; print(vllm.__version__)" 2>&1
  echo "== memory"; free -m 2>&1
  echo "== disk"; df -h / 2>&1
  echo "== cpus"; nproc 2>&1
}} > $S/info.txt 2>&1
(
  st setup
{ENSURE_GIT}
  if git clone -q {REPO_URL} $D/repo >> $S/setup.log 2>&1 && cd $D/repo \\
     && git checkout -q {commit} >> $S/setup.log 2>&1 && [ "$(git rev-parse HEAD)" = "{commit}" ]; then
    echo "== repo at {commit}" >> $S/setup.log
    python3 -m pip freeze 2>/dev/null | grep -iE '^(torch|transformers|vllm|tokenizers|safetensors)==' > $D/hold.txt
    if python3 -m pip install -q -c $D/hold.txt -r requirements-pod.txt > $S/pip.log 2>&1; then
      st job
      python3 scripts/pod_job.py --task {task} --work $D/work --out $D/out --inbox $D/in {extra} > $S/job.log 2>&1
      code=$?
      echo "JOB_EXIT $code $(date -u +%FT%TZ)" >> $S/job.log
    else
      code=97; echo "PIP_FAILED" >> $S/pip.log
    fi
  else
    code=98; echo "CLONE_OR_CHECKOUT_FAILED" > $S/job.log
  fi
  st pack
  tar -C $D/out -czf $S/results.tgz . 2>> $S/job.log
  if [ "$code" -eq 0 ]; then st done; else st "failed $code"; fi
) &
exec python3 -c "import base64, os; exec(base64.b64decode(os.environ['S15_POD_SRV']))"
"""


BOOTSTRAP = 'echo "$S15_POD_SH" | base64 -d > /tmp/s15.sh && exec bash /tmp/s15.sh'


def docker_args() -> str:
    """runpodctl's JSON form replaces the image's entrypoint with bash. No secret in it."""
    return json.dumps({"entrypoint": ["/bin/bash", "-c"], "cmd": [BOOTSTRAP]})


def pod_env(commit: str, task: str, token: str, deadline_epoch: int, args: Sequence[str] = ()) -> dict[str, str]:
    """The pod's environment. Never a RunPod key of ours: RunPod sets the pod's own pod-scoped key itself."""
    if len(token) < 32:
        raise ValueError("the pod's file token must be at least 32 characters")
    if deadline_epoch <= 0:
        raise ValueError("every pod gets an in-pod deadline")
    return {
        "S15_POD_SH": base64.b64encode(script(commit, task, args).encode()).decode(),
        "S15_POD_SRV": base64.b64encode(SERVER.encode()).decode(),
        "S15_POD_TOKEN": token,
        "S15_DEADLINE_EPOCH": str(int(deadline_epoch)),
    }


def phase(status: str) -> str:
    """'info', 'setup', 'job', 'pack', 'done', 'failed' or '' from the wrapper's status line."""
    m = re.search(r"phase (\w+)", status)
    return m.group(1) if m and m.group(1) in PHASES else ""


_PATTERNS = (
    re.compile(r"rpa_[A-Za-z0-9]{8,}"),
    re.compile(r"hf_[A-Za-z0-9]{8,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{10,}"),
    re.compile(r"(?i)\b(api[_-]?key|token|secret|password)(['\"]?\s*[:=]\s*['\"]?)[^\s,'\"}]+"),
)


def redact(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "[masked]")
    for i, p in enumerate(_PATTERNS):
        text = p.sub(r"\1\2[masked]" if i == 3 else "[masked]", text)
    return text


def error_lines(log: str, limit: int = 12) -> list[str]:
    keys = ("error", "traceback", "exception", "job_exit", "_failed", "fatal:", "killed", "out of memory", "refused")
    return [ln.strip() for ln in log.splitlines() if any(k in ln.lower() for k in keys)][-limit:]
