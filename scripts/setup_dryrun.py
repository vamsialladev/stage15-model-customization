"""A $0 dry run of the pod's setup step on this laptop (owner decision F, 2026-12-05). Not run in CI.

    .venv/Scripts/python scripts/setup_dryrun.py [--commit SHA] [--work DIR]

Probe-3's pod failed at its first step: the pinned vLLM image has no `git`, so the wrapper's `git clone` could not
run. This script repeats the wrapper's setup (`s15.pod.job.script`) as closely as a CPU laptop can, before any pod:

1. **Image:** reads the pinned image's build history from Docker Hub (manifest and config only, no layers) and
   reports whether it installs `git`; the wrapper must install it when it does not.
2. **Clone:** `git clone` of this public repo, `git checkout` of the commit, `git rev-parse HEAD` equal to it:
   the wrapper's commands.
3. **Install:** a fresh virtual environment on this Python (3.12, like the image's 3.12.3), then
   `pip install -c hold.txt -r requirements-pod.txt` from the clone, where hold.txt holds the image's versions
   read on probe-3 (torch 2.14.0, transformers 5.22.2; CPU wheels here). vLLM is Linux-only and is not installed.
4. **Imports:** `scripts/pod_job.py --help` and `scripts/build_data.py --help` in the clone (everything they import
   at the top), then the modules the job imports later (peft, the LoRA trainer, the merge).

Each step's result goes to `results/tmp/setup-dryrun.txt`; the exit code is 0 only if every step passed.
Difference from the pod: Windows and CPU wheels, no vLLM, and the image's other packages are absent. Running the
same steps inside the image itself (a 10+ GB pull) needs the owner's "machine is free".
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import pod  # noqa: E402
from s15.pod import job  # noqa: E402

# The image's own versions, read from probe-3's info.txt (verification row 53); the wrapper holds them fixed.
IMAGE_HELD = {"torch": "2.14.0", "transformers": "5.22.2"}
# the image has them installed: here they are installed at those versions, not only constrained
IMAGE_HELD_SPECS = [f"{name}=={version}" for name, version in sorted(IMAGE_HELD.items())]
REGISTRY = "https://registry-1.docker.io/v2"
ACCEPT = ", ".join((
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
))  # fmt: skip
USER_AGENT = "stage15-model-customization/setup-dryrun"
LATER_IMPORTS = "import peft, s15.train.lora, s15.train.inprocess, s15.train.examples, s15.train.config"


# ---------- pure pieces (unit-tested) ----------


def installs(history: Sequence[str], package: str) -> bool:
    """True if an `apt-get install` step of the image names the package as a word."""
    for step in history:
        if "apt-get install" in step and package in step.replace("\\", " ").split():
            return True
    return False


def hold_text(held: dict[str, str]) -> str:
    return "".join(f"{name}=={version}\n" for name, version in sorted(held.items()))


def wrapper_installs_git_when_missing(script: str) -> bool:
    """The wrapper must install git itself: the pinned image has none."""
    return "command -v git" in script and "apt-get install" in script and " git" in script


# ---------- steps ----------


def _get_json(url: str, headers: dict[str, str]) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})  # noqa: S310 (fixed https)
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        return json.loads(resp.read())


def image_history(image: str) -> list[str]:
    repo, digest = image.split("@", 1)
    token = _get_json(f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull", {})
    auth = {"Authorization": f"Bearer {token['token']}"}
    manifest = _get_json(f"{REGISTRY}/{repo}/manifests/{digest}", {**auth, "Accept": ACCEPT})
    if "manifests" in manifest:
        amd64 = next(m for m in manifest["manifests"] if m.get("platform", {}).get("architecture") == "amd64")
        manifest = _get_json(f"{REGISTRY}/{repo}/manifests/{amd64['digest']}", {**auth, "Accept": ACCEPT})
    config = _get_json(f"{REGISTRY}/{repo}/blobs/{manifest['config']['digest']}", auth)
    return [h.get("created_by", "") for h in config.get("history", [])]


def run(cmd: Sequence[str], cwd: Path | None = None, timeout: float = 1800) -> tuple[bool, str]:
    done = subprocess.run(list(cmd), cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    tail = (done.stdout + done.stderr).strip().splitlines()[-6:]
    return done.returncode == 0, " | ".join(t.strip() for t in tail)[:600]


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--commit", help="defaults to origin/main")
    parser.add_argument("--work", type=Path, help="defaults to a new temporary folder")
    args = parser.parse_args(argv)
    commit = args.commit or subprocess.run(["git", "rev-parse", "origin/main"], cwd=ROOT, capture_output=True,
                                           text=True, check=True).stdout.strip()  # fmt: skip
    work = args.work or Path(tempfile.mkdtemp(prefix="s15-setup-"))
    results: list[tuple[str, bool, str, float]] = []

    def step(name: str, fn: Callable[[], tuple[bool, str]]) -> bool:
        t0 = time.perf_counter()
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001 (each step reports; the run goes on where it can)
            ok, detail = False, f"{type(exc).__name__}: {str(exc)[:300]}"
        results.append((name, ok, detail, round(time.perf_counter() - t0, 1)))
        print(f"{'PASS' if ok else 'FAIL'} {name} ({results[-1][3]} s): {detail}", flush=True)
        return ok

    def image() -> tuple[bool, str]:
        history = image_history(pod.IMAGE)
        has_git = installs(history, "git")
        fixed = wrapper_installs_git_when_missing(job.script(commit, "probe"))
        return has_git or fixed, (f"image installs git: {'yes' if has_git else 'no'}; the wrapper installs it when "
                                  f"missing: {'yes' if fixed else 'NO'} ({len(history)} build steps read)")  # fmt: skip

    repo = work / "repo"

    def clone() -> tuple[bool, str]:
        for cmd in (["git", "clone", "-q", job.REPO_URL, str(repo)], ["git", "checkout", "-q", commit]):
            ok, detail = run(cmd, cwd=repo if cmd[1] == "checkout" else None)
            if not ok:
                return False, f"{' '.join(cmd[:2])}: {detail}"
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=False)
        return head.stdout.strip() == commit, f"HEAD {head.stdout.strip()[:12]}, wanted {commit[:12]}"

    venv = work / "venv"
    py = venv_python(venv)

    def install() -> tuple[bool, str]:
        ok, detail = run([sys.executable, "-m", "venv", str(venv)])
        if not ok:
            return False, f"venv: {detail}"
        (work / "hold.txt").write_text(hold_text(IMAGE_HELD), encoding="utf-8")
        ok, detail = run([str(py), "-m", "pip", "install", "-q", "-c", str(work / "hold.txt"), "-r",
                          str(repo / "requirements-pod.txt"), *IMAGE_HELD_SPECS], cwd=repo, timeout=3600)  # fmt: skip
        return ok, detail or "installed"

    def imports() -> tuple[bool, str]:
        for script in ("scripts/pod_job.py", "scripts/build_data.py"):
            ok, detail = run([str(py), script, "--help"], cwd=repo)
            if not ok:
                return False, f"{script} --help: {detail}"
        ok, detail = run([str(py), "-c", f"import sys; sys.path.insert(0, 'src'); {LATER_IMPORTS}"], cwd=repo)
        return ok, detail or "pod_job.py, build_data.py and the training modules import"

    step("image has git, or the wrapper installs it", image)
    if step("clone at the commit", clone) and step("pip install with the image's versions held", install):
        step("imports", imports)
    passed = len(results) == 4 and all(r[1] for r in results)
    lines = [f"# Setup dry run, {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", f"commit {commit}",
             f"python {sys.version.split()[0]}, held {IMAGE_HELD}", ""]  # fmt: skip
    lines += [f"{'PASS' if ok else 'FAIL'} | {name} | {seconds} s | {detail}" for name, ok, detail, seconds in results]
    lines += ["", "RESULT " + ("PASS" if passed else "FAIL")]
    out = ROOT / "results" / "tmp" / "setup-dryrun.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"RESULT {'PASS' if passed else 'FAIL'}; report in results/tmp/setup-dryrun.txt; work folder {work}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
