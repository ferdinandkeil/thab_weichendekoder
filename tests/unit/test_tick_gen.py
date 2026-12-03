# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``TickGen`` (issue #30).

Test cases: TC-TICK-01 to TC-TICK-06 (docs/test_cases.md, section TICK).

``TickGen`` is treated as a black box: only its signature ports ``tick_1us``
and ``tick_1ms`` are observed. Every expected value is written in terms of
P = ``timing.TICK_1US_CYCLES`` and K = ``timing.TICK_1MS_TICKS_1US`` as in the
catalogue, never taken from a simulation run.

Counting convention (catalogue): cycle 1 is the first clock cycle after the
release of reset; the value of an output "in cycle n" is the value read before
the n-th ``tick()`` after the release.

The module is placed in a wrapper that defines the ``sync`` domain explicitly
with an asynchronously asserted reset (D-008), so the testbench can drive the
reset of ``sync``.
"""

import pytest
from amaranth.back import rtlil
from amaranth.hdl import ClockDomain, Elaboratable, Module, Signal
from amaranth.sim import Simulator

from weichendekoder import timing as T
from weichendekoder.tick_gen import TickGen

P = T.TICK_1US_CYCLES
K = T.TICK_1MS_TICKS_1US

CLK_PERIOD = 1 / T.F_CLK_HZ

#: Cycles of reset before the first release in every test.
INITIAL_RESET_CYCLES = 10


class _Harness(Elaboratable):
    """TickGen with an explicit ``sync`` domain whose reset the test drives."""

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = TickGen()

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = self.dut
        return m


def _run(check):
    """Simulate ``check(ctx, harness)`` with a clock on the ``sync`` domain."""
    harness = _Harness()
    sim = Simulator(harness)
    sim.add_clock(CLK_PERIOD, domain="sync")

    async def testbench(ctx):
        await check(ctx, harness)

    sim.add_testbench(testbench)
    sim.run()


def _outputs(ctx, h):
    return ctx.get(h.dut.tick_1us), ctx.get(h.dut.tick_1ms)


async def _reset(ctx, h, cycles):
    """Hold reset for ``cycles`` clock cycles, check both outputs stay 0, release.

    Returns with reset released; the next value read is that of cycle 1.
    """
    ctx.set(h.cd_sync.rst, 1)
    for i in range(cycles):
        assert _outputs(ctx, h) == (0, 0), f"TC-TICK-04a output 1 in reset cycle {i + 1}"
        await ctx.tick()
    assert _outputs(ctx, h) == (0, 0), "TC-TICK-04a output 1 at the end of reset"
    ctx.set(h.cd_sync.rst, 0)


async def _record(ctx, h, cycles):
    """Return {cycle: (tick_1us, tick_1ms)} for cycles 1..``cycles``.

    ``ctx.tick().sample(...)`` returns the values as they were at each clock
    edge, before the edge updates them; that is the value read before the
    n-th ``tick()`` of the counting convention. It is used because a loop of
    ``await ctx.tick()`` slows down quadratically with the run length in
    Amaranth 0.5. ``test_tc_tick_01_sampling_matches_convention`` checks the
    equivalence against the literal form ``_record_literal``.
    """
    trace = {}
    if cycles == 0:
        return trace
    n = 0
    async for _clk, _rst, us, ms in ctx.tick().sample(h.dut.tick_1us, h.dut.tick_1ms):
        n += 1
        trace[n] = (us, ms)
        if n == cycles:
            break
    return trace


async def _record_literal(ctx, h, cycles):
    """As ``_record``, written literally after the convention: read, then tick()."""
    trace = {}
    for n in range(1, cycles + 1):
        trace[n] = _outputs(ctx, h)
        await ctx.tick()
    return trace


def _check_free_run(trace, case_prefix=""):
    """Expected results of TC-TICK-01, -02, -03 on a trace starting at cycle 1."""
    last = max(trace)
    # TC-TICK-01: tick_1us exactly in the cycles that are a multiple of P.
    for n in range(1, last + 1):
        expected = 1 if n % P == 0 else 0
        assert trace[n][0] == expected, (
            f"{case_prefix}TC-TICK-01 tick_1us in cycle {n}: got {trace[n][0]}, expected {expected}")
    # TC-TICK-02: tick_1ms exactly in the cycles that are a multiple of P * K.
    for n in range(1, last + 1):
        expected = 1 if n % (P * K) == 0 else 0
        assert trace[n][1] == expected, (
            f"{case_prefix}TC-TICK-02 tick_1ms in cycle {n}: got {trace[n][1]}, expected {expected}")


def _free_run_trace(cycles, record=_record):
    """Reset for INITIAL_RESET_CYCLES, release, record ``cycles`` cycles."""
    result = {}

    async def check(ctx, h):
        await _reset(ctx, h, INITIAL_RESET_CYCLES)
        result.update(await record(ctx, h, cycles))

    _run(check)
    return result


@pytest.fixture(scope="module")
def trace_3ms():
    """Free run for 3 * P * K cycles after reset (input of TC-TICK-01 to -03)."""
    return _free_run_trace(3 * P * K)


# --------------------------------------------------------------------------
# TC-TICK-01: tick_1us period, phase and width
# --------------------------------------------------------------------------

def test_tc_tick_01_sampling_matches_convention(trace_3ms):
    """TC-TICK-01 to -03 (test method): the sampled trace equals the literal one.

    Guards the counting convention: values sampled at the clock edge must be
    the same as values read before each ``tick()``, cycle by cycle.
    """
    assert _free_run_trace(3 * P * K, record=_record_literal) == trace_3ms


def test_tc_tick_01_tick_1us_period_phase(trace_3ms):
    """TC-TICK-01: tick_1us is 1 exactly in the cycles that are a multiple of P."""
    for n, (us, _) in trace_3ms.items():
        expected = 1 if n % P == 0 else 0
        assert us == expected, f"TC-TICK-01 tick_1us in cycle {n}: got {us}, expected {expected}"


def test_tc_tick_01_first_tick_1us_in_cycle_p(trace_3ms):
    """TC-TICK-01: the first tick_1us is in cycle P, one full period after reset."""
    first = min(n for n, (us, _) in trace_3ms.items() if us)
    assert first == P


def test_tc_tick_01_tick_1us_one_cycle_wide(trace_3ms):
    """TC-TICK-01: tick_1us is never 1 in two consecutive cycles."""
    for n in range(1, len(trace_3ms)):
        assert not (trace_3ms[n][0] and trace_3ms[n + 1][0]), (
            f"TC-TICK-01 tick_1us 1 in cycles {n} and {n + 1}")


# --------------------------------------------------------------------------
# TC-TICK-02: tick_1ms period, phase and width
# --------------------------------------------------------------------------

def test_tc_tick_02_tick_1ms_period_phase(trace_3ms):
    """TC-TICK-02: tick_1ms is 1 exactly in the cycles that are a multiple of P * K."""
    for n, (_, ms) in trace_3ms.items():
        expected = 1 if n % (P * K) == 0 else 0
        assert ms == expected, f"TC-TICK-02 tick_1ms in cycle {n}: got {ms}, expected {expected}"


def test_tc_tick_02_tick_1ms_cycles(trace_3ms):
    """TC-TICK-02: tick_1ms in exactly cycles P*K, 2*P*K, 3*P*K; first one in cycle P*K."""
    ms_cycles = [n for n, (_, ms) in trace_3ms.items() if ms]
    assert ms_cycles == [P * K, 2 * P * K, 3 * P * K]


# --------------------------------------------------------------------------
# TC-TICK-03: every tick_1ms coincides with a tick_1us
# --------------------------------------------------------------------------

def test_tc_tick_03_tick_1ms_coincides_with_tick_1us(trace_3ms):
    """TC-TICK-03: in every cycle with tick_1ms = 1, tick_1us is 1 too."""
    for n, (us, ms) in trace_3ms.items():
        if ms:
            assert us == 1, f"TC-TICK-03 tick_1ms without tick_1us in cycle {n}"


def test_tc_tick_03_k_tick_1us_between_tick_1ms(trace_3ms):
    """TC-TICK-03: exactly K tick_1us between two tick_1ms (incl. the one at the later)."""
    ms_cycles = [n for n, (_, ms) in trace_3ms.items() if ms]
    assert len(ms_cycles) >= 2, "TC-TICK-03 needs at least two tick_1ms"
    for earlier, later in zip(ms_cycles, ms_cycles[1:]):
        count = sum(trace_3ms[n][0] for n in range(earlier + 1, later + 1))
        assert count == K, (
            f"TC-TICK-03 {count} tick_1us between tick_1ms in cycles {earlier} and {later}, expected {K}")


# --------------------------------------------------------------------------
# TC-TICK-04: safe state after reset; a reset never shortens the next interval
# --------------------------------------------------------------------------

def test_tc_tick_04a_outputs_zero_during_reset():
    """TC-TICK-04 (a): reset held for 10 cycles; both outputs 0 in every cycle."""

    async def check(ctx, h):
        await _reset(ctx, h, 10)  # asserts (0, 0) in every reset cycle

    _run(check)


@pytest.mark.parametrize("strobe", ["tick_1us", "tick_1ms"])
def test_tc_tick_04a_outputs_zero_during_reset_while_running(strobe):
    """TC-TICK-04 (a): reset asserted in a cycle in which a strobe would be 1.

    After a free run, reset is asserted for 10 cycles starting in the cycle of
    the next tick_1us (cycle P after the initial release) or tick_1ms (cycle
    P * K). Both outputs must be 0 in every cycle while reset is active.
    """
    target = P if strobe == "tick_1us" else P * K

    async def check(ctx, h):
        await _reset(ctx, h, INITIAL_RESET_CYCLES)
        await _record(ctx, h, target - 1)  # now in cycle `target`
        await _reset(ctx, h, 10)

    _run(check)


# Free-run lengths before the 1-cycle reset in TC-TICK-04 (b). The catalogue
# example is "1 cycle after a tick_1us and 1234 cycles after reset": reset is
# applied in the cycle after cycle 617 * P (= 1234 at P = 2). Further points:
# reset in cycle 2, and reset in cycle P * K - 1, the cycle just before the
# first tick_1ms. (The value is the number of free-run cycles before the
# reset cycle.)
RESET_POINTS = {
    "catalogue_example": 617 * P,
    "after_cycle_1": 1,
    "before_tick_1ms": P * K - 2,
}


@pytest.mark.parametrize("before", RESET_POINTS.values(), ids=RESET_POINTS.keys())
def test_tc_tick_04b_reset_restarts_periods(before):
    """TC-TICK-04 (b): after a 1-cycle reset in mid-period, outputs as in TC-TICK-01/02.

    Counted from the new release: first tick_1us in cycle P, first tick_1ms in
    cycle P * K, no tick_1ms before that.
    """
    trace = {}

    async def check(ctx, h):
        await _reset(ctx, h, INITIAL_RESET_CYCLES)
        await _record(ctx, h, before)  # cycles 1..before; now in cycle before + 1
        await _reset(ctx, h, 1)
        trace.update(await _record(ctx, h, 3 * P * K))

    _run(check)

    _check_free_run(trace, case_prefix="TC-TICK-04b: ")
    assert min(n for n, (us, _) in trace.items() if us) == P, "TC-TICK-04b first tick_1us"
    assert min(n for n, (_, ms) in trace.items() if ms) == P * K, "TC-TICK-04b first tick_1ms"


# --------------------------------------------------------------------------
# TC-TICK-05: no drift over a long run
# --------------------------------------------------------------------------

def test_tc_tick_05_no_drift_over_100_ms():
    """TC-TICK-05: in 100 * P * K cycles exactly 100 * K tick_1us and 100 tick_1ms.

    The last tick_1ms is in cycle 100 * P * K.
    """
    cycles = 100 * P * K
    counts = {"us": 0, "ms": 0, "last_ms": None}

    async def check(ctx, h):
        await _reset(ctx, h, INITIAL_RESET_CYCLES)
        trace = await _record(ctx, h, cycles)
        for n, (us, ms) in trace.items():
            counts["us"] += us
            if ms:
                counts["ms"] += 1
                counts["last_ms"] = n

    _run(check)

    assert counts["us"] == 100 * K, f"TC-TICK-05 tick_1us count {counts['us']}"
    assert counts["ms"] == 100, f"TC-TICK-05 tick_1ms count {counts['ms']}"
    assert counts["last_ms"] == cycles, f"TC-TICK-05 last tick_1ms in cycle {counts['last_ms']}"


# --------------------------------------------------------------------------
# TC-TICK-06: a clock too slow for one-cycle strobes is rejected
# --------------------------------------------------------------------------

def _build_tick_gen():
    """Construct and elaborate ``TickGen`` by converting it to RTLIL (as TC-IF-07)."""
    dut = TickGen()
    ports = [value for _, _, value in dut.signature.flatten(dut) if isinstance(value, Signal)]
    rtlil.convert(dut, ports=ports)


def test_tc_tick_06_too_slow_clock_rejected(monkeypatch):
    """TC-TICK-06: with TICK_1US_CYCLES replaced by 1, building fails naming it.

    The constant is replaced in the ``weichendekoder.timing`` module, where it
    is defined. Construction and elaboration are both part of "building".
    """
    monkeypatch.setattr(T, "TICK_1US_CYCLES", 1)
    with pytest.raises(Exception) as excinfo:
        _build_tick_gen()
    assert "TICK_1US_CYCLES" in str(excinfo.value), (
        f"TC-TICK-06 error does not name TICK_1US_CYCLES: {excinfo.value!r}")


def test_tc_tick_06_real_value_builds():
    """TC-TICK-06: with the real value P, building succeeds."""
    assert T.TICK_1US_CYCLES == P
    _build_tick_gen()
