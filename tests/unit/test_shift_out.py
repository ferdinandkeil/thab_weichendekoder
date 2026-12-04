# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``ShiftOut`` (issue #52).

Test cases: TC-SR-01 to TC-SR-10 (docs/test_cases.md, section SR).

``ShiftOut`` is treated as a black box: the tests drive only its signature
ports ``coils`` and ``tick_1ms`` and the reset of ``sync``, and observe only
``sr_data``, ``sr_clk``, ``sr_latch`` and ``direct``. Expected values come from
the catalogue, ``interfaces.SHIFT_OUT`` and ``timing.py`` (M =
``SR_TRANSFER_CYCLES_MAX``, P = ``SR_CLK_PHASE_CYCLES``), never from a
simulation run.

Counting convention (catalogue, as in area TICK): the value of a signal "in
cycle n" is the value read before the n-th ``tick()`` after the release of
reset. In this file the cycles after the release are numbered from 0: index 0
is cycle r of the catalogue (the first cycle without reset), index i is cycle
r + i.

The conventions of area SR (model of the two 74HCT595, waveform rules,
``direct`` rule) are implemented once, in ``analyse``; every test checks its
trace with ``check``. Separate tests check ``analyse`` itself with hand-made
waveforms: one that keeps every rule, and one for each rule it must reject.

Interpretations agreed with Prof. Keil on 2026-12-04 (issue #52):

- "Outside a transfer ``sr_clk`` = 0 and ``sr_latch`` = 0": no rising edge of
  ``sr_clk`` after the last latch pulse and both signals 0 in the last cycle
  of a trace; every trace ends with a quiet tail of at least 2 · M cycles
  without a cause. A latch pulse outside a transfer shows as a latch pulse
  without its 16 rising edges of ``sr_clk``.
- A cause "with no transfer running" is placed only after at least 2 · M
  cycles without any cause, rising edge of ``sr_clk`` or latch pulse; each
  test checks this precondition on its trace.
- "Exactly one / two latch pulses" are counted from the cause to the end of a
  quiet tail of several M cycles.
- TC-SR-10: a latch pulse "follows" a tick if it lies strictly after it; "the
  M cycles before its latch pulse" are cycles ℓ − M … ℓ − 1.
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


#: The state before cycle r: all outputs 0 while reset is active (TC-SR-01 a).
_BEFORE = Cycle(coils=0, tick=0, sr_data=0, sr_clk=0, sr_latch=0, direct=0)

RULE_IDLE = "idle"  # outside a transfer sr_clk = 0 and sr_latch = 0
RULE_PHASE = "phase"  # every phase of sr_clk lasts at least P cycles
RULE_DATA = "data"  # sr_data stable at a rising edge and while sr_clk = 1
RULE_LATCH_WIDTH = "latch-width"  # sr_latch = 1 for exactly one cycle
RULE_LATCH_CLK = "latch-clk"  # sr_clk = 0 while sr_latch = 1
RULE_COUNT = "count"  # exactly 16 rising edges of sr_clk per latch pulse
RULE_DIRECT = "direct"  # direct = bits 3-0 of the latched word in every cycle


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


def analyse(trace, phase_cycles=P):
    """Run the 74HCT595 model and the waveform and ``direct`` rules on ``trace``.

    ``trace[i]`` is cycle r + i; the cycle before index 0 is reset, with all
    outputs 0 and the latched word 0 (conventions of area SR).
    """
    latched_per_cycle, latches, clk_edges, violations = [], [], [], []

    def broken(rule, i, text):
        violations.append((rule, i, f"{rule} rule broken in cycle r + {i}: {text}"))

    stages = 0  # bit k = shift stage k (k = 0: QA of the first 595)
    latched = 0  # bit k = output k = coil k
    edges_since_latch = 0
    prev = _BEFORE
    for i, cyc in enumerate(trace):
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

    # Phases of sr_clk. The low phase at the start continues the reset and the
    # phase at the end is cut off by the end of the trace; both are exempt.
    start = 0
    for i in range(1, len(trace)):
        if trace[i].sr_clk != trace[start].sr_clk:
            if not (start == 0 and not trace[0].sr_clk) and i - start < phase_cycles:
                broken(RULE_PHASE, start,
                       f"phase sr_clk = {trace[start].sr_clk} lasts {i - start} cycles, "
                       f"at least {phase_cycles} required")
            start = i

    if edges_since_latch:
        broken(RULE_IDLE, len(trace) - 1,
               f"{edges_since_latch} rising edges of sr_clk after the last latch pulse")
    if trace and (trace[-1].sr_clk or trace[-1].sr_latch):
        broken(RULE_IDLE, len(trace) - 1, "sr_clk or sr_latch = 1 at the end of the trace")

    return Analysis(latched_per_cycle, latches, clk_edges, violations)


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
