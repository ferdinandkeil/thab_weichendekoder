# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
#
# Based on the Tiny Tapeout GF Verilog template. Modified for this project:
# the example check is replaced by test cases TC-PH-01, TC-PH-02 and TC-PH-03
# for the placeholder top module (docs/test_cases.md, issue #1).

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

# Input patterns: all zeros, all ones, alternating bits, single bits.
PATTERNS = [0x00, 0xFF, 0x55, 0xAA] + [1 << i for i in range(8)]

# Bits of uo_out that must always be 0: shift register (2:0) and coils (7:4).
COIL_AND_SR_MASK = 0b1111_0111
LED_BIT = 3


def led(dut):
    return (int(dut.uo_out.value) >> LED_BIT) & 1


def check_outputs(dut, where):
    """TC-PH-01: coil/SR outputs and uio_out = 0; TC-PH-02: uio_oe = 0."""
    assert int(dut.uo_out.value) & COIL_AND_SR_MASK == 0, f"TC-PH-01 uo_out at {where}"
    assert dut.uio_out.value == 0, f"TC-PH-01 uio_out at {where}"
    assert dut.uio_oe.value == 0, f"TC-PH-02 uio_oe at {where}"


async def start(dut):
    # Set the clock period to 10 us (100 KHz)
    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)


@cocotb.test()
async def test_placeholder_outputs(dut):
    """TC-PH-01, TC-PH-02: coils off and all uio pins inputs, for all inputs, ena and rst_n."""
    await start(dut)
    check_outputs(dut, "reset")

    for rst_n in (0, 1):
        for ena in (0, 1):
            dut.rst_n.value = rst_n
            dut.ena.value = ena
            for ui in PATTERNS:
                for uio in PATTERNS:
                    dut.ui_in.value = ui
                    dut.uio_in.value = uio
                    await ClockCycles(dut.clk, 3)
                    check_outputs(
                        dut, f"ui_in={ui:#04x} uio_in={uio:#04x} ena={ena} rst_n={rst_n}"
                    )


@cocotb.test()
async def test_placeholder_led(dut):
    """TC-PH-03: LED off in reset; follows ui_in[0] after exactly two rising edges."""
    await start(dut)

    # (a) LED on, then reset clears it even with ui_in[0] = 1
    dut.rst_n.value = 1
    dut.ui_in.value = 1
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    assert led(dut) == 1, "precondition: LED on before reset"
    dut.rst_n.value = 0
    for cycle in range(5):
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        assert led(dut) == 0, f"TC-PH-03a LED on in reset cycle {cycle}"

    # (b) LED follows ui_in[0] after two rising edges, not after one
    dut.ui_in.value = 0
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 3)
    old = 0
    for new in (1, 0, 1, 1, 0):
        await RisingEdge(dut.clk)
        dut.ui_in.value = new  # changed shortly after a rising edge
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        assert led(dut) == old, f"TC-PH-03b LED changed after one edge ({old}->{new})"
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        assert led(dut) == new, f"TC-PH-03b LED not {new} after two edges"
        old = new
