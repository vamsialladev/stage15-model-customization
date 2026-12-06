"""End-to-end smoke test of training, merge and generation with a tiny in-memory model on CPU (CI job
"Smoke train"). Proves the pipeline runs; its outputs are never reported. Skipped where torch is not installed."""

from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("peft")

from s15.contract import render_service_answer  # noqa: E402
from s15.runner import run_set, score_record  # noqa: E402
from s15.tracing import check_no_text, read_spans, tracer_to_file  # noqa: E402
from s15.train import tiny  # noqa: E402
from s15.train.config import load  # noqa: E402
from s15.train.examples import build  # noqa: E402
from s15.train.inprocess import InProcessArm, merge  # noqa: E402
from s15.train.lora import IGNORE, encode, encode_all, eval_loss, measure, optimizer_step, train  # noqa: E402
from tests.fixtures import SERVICES, SLOTS, unique_text  # noqa: E402

pytestmark = pytest.mark.torch
ROOT = Path(__file__).resolve().parents[1]


def rows(n: int, prefix: str, start: int = 0) -> list[dict]:
    out = []
    for i in range(start, start + n):
        service = SERVICES[i % len(SERVICES)]
        out.append(
            {
                "id": f"{prefix}{i:05d}",
                "text": unique_text(i, prefix),
                "service": service,
                "slots": {SLOTS[service][0]: [f"v{i % 3}"]},
            }
        )
    return out


def test_train_merge_generate_end_to_end(tmp_path: Path) -> None:
    cfg = load(ROOT / "configs" / "smoke.toml")
    train_rows, dev_rows, eval_rows = rows(48, "tr"), rows(8, "tv", 500), rows(6, "dm", 900)
    examples = build(train_rows, [r["text"] for r in eval_rows])
    dev_examples = build(dev_rows, [r["text"] for r in eval_rows])
    corpus = (
        [e.prompt_messages[0]["content"] for e in examples[:1]]
        + [r["text"] for r in train_rows]
        + [e.answer for e in examples]
    )
    tok = tiny.tokenizer(corpus)
    model = tiny.model(len(tok), seed=0)

    enc = encode(tok, examples[0])
    learned = [t for t in enc.labels if t != IGNORE]
    assert 0 < len(learned) < len(enc.input_ids)  # the prompt is masked, the answer is learned

    tracer, provider = tracer_to_file(tmp_path / "spans.jsonl")
    metrics = train(model, tok, cfg, 13, examples, dev_examples, tmp_path / "adapter", tracer, "smoke")
    assert metrics["optimizer_steps"] == 3 * 6  # 48 examples / effective batch 8 = 6 steps x 3 epochs
    assert metrics["adapter_sha256"] and (tmp_path / "adapter" / "adapter_config.json").exists()
    curve = [x["loss"] for x in metrics["loss_curve"]]
    assert sum(curve[-3:]) / 3 < sum(curve[:3]) / 3, curve  # it learns something
    assert len(metrics["dev_loss_per_epoch"]) == 3

    # generation through the same runner and scorer as the real arms
    arm = InProcessArm("C", model, tok, "tiny-lora")
    recs = run_set(arm, "dev_main", eval_rows[:3], "smoke", 0, tracer, tmp_path / "answers.jsonl")
    provider.shutdown()
    assert len(recs) == 3
    for r, case in zip(recs, eval_rows[:3], strict=True):
        assert set(score_record("dev_main", case, r.answer)) >= {"valid", "joint_exact"}
    spans = read_spans(tmp_path / "spans.jsonl")
    assert any(s["name"] == "train_step" for s in spans) and any(s["name"] == "chat" for s in spans)
    check_no_text(spans, [r["text"] for r in train_rows + eval_rows])

    # merge for arm D's conversion step
    base = tiny.model(len(tok), seed=0)
    out = merge(base, tmp_path / "adapter", tmp_path / "merged")
    assert (out / "config.json").exists()


