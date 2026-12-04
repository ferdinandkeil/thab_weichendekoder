# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``ShiftOut`` (issue #52).

Test cases: TC-SR-01 to TC-SR-11 (docs/test_cases.md, section SR).

``ShiftOut`` is treated as a black box: the tests drive only its signature
ports ``coils`` and ``tick_1ms`` and the reset of ``sync``, and observe only
``sr_data``, ``sr_clk``, ``sr_latch`` and ``direct``. Expected values come from
the catalogue, ``interfaces.SHIFT_OUT`` and ``timing.py``, never from a
simulation run.

The conventions of area SR in the catalogue (counting of cycles, model of the
two 74HCT595, cause of a transfer, reset, waveform rules, observation and
``direct`` rule) apply to every test; they are not repeated here. They are
implemented once, in ``analyse``; every test checks its trace with ``check``.
Separate tests check ``analyse`` itself with hand-made waveforms: ones that
keep every rule, and one for each rule it must reject.

In this file the cycles after the first release of reset are numbered from
0: index 0 is cycle r of the catalogue, index i is cycle r + i. A reset
applied later inside a trace is recorded in ``Cycle.rst``.
"""

import dataclasses
import random

import pytest
from amaranth.hdl import ClockDomain, Elaboratable, Module, Shape
from amaranth.sim import Simulator

from weichendekoder import interfaces
from weichendekoder import timing as T
from weichendekoder.shift_out import ShiftOut

P = T.SR_CLK_PHASE_CYCLES
M = T.SR_TRANSFER_CYCLES_MAX
#: Bits of one transfer: two chained 74HCT595, one output per coil.
WORD_BITS = interfaces.COIL_COUNT
WORD_MASK = (1 << WORD_BITS) - 1
#: Bits of ``direct``: bits 3–0 of the latched word.
DIRECT_MASK = (1 << Shape.cast(interfaces.SHIFT_OUT.members["direct"].shape).width) - 1
#: Cycles between two ``tick_1ms`` in TC-SR-07: ``SR_REFRESH_MS`` (2 000 at 2 MHz).
TICK_PERIOD = T.us_to_cycles(T.SR_REFRESH_MS * 1000)

#: Cycles of reset before the release in every test (TC-SR-01: 10).
RESET_CYCLES = 10
#: Cycles without a cause before a cause "with no transfer running".
QUIET = 2 * M
#: Distance between two causes a test places one after another: room for the
#: transfer (at most M − 1 cycles) and the quiet time before the next cause.
GAP = 3 * M

CLK_PERIOD = 1 / T.F_CLK_HZ


# --- Trace and checker -------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Cycle:
    """Inputs and outputs of ``ShiftOut`` in one clock cycle."""

    coils: int
    tick: int
    sr_data: int
    sr_clk: int
    sr_latch: int
    direct: int
    #: 1 while the reset of ``sync`` is active (only resets inside a trace).
    rst: int = 0


#: The state before cycle r: all outputs 0 while reset is active (TC-SR-01 a).
_BEFORE = Cycle(coils=0, tick=0, sr_data=0, sr_clk=0, sr_latch=0, direct=0)

RULE_IDLE = "idle"  # outside a transfer sr_clk = 0 and sr_latch = 0
RULE_PHASE = "phase"  # every phase of sr_clk lasts at least P cycles
RULE_DATA = "data"  # sr_data stable at a rising edge and while sr_clk = 1
RULE_LATCH_WIDTH = "latch-width"  # sr_latch = 1 for exactly one cycle
RULE_LATCH_CLK = "latch-clk"  # sr_clk = 0 while sr_latch = 1
RULE_COUNT = "count"  # exactly 16 rising edges of sr_clk per latch pulse
RULE_DIRECT = "direct"  # direct = bits 3-0 of the latched word in every cycle
RULE_RESET = "reset"  # sr_clk = 0 and sr_latch = 0 while reset is active


@dataclasses.dataclass
class Analysis:
    """Result of the model of the two 74HCT595 on a trace."""

    #: Latched word in every cycle, after the edges of that cycle.
    latched: list
    #: Cycles with a rising edge of ``sr_latch`` (latch pulses).
    latches: list
    #: Cycles with a rising edge of ``sr_clk``.
    clk_edges: list
    #: Broken rules as (rule, cycle, text).
    violations: list
    #: Cycles r + i that are the first cycle without reset after a reset
    #: inside the trace (the release before index 0 is not listed).
    releases: list = dataclasses.field(default_factory=list)


def analyse(trace, phase_cycles=P):
    """Run the 74HCT595 model and the waveform and ``direct`` rules on ``trace``.

    ``trace[i]`` is cycle r + i; the cycle before index 0 is reset, with all
    outputs 0 and the latched word 0 (conventions of area SR). In a cycle with
    ``rst`` = 1 the latched word counts as 0 and ``sr_clk`` and ``sr_latch``
    must be 0; the release counts like a latch pulse for the 16-edge rule
    (convention "Reset").
    """
    latched_per_cycle, latches, clk_edges, violations, releases = [], [], [], [], []

    def broken(rule, i, text):
        violations.append((rule, i, f"{rule} rule broken in cycle r + {i}: {text}"))

    stages = 0  # bit k = shift stage k (k = 0: QA of the first 595)
    latched = 0  # bit k = output k = coil k
    edges_since_latch = 0
    prev = _BEFORE
    for i, cyc in enumerate(trace):
        if cyc.rst:
            if cyc.sr_clk or cyc.sr_latch:
                broken(RULE_RESET, i, "sr_clk or sr_latch = 1 while reset is active")
            latched = 0
            edges_since_latch = 0
            if cyc.direct != 0:
                broken(RULE_DIRECT, i, f"direct = {cyc.direct:#06b} while reset is active")
            latched_per_cycle.append(latched)
            prev = cyc
            continue
        if prev.rst:
            releases.append(i)
        if cyc.sr_clk and not prev.sr_clk:
            # Rising edge: the value of sr_data in the cycle before goes into
            # QA, every stage moves one place towards QH of the second 595.
            stages = ((stages << 1) | prev.sr_data) & WORD_MASK
            clk_edges.append(i)
            edges_since_latch += 1
        if cyc.sr_clk and cyc.sr_data != prev.sr_data:
            broken(RULE_DATA, i, "sr_data changes at a rising edge or while sr_clk = 1")
        if cyc.sr_latch and cyc.sr_clk:
            broken(RULE_LATCH_CLK, i, "sr_latch = 1 with sr_clk = 1")
        if cyc.sr_latch and prev.sr_latch:
            broken(RULE_LATCH_WIDTH, i, "sr_latch = 1 for more than one cycle")
        if cyc.sr_latch and not prev.sr_latch:
            if edges_since_latch != WORD_BITS:
                broken(RULE_COUNT, i,
                       f"{edges_since_latch} rising edges of sr_clk before this latch pulse, "
                       f"expected {WORD_BITS}")
            edges_since_latch = 0
            latched = stages
            latches.append(i)
        if cyc.direct != latched & DIRECT_MASK:
            broken(RULE_DIRECT, i,
                   f"direct = {cyc.direct:#06b}, latched word {latched:#06x}")
        latched_per_cycle.append(latched)
        prev = cyc

    # Phases of sr_clk. The low phase at the start continues the reset, a
    # phase ended by a reset is cut off by it, and the phase at the end is cut
    # off by the end of the trace; all three are exempt.
    start = 0
    for i in range(1, len(trace)):
        if trace[i].sr_clk != trace[start].sr_clk:
            exempt = (start == 0 and not trace[0].sr_clk) or trace[i].rst
            if not exempt and i - start < phase_cycles:
                broken(RULE_PHASE, start,
                       f"phase sr_clk = {trace[start].sr_clk} lasts {i - start} cycles, "
                       f"at least {phase_cycles} required")
            start = i

    if edges_since_latch:
        broken(RULE_IDLE, len(trace) - 1,
               f"{edges_since_latch} rising edges of sr_clk after the last latch pulse")
    if trace and (trace[-1].sr_clk or trace[-1].sr_latch):
        broken(RULE_IDLE, len(trace) - 1, "sr_clk or sr_latch = 1 at the end of the trace")

    return Analysis(latched_per_cycle, latches, clk_edges, violations, releases)


def check(trace, case):
    """Analyse ``trace`` and fail with ``case`` if a waveform or ``direct`` rule is broken."""
    an = analyse(trace)
    assert not an.violations, (
        f"{case}: " + "; ".join(text for _rule, _i, text in an.violations[:5])
        + (f"; ... ({len(an.violations)} in all)" if len(an.violations) > 5 else ""))
    return an


def rules_broken(trace, phase_cycles=P):
    """Set of rules that ``analyse`` reports as broken on ``trace``."""
    return {rule for rule, _i, _text in analyse(trace, phase_cycles).violations}


# --- Hand-made waveforms for the checker tests ----------------------------------


def _idle(cycles, direct=0):
    return [Cycle(0, 0, 0, 0, 0, direct) for _ in range(cycles)]


def _shift(bits, p, direct):
    """Cycles that shift ``bits`` (first element first): per bit p cycles with
    ``sr_clk`` = 0 and the bit on ``sr_data``, then p cycles with ``sr_clk`` = 1."""
    out = []
    for bit in bits:
        out += [Cycle(0, 0, bit, 0, 0, direct)] * p
        out += [Cycle(0, 0, bit, 1, 0, direct)] * p
    return out


def _latch(direct):
    return [Cycle(0, 0, 0, 0, 1, direct)]


def _hand_transfer(word, p, old_direct):
    """One transfer as the conventions describe it: one cycle to take the
    snapshot, 16 bits with ``coils[15]`` first, one latch cycle in which
    ``direct`` takes bits 3–0 of ``word``."""
    bits = [(word >> k) & 1 for k in reversed(range(WORD_BITS))]
    return (_idle(1, old_direct) + _shift(bits, p, old_direct)
            + _latch(word & DIRECT_MASK))


def _good_trace(p):
    """Idle, transfer of 0xA5C3, idle, transfer of 0x0001, idle."""
    return (_idle(3) + _hand_transfer(0xA5C3, p, 0)
            + _idle(3, 0x3) + _hand_transfer(0x0001, p, 0x3) + _idle(3, 0x1))


def _first_latch(p):
    """Index of the first latch pulse in ``_good_trace(p)``."""
    return 3 + 1 + 2 * p * WORD_BITS


def _replace(trace, i, **changes):
    trace = list(trace)
    trace[i] = dataclasses.replace(trace[i], **changes)
    return trace


# --- Tests of the checker ---------------------------------------------------------


@pytest.mark.parametrize("p", [P, 2])
def test_checker_accepts_correct_waveform(p):
    """TC-SR-01 to -10 (checker): a waveform that keeps every rule passes and
    latches the shifted words."""
    trace = _good_trace(p)
    an = analyse(trace, p)
    assert an.violations == []
    first = _first_latch(p)
    second = first + 1 + 3 + 1 + 2 * p * WORD_BITS
    assert an.latches == [first, second]
    assert an.latched[first - 1] == 0
    assert an.latched[first] == 0xA5C3
    assert an.latched[second] == 0x0001
    assert len(an.clk_edges) == 2 * WORD_BITS


def test_checker_model_first_bit_ends_at_qh_of_second_595():
    """TC-SR-02 (checker): the first of 16 shifted bits lands at output 15
    (QH of the second 595), the last at output 0 (QA of the first)."""
    first_only = _shift([1] + [0] * 15, 1, 0) + _latch(0) + _idle(2)
    last_only = _shift([0] * 15 + [1], 1, 0) + _latch(1) + _idle(2, 1)
    assert analyse(first_only).latched[-1] == 0x8000
    assert analyse(last_only).latched[-1] == 0x0001


def test_checker_model_shifts_value_of_cycle_before_edge():
    """TC-SR-02 (checker): a rising edge shifts ``sr_data`` of the cycle
    before the edge."""
    # sr_data = 1 in the low cycle, 0 in the edge cycle: the model takes 1
    # (and the data rule reports the change at the edge).
    trace = _shift([0] * 15, 1, 0) + [Cycle(0, 0, 1, 0, 0, 0), Cycle(0, 0, 0, 1, 0, 0)]
    trace += _latch(1) + _idle(2, 1)
    an = analyse(trace)
    assert an.latched[-1] == 0x0001
    assert {rule for rule, _i, _t in an.violations} == {RULE_DATA}


def test_checker_model_latched_word_zero_until_first_latch():
    """TC-SR-01 (checker): the latched word is 0 until the first latch pulse,
    and ``direct`` = 0 is accepted there."""
    trace = _hand_transfer(0xFFFF, 1, 0) + _idle(2, 0xF)
    an = analyse(trace)
    assert an.violations == []
    assert set(an.latched[:an.latches[0]]) == {0}


def test_checker_rejects_edge_after_last_latch():
    """Waveform rule: outside a transfer ``sr_clk`` = 0."""
    trace = _good_trace(1) + [Cycle(0, 0, 0, 1, 0, 1)] + _idle(3, 1)
    assert rules_broken(trace) == {RULE_IDLE}


def test_checker_rejects_trace_ending_with_clk_high():
    """Waveform rule: outside a transfer ``sr_clk`` = 0 (end of the trace)."""
    trace = _replace(_good_trace(1), -1, sr_clk=1)
    assert RULE_IDLE in rules_broken(trace)


def test_checker_rejects_latch_outside_transfer():
    """Waveform rule: outside a transfer ``sr_latch`` = 0 (a pulse without its
    16 edges)."""
    trace = _good_trace(1) + _latch(1) + _idle(3, 1)
    assert rules_broken(trace) == {RULE_COUNT}


def test_checker_rejects_short_high_phase():
    """Waveform rule: every phase of ``sr_clk`` lasts at least P cycles (here P = 2)."""
    trace = _good_trace(2)
    # Second high cycle of bit 5 of the first transfer goes low.
    i = 3 + 1 + 2 * 2 * 5 + 2 + 1
    assert trace[i].sr_clk == 1 and trace[i - 1].sr_clk == 1
    trace = _replace(trace, i, sr_clk=0)
    assert RULE_PHASE in rules_broken(trace, 2)


def test_checker_rejects_short_low_phase():
    """Waveform rule: every phase of ``sr_clk`` lasts at least P cycles (here P = 2)."""
    trace = _good_trace(2)
    # First low cycle of bit 5 stays high: the low phase lasts one cycle.
    i = 3 + 1 + 2 * 2 * 5
    assert trace[i].sr_clk == 0 and trace[i - 1].sr_clk == 1
    trace = _replace(trace, i, sr_clk=1, sr_data=trace[i - 1].sr_data)
    assert RULE_PHASE in rules_broken(trace, 2)


def test_checker_rejects_data_change_at_rising_edge():
    """Waveform rule: ``sr_data`` at a rising edge equals ``sr_data`` of the
    cycle before."""
    trace = _good_trace(1)
    i = 3 + 1 + 2 * 3 + 1  # rising edge of bit 3 (bit 12 of 0xA5C3 = 0)
    assert trace[i].sr_clk == 1 and trace[i - 1].sr_clk == 0
    trace = _replace(trace, i, sr_data=1 - trace[i].sr_data)
    assert rules_broken(trace) == {RULE_DATA}


def test_checker_rejects_data_change_while_clk_high():
    """Waveform rule: ``sr_data`` does not change while ``sr_clk`` = 1 (P = 2)."""
    trace = _good_trace(2)
    i = 3 + 1 + 2 * 2 * 3 + 3  # second high cycle of bit 3
    assert trace[i].sr_clk == 1 and trace[i - 1].sr_clk == 1
    trace = _replace(trace, i, sr_data=1 - trace[i].sr_data)
    assert RULE_DATA in rules_broken(trace, 2)


def test_checker_rejects_long_latch():
    """Waveform rule: ``sr_latch`` is 1 for exactly one cycle."""
    trace = _good_trace(1)
    i = _first_latch(1) + 1
    trace = _replace(trace, i, sr_latch=1)
    assert rules_broken(trace) == {RULE_LATCH_WIDTH}


def test_checker_rejects_latch_with_clk_high():
    """Waveform rule: ``sr_clk`` = 0 in the cycle with ``sr_latch`` = 1."""
    trace = _good_trace(1)
    i = _first_latch(1)
    # The last high phase of sr_clk is stretched over the latch cycle.
    trace = _replace(trace, i, sr_clk=1, sr_data=trace[i - 1].sr_data)
    assert rules_broken(trace) == {RULE_LATCH_CLK}


@pytest.mark.parametrize("edges", [WORD_BITS - 1, WORD_BITS + 1])
def test_checker_rejects_wrong_edge_count(edges):
    """Waveform rule: exactly 16 rising edges of ``sr_clk`` between two latch
    pulses (and between the release of reset and the first)."""
    trace = _idle(3) + _shift([1] * edges, 1, 0) + _latch(0xF) + _idle(3, 0xF)
    assert rules_broken(trace) == {RULE_COUNT}
    good = _idle(3) + _hand_transfer(0x0003, 1, 0) + _idle(1, 3)
    trace = good + _shift([1] * edges, 1, 3) + _latch(0xF) + _idle(3, 0xF)
    assert rules_broken(trace) == {RULE_COUNT}


@pytest.mark.parametrize("where", ["early", "late"])
def test_checker_rejects_direct_off_by_one_cycle(where):
    """``direct`` rule: ``direct`` changes exactly with the rising edge of ``sr_latch``."""
    trace = _good_trace(1)
    first = _first_latch(1)
    if where == "early":
        trace = _replace(trace, first - 1, direct=0x3)
    else:
        trace = _replace(trace, first, direct=0x0)
    assert rules_broken(trace) == {RULE_DIRECT}


def test_checker_rejects_wrong_direct_value():
    """``direct`` rule: ``direct`` equals bits 3–0 of the latched word, not
    other bits (0xA5C3: bits 3–0 = 0x3, bits 15–12 = 0xA)."""
    trace = _good_trace(1)
    first = _first_latch(1)
    trace = [dataclasses.replace(c, direct=0xA) if first <= i < first + 4 else c
             for i, c in enumerate(trace)]
    assert rules_broken(trace) == {RULE_DIRECT}



def _reset(cycles):
    return [Cycle(0, 0, 0, 0, 0, 0, rst=1) for _ in range(cycles)]


def _reset_mid_transfer_trace():
    """Coil 0 latched, a transfer cut by a reset of 3 cycles after 8 rising
    edges of ``sr_clk``, then a complete transfer of 0x0001 after the release."""
    head = _idle(3) + _hand_transfer(0x0001, 1, 0) + _idle(3, 1)
    cut = _idle(1, 1) + _shift([0] * 8, 1, 1)
    return head + cut + _reset(3) + _hand_transfer(0x0001, 1, 0) + _idle(3, 1)


def test_checker_accepts_reset_between_transfers():
    """TC-SR-11 (checker): a reset between transfers, ``direct`` 0 from the
    first reset cycle until the first latch pulse after the release."""
    head = _idle(3) + _hand_transfer(0x0001, 1, 0) + _idle(3, 1)
    trace = head + _reset(3) + _hand_transfer(0x0000, 1, 0) + _idle(3)
    an = analyse(trace)
    assert an.violations == []
    assert an.releases == [len(head) + 3]
    assert an.latched[len(head) - 1] == 0x0001
    assert set(an.latched[len(head):len(head) + 3]) == {0}


def test_checker_accepts_reset_in_the_middle_of_a_transfer():
    """TC-SR-11 (checker): a transfer cut by a reset; the release counts like
    a latch pulse for the 16-edge rule."""
    an = analyse(_reset_mid_transfer_trace())
    assert an.violations == []
    assert an.latched[-1] == 0x0001


@pytest.mark.parametrize("signal", ["sr_clk", "sr_latch"])
def test_checker_rejects_activity_during_reset(signal):
    """Reset convention: ``sr_clk`` = 0 and ``sr_latch`` = 0 while reset is active."""
    trace = _reset_mid_transfer_trace()
    i = next(i for i, c in enumerate(trace) if c.rst) + 1
    trace = _replace(trace, i, **{signal: 1})
    assert RULE_RESET in rules_broken(trace)


def test_checker_rejects_direct_during_reset():
    """Reset convention: the latched word counts as 0 from the first reset cycle."""
    trace = _reset_mid_transfer_trace()
    i = next(i for i, c in enumerate(trace) if c.rst)
    trace = _replace(trace, i, direct=1)
    assert rules_broken(trace) == {RULE_DIRECT}


def test_checker_rejects_old_direct_after_release():
    """Reset convention: the latched word counts as 0 until the first latch
    pulse after the release."""
    trace = _reset_mid_transfer_trace()
    i = max(i for i, c in enumerate(trace) if c.rst) + 1
    trace = _replace(trace, i, direct=1)
    assert rules_broken(trace) == {RULE_DIRECT}


def test_checker_rejects_edges_counted_across_reset():
    """Reset convention: edges before a reset do not count for the first
    latch pulse after the release (8 before + 8 after is wrong)."""
    head = _idle(3) + _hand_transfer(0x0001, 1, 0) + _idle(3, 1)
    trace = (head + _idle(1, 1) + _shift([0] * 8, 1, 1) + _reset(3)
             + _idle(1) + _shift([0] * 8, 1, 0) + _latch(0) + _idle(3))
    assert rules_broken(trace) == {RULE_COUNT}

# --- Test bench ------------------------------------------------------------------


class _Harness(Elaboratable):
    """``ShiftOut`` with an explicit ``sync`` domain whose reset the test drives
    (asynchronously asserted, released right after a clock edge, D-008)."""

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = ShiftOut()

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = self.dut
        return m


@dataclasses.dataclass
class Run:
    """Result of one simulation."""

    #: (sr_data, sr_clk, sr_latch, direct) read in every cycle with reset active.
    reset: list
    #: ``Cycle`` for cycles r, r + 1, …
    trace: list
    #: ``coils`` while reset is active.
    reset_coils: int

    def coils_at(self, i):
        """``coils`` in cycle r + i; before r the value applied during reset."""
        return self.trace[i].coils if i >= 0 else self.reset_coils


def simulate(coils, ticks=(), reset_coils=0, reset_tick=0, reset_at=None):
    """Hold reset for ``RESET_CYCLES`` cycles with ``reset_coils`` and
    ``reset_tick``, release it, then apply ``coils[i]`` and ``tick_1ms`` =
    (i in ``ticks``) in cycle r + i for i = 0 … len(coils) − 1.

    ``reset_at(i, trace)``, if given, says whether the reset of ``sync`` is
    active in cycle r + i (i ≥ 1); ``trace`` holds the cycles before it. The
    reset is asserted right after a clock edge (asynchronously) and released
    right after a clock edge (D-008)."""
    harness = _Harness()
    dut = harness.dut
    ticks = frozenset(ticks)
    run = Run(reset=[], trace=[], reset_coils=reset_coils)

    def outputs(ctx):
        return (ctx.get(dut.sr_data), ctx.get(dut.sr_clk), ctx.get(dut.sr_latch),
                ctx.get(dut.direct))

    async def testbench(ctx):
        ctx.set(harness.cd_sync.rst, 1)
        ctx.set(dut.coils, reset_coils)
        ctx.set(dut.tick_1ms, reset_tick)
        for _ in range(RESET_CYCLES):
            run.reset.append(outputs(ctx))
            await ctx.tick()
        run.reset.append(outputs(ctx))
        ctx.set(harness.cd_sync.rst, 0)
        ctx.set(dut.coils, coils[0])
        ctx.set(dut.tick_1ms, int(0 in ticks))
        if reset_at is None:
            # ``ctx.tick().sample`` gives the values as they were at each clock
            # edge, i.e. the values read before the n-th tick() (test_tick_gen.py).
            async for _clk, _rst, *values in ctx.tick().sample(
                    dut.coils, dut.tick_1ms, dut.sr_data, dut.sr_clk, dut.sr_latch, dut.direct):
                run.trace.append(Cycle(*values))
                i = len(run.trace)
                if i == len(coils):
                    break
                if coils[i] != coils[i - 1]:
                    ctx.set(dut.coils, coils[i])
                if (i in ticks) != (i - 1 in ticks):
                    ctx.set(dut.tick_1ms, int(i in ticks))
            return
        # With resets inside the trace the literal form is used (read, then
        # tick()): the tick trigger of a domain with asynchronous reset also
        # fires on the reset edge, so asserting the reset inside a
        # ``sample()`` loop would break that loop.
        rst = 0
        for i in range(len(coils)):
            if i:
                new_rst = int(bool(reset_at(i, run.trace)))
                if new_rst != rst:
                    rst = new_rst
                    ctx.set(harness.cd_sync.rst, rst)
                ctx.set(dut.coils, coils[i])
                ctx.set(dut.tick_1ms, int(i in ticks))
            run.trace.append(Cycle(*(ctx.get(sig) for sig in (
                dut.coils, dut.tick_1ms, dut.sr_data, dut.sr_clk, dut.sr_latch, dut.direct)),
                rst=rst))
            await ctx.tick()

    sim = Simulator(harness)
    sim.add_clock(CLK_PERIOD, domain="sync")
    sim.add_testbench(testbench)
    sim.run()
    return run


def steps(length, start, changes):
    """``coils`` for ``length`` cycles: ``start``, and from cycle i on
    ``changes[i]``."""
    out, value = [], start
    for i in range(length):
        value = changes.get(i, value)
        out.append(value)
    return out


def latches_in(an, first, last):
    """Latch pulses in cycles r + first … r + last."""
    return [i for i in an.latches if first <= i <= last]


def assert_quiet_before(run, an, c, case):
    """Precondition "no transfer running" at cause c: the 2 · M cycles before
    c lie after the reset cause and contain no cause (``tick_1ms`` = 1 or
    ``coils`` different from the latched word), no rising edge of ``sr_clk``
    and no latch pulse."""
    assert c - QUIET >= 1, f"{case}: test error, cause r + {c} too close to reset"
    for i in range(c - QUIET, c):
        cyc = run.trace[i]
        assert not cyc.tick and cyc.coils == an.latched[i], (
            f"{case}: precondition broken, cause in cycle r + {i} before r + {c}")
    assert not [i for i in an.clk_edges if c - QUIET <= i < c], (
        f"{case}: precondition broken, sr_clk active before the cause in r + {c}")
    assert not latches_in(an, c - QUIET, c - 1), (
        f"{case}: precondition broken, latch pulse before the cause in r + {c}")


def popcount(word):
    return bin(word).count("1")


# --- TC-SR-01 ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def sr01():
    """TC-SR-01: reset with ``coils`` = 0x0001 and ``tick_1ms`` = 1, then
    ``coils`` = 0x0001 and ``tick_1ms`` = 0."""
    run = simulate([0x0001] * (M + GAP), reset_coils=0x0001, reset_tick=1)
    return run, analyse(run.trace)


def test_tc_sr_01_outputs_zero_during_reset(sr01):
    """TC-SR-01 (a): while reset is active all outputs are 0."""
    run, _an = sr01
    for n, values in enumerate(run.reset):
        assert values == (0, 0, 0, 0), (
            f"TC-SR-01 (a): (sr_data, sr_clk, sr_latch, direct) = {values} in reset cycle {n + 1}")


def test_tc_sr_01_first_transfer(sr01):
    """TC-SR-01 (b): exactly one latch pulse, at the latest in cycle r + M − 1,
    latched word 0x0001; ``direct`` 0 before it and 0b0001 from it on."""
    run, _an = sr01
    an = check(run.trace, "TC-SR-01")
    assert len(an.latches) == 1, f"TC-SR-01 (b): latch pulses in cycles r + {an.latches}"
    first = an.latches[0]
    assert first <= M - 1, f"TC-SR-01 (b): first latch pulse in r + {first}, latest r + {M - 1}"
    assert an.latched[first] == 0x0001, f"TC-SR-01 (b): latched {an.latched[first]:#06x}"
    for i, cyc in enumerate(run.trace):
        expected = 0b0000 if i < first else 0b0001
        assert cyc.direct == expected, (
            f"TC-SR-01 (b): direct = {cyc.direct:#06b} in cycle r + {i}, expected {expected:#06b}")


# --- TC-SR-02 ----------------------------------------------------------------------

#: Words of TC-SR-02 in the order applied.
SR02_WORDS = [0x0000] + [1 << k for k in range(WORD_BITS)] + [0xFFFF, 0xA5C3, 0x3C5A]


@pytest.fixture(scope="module")
def sr02():
    """TC-SR-02: one transfer per word; word k applied in cycle c_k and held,
    with a tick in c_k if the word equals the word before (only 0 after a reset
    with ``coils`` = 0). Returns (run, analysis, [(c_k, word_k)])."""
    causes = [(GAP * (k + 1), word) for k, word in enumerate(SR02_WORDS)]
    ticks = [c for k, (c, word) in enumerate(causes)
             if word == (causes[k - 1][1] if k else 0)]
    coils = steps(GAP * (len(causes) + 1), 0, dict(causes))
    run = simulate(coils, ticks)
    return run, analyse(run.trace), causes


def test_tc_sr_02_bit_order(sr02):
    """TC-SR-02: the latched word equals ``coils`` (``coils[0]`` at QA of the
    first 595, ``coils[15]`` at QH of the second); ``direct`` = ``coils[3:0]``."""
    run, _an, causes = sr02
    an = check(run.trace, "TC-SR-02")
    for c, word in causes:
        assert_quiet_before(run, an, c, f"TC-SR-02 word {word:#06x}")
        pulses = latches_in(an, c, c + GAP - 1)
        assert pulses, f"TC-SR-02: no latch pulse after word {word:#06x} in r + {c}"
        for i in range(pulses[0], c + GAP):
            assert an.latched[i] == word, (
                f"TC-SR-02: latched {an.latched[i]:#06x} in r + {i}, expected {word:#06x}")
            assert run.trace[i].direct == word & DIRECT_MASK, (
                f"TC-SR-02: direct = {run.trace[i].direct:#06b} in r + {i} for word {word:#06x}")


# --- TC-SR-05 ----------------------------------------------------------------------

SR05_WORDS = [0x0010, 0x8000, 0x0000]


@pytest.fixture(scope="module")
def sr05():
    """TC-SR-05: ``coils`` 0 → 0x0010 → 0x8000 → 0, ``tick_1ms`` = 0."""
    causes = [(GAP * (k + 1), word) for k, word in enumerate(SR05_WORDS)]
    run = simulate(steps(GAP * (len(causes) + 1), 0, dict(causes)))
    return run, analyse(run.trace), causes


def test_tc_sr_05_change_starts_transfer(sr05):
    """TC-SR-05: for each change in cycle c exactly one latch pulse, at the
    latest in c + M − 1; latched word = new value."""
    run, _an, causes = sr05
    an = check(run.trace, "TC-SR-05")
    for c, word in causes:
        assert_quiet_before(run, an, c, f"TC-SR-05 change to {word:#06x}")
        pulses = latches_in(an, c, c + GAP - 1)
        assert len(pulses) == 1, (
            f"TC-SR-05: latch pulses {pulses} after the change to {word:#06x} in r + {c}")
        assert pulses[0] <= c + M - 1, (
            f"TC-SR-05: latch pulse in r + {pulses[0]}, latest r + {c + M - 1}")
        assert an.latched[pulses[0]] == word, (
            f"TC-SR-05: latched {an.latched[pulses[0]]:#06x}, expected {word:#06x}")


# --- TC-SR-03 ----------------------------------------------------------------------


def test_tc_sr_03_waveform_and_bound(sr01, sr02, sr05):
    """TC-SR-03: in all transfers of TC-SR-01, -02 and -05 the waveform rules
    hold and every transfer ends with its latch pulse at the latest M − 1
    cycles after its cause."""
    for case, (run, _an, causes) in [("TC-SR-01", (*sr01, [(0, 0x0001)])),
                                     ("TC-SR-02", sr02), ("TC-SR-05", sr05)]:
        an = check(run.trace, f"TC-SR-03 ({case})")
        for c, _word in causes:
            if c:
                assert_quiet_before(run, an, c, f"TC-SR-03 ({case})")
            assert latches_in(an, c, c + M - 1), (
                f"TC-SR-03 ({case}): no latch pulse in r + {c} … r + {c + M - 1}")


# --- TC-SR-04 ----------------------------------------------------------------------


@pytest.mark.parametrize("spacing", list(range(1, M + 1)) + [GAP],
                         ids=lambda s: "after-latch" if s == GAP else f"{s}")
def test_tc_sr_04_direct_and_595_switch_together(spacing):
    """TC-SR-04: coil 0 on and latched, then 0x0200, 0x0002, 0, each change
    ``spacing`` cycles after the one before (GAP: after the word before is
    latched). The union of ``direct`` and the latched word has at most one bit
    set in every cycle."""
    c1 = 2 * GAP
    changes = {GAP: 0x0001, c1: 0x0200, c1 + spacing: 0x0002, c1 + 2 * spacing: 0x0000}
    run = simulate(steps(c1 + 2 * spacing + GAP, 0, changes))
    an = check(run.trace, "TC-SR-04")
    assert an.latched[c1 - 1] == 0x0001, "TC-SR-04: precondition, coil 0 not latched"
    for i, cyc in enumerate(run.trace):
        union = cyc.direct | an.latched[i]
        assert popcount(union) <= 1, (
            f"TC-SR-04: direct = {cyc.direct:#06b} and latched word {an.latched[i]:#06x} "
            f"in cycle r + {i}")


# --- TC-SR-06 ----------------------------------------------------------------------


@pytest.mark.parametrize("d", range(M))
def test_tc_sr_06_snapshot(d):
    """TC-SR-06: transfer started by a tick in c with ``coils`` = 0x0001;
    ``coils`` changes to 0x0100 in c + d. Every latched word is 0x0001 or
    0x0100; latched word 0x0100 at the latest in c + 2 · M − 1; at most two
    latch pulses in c … c + 2 · M − 1."""
    c = GAP
    run = simulate(steps(c + 2 * M + GAP, 0x0001, {c + d: 0x0100}), ticks=[c],
                   reset_coils=0x0001)
    an = check(run.trace, "TC-SR-06")
    assert_quiet_before(run, an, c, "TC-SR-06")
    assert an.latched[c - 1] == 0x0001, "TC-SR-06: precondition, 0x0001 not latched"
    for i in an.latches:
        assert an.latched[i] in (0x0001, 0x0100), (
            f"TC-SR-06: mixed word {an.latched[i]:#06x} latched in r + {i}")
    assert an.latched[c + 2 * M - 1] == 0x0100, (
        f"TC-SR-06: latched {an.latched[c + 2 * M - 1]:#06x} in r + {c + 2 * M - 1}")
    pulses = latches_in(an, c, c + 2 * M - 1)
    assert len(pulses) <= 2, f"TC-SR-06: latch pulses in {pulses}"


# --- TC-SR-07 ----------------------------------------------------------------------


def test_tc_sr_07_refresh():
    """TC-SR-07: ``coils`` = 0x0004 latched, ``tick_1ms`` every 2 000 cycles
    for 20 ticks: exactly one latch pulse per tick, at the latest M − 1 cycles
    after it, no other latch pulse; latched word and ``direct`` unchanged."""
    ticks = [TICK_PERIOD * (k + 1) for k in range(20)]
    run = simulate([0x0004] * (TICK_PERIOD * 21), ticks, reset_coils=0x0004)
    an = check(run.trace, "TC-SR-07")
    assert_quiet_before(run, an, ticks[0], "TC-SR-07")
    first = an.latches[0]
    assert an.latched[ticks[0] - 1] == 0x0004, "TC-SR-07: precondition, 0x0004 not latched"
    later = an.latches[1:]
    assert len(later) == len(ticks), f"TC-SR-07: {len(later)} latch pulses for {len(ticks)} ticks"
    for t, pulse in zip(ticks, later):
        assert t <= pulse <= t + M - 1, (
            f"TC-SR-07: latch pulse in r + {pulse} for the tick in r + {t}")
    for i in range(first, len(run.trace)):
        assert an.latched[i] == 0x0004 and run.trace[i].direct == 0x4, (
            f"TC-SR-07: latched {an.latched[i]:#06x}, direct {run.trace[i].direct:#06b} in r + {i}")


# --- TC-SR-08 ----------------------------------------------------------------------


@pytest.mark.parametrize("d", range(1, M))
def test_tc_sr_08_tick_during_transfer(d):
    """TC-SR-08: transfer started in c by 0 → 0x0040, tick in c + d. Exactly
    two latch pulses: the first at the latest in c + M − 1, the second after
    it and at the latest in c + d + 2 · M − 1; both latch 0x0040."""
    c = GAP
    run = simulate(steps(c + d + 2 * M + GAP, 0, {c: 0x0040}), ticks=[c + d])
    an = check(run.trace, "TC-SR-08")
    assert_quiet_before(run, an, c, "TC-SR-08")
    pulses = latches_in(an, c, len(run.trace) - 1)
    assert len(pulses) == 2, f"TC-SR-08: latch pulses in {pulses}"
    assert pulses[0] <= c + M - 1, f"TC-SR-08: first latch pulse in r + {pulses[0]}"
    assert pulses[1] <= c + d + 2 * M - 1, f"TC-SR-08: second latch pulse in r + {pulses[1]}"
    for i in pulses:
        assert an.latched[i] == 0x0040, f"TC-SR-08: latched {an.latched[i]:#06x} in r + {i}"


# --- TC-SR-09 ----------------------------------------------------------------------


@pytest.mark.parametrize("word", [0x0000, 0x0001, 0xA5C3], ids=lambda w: f"{w:#06x}")
def test_tc_sr_09_no_transfer_without_cause(word):
    """TC-SR-09: after the first transfer, ``coils`` constant and ``tick_1ms``
    = 0 for 10 000 cycles: no rising edge of ``sr_clk``, no latch pulse,
    ``direct`` unchanged."""
    idle = 10_000
    run = simulate([word] * (M + idle), reset_coils=word)
    an = check(run.trace, "TC-SR-09")
    assert an.latches and an.latches[0] <= M - 1, "TC-SR-09: precondition, no first transfer"
    first = an.latches[0]
    window = range(first + 1, first + 1 + idle)
    assert not [i for i in an.clk_edges if i in window], "TC-SR-09: rising edge of sr_clk"
    assert not [i for i in an.latches if i in window], "TC-SR-09: latch pulse"
    for i in window:
        assert run.trace[i].direct == run.trace[first].direct, f"TC-SR-09: direct changed in r + {i}"


# --- TC-SR-10 ----------------------------------------------------------------------

SR10_RUNS = 20
SR10_CYCLES = 5_000
#: Probability per cycle of a change of ``coils`` (test design: about half
#: of the gaps between changes are longer than 2 · M, many changes fall into
#: a running transfer).
SR10_P_CHANGE = 1 / 60
#: Probability per cycle of ``tick_1ms`` = 1 (catalogue).
SR10_P_TICK = 1 / 500


@pytest.mark.parametrize("seed", range(SR10_RUNS))
def test_tc_sr_10_random(seed):
    """TC-SR-10: random ``coils`` words and ticks. Waveform and ``direct``
    rules hold; every latched word equals ``coils`` of one cycle in the M
    cycles before its latch pulse; after every tick a latch pulse follows
    within 2 · M − 1 cycles; when ``coils`` has been constant for 2 · M cycles
    the latched word equals ``coils``."""
    rng = random.Random(seed)
    reset_coils = rng.getrandbits(WORD_BITS)
    coils, value = [], reset_coils
    for _ in range(SR10_CYCLES):
        if rng.random() < SR10_P_CHANGE:
            value = rng.getrandbits(WORD_BITS)
        coils.append(value)
    ticks = [i for i in range(SR10_CYCLES) if rng.random() < SR10_P_TICK]
    coils += [value] * QUIET  # quiet tail
    run = simulate(coils, ticks, reset_coils=reset_coils)
    case = f"TC-SR-10 (seed {seed})"
    an = check(run.trace, case)
    for pulse in an.latches:
        candidates = {run.coils_at(j) for j in range(pulse - M, pulse)}
        assert an.latched[pulse] in candidates, (
            f"{case}: latched {an.latched[pulse]:#06x} in r + {pulse} was not coils "
            f"in the {M} cycles before")
    for t in ticks:
        assert latches_in(an, t + 1, t + 2 * M - 1), (
            f"{case}: no latch pulse within {2 * M - 1} cycles after the tick in r + {t}")
    since = 0  # first cycle of the current run of constant coils
    for n in range(len(coils)):
        if coils[n] != coils[since]:
            since = n
        if n - since + 1 >= 2 * M:
            assert an.latched[n] == coils[n], (
                f"{case}: coils = {coils[n]:#06x} constant since r + {since}, "
                f"latched {an.latched[n]:#06x} in r + {n}")


# --- TC-SR-11 ----------------------------------------------------------------------

#: Cycles of reset in TC-SR-11 (a) and (b).
SR11_RESET_CYCLES = 3
#: Rising edges of ``sr_clk`` of the cut transfer before the reset in TC-SR-11 (b).
SR11_EDGES_BEFORE_RESET = 8
SR11_RESETS = 20
SR11_RESET_MAX = 5


def check_release(run, an, start, release, case):
    """Expected results of TC-SR-11 for a reset in cycles start … release − 1."""
    for i in range(start, release):
        assert run.trace[i].rst, f"{case}: test error, no reset in r + {i}"
        assert run.trace[i].sr_clk == 0 and run.trace[i].sr_latch == 0, (
            f"{case}: sr_clk or sr_latch = 1 during reset in r + {i}")
    pulses = latches_in(an, release, len(run.trace) - 1)
    assert pulses and pulses[0] <= release + M - 1, (
        f"{case}: first latch pulse after the release in r + {release}: "
        f"{pulses[:1]}, latest r + {release + M - 1}")
    first = pulses[0]
    assert not any(c.rst for c in run.trace[release:first]), f"{case}: test error, reset too early"
    for i in range(start, first):
        assert run.trace[i].direct == 0, (
            f"{case}: direct = {run.trace[i].direct:#06b} in r + {i}, between the first "
            f"reset cycle r + {start} and the first latch pulse r + {first}")
    assert an.latched[first] == run.trace[release].coils, (
        f"{case}: latched {an.latched[first]:#06x} in r + {first}, coils of the release "
        f"cycle {run.trace[release].coils:#06x}")


def test_tc_sr_11_a_reset_between_transfers():
    """TC-SR-11 (a): coil 0 latched, reset for 3 cycles between transfers,
    released with ``coils`` = 0."""
    case = "TC-SR-11 (a)"
    start = 2 * GAP
    release = start + SR11_RESET_CYCLES
    coils = steps(release + GAP, 0, {GAP: 0x0001, start: 0x0000})
    run = simulate(coils, reset_at=lambda i, _trace: start <= i < release)
    an = check(run.trace, case)
    assert an.latched[start - 1] == 0x0001, f"{case}: precondition, coil 0 not latched"
    assert_quiet_before(run, an, start, case)
    check_release(run, an, start, release, case)


@pytest.mark.parametrize("cause", ["tick", "change"])
def test_tc_sr_11_b_reset_during_transfer(cause):
    """TC-SR-11 (b): coil 0 latched, a transfer (started by a tick with
    ``coils`` unchanged, or by a change to 0x0002) cut by a reset of 3 cycles
    after 8 rising edges of ``sr_clk``; ``coils`` unchanged after the
    release."""
    case = f"TC-SR-11 (b, {cause})"
    c = 2 * GAP
    word = 0x0001 if cause == "tick" else 0x0002
    coils = steps(c + 2 * GAP, 0, {GAP: 0x0001, c: word})
    ticks = [c] if cause == "tick" else []
    state = {"edges": 0, "start": None}

    def reset_at(i, trace):
        j = i - 1  # the cycle just recorded
        if state["start"] is None and j >= c and trace[j].sr_clk and not trace[j - 1].sr_clk:
            state["edges"] += 1
            if state["edges"] == SR11_EDGES_BEFORE_RESET:
                state["start"] = i
        start = state["start"]
        return start is not None and start <= i < start + SR11_RESET_CYCLES

    run = simulate(coils, ticks, reset_at=reset_at)
    start = state["start"]
    assert start is not None, f"{case}: precondition, the transfer did not reach 8 edges"
    an = check(run.trace, case)
    assert an.latched[c - 1] == 0x0001, f"{case}: precondition, coil 0 not latched"
    assert_quiet_before(run, an, c, case)
    assert not latches_in(an, c, start - 1), f"{case}: precondition, transfer ended before the reset"
    check_release(run, an, start, start + SR11_RESET_CYCLES, case)


@pytest.mark.parametrize("seed", range(5))
def test_tc_sr_11_c_random_resets(seed):
    """TC-SR-11 (c): TC-SR-10 style random run of 5 000 cycles with reset at
    20 random cycles for 1–5 cycles each. Each reset starts at least 2 · M
    cycles after the release before it (test design: otherwise the next reset
    could cut the first transfer after a release)."""
    case = f"TC-SR-11 (c, seed {seed})"
    rng = random.Random(1000 + seed)
    coils, value = [], rng.getrandbits(WORD_BITS)
    reset_coils = value
    for _ in range(SR10_CYCLES):
        if rng.random() < SR10_P_CHANGE:
            value = rng.getrandbits(WORD_BITS)
        coils.append(value)
    ticks = [i for i in range(SR10_CYCLES) if rng.random() < SR10_P_TICK]
    coils += [value] * QUIET
    stride = SR11_RESET_MAX + QUIET
    slots = sorted(rng.sample(range(SR10_CYCLES - QUIET - SR11_RESETS * stride), SR11_RESETS))
    windows = []
    for k, slot in enumerate(slots):
        start = QUIET + slot + k * stride
        windows.append((start, start + rng.randint(1, SR11_RESET_MAX)))
    in_reset = set()
    for start, release in windows:
        in_reset.update(range(start, release))
    run = simulate(coils, ticks, reset_coils=reset_coils,
                   reset_at=lambda i, _trace: i in in_reset)
    an = check(run.trace, case)
    assert an.releases == [release for _start, release in windows], f"{case}: test error"
    for start, release in windows:
        check_release(run, an, start, release, f"{case}, reset in r + {start}")
