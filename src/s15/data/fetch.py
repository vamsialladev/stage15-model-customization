"""Where every raw input comes from, pinned by commit or revision and by SHA-256 (amendment 001).

Used on the laptop (once, M1) and on the GPU pod, which rebuilds the same case sets from the same public sources and
must reproduce the committed manifest and seal byte for byte. Network access lives in `scripts/fetch_raw.py`; this
module only lists and checks.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from s15.data import injection, multiwoz

DEEPSET_URL = "https://huggingface.co/datasets/deepset/prompt-injections/resolve/" + injection.REVISION + "/data/{name}"


@dataclass(frozen=True)
class Source:
    url: str
    relpath: str  # under the raw folder (build_data.py --raw)
    sha256: str


def sources() -> list[Source]:
    out: list[Source] = []
    for split, folder, pins in (
        ("train", "train", multiwoz.TRAIN_FILES),
        ("dev", "dev", multiwoz.VALIDATION_FILES),
        ("test", "test", multiwoz.TEST_FILES),
    ):
        for name, digest in pins.items():
            out.append(Source(multiwoz.RAW_URL.format(split=split, name=name), f"multiwoz/{folder}/{name}", digest))
    for name, digest in injection.FILES.items():
        out.append(Source(DEEPSET_URL.format(name=name), f"deepset/{name}", digest))
    return out


def fetch_all(raw: Path, download: Callable[[str], bytes]) -> list[str]:
    """Download what is missing, check every file's SHA-256, and refuse on any mismatch. Returns the paths fetched."""
    fetched: list[str] = []
    for src in sources():
        path = raw / src.relpath
        if not path.exists():
            if not src.url.startswith("https://"):
                raise ValueError(f"{src.url}: only https sources are allowed")
            data = download(src.url)
            if hashlib.sha256(data).hexdigest() != src.sha256:
                raise ValueError(f"{src.relpath}: downloaded bytes do not match the pinned SHA-256")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            fetched.append(src.relpath)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != src.sha256:
            raise ValueError(f"{src.relpath}: the file on disk does not match the pinned SHA-256")
    return fetched
