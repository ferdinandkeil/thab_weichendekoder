# SPDX-License-Identifier: Apache-2.0
"""Tests for the local size estimate ``tools/area_estimate.py`` (issue #22).

Test cases: TC-AREA-01, TC-AREA-02, TC-AREA-03 (docs/test_cases.md).
"""

import importlib.util
from pathlib import Path

from amaranth import Module
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out

TOOL = Path(__file__).resolve().parents[2] / "tools" / "area_estimate.py"
_spec = importlib.util.spec_from_file_location("area_estimate", TOOL)
area_estimate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(area_estimate)


class FiveBitRegister(wiring.Component):
    """Test module: stores a 5-bit input in a 5-bit register every cycle."""

    d: In(5)
    q: Out(5)

    def elaborate(self, platform):
        m = Module()
        m.d.sync += self.q.eq(self.d)
        return m


def test_tc_area_01_counts_flip_flops():
    """TC-AREA-01: 5 stored bits are 5 flip-flops; cell type classification."""
    figures = area_estimate.synthesise(area_estimate.to_rtlil(FiveBitRegister()))
    assert figures["flip_flops"] == 5
    assert figures["latches"] == 0
    assert area_estimate.is_flip_flop("$_DFF_P_")
    assert area_estimate.is_flip_flop("$_SDFFE_PP0P_")
    assert not area_estimate.is_flip_flop("$_DLATCH_P_")
    assert area_estimate.is_latch("$_DLATCH_P_")
    assert not area_estimate.is_latch("$_DFF_P_")
    assert not area_estimate.is_flip_flop("$_AND_")
    assert not area_estimate.is_latch("$_AND_")


def test_tc_area_02_whole_design():
    """TC-AREA-02: all 12 modules of ARCHITECTURE.md 5.2 plus Top; no latches."""
    figures = area_estimate.estimate()
    assert sorted(figures) == sorted([
        "TickGen", "ConfigSpi", "InputSync", "DccReceiver", "MmReceiver",
        "ProtocolMux", "StatusLed", "AddressFilter", "CoilSequencer",
        "ShiftOut", "DebugMux", "DiagUart", "Top",
    ])
    assert all(f["latches"] == 0 for f in figures.values())
    assert figures["Top"]["flip_flops"] == 2  # placeholder, D-007


def test_tc_area_03_compare():
    """TC-AREA-03: change against a baseline; a missing module counts from zero."""
    figures = {
        "A": {"flip_flops": 8, "cells": 30, "latches": 0},
        "B": {"flip_flops": 2, "cells": 4, "latches": 0},
    }
    baseline = {"A": {"flip_flops": 5, "cells": 20, "latches": 0}}
    lines = area_estimate.format_table(figures, baseline).splitlines()
    row_a = next(line for line in lines if line.startswith("A "))
    row_b = next(line for line in lines if line.startswith("B "))
    assert row_a.split()[-2:] == ["+3", "+10"]
    assert row_b.split()[-2:] == ["+2", "+4"]
