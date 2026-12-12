"""The results explorer shows only stored results, each traceable word for word to a committed file.

The Docker image carries neither `explorer/` nor the reports it quotes, so these tests skip there; CI's Tests job
runs them.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "explorer" / "figures.toml").is_file() or not (ROOT / "results" / "reports").is_dir():
    pytest.skip("the explorer and its sources are not in this checkout (Docker image)", allow_module_level=True)
sys.path.insert(0, str(ROOT / "explorer"))

import registry as rx  # noqa: E402

FIGURES = rx.load()


def figure(figure_id: str) -> rx.Figure:
    return rx.by_id(FIGURES)[figure_id]


def test_every_figure_traces_to_its_source() -> None:
    assert rx.problems(FIGURES) == []


def test_the_fails_are_shown_as_fails_and_the_decision_as_measured() -> None:
    assert figure("r-decision").value == "Keep prompting A"
    for fid in ("r-d-5", "r-c-5", "r-b-5", "r-b-2", "r-b-3"):
        assert figure(fid).verdict == "FAIL", fid
    assert figure("r-d-5").value == "$1,575.02" and figure("k-a").value == "$24.00"
    assert figure("r-d-4c").value == "29/30 (96.7%) vs A 81/90 (90.0%)"


def test_the_injection_bug_is_shown_as_a_bug_not_a_result() -> None:
    bugs = [f for f in FIGURES if f.verdict == "CODE BUG"]
    assert {f.id for f in bugs} == {"i-bug-a", "i-bug-b5", "i-bug-c", "i-bug-d"}
    assert all(f.part == "I" and "not a result" in f.section for f in bugs)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"value": "$1,575.03"}, "numbers not in its quote"),
        ({"verdict": "PASS"}, "says PASS but its quote does not"),
        ({"quote": "| 5. 12-month cost at base < A's ($24.00) | **PASS** $1,575.02 |"}, "quote not found"),
        ({"source": "heldout/answers/m5/runs/m5-D/answers.jsonl"}, "may not be cited"),
        ({"source": ".env"}, "may not be cited"),
        ({"verdict": "GREAT"}, "unknown verdict"),
        ({"note": "Saves 40% a year."}, "numbers not in its quote"),
        ({"part": "Z"}, "unknown part"),
    ],
)
def test_a_planted_error_is_caught(change: dict[str, object], problem: str) -> None:
    planted = dataclasses.replace(figure("r-d-5"), **change)  # type: ignore[arg-type]
    found = rx.problems([planted])
    assert any(problem in line for line in found), found


def test_a_duplicate_figure_is_caught() -> None:
    assert any("duplicate id" in line for line in rx.problems([figure("h-a"), figure("h-a")]))


def test_numbers_inside_names_are_not_results() -> None:
    assert rx.tokens("B5, C13, C1234, Q4_K_M, c7i, L4: 1,575.02 and 96.7%, 2026-12-12") == {"1575.02", "96.7", "2026",
                                                                                           "12"}  # fmt: skip


def test_every_part_has_figures_and_every_figure_a_source_line() -> None:
    for part in rx.PARTS:
        assert rx.by_part(FIGURES, part), part
    for f in FIGURES:
        assert rx.line_of(f.source, f.quote).startswith("line "), f.id


def test_search_finds_by_word_and_part() -> None:
    assert [f.id for f in rx.search(FIGURES, "cost", ["R"])] == ["r-d-5", "r-c-5", "r-b-5"]
    assert rx.search(FIGURES, "", ["S"]) == [f for f in FIGURES if f.part == "S"]


def test_the_explorer_reads_no_key_and_calls_no_model() -> None:
    for name in ("streamlit_app.py", "registry.py"):
        code = (ROOT / "explorer" / name).read_text(encoding="utf-8")
        for banned in ("import anthropic", "import httpx", "import requests", "import openai", "os.environ", "getenv",
                       "st.secrets", "open(", "heldout_main", "heldout_injection"):  # fmt: skip
            assert banned not in code, (name, banned)


@pytest.mark.skipif(sys.platform == "win32", reason="runs in CI (ubuntu): asyncio's Windows socket pair needs a "
                    "loopback connect, which the network guard refuses")  # fmt: skip
def test_the_page_renders_with_a_source_button_per_figure() -> None:
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(ROOT / "explorer" / "streamlit_app.py"), default_timeout=60).run()
    assert not app.exception
    page = " ".join(str(block.value) for block in app.markdown)
    assert "Simulated client engagement" in page and "synthetic data" in page
    assert "fails the cost line" in page and "keep prompting A" in page
    # One Source button per figure on its part's tab, plus one per headline figure on the overview.
    assert len(app.get("popover")) == len(FIGURES) + 4
