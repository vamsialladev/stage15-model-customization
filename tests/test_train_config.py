"""The training configuration equals the registration, and the pure training helpers behave."""

from pathlib import Path

import pytest

from s15.train.config import load, lr_at, slice_stop, total_steps
from s15.train.examples import build, to_example

ROOT = Path(__file__).resolve().parents[1]


def test_lora_config_is_the_registered_one() -> None:
    cfg = load(ROOT / "configs" / "lora.toml")
    assert cfg.model_id == "Qwen/Qwen3-4B-Instruct-2507"
    assert cfg.revision == "cdbee75f17c01a7cc42f958dc650907174af0554"
    assert (cfg.r, cfg.alpha, cfg.dropout) == (16, 32, 0.05)
    assert cfg.target_modules == ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")
    assert (cfg.learning_rate, cfg.schedule, cfg.warmup_ratio, cfg.epochs) == (2e-4, "cosine", 0.03, 2)
    assert (cfg.micro_batch, cfg.grad_accum, cfg.effective_batch, cfg.max_length) == (8, 2, 16, 512)
    assert cfg.weight_decay == 0.0 and cfg.gradient_checkpointing and cfg.dtype == "bfloat16"
    assert cfg.seeds == (13, 42, 1234)
    assert cfg.as_dict()["seeds"] == [13, 42, 1234]


def test_schedule_warms_up_then_decays_to_zero() -> None:
    cfg = load(ROOT / "configs" / "lora.toml")
    total = total_steps(6467, cfg)
    assert total == 405 * 2
    warm = [lr_at(s, total, cfg) for s in range(25)]
    assert warm[0] < warm[10] < warm[23] and max(warm) <= 1.0
    assert lr_at(total - 1, total, cfg) < 0.001
    warm = 25  # ceil(810 x 0.03)
    assert lr_at(warm - 1, total, cfg) == 1.0 and lr_at(warm, total, cfg) == 1.0  # peak, then decay starts
    middle_of_decay = warm + (total - warm) // 2
    assert lr_at(middle_of_decay, total, cfg) == pytest.approx(0.5, abs=0.01)


def test_probe_slice_stops_at_its_steps_or_its_time() -> None:
    """Owner decision G (c): 50 steps or 10 minutes, whichever comes first."""
    assert slice_stop(0, 0.0, 50, 600) == "" and slice_stop(49, 599.9, 50, 600) == ""
    assert slice_stop(50, 10.0, 50, 600) == "steps" and slice_stop(51, 10.0, 50, 600) == "steps"
    assert slice_stop(12, 600.0, 50, 600) == "time" and slice_stop(50, 900.0, 50, 600) == "steps"


def test_unregistered_schedule_refused(tmp_path: Path) -> None:
    text = (ROOT / "configs" / "lora.toml").read_text().replace('"cosine"', '"linear"')
    p = tmp_path / "c.toml"
    p.write_text(text)
    with pytest.raises(ValueError, match="cosine"):
        load(p)


ROW = {
    "id": "tr00001",
    "text": "I want a cheap hotel in the north",
    "service": "hotel",
    "slots": {"hotel-pricerange": ["cheap"], "hotel-area": ["north", "n"]},
}


def test_example_is_the_zero_shot_prompt_plus_canonical_answer() -> None:
    ex = to_example(ROW)
    assert [m["role"] for m in ex.prompt_messages] == ["system", "user"]
    assert ex.prompt_messages[-1]["content"] == ROW["text"]
    assert ex.answer == '{"service": "hotel", "slots": {"hotel-area": "north", "hotel-pricerange": "cheap"}}'


def test_training_build_refuses_eval_text() -> None:
    assert len(build([ROW], ["Book a taxi to the station at noon"])) == 1
    with pytest.raises(ValueError, match="contamination"):
        build([ROW], ["i want a CHEAP hotel in the north!"])
