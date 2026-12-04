"""Fetch the pinned public inputs (MultiWOZ 2.2 at its commit, deepset/prompt-injections at its revision).

    .venv\\Scripts\\python.exe scripts\\fetch_raw.py --raw data\\raw

Every file is checked against its SHA-256 pin; a mismatch stops the run and nothing unchecked is written. Prints
paths and counts only. Free; no key; https only.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15.data.fetch import fetch_all, sources  # noqa: E402


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "stage15-fetch/1"})  # noqa: S310 (https checked first)
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310
        return resp.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    args = parser.parse_args(argv)
    fetched = fetch_all(args.raw, download)
    print(f"{len(sources())} pinned files present and checked; {len(fetched)} downloaded now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
