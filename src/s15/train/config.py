"""Training configuration: loaded from TOML, checked against the registration. No torch import here."""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TrainConfig:
    model_id: str
    revision: str
    dtype: str
    r: int
    alpha: int
    dropout: float
    target_modules: tuple[str, ...]
    learning_rate: float
    schedule: str
    warmup_ratio: float
    epochs: int
    micro_batch: int
    grad_accum: int
    max_length: int
    weight_decay: float
    gradient_checkpointing: bool
    seeds: tuple[int, ...]

    @property
    def effective_batch(self) -> int:
        return self.micro_batch * self.grad_accum

    def as_dict(self) -> dict[str, object]:
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in self.__dict__.items()}


def load(path: Path) -> TrainConfig:
    d = tomllib.loads(path.read_text(encoding="utf-8"))
    m, lo, t = d["model"], d["lora"], d["train"]
    cfg = TrainConfig(
        model_id=m["id"],
        revision=m["revision"],
        dtype=m["dtype"],
        r=int(lo["r"]),
        alpha=int(lo["alpha"]),
        dropout=float(lo["dropout"]),
        target_modules=tuple(lo["target_modules"]),
        learning_rate=float(t["learning_rate"]),
        schedule=t["schedule"],
        warmup_ratio=float(t["warmup_ratio"]),
        epochs=int(t["epochs"]),
        micro_batch=int(t["micro_batch"]),
        grad_accum=int(t["grad_accum"]),
        max_length=int(t["max_length"]),
        weight_decay=float(t["weight_decay"]),
        gradient_checkpointing=bool(t["gradient_checkpointing"]),
        seeds=tuple(int(s) for s in t["seeds"]),
    )
    if cfg.schedule != "cosine":
        raise ValueError("only the registered cosine schedule is implemented")
    return cfg


def total_steps(n_examples: int, cfg: TrainConfig) -> int:
    """Optimizer steps: ceil(examples / effective batch) per epoch."""
    return math.ceil(n_examples / cfg.effective_batch) * cfg.epochs


def slice_stop(steps_done: int, elapsed_s: float, max_steps: int, max_seconds: float) -> str:
    """Probe slice (owner decision G): why to stop before the next step ("steps", "time"), or "" to go on."""
    if steps_done >= max_steps:
        return "steps"
    if elapsed_s >= max_seconds:
        return "time"
    return ""


def lr_at(step: int, total: int, cfg: TrainConfig) -> float:
    """Linear warm-up then cosine decay to 0, as a multiplier of the learning rate (step counts from 0)."""
    warm = max(1, math.ceil(total * cfg.warmup_ratio))
    if step < warm:
        return (step + 1) / warm
    progress = (step - warm) / max(1, total - warm)
    return 0.5 * (1 + math.cos(math.pi * min(1.0, progress)))
