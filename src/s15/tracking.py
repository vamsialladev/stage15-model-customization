"""Experiment tracking as logged JSON (ADR 0008): one `run.json` per run, MLflow-shaped (params, metrics, tags)."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def config_hash(config: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def git_commit(root: Path) -> str:
    try:
        cmd = ["git", "-C", str(root), "rev-parse", "HEAD"]  # fixed arguments
        out = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=10)  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out.stdout.strip()


@dataclass
class Run:
    run_id: str
    arm: str
    kind: str  # "eval" or "train"
    params: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    tags: dict[str, str] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)  # name -> relative path or SHA-256
    started: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    ended: str = ""

    def finish(self, folder: Path, root: Path) -> Path:
        self.ended = datetime.now(UTC).isoformat(timespec="seconds")
        self.tags.setdefault("git_commit", git_commit(root))
        self.tags.setdefault("python", platform.python_version())
        self.tags.setdefault("config_sha256", config_hash(self.params))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "run.json"
        path.write_text(
            json.dumps(self.__dict__, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return path
