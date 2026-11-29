# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the placeholder top module (issue #1).

Test cases: TC-PH-01, TC-PH-02, TC-PH-03 (docs/test_cases.md).

The design's clock is the ``clk`` port, so the testbench drives ``clk``
directly instead of using a simulator clock.
"""

import itertools

from amaranth.sim import Simulator

from weichendekoder.top import Top

# Input patterns: all zeros, all ones, alternating bits, single bits.
PATTERNS = [0x00, 0xFF, 0x55, 0xAA] + [1 << i for i in range(8)]

# Bits of uo_out that must always be 0: shift register (2:0) and coils (7:4).
COIL_AND_SR_MASK = 0b1111_0111
LED_BIT = 3

HALF_PERIOD = 0.5e-6  # simulation step only; the design has no time constants


async def _rising_edge(ctx, dut):
    """Drive one full clock period on the clk port, ending just after the rising edge."""
    ctx.set(dut.clk, 0)
    await ctx.delay(HALF_PERIOD)
    ctx.set(dut.clk, 1)
    await ctx.delay(HALF_PERIOD / 10)


def _run(check):
    dut = Top()
    sim = Simulator(dut)

    async def testbench(ctx):
        await check(ctx, dut)

    sim.add_testbench(testbench)
    sim.run()


def _led(ctx, dut):
    return (ctx.get(dut.uo_out) >> LED_BIT) & 1


def test_tc_ph_01_02_coils_off_and_uio_inputs():
    """TC-PH-01: coil/SR outputs and uio_out are 0; TC-PH-02: uio_oe = 0; for all inputs."""

    async def check(ctx, dut):
        for ui, uio, ena, rst_n in itertools.product(PATTERNS, PATTERNS, (0, 1), (0, 1)):
            ctx.set(dut.ui_in, ui)
            ctx.set(dut.uio_in, uio)
            ctx.set(dut.ena, ena)
            ctx.set(dut.rst_n, rst_n)
            for _ in range(3):
                await _rising_edge(ctx, dut)
                where = f"ui_in={ui:#04x} uio_in={uio:#04x} ena={ena} rst_n={rst_n}"
                assert ctx.get(dut.uo_out) & COIL_AND_SR_MASK == 0, f"TC-PH-01 uo_out at {where}"
                assert ctx.get(dut.uio_out) == 0, f"TC-PH-01 uio_out at {where}"
                assert ctx.get(dut.uio_oe) == 0, f"TC-PH-02 uio_oe at {where}"

    _run(check)


def test_tc_ph_03a_led_off_during_reset():
    """TC-PH-03 (a): uo_out[3] = 0 while rst_n = 0, even with ui_in[0] = 1."""

    async def check(ctx, dut):
        ctx.set(dut.ena, 1)
        # First bring the LED on, so the reset has something to clear.
        ctx.set(dut.rst_n, 1)
        ctx.set(dut.ui_in, 1)
        for _ in range(3):
            await _rising_edge(ctx, dut)
        assert _led(ctx, dut) == 1, "precondition: LED on before reset"

        ctx.set(dut.rst_n, 0)
        for cycle in range(5):
            await _rising_edge(ctx, dut)
            assert _led(ctx, dut) == 0, f"TC-PH-03a LED on in reset cycle {cycle}"

    _run(check)


def test_tc_ph_03b_led_follows_track_after_two_edges():
    """TC-PH-03 (b): uo_out[3] takes the new ui_in[0] value after exactly two rising edges."""

    async def check(ctx, dut):
        ctx.set(dut.ena, 1)
        ctx.set(dut.rst_n, 0)
        ctx.set(dut.ui_in, 0)
        for _ in range(2):
            await _rising_edge(ctx, dut)
        ctx.set(dut.rst_n, 1)
        for _ in range(3):
            await _rising_edge(ctx, dut)

        old = 0
        for new in (1, 0, 1, 1, 0):
            ctx.set(dut.ui_in, new)  # changed shortly after a rising edge
            await _rising_edge(ctx, dut)
            assert _led(ctx, dut) == old, f"TC-PH-03b LED changed after one edge ({old}->{new})"
            await _rising_edge(ctx, dut)
            assert _led(ctx, dut) == new, f"TC-PH-03b LED not {new} after two edges"
            old = new

    _run(check)
