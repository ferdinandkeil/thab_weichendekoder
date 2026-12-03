# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``InputSync`` (issue #27).

Test cases: TC-SYNC-01 to TC-SYNC-14 (docs/test_cases.md, section SYNC).

Expected values come from the catalogue, which takes them from ARCHITECTURE.md
5.2, ``interfaces.INPUT_SYNC``, D-008, D-017 and the assumptions A1-A4 of the
implementation (to become D-030). They are never taken from the
implementation. Where the catalogue states a rule instead of a list of values
(the run rule, the rule k >= 2 + N(k) of TC-SYNC-10 and the pairing rule of
TC-SYNC-12), a helper below spells the rule out. Separate tests check the
helpers against values worked out by hand: the named cases of TC-SYNC-06 and
TC-SYNC-10 come from the catalogue, the other examples are worked out in those
tests.

How the tests drive the module (conventions of section SYNC):

- The ``sync`` domain has an asynchronous reset, released right after an edge
  (D-008).
- Before each edge the test sets ``raw`` and ``glitch_cycles`` for that edge
  and reads ``track`` just before the edge. The value read before edge k + 1 is
  "``track`` after edge k".
- Signals given in time are sampled at the times of the edges, which never
  coincide with a level change of the signal.

Only the ports of ``InputSync`` are used, no internal signal.
"""

import random

import pytest
from amaranth import ClockDomain, Module
from amaranth.hdl import Fragment
from amaranth.sim import Simulator

from siggen import ACTIVE_LOW, Waveform, dcc, mm
from weichendekoder import input_sync, timing
from weichendekoder.input_sync import InputSync

#: One clock cycle in ns (section SYNC: 0.5 µs, TC-TIME-01).
CYCLE_NS = 500
#: Every value of the 4-bit field ``glitch_cycles`` (D-017).
ALL_N = range(16)


# --- Test bench --------------------------------------------------------------


class Bench:
    """``InputSync`` in a ``sync`` domain with asynchronous reset (D-008)."""

    def __init__(self):
        self.dut = InputSync()
        top = Module()
        top.domains.sync = self.domain = ClockDomain("sync", async_reset=True)
        top.submodules.dut = self.dut
        self.sim = Simulator(top)
        self.sim.add_clock(CYCLE_NS * 1e-9, domain="sync")

    async def reset(self, ctx, raws, n):
        """Assert the reset between two edges, hold it for ``len(raws)`` edges
        and release it right after the last of them.

        ``raws[i]`` is ``raw`` before held edge i + 1. Returns ``track`` just
        before the reset, ``track`` right after the reset was asserted (before
        any edge), and the list of values of ``track`` before and after every
        held edge.
        """
        dut = self.dut
        just_before = ctx.get(dut.track)
        ctx.set(dut.glitch_cycles, n)
        ctx.set(dut.raw, raws[0])
        ctx.set(self.domain.rst, 1)
        at_once = ctx.get(dut.track)
        seen = []
        for raw in raws:
            ctx.set(dut.raw, raw)
            seen.append(ctx.get(dut.track))
            await ctx.tick()
            seen.append(ctx.get(dut.track))
        ctx.set(self.domain.rst, 0)
        return just_before, at_once, seen

    async def play(self, ctx, steps):
        """Set ``steps[i] = (raw, n)`` for edge i + 1; return ``track`` after
        edges 0 .. len(steps) - 1.

        The value for edge k is read just before edge k + 1, after the inputs
        for that edge are set. Exactly ``len(steps)`` edges pass; the inputs of
        the last step stay set.
        """
        dut = self.dut
        applied = steps[0]
        ctx.set(dut.raw, applied[0])
        ctx.set(dut.glitch_cycles, applied[1])
        after = []
        async for _clk, _rst, track in ctx.tick().sample(dut.track):
            after.append(track)
            if len(after) == len(steps):
                break
            step = steps[len(after)]
            if step != applied:
                ctx.set(dut.raw, step[0])
                ctx.set(dut.glitch_cycles, step[1])
                applied = step
        return after


def simulate(script):
    """Run ``script(bench, ctx)`` as the only testbench; return its result."""
    bench = Bench()
    result = []

    async def testbench(ctx):
        result.append(await script(bench, ctx))

    bench.sim.add_testbench(testbench)
    bench.sim.run()
    return result[0]


def raw_for(levels, n):
    """Steps that give the input levels ``levels`` (``raw`` is inverted) at a constant N."""
    return [(1 - level, n) for level in levels]


# --- Rules of the catalogue ----------------------------------------------------


def run_rule(levels, n, before):
    """``track`` after edges 0 .. len(levels) - 1 by the run rule (constant N).

    ``levels[i]`` is the input level at edge i + 1; ``before`` is the input
    level before edge 1, which ``track`` already shows. A run of at least N
    edges passes: ``track`` takes its level after the (2 + N)-th edge counted
    from the run's first edge. A shorter run does not pass.
    """
    switch = {}
    i = 0
    while i < len(levels):
        start = i
        while i < len(levels) and levels[i] == levels[start]:
            i += 1
        if start == 0 and levels[0] == before:
            continue  # the level from before edge 1 goes on; not a new run
        if i - start >= n:
            first_edge = start + 1
            switch[first_edge + 1 + n] = levels[start]
    expected, track = [], before
    for k in range(len(levels)):
        track = switch.get(k, track)
        expected.append(track)
    return expected


def delayed(levels, delay, before):
    """``track`` after edges 0 .. len(levels) - 1 if every change of the input
    level arrives with a delay of exactly ``delay`` cycles."""
    return [levels[k - delay] if k >= delay else before for k in range(len(levels))]


def first_passing_edge(n1, n2, j):
    """TC-SYNC-10: the first edge k (counted from the change of ``raw``) with
    k >= 2 + N(k), where N(k) = n1 for k <= j and n2 for k > j."""
    k = 1
    while k < 2 + (n1 if k <= j else n2):
        k += 1
    return k


def input_changes(levels, before):
    """(edge, new level) for every change of the input level; edge 1 is the first edge."""
    out, previous = [], before
    for i, level in enumerate(levels):
        if level != previous:
            out.append((i + 1, level))
            previous = level
    return out


def track_changes(after):
    """(k, new level) for every change of ``track``: it changes after edge k."""
    return [(k, after[k]) for k in range(1, len(after)) if after[k] != after[k - 1]]


def unpaired_track_changes(levels, after, before):
    """TC-SYNC-12: changes of ``track`` that cannot be paired with a change of
    the input level.

    A change of ``track`` to level v after edge k is paired with the earliest
    unpaired change of the input level to v that came before edge k - 1 (first
    seen at an edge m <= k - 1). Pairs keep their order and every change of the
    input level is used at most once. Taking the earliest possible partner
    never spoils a later pairing, so an empty result means a valid pairing
    exists.
    """
    changes = input_changes(levels, before)
    unpaired, next_free = [], 0
    for k, level in track_changes(after):
        i = next_free
        while i < len(changes) and changes[i][1] != level:
            i += 1
        if i < len(changes) and changes[i][0] <= k - 1:
            next_free = i + 1
        else:
            unpaired.append((k, level))
    return unpaired


def sample_at_edges(waveform, phase_ns):
    """Levels of ``waveform`` at the edges phase_ns + i * CYCLE_NS inside it.

    Section SYNC, "signals given in time": the module sees ``raw`` only at the
    edges, and no edge may coincide with a level change of the signal.
    """
    edges, end = waveform.edges()
    change_times = {t for t, _ in edges[1:]}
    levels, segment, t = [], 0, phase_ns
    while t < end:
        assert t not in change_times, f"clock edge at {t} ns coincides with a level change"
        while segment + 1 < len(edges) and edges[segment + 1][0] <= t:
            segment += 1
        levels.append(edges[segment][1])
        t += CYCLE_NS
    return levels


def test_tc_sync_helpers_reproduce_catalogue_examples():
    """TC-SYNC-05, -06, -07, -10: the rule helpers give values worked out by
    hand. For TC-SYNC-06 and the named cases of TC-SYNC-10 the catalogue states
    them; for TC-SYNC-05 and -07 they are worked out below from its rules."""
    # TC-SYNC-05 (a), N = 4: pulse of 4 cycles after 3 settled edges -> on
    # track after edges 3 + 2 + 4 = 9 to 12 (4 cycles).
    levels = [0] * 3 + [1] * 4 + [0] * 20
    expected = run_rule(levels, 4, before=0)
    assert [k for k, t in enumerate(expected) if t] == [9, 10, 11, 12]
    # TC-SYNC-05 (b), N = 4: pulse of 3 cycles does not pass.
    assert run_rule([0] * 3 + [1] * 3 + [0] * 20, 4, before=0) == [0] * 26
    # TC-SYNC-06 (a): 1-cycle pulse after edge 2 (N = 0) or edge 3 (N = 1).
    assert run_rule([1] + [0] * 6, 0, before=0) == [0, 0, 1, 0, 0, 0, 0]
    assert run_rule([1] + [0] * 6, 1, before=0) == [0, 0, 0, 1, 0, 0, 0]
    # TC-SYNC-07 (a), N = 4: 3 new, 1 old, then new -> change after edge
    # 2 + N = 6 counted from the last change, which is edge 5; i.e. edge 10.
    expected = run_rule([1] * 3 + [0] + [1] * 20, 4, before=0)
    assert track_changes(expected) == [(10, 1)]
    # TC-SYNC-10, named cases.
    assert first_passing_edge(15, 4, 10) == 11
    assert first_passing_edge(15, 4, 3) == 6
    assert first_passing_edge(4, 15, 3) == 17
    assert first_passing_edge(0, 4, 1) == 6
    assert first_passing_edge(0, 4, 2) == 2
    assert first_passing_edge(4, 0, 3) == 4
    # Without a change of N the rule is the delay 2 + N.
    for n in ALL_N:
        assert first_passing_edge(n, n, 0) == 2 + n


def test_tc_sync_09_13_14_cycle_is_half_a_microsecond():
    """TC-SYNC-09, -13, -14 precondition: one clock cycle is 0.5 µs (TC-TIME-01)."""
    assert timing.F_CLK_HZ * CYCLE_NS == 1_000_000_000


# --- Reset (TC-SYNC-01 to TC-SYNC-03) ------------------------------------------


def counting(n):
    """TC-SYNC-01 to -03: edges with the new level before the reset, one edge
    before the change would reach ``track`` (for N >= 2 the filter has then
    counted N - 1 of N cycles)."""
    return n + 1


@pytest.mark.parametrize("n", [0, 1, 4, 15])
def test_tc_sync_01_safe_state_during_reset(n):
    """TC-SYNC-01: ``track`` = 0 at once when the reset is asserted, and while it
    is held; the reset comes while a change of ``raw`` is being counted."""

    async def script(bench, ctx):
        await bench.reset(ctx, [1, 1], n)
        await bench.play(ctx, raw_for([1] * (2 + n + 3) + [0] * counting(n), n))
        return await bench.reset(ctx, [0] * 10 + [1] * 10, n)

    just_before, at_once, seen = simulate(script)
    assert just_before == 1, f"precondition: the change has not reached track yet (N={n})"
    assert at_once == 0, f"TC-SYNC-01: track not 0 right after asserting the reset (N={n})"
    assert seen == [0] * 40, f"TC-SYNC-01: track not 0 while the reset is held (N={n}): {seen}"


@pytest.mark.parametrize("n", ALL_N)
def test_tc_sync_02_no_spurious_edge_on_release(n):
    """TC-SYNC-02: release with ``raw`` = 1 gives no pulse on ``track``, also for N = 0."""

    async def script(bench, ctx):
        await bench.reset(ctx, [1, 1], n)
        await bench.play(ctx, raw_for([1] * (2 + n + 3) + [0] * counting(n), n))
        just_before, _, seen = await bench.reset(ctx, [1] * 5, n)
        after = await bench.play(ctx, raw_for([0] * (2 + n + 20), n))
        return just_before, seen, after

    just_before, seen, after = simulate(script)
    assert just_before == 1, f"precondition: the change has not reached track yet (N={n})"
    assert seen == [0] * 10, f"TC-SYNC-02: track not 0 during the reset (N={n})"
    assert after == [0] * (2 + n + 20), f"TC-SYNC-02: pulse after the release (N={n}): {after}"


@pytest.mark.parametrize("n", ALL_N)
@pytest.mark.parametrize("variant", ["a", "b"])
def test_tc_sync_03_track_after_release_with_optocoupler_conducting(variant, n):
    """TC-SYNC-03: released with ``raw`` = 0, ``track`` = 1 from edge 2 + N on.
    (a) ``track`` = 1 before the reset; (b) a change to 1 being counted."""

    async def script(bench, ctx):
        if variant == "a":
            await bench.reset(ctx, [0, 0], n)
            await bench.play(ctx, raw_for([1] * (2 + n + 3), n))
        else:
            await bench.reset(ctx, [1, 1], n)
            await bench.play(ctx, raw_for([0] * 3 + [1] * counting(n), n))
        just_before, _, seen = await bench.reset(ctx, [0] * 5, n)
        after = await bench.play(ctx, raw_for([1] * (2 + n + 10), n))
        return just_before, seen, after

    just_before, seen, after = simulate(script)
    assert just_before == (1 if variant == "a" else 0), f"precondition ({variant}), N={n}"
    assert seen == [0] * 10, f"TC-SYNC-03 ({variant}): track not 0 during the reset (N={n})"
    expected = [0] * (2 + n) + [1] * 10  # 0 up to and including edge 1 + N
    assert after == expected, f"TC-SYNC-03 ({variant}): N={n}, got {after}"


# --- Delay and filter at constant N (TC-SYNC-04 to TC-SYNC-08) ---------------


@pytest.mark.parametrize("n", ALL_N)
def test_tc_sync_04_delay_is_two_plus_n(n):
    """TC-SYNC-04: both changes of ``raw`` reach ``track`` after exactly 2 + N cycles."""
    hold = 2 + n + 10
    levels = [0] * 3 + [1] * hold + [0] * hold

    async def script(bench, ctx):
        await bench.reset(ctx, [1, 1], n)
        return await bench.play(ctx, raw_for(levels, n))

    after = simulate(script)
    assert after == delayed(levels, 2 + n, before=0), f"TC-SYNC-04: N={n}, got {after}"
    # The first change of raw is at edge 4. Two flip-flops: no change of
    # track before edge 2 counted from there (after[3 + 1] is after edge 1).
    assert after[3 + 1] == 0, f"TC-SYNC-04: track changed before edge 2 (N={n})"
    assert track_changes(after) == [(3 + 2 + n, 1), (3 + hold + 2 + n, 0)]


def pulse_cases(n, lengths, lead=3):
    """Single pulses on a settled background, both polarities (TC-SYNC-05, -06).

    Returns (background, length, levels, first pulse edge) per case.
    """
    cases = []
    for background in (0, 1):
        for length in lengths:
            tail = 2 * n + 10
            levels = [background] * lead + [1 - background] * length + [background] * tail
            cases.append((background, length, levels, lead + 1))
    return cases


def run_settled(levels, n, background):
    """Reset, settle ``track`` at ``background``, then play ``levels``; return
    ``track`` after edges 0 .. len(levels) - 1 of ``levels``."""

    async def script(bench, ctx):
        await bench.reset(ctx, [1, 1], n)
        settle = await bench.play(ctx, raw_for([background] * (2 + n + 3), n))
        assert settle[-1] == background, "precondition: track settled"
        return await bench.play(ctx, raw_for(levels, n))

    return simulate(script)


@pytest.mark.parametrize("n", range(2, 16))
def test_tc_sync_05_filter_limit(n):
    """TC-SYNC-05: a pulse of N cycles passes with N cycles, one of N - 1 cycles does not."""
    for background, length, levels, first in pulse_cases(n, [n, n - 1]):
        after = run_settled(levels, n, background)
        where = f"N={n}, background={background}, pulse of {length} cycles"
        if length == n:
            # (a) Pulse on track after edges 2 + N .. 1 + 2N counted from its start.
            start = first - 1 + 2 + n
            expected = [background] * start + [1 - background] * n
            expected += [background] * (len(levels) - len(expected))
            assert after == expected, f"TC-SYNC-05 (a): {where}, got {after}"
        else:
            # (b) No change.
            assert after == [background] * len(levels), f"TC-SYNC-05 (b): {where}, got {after}"


@pytest.mark.parametrize("n", [0, 1])
def test_tc_sync_06a_one_cycle_pulse_passes(n):
    """TC-SYNC-06 (a): with N = 0 and 1 a 1-cycle pulse passes, after edge 2 or 3."""
    for background, _length, levels, first in pulse_cases(n, [1]):
        after = run_settled(levels, n, background)
        start = first - 1 + 2 + n
        expected = [background] * start + [1 - background]
        expected += [background] * (len(levels) - len(expected))
        assert after == expected, f"TC-SYNC-06 (a): N={n}, background={background}, got {after}"


@pytest.mark.parametrize("n", [0, 1, 2])
def test_tc_sync_06b_alternating_raw(n):
    """TC-SYNC-06 (b): ``raw`` changing at every edge; N = 0, 1 follow, N = 2 stays."""
    for background in (0, 1):
        levels = [background] * 3 + [1 - background, background] * 10 + [background] * 10
        after = run_settled(levels, n, background)
        where = f"N={n}, background={background}"
        if n < 2:
            assert after == delayed(levels, 2 + n, background), f"TC-SYNC-06 (b): {where}, got {after}"
            assert len(track_changes(after)) == 20, f"TC-SYNC-06 (b): {where}"
        else:
            assert after == [background] * len(levels), f"TC-SYNC-06 (b): {where}, got {after}"


def bounce(n, old, new):
    """TC-SYNC-07 (b): runs of the new level of 1 .. N - 1 cycles, separated
    alternately by 1 and 2 cycles of the old level."""
    levels = []
    for length in range(1, n):
        levels += [new] * length + [old] * (1 if length % 2 else 2)
    return levels


@pytest.mark.parametrize("n", range(2, 16))
def test_tc_sync_07a_interrupted_change_starts_again(n):
    """TC-SYNC-07 (a): N - 1 cycles new, 1 cycle old, then new: one change,
    2 + N cycles after the last change of ``raw``."""
    for old in (0, 1):
        new = 1 - old
        levels = [old] * 3 + [new] * (n - 1) + [old] + [new] * (2 + n + 10)
        after = run_settled(levels, n, old)
        last_change = 3 + (n - 1) + 1 + 1  # edge at which raw changes for the last time
        assert track_changes(after) == [(last_change + 1 + n, new)], (
            f"TC-SYNC-07 (a): N={n}, {old}->{new}, got {track_changes(after)}"
        )


@pytest.mark.parametrize("n", [4, 15])
def test_tc_sync_07b_bounce_before_real_edge(n):
    """TC-SYNC-07 (b): bouncing before a real edge gives one change, 2 + N cycles
    after the last change of ``raw``."""
    for old in (0, 1):
        new = 1 - old
        levels = [old] * 3 + bounce(n, old, new) + [new] * (2 + n + 10)
        after = run_settled(levels, n, old)
        last_change = input_changes(levels, old)[-1][0]
        assert track_changes(after) == [(last_change + 1 + n, new)], (
            f"TC-SYNC-07 (b): N={n}, {old}->{new}, got {track_changes(after)}"
        )


@pytest.mark.parametrize("n", ALL_N)
def test_tc_sync_08_run_rule_on_random_input(n):
    """TC-SYNC-08: random runs of 1 to 2N + 2 cycles; ``track`` follows the run rule."""
    rng = random.Random(800 + n)
    levels, level = [], 1
    while len(levels) < 1500:
        levels += [level] * rng.randint(1, 2 * n + 2)
        level = 1 - level
    levels = levels[:1500]

    async def script(bench, ctx):
        await bench.reset(ctx, [1, 1], n)
        return await bench.play(ctx, raw_for(levels, n))

    after = simulate(script)
    expected = run_rule(levels, n, before=0)
    wrong = [k for k in range(len(levels)) if after[k] != expected[k]]
    assert not wrong, (
        f"TC-SYNC-08: N={n}, {len(wrong)} edges differ, first after edge {wrong[0]}: "
        f"input {levels[max(0, wrong[0] - 20):wrong[0] + 1]}, "
        f"track {after[max(0, wrong[0] - 20):wrong[0] + 1]}, "
        f"expected {expected[max(0, wrong[0] - 20):wrong[0] + 1]}"
    )


# --- Filter limit in µs (TC-SYNC-09) -------------------------------------------

#: Pulse starts after an edge, in ns (TC-SYNC-09).
POSITIONS_NS = [10 + 50 * i for i in range(10)]
#: Pulse durations in ns per N (TC-SYNC-09).
DURATIONS_NS = {
    4: range(100, 3001, 100),
    15: range(6000, 8501, 100),
}


def edges_during(start_ns, duration_ns):
    """Number of edges at multiples of CYCLE_NS strictly inside the pulse."""
    first = start_ns // CYCLE_NS + 1
    last = (start_ns + duration_ns - 1) // CYCLE_NS
    return max(0, last - first + 1)


@pytest.mark.parametrize("n", [4, 15])
def test_tc_sync_09_filter_limit_in_microseconds(n):
    """TC-SYNC-09: pulses given in µs at 10 positions relative to the clock."""
    outcome = {}  # (duration, position, background) -> pulse seen on track
    for background in (0, 1):
        pulse = 1 - background
        steps, cases = [], []
        for duration in DURATIONS_NS[n]:
            for position in POSITIONS_NS:
                # The edge before the pulse is at time 0 of this case; the
                # pulse lasts from `position` for `duration` ns. Sample the
                # edges 1, 2, ... at multiples of CYCLE_NS.
                count = (position + duration) // CYCLE_NS + 2 + n + 4
                levels = [
                    pulse if position < j * CYCLE_NS < position + duration else background
                    for j in range(1, count + 1)
                ]
                m = edges_during(position, duration)
                assert m == levels.count(pulse)
                cases.append((duration, position, m, len(steps), count))
                steps += raw_for(levels, n)

        async def script(bench, ctx, steps=steps, background=background):
            await bench.reset(ctx, [1, 1], n)
            settle = await bench.play(ctx, raw_for([background] * (2 + n + 3), n))
            assert settle[-1] == background, "precondition: track settled"
            return await bench.play(ctx, steps)

        after = simulate(script)
        for duration, position, m, offset, count in cases:
            got = after[offset:offset + count]
            # Edge 1 of the case is the first edge after the start of the pulse.
            # after[offset + d] is track after that case's edge d.
            if m >= n:
                expected = [background] * (2 + n) + [pulse] * m
                expected += [background] * (count - len(expected))
            else:
                expected = [background] * count
            assert got == expected, (
                f"TC-SYNC-09: N={n}, background={background}, pulse of {duration} ns "
                f"starting {position} ns after an edge ({m} edges): got {got}"
            )
            outcome[duration, position, background] = pulse in got

    # The conclusions of the catalogue, in µs.
    limit = n * CYCLE_NS  # 2.0 µs for N = 4, 7.5 µs for N = 15
    for duration in DURATIONS_NS[n]:
        seen = [outcome[duration, p, b] for p in POSITIONS_NS for b in (0, 1)]
        if duration >= limit:
            assert all(seen), f"TC-SYNC-09: {duration} ns must pass at every position (N={n})"
        elif duration <= limit - CYCLE_NS:
            assert not any(seen), f"TC-SYNC-09: {duration} ns must pass at no position (N={n})"
        else:
            assert any(seen) and not all(seen), (
                f"TC-SYNC-09: {duration} ns must pass at some positions only (N={n})"
            )


# --- Changes of glitch_cycles (TC-SYNC-10 to TC-SYNC-12) ----------------------

#: N1 and N2 of TC-SYNC-10.
TC_SYNC_10_N = [0, 1, 2, 3, 4, 5, 14, 15]
#: Edges observed after each change of raw in TC-SYNC-10 (the latest change is after edge 17).
TC_SYNC_10_WINDOW = 25
#: Edges with constant raw before each change in TC-SYNC-10, at N1.
TC_SYNC_10_SETTLE = 3


@pytest.mark.parametrize("start_level", [0, 1])
def test_tc_sync_10_glitch_cycles_changed_while_counting(start_level):
    """TC-SYNC-10: ``glitch_cycles`` changes once while a change of ``raw`` is
    counted; ``track`` changes once, after the first edge k with k >= 2 + N(k).

    The changes of ``raw`` alternate in direction; with both start levels every
    combination is run in both directions.
    """
    combos = [(n1, n2, j) for n1 in TC_SYNC_10_N for n2 in TC_SYNC_10_N for j in range(19)]
    steps, cases, level = [], [], start_level
    for n1, n2, j in combos:
        new = 1 - level
        steps += [(1 - level, n1)] * TC_SYNC_10_SETTLE
        first = len(steps)  # steps[first] is the input at edge 1 of this case
        steps += [(1 - new, n1 if d <= j else n2) for d in range(1, TC_SYNC_10_WINDOW + 1)]
        cases.append((n1, n2, j, level, new, first))
        level = new

    async def script(bench, ctx):
        await bench.reset(ctx, [1 - start_level] * 2, 15)
        settle = await bench.play(ctx, raw_for([start_level] * 20, 15))
        assert settle[-1] == start_level, "precondition: track settled"
        return await bench.play(ctx, steps)

    after = simulate(script)
    wrong = []
    for n1, n2, j, old, new, first in cases:
        k = first_passing_edge(n1, n2, j)
        # after[first + d] is track after edge d of this case; the settle edges
        # before it belong to the case as well (constant raw, N changed to N1).
        got = after[first - TC_SYNC_10_SETTLE:first + TC_SYNC_10_WINDOW]
        expected = [old] * (TC_SYNC_10_SETTLE + k) + [new] * (TC_SYNC_10_WINDOW - k)
        if got != expected:
            changes = track_changes([old] + got)
            wrong.append(
                f"{old}->{new}, N {n1}->{n2} after edge {j}: expected the change after "
                f"edge {k}, track changes after {[c - 1 - TC_SYNC_10_SETTLE for c, _ in changes]}"
            )
    assert not wrong, (
        f"TC-SYNC-10: {len(wrong)} of {len(cases)} cases differ, e.g.\n  " + "\n  ".join(wrong[:8])
    )


@pytest.mark.parametrize("raw", [0, 1])
def test_tc_sync_11_glitch_cycles_alone_never_moves_track(raw):
    """TC-SYNC-11: with constant ``raw``, no change of ``glitch_cycles`` changes ``track``."""
    level = 1 - raw
    steps = []
    for n1 in ALL_N:  # (a) every change N1 -> N2, each value for 10 edges
        for n2 in ALL_N:
            steps += [(raw, n1)] * 10 + [(raw, n2)] * 10
    for other in (4, 15):  # (b) alternating after every edge
        steps += [(raw, 0 if i % 2 == 0 else other) for i in range(40)]
    rng = random.Random(11)  # (c) a random value after every edge
    steps += [(raw, rng.randrange(16)) for _ in range(500)]

    async def script(bench, ctx):
        await bench.reset(ctx, [raw, raw], 15)
        settle = await bench.play(ctx, [(raw, 15)] * 20)
        assert settle[-1] == level, "precondition: track settled"
        return await bench.play(ctx, steps)

    after = simulate(script)
    wrong = [k for k, t in enumerate(after) if t != level]
    assert not wrong, (
        f"TC-SYNC-11: raw={raw}: track changed after edge {wrong[0]} "
        f"(glitch_cycles around it: {[n for _, n in steps[max(0, wrong[0] - 5):wrong[0] + 1]]})"
    )


@pytest.mark.parametrize("seed", range(5))
def test_tc_sync_12_no_extra_edge_while_glitch_cycles_changes(seed):
    """TC-SYNC-12: random ``raw`` and random changes of ``glitch_cycles``; every
    change of ``track`` pairs with an earlier change of the input level."""
    rng = random.Random(1200 + seed)
    levels, ns, level, n = [], [], 1, rng.randrange(16)
    until_n_change = rng.randint(1, 8)
    while len(levels) < 3000:
        for _ in range(rng.randint(1, 20)):
            levels.append(level)
            ns.append(n)
            until_n_change -= 1
            if until_n_change == 0:
                n, until_n_change = rng.randrange(16), rng.randint(1, 8)
        level = 1 - level
    levels, ns = levels[:3000], ns[:3000]
    levels += [levels[-1]] * 20  # then raw and glitch_cycles held for 20 edges
    ns += [ns[-1]] * 20
    steps = [(1 - x, n) for x, n in zip(levels, ns)]

    async def script(bench, ctx):
        await bench.reset(ctx, [1, 1], 4)
        return await bench.play(ctx, steps)

    after = simulate(script)
    assert after[0] == 0, "precondition: track = 0 after the reset"
    unpaired = unpaired_track_changes(levels, after, before=0)
    assert not unpaired, f"TC-SYNC-12: seed {seed}: changes of track without a cause: {unpaired[:5]}"
    assert after[-1] == levels[-1], f"TC-SYNC-12: seed {seed}: track not settled at the end"


def test_tc_sync_12_pairing_rule_catches_extra_edges():
    """TC-SYNC-12: the pairing helper finds an extra edge and a premature one."""
    levels = [0, 1, 1, 1, 1, 1, 1, 1]
    # Correct: the change at edge 2 arrives after edge 2 + 1 + N = 3 with N = 0.
    assert unpaired_track_changes(levels, [0, 0, 0, 1, 1, 1, 1, 1], before=0) == []
    # Extra pulse: 1, back to 0, 1 again; only one change of the input exists.
    assert unpaired_track_changes(levels, [0, 0, 0, 1, 0, 1, 1, 1], before=0) == [(4, 0), (5, 1)]
    # Too early: the change of the input at edge 2 cannot show after edge 2.
    assert unpaired_track_changes(levels, [0, 0, 1, 1, 1, 1, 1, 1], before=0) == [(2, 1)]


# --- Signals from the generator (TC-SYNC-13, TC-SYNC-14) ----------------------

#: DCC half bits in cycles (TC-SYNC-13: 58 µs = 116 cycles, 100 µs = 200 cycles).
DCC_HALF_BIT_CYCLES = {58_000: 116, 100_000: 200}
#: MM phases in cycles (TC-SYNC-14: 13 µs = 26 cycles, 91 µs = 182 cycles).
MM_PHASE_CYCLES = {13_000: 26, 91_000: 182}


def v1_waveform():
    """Reference packet V1 (TC-GEN-17 a)."""
    return dcc.packet_waveform(dcc.basic_accessory(4, activate=1, output=0), sync_bits=17)


def v3_waveform():
    """Reference packet V3 (TC-GEN-28)."""
    return mm.packet_waveform(mm.solenoid_positions(34, 1, 1), pulse_ns=mm.SOLENOID_PULSE_NS)


def tc_sync_13_waveform(glitch_ns=None):
    """TC-SYNC-13: V1 with 50 µs of level 0 before and 58 µs of level 1 after it,
    optionally with an interference pulse 20 µs after the start of every half bit."""
    prefix = 50_000
    waveform = Waveform([(0, prefix)]) + v1_waveform() + Waveform([(1, 58_000)])
    if glitch_ns is not None:
        t = prefix
        for _level, duration in v1_waveform().as_tuples():
            waveform = waveform.with_glitch(t + 20_000, glitch_ns)
            t += duration
    return waveform


def run_waveform(waveform, n, phase_ns):
    """Apply ``waveform`` through the active-low pin (TC-GEN-16), sampled at the
    edges phase_ns + i * CYCLE_NS; return (generator levels, track)."""
    raw = sample_at_edges(waveform.to_pin(ACTIVE_LOW), phase_ns)
    levels = sample_at_edges(waveform, phase_ns)
    assert levels == [1 - r for r in raw]

    async def script(bench, ctx):
        await bench.reset(ctx, [raw[0]] * 2, n)
        return await bench.play(ctx, [(r, n) for r in raw])

    return levels, simulate(script)


def check_reproduced(levels, after, n, what):
    """Every change of the generator level reaches ``track`` after exactly 2 + N
    cycles, with the same level, and ``track`` has no other change."""
    assert after[0] == levels[0], f"{what}: track does not start at the level of the signal"
    expected = [(m + 1 + n, level) for m, level in input_changes(levels, levels[0])]
    expected = [(k, level) for k, level in expected if k < len(after)]
    assert track_changes(after) == expected, f"{what}: changes of track differ"


def run_lengths(after):
    """Cycles between successive changes of ``track``."""
    changes = [k for k, _ in track_changes(after)]
    return [b - a for a, b in zip(changes, changes[1:])]


@pytest.mark.parametrize(
    ("n", "phase_ns"),
    [(0, 250), (4, 250), (15, 250), (4, 100), (4, 400)],
)
def test_tc_sync_13a_dcc_half_bits_pass_unchanged(n, phase_ns):
    """TC-SYNC-13 (a): every half bit of V1 lasts exactly its duration in cycles."""
    levels, after = run_waveform(tc_sync_13_waveform(), n, phase_ns)
    what = f"TC-SYNC-13 (a): N={n}, clock edges at {phase_ns} ns + k * 0.5 µs"
    check_reproduced(levels, after, n, what)
    half_bits = [DCC_HALF_BIT_CYCLES[d] for _, d in v1_waveform().as_tuples()]
    assert run_lengths(after) == half_bits, what
    # The first change after edge 2 + N counted from the first edge of V1.
    first_v1_edge = input_changes(levels, 0)[0][0]
    assert track_changes(after)[0] == (first_v1_edge + 1 + n, 1), what


@pytest.mark.parametrize(
    ("n", "glitch_ns", "passes"),
    [(4, 500, False), (4, 1000, False), (4, 1500, False), (4, 2000, True),
     (15, 7000, False), (15, 7500, True)],
)
def test_tc_sync_13bc_interference_pulses(n, glitch_ns, passes):
    """TC-SYNC-13 (b), (c): interference pulses below N cycles vanish, those of N
    cycles appear with N cycles."""
    phase_ns = 250  # clock edges at 0.25 µs + k * 0.5 µs (catalogue)
    levels, after = run_waveform(tc_sync_13_waveform(glitch_ns), n, phase_ns)
    what = f"TC-SYNC-13: N={n}, interference pulses of {glitch_ns} ns"
    half_bits = [DCC_HALF_BIT_CYCLES[d] for _, d in v1_waveform().as_tuples()]
    if not passes:
        # As in (a): track shows the levels of the waveform without the pulses.
        clean_levels = sample_at_edges(tc_sync_13_waveform(), phase_ns)
        check_reproduced(clean_levels, after, n, what)
        assert run_lengths(after) == half_bits, what
        return
    check_reproduced(levels, after, n, what)
    glitch_cycles = glitch_ns // CYCLE_NS  # 4 or 15 cycles (catalogue)
    expected = []
    for half in half_bits:
        expected += [40, glitch_cycles, half - 40 - glitch_cycles]  # 20 µs = 40 cycles
    assert run_lengths(after) == expected, what


@pytest.mark.parametrize("n", ALL_N)
def test_tc_sync_14_mm_pulses_pass_unchanged(n):
    """TC-SYNC-14: every phase of V3 lasts exactly its duration in cycles."""
    waveform = mm.rest(100_000) + v3_waveform() + mm.rest(100_000)
    levels, after = run_waveform(waveform, n, 250)
    what = f"TC-SYNC-14: N={n}"
    check_reproduced(levels, after, n, what)
    v3 = v3_waveform().as_tuples()
    # The last phase of V3 is rest level and runs into the rest after it.
    assert run_lengths(after) == [MM_PHASE_CYCLES[d] for _, d in v3[:-1]], what
    first_v3_edge = input_changes(levels, 0)[0][0]
    assert track_changes(after)[0] == (first_v3_edge + 1 + n, 1), what


# --- Counter width (TC-SYNC-15) -----------------------------------------------


def test_tc_sync_15_counter_covers_every_glitch_cycles_value(monkeypatch):
    """TC-SYNC-15: ``InputSync`` builds with ``GLITCH_CYCLES_MAX`` = 15 and
    refuses to build when the constant is below the largest value of the port."""
    # (a) timing.py as it is.
    Fragment.get(InputSync(), None)
    # (b) GLITCH_CYCLES_MAX = 14. The module may read the constant through
    # timing or under its own name, so both are set for this test only.
    monkeypatch.setattr(timing, "GLITCH_CYCLES_MAX", 14)
    monkeypatch.setattr(input_sync, "GLITCH_CYCLES_MAX", 14, raising=False)
    with pytest.raises(ValueError):
        Fragment.get(InputSync(), None)
