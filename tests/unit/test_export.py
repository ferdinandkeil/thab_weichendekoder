# SPDX-License-Identifier: Apache-2.0
"""Tests for the Verilog export.

Test cases: TC-EXP-01, TC-EXP-02 (docs/test_cases.md).
"""

import importlib.util
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _load_export():
    spec = importlib.util.spec_from_file_location("export", REPO / "tools" / "export.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tc_exp_01_src_matches_export():
    """TC-EXP-01: committed src/project.v is identical to a fresh export."""
    export = _load_export()
    committed = (REPO / "src" / "project.v").read_text()
    assert committed == export.export(), "src/project.v is out of date; run tools/export.py"


def test_tc_exp_02_tiny_tapeout_interface():
    """TC-EXP-02: module name and port list match the Tiny Tapeout interface."""
    text = _load_export().export()

    top = re.search(
        r"^module tt_um_ferdinandkeil_weichendekoder\s*\(.*?^endmodule", text, re.M | re.S
    )
    assert top
    # Only the ports of the top module itself; the file also holds the
    # submodules of the hierarchy, each with its own ports.
    text = top.group(0)

    expected = {
        "ui_in": ("input", 8),
        "uio_in": ("input", 8),
        "ena": ("input", 1),
        "clk": ("input", 1),
        "rst_n": ("input", 1),
        "uo_out": ("output", 8),
        "uio_out": ("output", 8),
        "uio_oe": ("output", 8),
    }
    found = {}
    for direction, msb, name in re.findall(
        r"^\s*(input|output)\s+(?:wire\s+|reg\s+)?(?:\[(\d+):0\]\s+)?(\w+);", text, re.M
    ):
        found[name] = (direction, int(msb) + 1 if msb else 1)
    assert found == expected
