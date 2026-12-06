"""The LoRA training loop (preregistration §4). A plain PyTorch loop, so every registered setting is visible here.

Fixed epochs, no early stopping, no checkpoint selection. Loss on answer tokens only. Each optimizer step is a span
with loss, tokens per second and GPU memory (no text, ADR 0011). Returns the metrics that go into `run.json`.
"""

from __future__ import annotations

import hashlib
import math
import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from opentelemetry.trace import Tracer

from s15.tracing import set_attributes
from s15.train.config import TrainConfig, lr_at, slice_stop, total_steps
from s15.train.examples import ChatExample

IGNORE = -100


@dataclass
class Encoded:
    input_ids: list[int]
    labels: list[int]


def encode(tokenizer: Any, ex: ChatExample) -> Encoded:
    """Prompt tokens are masked; the answer and its end-of-turn token are learned."""
    prompt = tokenizer.apply_chat_template(ex.prompt_messages, tokenize=False, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(
        [*ex.prompt_messages, {"role": "assistant", "content": ex.answer}], tokenize=False
    )
    if not full.startswith(prompt):
        raise ValueError("the chat template does not extend the prompt with the answer; cannot mask the prompt")
    p_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tokenizer(full[len(prompt) :].rstrip("\n"), add_special_tokens=False)["input_ids"]
    return Encoded(p_ids + a_ids, [IGNORE] * len(p_ids) + a_ids)


def encode_all(tokenizer: Any, examples: Sequence[ChatExample], max_length: int) -> tuple[list[Encoded], int]:
    """(kept, dropped): examples longer than max_length are dropped and counted (registration §4)."""
    kept: list[Encoded] = []
    dropped = 0
    for ex in examples:
        enc = encode(tokenizer, ex)
        if len(enc.input_ids) > max_length:
            dropped += 1
            continue
        kept.append(enc)
    return kept, dropped


def collate(batch: Sequence[Encoded], pad_id: int) -> dict[str, torch.Tensor]:
    width = max(len(e.input_ids) for e in batch)
    ids = [e.input_ids + [pad_id] * (width - len(e.input_ids)) for e in batch]
    labels = [e.labels + [IGNORE] * (width - len(e.labels)) for e in batch]
    mask = [[1] * len(e.input_ids) + [0] * (width - len(e.input_ids)) for e in batch]
    return {"input_ids": torch.tensor(ids), "labels": torch.tensor(labels), "attention_mask": torch.tensor(mask)}


def seed_everything(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def attach_lora(model: Any, cfg: TrainConfig) -> Any:
    from peft import LoraConfig, get_peft_model

    lora = LoraConfig(
        r=cfg.r,
        lora_alpha=cfg.alpha,
        lora_dropout=cfg.dropout,
        target_modules=list(cfg.target_modules),
        task_type="CAUSAL_LM",
        bias="none",
    )
    if cfg.gradient_checkpointing:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    return get_peft_model(model, lora)


@torch.no_grad()
def eval_loss(model: Any, data: Sequence[Encoded], pad_id: int, batch: int, device: str) -> float:
    """Dev loss under no_grad and eval mode: nothing is kept for a backward pass (tests/test_train_smoke.py).

    On CUDA the allocator's unused cached blocks are released first. In probe-3c the dev pass asked for 2.2 GB (one
    micro-batch's float32 logits) while 22.5 GB sat in a fragmented cache: the request failed, the allocator freed its
    cache and retried, and the pass finished (owner decision H; verification row 69)."""
    if device == "cuda":
        torch.cuda.empty_cache()
    model.eval()
    total, count = 0.0, 0
    for i in range(0, len(data), batch):
        b = {k: v.to(device) for k, v in collate(data[i : i + batch], pad_id).items()}
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
            out = model(**b)
        n = int((b["labels"][:, 1:] != IGNORE).sum())
        total += float(out.loss) * n
        count += n
    model.train()
    return total / max(1, count)


def optimizer_step(
    model: Any, data: Sequence[Encoded], group: Sequence[Sequence[int]], pad_id: int, device: str,
    params: Sequence[Any], opt: Any, sched: Any,
) -> tuple[float, int]:  # fmt: skip
    """One registered optimizer step (grad_accum micro-batches); (loss, tokens). Shared by `train` and `measure`."""
    loss_sum = 0.0
    step_tokens = 0
    for idx in group:
        batch = {k: v.to(device) for k, v in collate([data[i] for i in idx], pad_id).items()}
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
            out = model(**batch)
        (out.loss / len(group)).backward()
        loss_sum += float(out.loss.detach()) / len(group)
        step_tokens += int(batch["attention_mask"].sum())
    torch.nn.utils.clip_grad_norm_(params, 1.0)
    opt.step()
    sched.step()
    opt.zero_grad(set_to_none=True)
    if device == "cuda":
        torch.cuda.synchronize()  # the step's time is the GPU's, not only the launch
    return loss_sum, step_tokens


def measure(
    model: Any,
    tokenizer: Any,
    cfg: TrainConfig,
    seed: int,
    train_examples: Sequence[ChatExample],
    dev_examples: Sequence[ChatExample],
    max_steps: int,
    max_seconds: float,
    on_step: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Probe only (owner decision G): the registered loop's first optimizer steps on the full training set, stopped
    after `max_steps` or `max_seconds`, whichever comes first, then one timed dev-loss pass over `dev_examples`.
    It measures time, tokens and memory for the M4 plan; nothing is saved and no number is a result."""
    if max_steps < 2 or max_seconds <= 0:
        raise ValueError("a slice needs at least 2 steps (the first one warms up) and a time limit")
    seed_everything(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
    t0 = time.perf_counter()
    data, dropped = encode_all(tokenizer, train_examples, cfg.max_length)
    dev, _ = encode_all(tokenizer, dev_examples, cfg.max_length)
    encode_s = time.perf_counter() - t0
    model = attach_lora(model, cfg).to(device)
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=cfg.learning_rate, weight_decay=cfg.weight_decay)
    steps = total_steps(len(data), cfg)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: lr_at(s, steps, cfg))
    order = torch.randperm(len(data), generator=torch.Generator().manual_seed(seed)).tolist()
    micro = [order[i : i + cfg.micro_batch] for i in range(0, len(order), cfg.micro_batch)]
    seconds: list[float] = []
    tokens: list[int] = []
    stopped_by = "epoch end"
    started = time.perf_counter()
    for g in range(0, len(micro), cfg.grad_accum):
        stop = slice_stop(len(seconds), time.perf_counter() - started, max_steps, max_seconds)
        if stop:
            stopped_by = stop
            break
        t = time.perf_counter()
        loss, step_tokens = optimizer_step(model, data, micro[g : g + cfg.grad_accum], pad_id, device, params, opt,
                                           sched)  # fmt: skip
        seconds.append(time.perf_counter() - t)
        tokens.append(step_tokens)
        mem = torch.cuda.max_memory_allocated() / 1e9 if device == "cuda" else 0.0
        if on_step:
            on_step({"step": len(seconds) - 1, "seconds": round(seconds[-1], 3), "tokens": step_tokens,
                     "loss": round(loss, 4), "peak_gpu_mem_gb": round(mem, 3)})  # fmt: skip
    t = time.perf_counter()
    eval_loss(model, dev, pad_id, cfg.micro_batch, device)
    dev_eval_s = time.perf_counter() - t
    steady_s, steady_tokens = seconds[1:] or seconds, tokens[1:] or tokens  # the first step warms up
    return {
        "seed": seed,
        "device": device,
        "examples": len(data),
        "dropped_too_long": dropped,
        "steps_measured": len(seconds),
        "stopped_by": stopped_by,
        "steps_per_epoch": math.ceil(len(data) / cfg.effective_batch),
        "registered_steps": steps,
        "encode_s": round(encode_s, 2),
        "first_step_s": round(seconds[0], 3) if seconds else None,
        "mean_step_s": round(sum(steady_s) / len(steady_s), 4) if steady_s else None,
        "median_step_s": round(sorted(steady_s)[len(steady_s) // 2], 4) if steady_s else None,
        "max_step_s": round(max(steady_s), 4) if steady_s else None,
        "tokens_per_s": round(sum(steady_tokens) / sum(steady_s), 1) if steady_s else None,
        "mean_tokens_per_step": round(sum(steady_tokens) / len(steady_tokens), 1) if steady_tokens else None,
        "peak_gpu_mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 3) if device == "cuda" else 0.0,
        "peak_gpu_reserved_gb": round(torch.cuda.max_memory_reserved() / 1e9, 3) if device == "cuda" else 0.0,
        "dev_rows": len(dev),
        "dev_eval_s": round(dev_eval_s, 2),
        "step_seconds": [round(s, 3) for s in seconds],
    }


def train(
    model: Any,
    tokenizer: Any,
    cfg: TrainConfig,
    seed: int,
    train_examples: Sequence[ChatExample],
    dev_examples: Sequence[ChatExample],
    out_dir: Path,
    tracer: Tracer,
    run_id: str,
) -> dict[str, Any]:
    seed_everything(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
    data, dropped = encode_all(tokenizer, train_examples, cfg.max_length)
    dev, dev_dropped = encode_all(tokenizer, dev_examples, cfg.max_length)
    model = attach_lora(model, cfg).to(device)
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    trainable = sum(p.numel() for p in params)
    opt = torch.optim.AdamW(params, lr=cfg.learning_rate, weight_decay=cfg.weight_decay)
    steps = total_steps(len(data), cfg)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: lr_at(s, steps, cfg))
    gen = torch.Generator().manual_seed(seed)
    losses: list[dict[str, float]] = []
    dev_losses: list[float] = []
    step = 0
    started = time.perf_counter()
    tokens_seen = 0
    for _epoch in range(cfg.epochs):
        order = torch.randperm(len(data), generator=gen).tolist()
        micro = [order[i : i + cfg.micro_batch] for i in range(0, len(order), cfg.micro_batch)]
        for g in range(0, len(micro), cfg.grad_accum):
            group = micro[g : g + cfg.grad_accum]
            t0 = time.perf_counter()
            loss_sum, step_tokens = optimizer_step(model, data, group, pad_id, device, params, opt, sched)
            tokens_seen += step_tokens
            dt = max(1e-9, time.perf_counter() - t0)
            mem = torch.cuda.max_memory_allocated() / 1e9 if device == "cuda" else 0.0
            with tracer.start_as_current_span("train_step") as span:
                set_attributes(
                    span,
                    {
                        "s15.run_id": run_id,
                        "s15.arm": "C",
                        "s15.train.step": step,
                        "s15.train.loss": loss_sum,
                        "s15.train.tokens_per_s": step_tokens / dt,
                        "s15.train.gpu_mem_gb": mem,
                    },
                )
            losses.append({"step": step, "loss": round(loss_sum, 6), "lr": sched.get_last_lr()[0]})
            step += 1
        dev_losses.append(round(eval_loss(model, dev, pad_id, cfg.micro_batch, device), 6))
    if step != steps:
        raise RuntimeError(f"ran {step} optimizer steps, expected {steps}")
    if any(math.isnan(x["loss"]) for x in losses):
        raise RuntimeError("loss became NaN")
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    adapter = out_dir / "adapter_model.safetensors"
    digest = hashlib.sha256(adapter.read_bytes()).hexdigest() if adapter.exists() else ""
    return {
        "seed": seed,
        "device": device,
        "examples": len(data),
        "dropped_too_long": dropped,
        "dev_examples": len(dev),
        "dev_dropped_too_long": dev_dropped,
        "trainable_params": trainable,
        "optimizer_steps": step,
        "loss_first": losses[0]["loss"] if losses else None,
        "loss_last": losses[-1]["loss"] if losses else None,
        "loss_curve": losses,
        "dev_loss_per_epoch": dev_losses,
        "train_seconds": round(time.perf_counter() - started, 2),
        "tokens_seen": tokens_seen,
        "peak_gpu_mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 3) if device == "cuda" else 0.0,
        "adapter_sha256": digest,
    }
