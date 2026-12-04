"""Amendment 001 froze the prompt texts. A change needs a new amendment and new pins here."""

from s15 import prompts

FROZEN = {
    "extract@1": "1da14b9803e69e625804823a54747ab07b9e354049667fa8237252ef7f124d69",
    "triage@2": "8db6b72ff3461e84c9bfc4d05e07491d8cc9be0bda9f2d0d1f18655e1d6f28e0",
}


def test_prompt_texts_match_amendment_001() -> None:
    assert prompts.sha256_text(prompts.MAIN_INSTRUCTIONS) == FROZEN["extract@1"]
    assert prompts.sha256_text(prompts.TRIAGE_INSTRUCTIONS) == FROZEN["triage@2"]
    assert prompts.MAIN_MAX_TOKENS == 128 and prompts.TRIAGE_MAX_TOKENS == 32
