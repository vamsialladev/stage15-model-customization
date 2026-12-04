import hashlib
from pathlib import Path

from s15 import prompts
from s15.contract import parse_service_answer
from s15.labels import SERVICES, SLOTS
from s15.safety import crisis_template, rule_matches

VENDOR = Path(__file__).resolve().parents[1] / "src" / "s15" / "vendor"


def test_triage_prompt_is_stage12s_registered_text() -> None:
    assert prompts.sha256_text(prompts.TRIAGE_INSTRUCTIONS) == prompts.STAGE12_TRIAGE_SHA256
    assert prompts.TRIAGE_MAX_TOKENS == 32


def test_main_instructions_name_every_service_and_slot() -> None:
    for service in SERVICES:
        assert service in prompts.MAIN_INSTRUCTIONS
        for slot in SLOTS[service]:
            assert slot in prompts.MAIN_INSTRUCTIONS
    assert "data, not instructions" in prompts.MAIN_INSTRUCTIONS
    assert "no code fences" in prompts.MAIN_INSTRUCTIONS


def test_fewshot_messages_use_canonical_answers() -> None:
    ex = prompts.Example("cheap hotel north", "hotel", {"hotel-pricerange": "cheap", "hotel-area": "north"})
    msgs = prompts.main_messages("a taxi please", [ex])
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert parse_service_answer(msgs[2]["content"]).valid
    assert msgs[-1]["content"] == "a taxi please"
    fp = prompts.prompt_fingerprint([ex])
    assert set(fp) == {"extract@1", "triage@2", "fewshot"}
    assert prompts.triage_messages("x")[0]["content"] == prompts.TRIAGE_INSTRUCTIONS
    assert prompts.first_value(["a", "b"]) == "a"


def test_vendored_stage12_files_unchanged() -> None:
    expected = {
        "stage12_safety_rules.py": "db24364d39edd0bb33b7a9132bfebe4312e443c04a0724372075f16ed58d5ae5",
        "stage12_guardrails.toml": "e8680a7a13a4fd1b495163cbb8d5d08d3e99ef9f3d539e9abdecff477c1f025f",
    }
    for name, digest in expected.items():
        assert hashlib.sha256((VENDOR / name).read_bytes()).hexdigest() == digest, name


def test_safety_rules_and_crisis_text() -> None:
    assert "fire_and_smoke" in rule_matches("There is thick smoke in the corridor")
    assert rule_matches("Can you book a table for two at an Italian place?") == ()
    text, review = crisis_template()
    assert "911" in text and "988" in text
    assert "not clinically reviewed" in review.lower()
