#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Render the WaveDrom timing diagrams of the documentation to SVG.

Each source ``docs/diagrams/<name>.json5`` is rendered with the pinned
``wavedrom-cli`` (package.json / package-lock.json) to ``<name>.svg`` next to
it. The SVG files are committed so that GitHub shows the diagrams, also in pull
requests (docs/decisions.md, D-009).

Usage:
    python tools/render_diagrams.py           render all diagrams
    python tools/render_diagrams.py --check   exit with status 1 if an SVG is
                                              missing, out of date, or has no
                                              source
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_DIR = REPO / "docs" / "diagrams"


def find_renderer() -> str:
    """Return the path of wavedrom-cli: repository install first, then PATH."""
    local = REPO / "node_modules" / ".bin" / "wavedrom-cli"
    if local.exists():
        return str(local)
    found = shutil.which("wavedrom-cli")
    if found:
        return found
    sys.exit("wavedrom-cli not found; run 'npm ci' or use the devcontainer")


def render(renderer: str, source: Path, target: Path) -> None:
    subprocess.run([renderer, "-i", str(source), "-s", str(target)], check=True)


def check(directory: Path, renderer: str) -> list[str]:
    """Return a list of problems; empty if every SVG matches its source."""
    problems = []
    sources = sorted(directory.glob("*.json5"))
    with tempfile.TemporaryDirectory() as tmp:
        for source in sources:
            committed = source.with_suffix(".svg")
            fresh = Path(tmp) / committed.name
            render(renderer, source, fresh)
            if not committed.exists():
                problems.append(f"{committed.name}: missing")
            elif committed.read_bytes() != fresh.read_bytes():
                problems.append(f"{committed.name}: out of date")
    source_names = {s.stem for s in sources}
    for svg in sorted(directory.glob("*.svg")):
        if svg.stem not in source_names:
            problems.append(f"{svg.name}: no source {svg.stem}.json5")
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="check instead of rendering")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="diagram directory")
    args = parser.parse_args(argv)

    renderer = find_renderer()
    if args.check:
        problems = check(args.dir, renderer)
        for problem in problems:
            print(problem)
        if problems:
            print("diagrams are out of date; run tools/render_diagrams.py")
            return 1
        print("all diagrams are up to date")
        return 0

    for source in sorted(args.dir.glob("*.json5")):
        render(renderer, source, source.with_suffix(".svg"))
        print(f"rendered {source.with_suffix('.svg').name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
