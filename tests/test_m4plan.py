"""The M4 plan's arithmetic (owner decision G, item 3), on made-up slice numbers. Never a reported number."""

import pytest

from s15.pod import m4plan

SLICE = {"epochs": 2, "steps_per_epoch": 405, "full_dev_rows": 809, "dev_rows": 160, "build_s": 2.0,
         "model_load_s": 20.0, "encode_s": 8.0, "first_step_s": 5.0, "mean_step_s": 2.0,
         "dev_eval_s": 16.0}  # fmt: skip


def test_training_part_follows_the_formula() -> None:
    zero = m4plan.Assumptions(0, 0, 0, 0, 0, 0, 0, 0)
    out = m4plan.estimate(SLICE, boot_setup_s=0, data_s=0, a=zero)
    per_seed = 2 + 20 + 8 + 5 + (810 - 1) * 2.0 + 2 * 16.0 * 809 / 160
    assert out["steps_per_seed"] == 810
    assert out["train_per_seed_h"] == round(per_seed / 3600, 3)
    assert out["hours"] == round(3 * per_seed / 3600, 2)
    assert out["planned_hours"] == round(3 * per_seed / 3600 * 1.3, 2)
    assert out["measured_share"] == 1.0


def test_every_m4_step_is_counted_once() -> None:
    assert m4plan.vllm_starts(m4plan.st.plan("m4")) == 7  # B0, B5, B0 throughput, C x 3, C throughput
    out = m4plan.estimate(SLICE, boot_setup_s=450, data_s=60)
    assert out["eval_runs"] == 2 + 2 + 3 and out["eval_requests"] == 7 * 438
    assert set(out["parts_h"]) == {
        "boot_and_setup (measured)", "data (measured)", "train, 3 seeds (from the slice)", "vLLM starts (assumed)",
        "B and C eval requests (assumed)", "throughput (assumed)", "merge and quantize (assumed)",
        "D eval (assumed)", "D latency (assumed)",
    }  # fmt: skip
    assert out["planned_cost_usd"] == pytest.approx(out["planned_hours"] * 0.69, abs=0.01)
    assert 0 < out["measured_share"] < 1 and out["margin"] == 0.30
