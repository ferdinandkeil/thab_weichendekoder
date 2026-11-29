# SPDX-License-Identifier: Apache-2.0
"""Tests for the rendered documentation diagrams.

Test cases: TC-DOC-01, TC-DOC-02, TC-DOC-03 (docs/test_cases.md).
"""

import importlib.util
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "render_diagrams", REPO / "tools" / "render_diagrams.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tc_doc_01_committed_svgs_match_sources():
    """TC-DOC-01: every committed SVG equals a fresh rendering; no orphan SVGs."""
    rd = _load()
    problems = rd.check(rd.DEFAULT_DIR, rd.find_renderer())
    assert problems == []


def test_tc_doc_02_check_detects_deviations(tmp_path):
    """TC-DOC-02: changed, missing and orphan SVGs are reported."""
    rd = _load()
    renderer = rd.find_renderer()
    source = REPO / "docs" / "diagrams" / "example.json5"
    work = tmp_path / "diagrams"
    work.mkdir()
    shutil.copy(source, work / "example.json5")
    rd.render(renderer, work / "example.json5", work / "example.svg")
    assert rd.check(work, renderer) == [], "unchanged copy must pass"

    # (a) changed SVG
    svg = work / "example.svg"
    original = svg.read_bytes()
    svg.write_bytes(original + b"\n")
    assert rd.check(work, renderer) == ["example.svg: out of date"]
    svg.write_bytes(original)

    # (b) missing SVG
    svg.unlink()
    assert rd.check(work, renderer) == ["example.svg: missing"]
    svg.write_bytes(original)

    # (c) SVG without source
    (work / "orphan.svg").write_bytes(original)
    assert rd.check(work, renderer) == ["orphan.svg: no source orphan.json5"]
    (work / "orphan.svg").unlink()

    # (d) source that cannot be rendered
    (work / "broken.json5").write_text("{ signal: [ this is not json5 ")
    assert rd.check(work, renderer) == ["broken.svg: render failed"]


def test_tc_doc_03_renderer_version_is_pinned():
    """TC-DOC-03: the renderer in use has the version from package.json."""
    import json

    rd = _load()
    pinned = json.loads((REPO / "package.json").read_text())["devDependencies"]["wavedrom-cli"]
    assert rd.renderer_version(rd.find_renderer()) == pinned
