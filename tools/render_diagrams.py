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
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_DIR = REPO / "docs" / "diagrams"


class RenderError(Exception):
    """wavedrom-cli failed or did not produce the SVG file."""


def pinned_version() -> str:
    """Return the wavedrom-cli version pinned in package.json."""
    package = json.loads((REPO / "package.json").read_text())
    return package["devDependencies"]["wavedrom-cli"]


def renderer_version(renderer: str) -> str:
    """Return the version reported by the given wavedrom-cli."""
    result = subprocess.run([renderer, "--version"], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def find_renderer() -> str:
    """Return the path of wavedrom-cli (repository install first, then PATH).

    Stops with an error if none is found or if its version differs from the
    version pinned in package.json (TC-DOC-03).
    """
    local = REPO / "node_modules" / ".bin" / "wavedrom-cli"
    renderer = str(local) if local.exists() else shutil.which("wavedrom-cli")
    if not renderer:
        sys.exit("wavedrom-cli not found; run 'npm ci' or use the devcontainer")
    version = renderer_version(renderer)
    if version != pinned_version():
        sys.exit(
            f"{renderer} has version {version}, package.json pins {pinned_version()}; "
            "run 'npm ci' or use the devcontainer"
        )
    return renderer


def render(renderer: str, source: Path, target: Path) -> None:
    """Render one source to SVG; raise RenderError if that fails."""
    target.unlink(missing_ok=True)
    result = subprocess.run(
        [renderer, "-i", str(source), "-s", str(target)], capture_output=True, text=True
    )
    if result.returncode != 0 or not target.exists():
        raise RenderError(f"{source.name}: {result.stderr.strip() or 'no output'}")


def check(directory: Path, renderer: str) -> list[str]:
    """Return a list of problems; empty if every SVG matches its source."""
    problems = []
    sources = sorted(directory.glob("*.json5"))
    with tempfile.TemporaryDirectory() as tmp:
        for source in sources:
            committed = source.with_suffix(".svg")
            fresh = Path(tmp) / committed.name
            try:
                render(renderer, source, fresh)
            except RenderError:
                problems.append(f"{committed.name}: render failed")
                continue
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

    failed = False
    for source in sorted(args.dir.glob("*.json5")):
        try:
            render(renderer, source, source.with_suffix(".svg"))
            print(f"rendered {source.with_suffix('.svg').name}")
        except RenderError as error:
            print(f"render failed: {error}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
