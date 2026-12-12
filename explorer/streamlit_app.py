"""Stage 15 results explorer: fine-tune or prompt? The stored results, each with a Source button.

Hosted on Streamlit Community Cloud from this public repository (main file explorer/streamlit_app.py, no secrets).
No model is called, no key is read, nothing is stored. Every figure comes from `explorer/figures.toml`, which
`registry.problems()` checks against the committed files it quotes. Run it locally:

    python -m streamlit run explorer/streamlit_app.py

Simulated client engagement for a fictional hotel group; public data plus synthetic personal information.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import registry as rx  # noqa: E402
import streamlit as st  # noqa: E402

COLOURS = {
    "PASS": "green",
    "FAIL": "red",
    "DECISION": "blue",
    "REPORTED": "gray",
    "PROJECTED": "orange",
    "CODE BUG": "violet",
}
# The headline figures, with a short label that fits a metric; the full label is in the help and the Source.
OVERVIEW = {
    "h-d": "D (fine-tuned, CPU): held-out accuracy",
    "h-a": "A (prompted API): held-out accuracy",
    "r-d-5": "D: a year at base volume",
    "k-a": "A: a year at base volume",
}
TABS = {
    "R": "Every line of the registered rule, as the frozen driver stated it. PASS and FAIL are never judged here.",
    "H": "Held-out set: 250 guest requests, sealed before any model was trained, answered and scored once.",
    "I": (
        "A bug found after scoring: the first injection measure scored every arm 100% on held-out. It was fixed to "
        "the registered definition with the owner's approval; the decision did not change."
    ),
    "K": "The 12-month costs are projections from stated assumptions; the API cost per request is measured.",
    "V": "Dev numbers, measured before the held-out run. They guided nothing after it and decide nothing.",
    "S": "Everything the stage spent, failed GPU sessions included.",
}


def badge(verdict: str) -> str:
    return f":{COLOURS[verdict]}-badge[{verdict}]"


def source_button(figure: rx.Figure, key: str) -> None:
    """The Source button: the file, the exact quote and the line it sits on."""
    with st.popover("Source", key=f"src-{key}"):
        st.markdown(f"**{figure.label}**: {figure.value}  \nFrom `{figure.source}`")
        st.caption("Quoted word for word from the source:")
        st.code(figure.quote, language=None, wrap_lines=True)
        st.caption("The line in the file:")
        st.code(rx.line_of(figure.source, figure.quote), language=None, wrap_lines=True)


def figure_rows(figures: list[rx.Figure], prefix: str) -> None:
    for figure in figures:
        name, value, verdict, source = st.columns([5, 3, 1.8, 1.4], vertical_alignment="center")
        name.markdown(figure.label + (f"  \n:gray[{figure.note}]" if figure.note else ""))
        value.markdown(f"**{figure.value}**")
        verdict.markdown(badge(figure.verdict))
        with source:
            source_button(figure, f"{prefix}-{figure.id}")


def part_tab(figures: list[rx.Figure], part: str) -> None:
    st.caption(TABS[part])
    for section, members in rx.by_part(figures, part).items():
        st.subheader(section)
        figure_rows(members, part)


def overview_tab(figures: list[rx.Figure]) -> None:
    lookup = rx.by_id(figures)
    columns = st.columns(len(OVERVIEW))
    for column, (figure_id, short) in zip(columns, OVERVIEW.items(), strict=True):
        figure = lookup[figure_id]
        with column:
            # Text, not st.metric: a metric cuts long values ("638/750, 85.1% (80.5–89.3)") off at any width.
            st.markdown(f"{short}  \n### {figure.value}")
            st.markdown(badge(figure.verdict))
            source_button(figure, f"overview-{figure.id}")
    st.markdown(
        "**The headline: the fine-tuned model was the most accurate, but it fails the cost line, so the answer is "
        "keep prompting A.** A hotel group's front desk gets free-text guest requests; each must go to one service "
        "with its details pulled out. I compared prompting an API model (A) with a small open model, untuned (B), "
        "fine-tuned with LoRA (C) and quantized for a CPU (D). I wrote the rule down before training anything, "
        "sealed a held-out set, and scored it once."
    )
    st.markdown(
        "On held-out, C and D beat the untuned model by about 24 points and A by about 4, with valid output, no "
        "safety regression and injection resistance at least A's. They fail one line: at two properties and 300 "
        "messages a day, the API costs about $24 a year, and any always-on server costs more than that. The "
        "untuned model fails three lines."
    )
    st.markdown(
        "**Read these before the numbers.** The 12-month costs are projections from stated assumptions. The CPU "
        "price is indicative, read from a third-party listing; the cost line does not hinge on it. An injection "
        "measure was wrong at first and was fixed after scoring (see Injection). The data is public (MultiWOZ, "
        "deepset prompt injections) plus synthetic personal information."
    )
    st.markdown(
        "**Next (roadmap).** The volume at which a self-hosted model would win, measured rather than assumed; a "
        "proper cold-start latency for D; the same comparison on a second task."
    )


def evidence_tab(figures: list[rx.Figure]) -> None:
    st.markdown(
        "Every figure on these pages, with the committed file it comes from. Search or filter, then open a "
        "figure's Source button on its own tab."
    )
    left, right = st.columns([3, 2])
    with left:
        text = st.text_input("Search figures or files", key="search")
    with right:
        parts = st.multiselect("Part", list(rx.PARTS), format_func=lambda p: rx.PARTS[p], key="parts")
    shown = rx.search(figures, text, parts)
    st.caption(f"Showing {len(shown)} of {len(figures)} figures.")
    st.dataframe(
        [
            {
                "ID": f.id,
                "Part": rx.PARTS[f.part],
                "Figure": f.label,
                "Value": f.value,
                "Verdict": f.verdict,
                "Source": f.source,
            }
            for f in shown
        ],
        hide_index=True,
        width="stretch",
    )


def main() -> None:
    st.set_page_config(page_title="Stage 15: fine-tune or prompt?", page_icon="⚖️", layout="wide")
    st.title("Fine-tune or prompt? Stage 15 results explorer")
    st.markdown(
        "When is fine-tuning a small open model worth it, compared with prompting an API model? **Simulated client "
        "engagement** for a fictional hotel group; public data plus **synthetic data** for personal information. "
        "**Stored results only:** no model is called, no key is used, nothing is stored. Every figure has a "
        "**Source** button with the file it is quoted from."
    )
    figures = rx.load()
    names = ["Overview", *rx.PARTS.values(), "Evidence"]
    tabs = st.tabs(names)
    with tabs[0]:
        overview_tab(figures)
    for tab, part in zip(tabs[1:-1], rx.PARTS, strict=True):
        with tab:
            part_tab(figures, part)
    with tabs[-1]:
        evidence_tab(figures)
    st.divider()
    st.caption(
        "Read-only: no model calls, no keys, no sign-in, no analytics. Simulated organisation; public data plus "
        "synthetic personal information. Vamsi Alla."
    )


main()
