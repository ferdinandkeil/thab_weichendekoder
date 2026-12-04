# SPDX-License-Identifier: Apache-2.0
"""Tests for the local size estimate ``tools/area_estimate.py`` (issue #22).

Test cases: TC-AREA-01 to TC-AREA-04 (docs/test_cases.md).
"""

import importlib.util
from pathlib import Path

from amaranth import Cat, Module
from amaranth.lib import data, enum, wiring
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
    for flip_flop in ("$_DFF_P_", "$_DFF_PN0_", "$_SDFFE_PP0P_", "$_FF_"):
        assert area_estimate.is_flip_flop(flip_flop), flip_flop
        assert not area_estimate.is_latch(flip_flop), flip_flop
    for latch in ("$_DLATCH_P_", "$_DLATCHSR_PPP_", "$_SR_PP_"):
        assert area_estimate.is_latch(latch), latch
        assert not area_estimate.is_flip_flop(latch), latch
    assert not area_estimate.is_flip_flop("$_AND_")
    assert not area_estimate.is_latch("$_AND_")
    assert area_estimate.is_gate("$_AND_")
    assert not area_estimate.is_gate("$scopeinfo")


# A netlist with one latch, written directly in RTLIL (Amaranth cannot
# describe a latch): q follows d while en is 1.
LATCH_RTLIL = """
module \\top
  wire input 1 \\d
  wire input 2 \\en
  wire output 3 \\q
  cell $dlatch $latch
    parameter \\WIDTH 1
    parameter \\EN_POLARITY 1
    connect \\D \\d
    connect \\EN \\en
    connect \\Q \\q
  end
end
"""


def test_tc_area_01_detects_latch(monkeypatch, capsys):
    """TC-AREA-01: a latch is reported and makes the tool fail."""
    figures = area_estimate.synthesise(LATCH_RTLIL)
    assert figures["latches"] == 1
    assert figures["flip_flops"] == 0
    monkeypatch.setattr(area_estimate, "estimate", lambda: {"Latch": figures})
    monkeypatch.setattr("sys.argv", ["area_estimate.py"])
    assert area_estimate.main() == 1
    assert "latches found" in capsys.readouterr().out


def test_tc_area_01_cells_without_bookkeeping():
    """TC-AREA-01: a module containing a 5-bit register submodule still counts 5 cells."""

    class Parent(wiring.Component):
        d: In(5)
        q: Out(5)

        def elaborate(self, platform):
            m = Module()
            m.submodules.child = child = FiveBitRegister()
            m.d.comb += [child.d.eq(self.d), self.q.eq(child.q)]
            return m

    figures = area_estimate.synthesise(area_estimate.to_rtlil(Parent()))
    assert figures["flip_flops"] == 5
    assert figures["cells"] == 5


def test_tc_area_02_whole_design():
    """TC-AREA-02: all 12 modules of ARCHITECTURE.md 5.2 plus Top; no latches."""
    figures = area_estimate.estimate()
    assert sorted(figures) == sorted([
        "TickGen", "ConfigSpi", "InputSync", "DccReceiver", "MmReceiver",
        "ProtocolMux", "StatusLed", "AddressFilter", "CoilSequencer",
        "ShiftOut", "DebugMux", "DiagUart", "Top",
    ])
    assert all(f["latches"] == 0 for f in figures.values())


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
    removed = area_estimate.format_table({}, baseline)
    assert "removed: A (-5 flip-flops, -20 cells)" in removed


class StructRegister(wiring.Component):
    """Test module: a 5-bit input stored in the two fields of a struct output."""

    d: In(5)
    q: Out(data.StructLayout({"a": 2, "b": 3}))

    def elaborate(self, platform):
        m = Module()
        m.d.sync += [self.q.a.eq(self.d[0:2]), self.q.b.eq(self.d[2:5])]
        return m


def test_tc_area_04a_struct_output_kept():
    """TC-AREA-04 (a): an output with a struct shape stays a port (issue #64)."""
    figures = area_estimate.synthesise(area_estimate.to_rtlil(StructRegister()))
    assert figures["flip_flops"] == 5


class Mode(enum.Enum, shape=2):
    """Enum shape of 2 bits for TC-AREA-04 (b)."""

    A = 0
    B = 1
    C = 2
    D = 3


class StructEnumInputs(wiring.Component):
    """Test module: struct and enum inputs stored in a plain 5-bit register."""

    s: In(data.StructLayout({"x": 1, "y": 2}))
    e: In(Mode)
    q: Out(5)

    def elaborate(self, platform):
        m = Module()
        m.d.sync += self.q.eq(Cat(self.s.x, self.s.y, self.e))
        return m


def test_tc_area_04b_struct_and_enum_inputs_kept():
    """TC-AREA-04 (b): inputs with a struct or enum shape stay ports (issue #64)."""
    figures = area_estimate.synthesise(area_estimate.to_rtlil(StructEnumInputs()))
    assert figures["flip_flops"] == 5