def test_measure_slice_stops_after_its_steps_or_its_time() -> None:
    """Probe mode (owner decision G): the registered loop's first steps, timed, then stop. Never a result."""
    cfg = load(ROOT / "configs" / "smoke.toml")
    train_rows, eval_rows = rows(80, "tr"), rows(6, "dm", 900)
    examples = build(train_rows, [r["text"] for r in eval_rows])
    dev_examples = build(rows(8, "tv", 500), [r["text"] for r in eval_rows])
    corpus = (
        [e.prompt_messages[0]["content"] for e in examples[:1]]
        + [r["text"] for r in train_rows]
        + [e.answer for e in examples]
    )
    tok = tiny.tokenizer(corpus)
    seen: list[dict] = []
    m = measure(tiny.model(len(tok), seed=0), tok, cfg, 13, examples, dev_examples, 4, 600, seen.append)
    assert m["steps_measured"] == 4 and m["stopped_by"] == "steps"
    assert [s["step"] for s in seen] == [0, 1, 2, 3] and all(s["seconds"] > 0 and s["tokens"] > 0 for s in seen)
    assert m["steps_per_epoch"] == 10 and m["registered_steps"] == 10 * cfg.epochs  # 80 / effective batch 8
    assert m["tokens_per_s"] > 0 and m["mean_step_s"] > 0 and m["dev_rows"] == 8 and m["dev_eval_s"] >= 0
    assert len(m["step_seconds"]) == 4
    by_time = measure(tiny.model(len(tok), seed=0), tok, cfg, 13, examples, dev_examples, 50, 1e-9)
    assert by_time["stopped_by"] == "time" and by_time["steps_measured"] <= 1
    with pytest.raises(ValueError):
        measure(tiny.model(len(tok), seed=0), tok, cfg, 13, examples, dev_examples, 1, 60)


def saved_for_backward(fn: object) -> int:
    """Bytes autograd keeps for a backward pass while fn runs: the activation memory a training step holds at its
    peak and a dev pass must not (CPU has no peak-memory counter; on the GPU this is what no_grad removes)."""
    total = 0

    def pack(t: torch.Tensor) -> torch.Tensor:
        nonlocal total
        total += t.numel() * t.element_size()
        return t

    with torch.autograd.graph.saved_tensors_hooks(pack, lambda t: t):
        fn()  # type: ignore[operator]
    return total


def test_dev_pass_keeps_less_memory_than_a_training_step() -> None:
    """Owner decision H, item 1a: the dev-loss pass runs in eval mode under no_grad on a small batch, holds nothing
    for a backward pass (a training step on the same batch does), and hands the model back in training mode."""
    cfg = load(ROOT / "configs" / "smoke.toml")
    train_rows, eval_rows = rows(16, "tr"), rows(4, "dm", 900)
    examples = build(train_rows, [r["text"] for r in eval_rows])
    corpus = (
        [examples[0].prompt_messages[0]["content"]] + [r["text"] for r in train_rows] + [e.answer for e in examples]
    )
    tok = tiny.tokenizer(corpus)
    model = tiny.model(len(tok), seed=0)
    data, _ = encode_all(tok, examples, cfg.max_length)
    pad = tok.pad_token_id
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=1e-3)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda _s: 1.0)
    modes: list[bool] = []
    model.register_forward_pre_hook(lambda m, _a: modes.append(m.training))
    model.train()

    train_bytes = saved_for_backward(
        lambda: optimizer_step(model, data, [[0, 1, 2, 3]], pad, "cpu", params, opt, sched)
    )
    assert modes == [True] and train_bytes > 0
    dev_bytes = saved_for_backward(lambda: eval_loss(model, data[:4], pad, 4, "cpu"))
    assert modes[1:] == [False], "the dev pass must run in eval mode (no dropout)"
    assert dev_bytes == 0 < train_bytes, f"dev pass kept {dev_bytes} bytes for backward (training step {train_bytes})"
    assert model.training, "the model must go back to training mode after the dev pass"


def test_answer_rendering_matches_training_target() -> None:
    assert render_service_answer("taxi", {}) == '{"service": "taxi", "slots": {}}'
