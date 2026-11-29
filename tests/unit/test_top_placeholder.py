# SPDX-License-Identifier: MIT
"""Unit tests for the placeholder top module (issue #1).

Test cases: TC-PH-01, TC-PH-02 (docs/test_cases.md).
"""

import itertools

from amaranth.sim import Simulator

from weichendekoder.top import Top

# Input patterns: all zeros, all ones, alternating bits, single bits.
PATTERNS = [0x00, 0xFF, 0x55, 0xAA] + [1 << i for i in range(8)]


def _run(check):
    dut = Top()
    sim = Simulator(dut)

    async def testbench(ctx):
        await check(ctx, dut)

    sim.add_testbench(testbench)
    sim.run()


def test_tc_ph_01_02_outputs_zero_and_uio_inputs():
    """TC-PH-01: uo_out = 0 and uio_out = 0; TC-PH-02: uio_oe = 0, for all inputs."""

    async def check(ctx, dut):
        for ui, uio, ena, rst_n in itertools.product(PATTERNS, PATTERNS, (0, 1), (0, 1)):
            ctx.set(dut.ui_in, ui)
            ctx.set(dut.uio_in, uio)
            ctx.set(dut.ena, ena)
            ctx.set(dut.rst_n, rst_n)
            await ctx.delay(1e-6)
            where = f"ui_in={ui:#04x} uio_in={uio:#04x} ena={ena} rst_n={rst_n}"
            assert ctx.get(dut.uo_out) == 0, f"TC-PH-01 uo_out at {where}"
            assert ctx.get(dut.uio_out) == 0, f"TC-PH-01 uio_out at {where}"
            assert ctx.get(dut.uio_oe) == 0, f"TC-PH-02 uio_oe at {where}"

    _run(check)
