# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
#
# Based on the Tiny Tapeout GF Verilog template. Modified for this project:
# the example check is replaced by test cases TC-PH-01 and TC-PH-02 for the
# placeholder top module (docs/test_cases.md, issue #1).

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

# Input patterns: all zeros, all ones, alternating bits, single bits.
PATTERNS = [0x00, 0xFF, 0x55, 0xAA] + [1 << i for i in range(8)]


def check_outputs(dut, where):
    """TC-PH-01: uo_out = 0 and uio_out = 0; TC-PH-02: uio_oe = 0."""
    assert dut.uo_out.value == 0, f"TC-PH-01 uo_out at {where}"
    assert dut.uio_out.value == 0, f"TC-PH-01 uio_out at {where}"
    assert dut.uio_oe.value == 0, f"TC-PH-02 uio_oe at {where}"


@cocotb.test()
async def test_placeholder_outputs(dut):
    """TC-PH-01, TC-PH-02: all outputs 0 and all uio pins inputs, in and after reset."""
    dut._log.info("Start")

    # Set the clock period to 10 us (100 KHz)
    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    check_outputs(dut, "reset")
    dut.rst_n.value = 1

    dut._log.info("Test project behavior")
    for ui in PATTERNS:
        for uio in PATTERNS:
            dut.ui_in.value = ui
            dut.uio_in.value = uio
            await ClockCycles(dut.clk, 1)
            check_outputs(dut, f"ui_in={ui:#04x} uio_in={uio:#04x}")
