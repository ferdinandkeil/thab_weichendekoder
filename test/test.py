# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
#
# Based on the Tiny Tapeout GF Verilog template. Modified for this project:
# the example check is replaced by test case TC-TOP-16 (docs/test_cases.md,
# issue #47), which replaces TC-PH-01 to TC-PH-03 of the placeholder top module.
# Modified again (issue #62): with tools/export_config.py UART = True, the pin
# check P5 runs in every case and TC-TOP-15 (a) and (f) are added.
# Modified again (issue #47, review of PR #90): with tools/export_config.py
# MM = True, TC-TOP-14 (b) is added (MM command with mm_enable = 1).

"""TC-TOP-16: core scenarios on the RTL of ``src/`` and on the gate-level netlist.

The cases are those of ``tests/integration/top_cases.py`` (TC-TOP-01,
TC-TOP-02 (a) and (b), TC-TOP-03 (a), TC-TOP-04 with coils 0–4 and 15 only,
TC-TOP-07 (b) and TC-TOP-13 (a)), with the same stimulus, the same pin checks
P1–P4 and the same expected results as in ``tests/integration/test_top.py``.
If the Verilog under test includes ``DiagUart`` (``tools/export_config.py``,
``UART`` = True), the pin check P5 runs in every case as well, and TC-TOP-15
(a) and (f) run (``tests/integration/top_uart.py``); otherwise these two are
reported as skipped, because the exported design has no UART to test.
Likewise, if it includes ``MmReceiver`` (``MM`` = True), TC-TOP-14 (b) runs
with ``mm_enable`` = 1 (``tests/integration/top_mm.py``); all other cases keep
``mm_enable`` = 0. That code is plain Python (``siggen`` and ``timing.py``),
because the gate-level action installs only ``test/requirements.txt``.

The inputs and outputs are timed as in ``tests/integration/top_bench.py``:
clock period 500 ns with rising edge c at c · 500 ns; the inputs for cycle c
change 125 ns after edge c − 1, and the outputs of cycle c are read 125 ns
before edge c.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "hdl"), str(ROOT / "tools"), str(ROOT / "tests" / "integration")]

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import First, Timer, ValueChange  # noqa: E402
from cocotb.utils import get_sim_time  # noqa: E402

import export_config  # noqa: E402
import top_cases as C  # noqa: E402
import top_mm as M  # noqa: E402
import top_uart as U  # noqa: E402
from top_pins import Pins  # noqa: E402

PERIOD_NS = 500
QUARTER_NS = PERIOD_NS // 4
TRACK = [False, True]  # track signal as generated and inverted


def now():
    return int(get_sim_time(unit="ns"))


async def wait_until(t):
    if t > now():
        await Timer(t - now(), unit="ns")


def outputs(dut, cycle):
    values = (dut.uo_out.value, dut.uio_out.value, dut.uio_oe.value)
    assert all(v.is_resolvable for v in values), f"undefined output in cycle {cycle}: {values}"
    return tuple(int(v) for v in values)


async def record(dut, t0, length, log):
    """Append (cycle, uo_out, uio_out, uio_oe) for cycle 1 and for every cycle
    up to ``length`` whose outputs differ from the cycle before, read 125 ns
    before the edge that ends it."""
    t_end = t0 + length * PERIOD_NS
    await wait_until(t0 + PERIOD_NS - QUARTER_NS)
    last = outputs(dut, 1)
    log.append((1, *last))
    while now() < t_end:
        await First(
            ValueChange(dut.uo_out), ValueChange(dut.uio_out), ValueChange(dut.uio_oe), Timer(t_end - now(), unit="ns")
        )
        cycle = (now() - t0) // PERIOD_NS + 1
        if cycle > length:
            return
        await wait_until(t0 + cycle * PERIOD_NS - QUARTER_NS)
        values = outputs(dut, cycle)
        if values != last:
            log.append((cycle, *values))
            last = values


async def drive(dut, run):
    """Apply the input pins of ``run`` from the next rising edge on and return
    the ``Pins`` of the run."""
    t0 = -(-now() // PERIOD_NS) * PERIOD_NS
    lines = run.lines(run.now).splitlines()
    length = int(lines[0])
    log = []
    recorder = cocotb.start_soon(record(dut, t0, length, log))
    for line in lines[1:]:
        cycle, ui, uio, rst_n, clk = line.split()
        assert clk == "1", "TC-TOP-16 does not stop the clock"
        await wait_until(t0 + (int(cycle) - 1) * PERIOD_NS + QUARTER_NS)
        dut.ui_in.value = int(ui, 16)
        dut.uio_in.value = int(uio, 16)
        dut.rst_n.value = int(rst_n)
    await recorder
    return Pins(log, run, length)


async def run_case(dut, case):
    """Simulate every run of a case, check P1–P4 and then the case."""
    runs, check = case
    pins = []
    for run in runs:
        p = await drive(dut, run)
        p.check()
        if export_config.UART:
            U.check_p5(p)
        pins.append(p)
    check(*pins)


async def start(dut):
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0x01
    dut.uio_in.value = 0x80
    Clock(dut.clk, PERIOD_NS, unit="ns").start(start_high=True)


@cocotb.test()
async def test_tc_top_01(dut):
    """TC-TOP-16 / TC-TOP-01: pin directions and fixed outputs."""
    await start(dut)
    await run_case(dut, C.tc_top_01())


@cocotb.test()
async def test_tc_top_02a(dut):
    """TC-TOP-16 / TC-TOP-02 (a): input during 10 ms of reset at power-up."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, C.tc_top_02a(inverted))


@cocotb.test()
async def test_tc_top_02b(dut):
    """TC-TOP-16 / TC-TOP-02 (b): reset during a pulse of coil 1."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, C.tc_top_02b(inverted))


@cocotb.test()
async def test_tc_top_03a(dut):
    """TC-TOP-16 / TC-TOP-03 (a): refresh without input."""
    await start(dut)
    await run_case(dut, C.tc_top_03a())


@cocotb.test()
async def test_tc_top_04(dut):
    """TC-TOP-16 / TC-TOP-04 with coils 0–4 and 15 only."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, C.tc_top_04(inverted, coils=[0, 1, 2, 3, 4, 15]))


@cocotb.test()
async def test_tc_top_07b(dut):
    """TC-TOP-16 / TC-TOP-07 (b): pulse of 50 ms on coil 9."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, C.tc_top_07b(inverted))


@cocotb.test()
async def test_tc_top_13a(dut):
    """TC-TOP-16 / TC-TOP-13 (a): SPI configuration word."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, C.tc_top_13a(inverted))


@cocotb.test(skip=not export_config.UART)
async def test_tc_top_15a(dut):
    """TC-TOP-16 / TC-TOP-15 (a): one line ``D0 1805`` (only with the UART)."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, U.tc_top_15a(inverted))


@cocotb.test(skip=not export_config.UART)
async def test_tc_top_15f(dut):
    """TC-TOP-16 / TC-TOP-15 (f): reset during a line (only with the UART)."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, U.tc_top_15f(inverted))


@cocotb.test(skip=not export_config.MM)
async def test_tc_top_14b(dut):
    """TC-TOP-16 / TC-TOP-14 (b): ``mm_on(4, 1)``, pulse of coil 9 (only with MM)."""
    await start(dut)
    for inverted in TRACK:
        await run_case(dut, M.tc_top_14b(inverted))
