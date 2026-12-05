"""The setup dry run's pure pieces (the run itself needs the network and is not run in CI)."""

from __future__ import annotations

from scripts import setup_dryrun as dr

# shortened from the pinned image's real build history (verification row 54)
HISTORY = [
    "RUN /bin/sh -c apt-get update && apt-get install -y --no-install-recommends gnupg2 curl ca-certificates",
    "RUN apt-get install -y --no-install-recommends         ca-certificates         sudo         ffmpeg  \\",
    "LABEL org.opencontainers.image.source=https://github.com/vllm-project/vllm",
]


def test_installs_reads_apt_steps_by_whole_word() -> None:
    assert not dr.installs(HISTORY, "git")  # "github" in a label is not an install of git
    assert dr.installs(HISTORY, "curl") and dr.installs(HISTORY, "ffmpeg")
    assert dr.installs([*HISTORY, "RUN apt-get install -y git \\ && rm -rf /var/lib/apt/lists/*"], "git")


def test_hold_text_pins_the_image_versions() -> None:
    assert dr.hold_text(dr.IMAGE_HELD) == "torch==2.14.0\ntransformers==5.22.2\n"
    assert dr.IMAGE_HELD_SPECS == ["torch==2.14.0", "transformers==5.22.2"]
