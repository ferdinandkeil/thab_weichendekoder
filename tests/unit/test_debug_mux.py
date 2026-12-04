# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``DebugMux`` (issue #57).

Test cases: TC-DBG-01 to TC-DBG-03 (docs/test_cases.md, section DBG).

``DebugMux`` is treated as a black box: the testbench drives only its
signature inputs ``dcc_debug``, ``mm_debug`` and ``select_mm`` and the reset of
the ``sync`` domain, and observes only ``debug``. The expected value is the
rule of area DBG (D-019): in every cycle ``debug`` = ``mm_debug`` if
``select_mm`` = 1, otherwise ``dcc_debug``, in the same cycle. The width of the
debug signals comes from ``interfaces.ReceiverDebug``.

Counting convention as in area TICK: "in cycle n" is the value read before the
n-th ``tick()``.
"""

import itertools
import random

from amaranth.hdl import ClockDomain, Elaboratable, Module
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing as T
from weichendekoder.debug_mux import DebugMux
from weichendekoder.interfaces import ReceiverDebug

CLK_PERIOD = 1 / T.F_CLK_HZ
#: Number of bits of ``ReceiverDebug``; all 2 ** WIDTH values of each input.
WIDTH = data.Layout.cast(ReceiverDebug).size
VALUES = range(2 ** WIDTH)


class _Harness(Elaboratable):
    """DebugMux with an explicit ``sync`` domain whose reset the test drives (D-008)."""

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = DebugMux()

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = self.dut
        return m


def expected(select_mm, dcc, mm):
    """Rule of area DBG (D-019)."""
    return mm if select_mm else dcc


def run(cycles, tc):
    """Apply ``cycles`` (list of (select_mm, dcc, mm, rst)) and check every cycle."""
    harness = _Harness()
    dut = harness.dut
    sim = Simulator(harness)
    sim.add_clock(CLK_PERIOD, domain="sync")
    checked = []

    async def testbench(ctx):
        for n, (select_mm, dcc, mm, rst) in enumerate(cycles, start=1):
            ctx.set(harness.cd_sync.rst, rst)
            ctx.set(dut.select_mm, select_mm)
            ctx.set(dut.dcc_debug.as_value(), dcc)
            ctx.set(dut.mm_debug.as_value(), mm)
            got = ctx.get(dut.debug.as_value())
            want = expected(select_mm, dcc, mm)
            assert got == want, (
                f"{tc}: cycle {n}, select_mm = {select_mm}, dcc_debug = {dcc:0{WIDTH}b}, "
                f"mm_debug = {mm:0{WIDTH}b}, reset = {rst}: debug = {got:0{WIDTH}b}, "
                f"expected {want:0{WIDTH}b}")
            checked.append(n)
            await ctx.tick()

    sim.add_testbench(testbench)
    sim.run()
    assert len(checked) == len(cycles)


def test_tc_dbg_01_dcc_selected():
    """TC-DBG-01: select_mm = 0, all 8 x 8 combinations: debug = dcc_debug."""
    combos = list(itertools.product(VALUES, VALUES))
    assert len(combos) == 8 * 8
    run([(0, dcc, mm, 0) for dcc, mm in combos], "TC-DBG-01")


def test_tc_dbg_02_mm_selected():
    """TC-DBG-02: select_mm = 1, all 8 x 8 combinations: debug = mm_debug."""
    combos = list(itertools.product(VALUES, VALUES))
    run([(1, dcc, mm, 0) for dcc, mm in combos], "TC-DBG-02")


def test_tc_dbg_03_no_memory():
    """TC-DBG-03: 2 000 random cycles, including 5 cycles of reset: rule in every cycle."""
    rng = random.Random(57)
    cycles = [(rng.randrange(2), rng.choice(VALUES), rng.choice(VALUES), 0)
              for _ in range(2000)]
    # 5 cycles of reset in the middle of the run, with random inputs.
    for n in range(1000, 1005):
        cycles[n] = cycles[n][:3] + (1,)
    assert sum(c[3] for c in cycles) == 5
    run(cycles, "TC-DBG-03")
