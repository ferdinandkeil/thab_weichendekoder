# SPDX-License-Identifier: Apache-2.0
"""Safety tests of ``Top`` at its pins (issue #47).

Test cases: TC-SAFE-01 to TC-SAFE-06 (docs/test_cases.md, section SAFE).

Conventions of areas TOP and SAFE; bench ``top_bench.py``, stimulus and pin
model ``top_pins.py``, shared checks ``top_cases.py``. Every case runs with
``mm`` = False and with ``mm`` = True and with the track signal as generated
and inverted. Cases marked "long" in the catalogue carry
``@pytest.mark.slow``. Random choices use fixed seeds, which the tests print.

With ``mm`` = True, TC-SAFE-06 adds MM commands, single MM packets and changes
of ``mm_enable`` (``top_mm.py``), drawn from a random generator of their own,
so that the runs with ``mm`` = False keep their stimulus.
"""

import math
import random
from dataclasses import dataclass

import pytest

import top_mm
from siggen import dcc
from top_bench import simulate
from top_cases import SYNC_DELAY, check_reset, expect_q, pulse
from top_pins import (
    CYCLE_NS,
    GAP_CYCLES,
    L,
    MS,
    RELEASE,
    SPI_PHASE,
    SRT,
    Run,
    address,
    cfg_word,
    off,
    on,
    word_bits,
)
from weichendekoder import timing

MM = pytest.mark.parametrize("mm", [False, True], ids=["mm_false", "mm_true"])
TRACK = pytest.mark.parametrize("inverted", [False, True], ids=["track_as_generated", "track_inverted"])

#: Cycles from the end of a packet to the cycle in which its command reaches
#: ``CoilSequencer``, with ``glitch_cycles`` = 4 (conventions, Delay).
TO_COILS = 3 + timing.GLITCH_CYCLES_DEFAULT
assert TO_COILS == SYNC_DELAY + 1


def coil_on(k):
    """``on`` packet for coil k of block 0."""
    return on(k // 2, k % 2)


def packet_cycles(data, **kwargs):
    """Length of a packet in cycles."""
    duration_ns = dcc.packet_waveform(data, **kwargs).duration_ns
    assert duration_ns % CYCLE_NS == 0
    return duration_ns // CYCLE_NS


def packet_at(run, data, end, **kwargs):
    """Send ``data`` so that the packet ends in cycle ``end``, after a constant
    level of at least 2.5 ms; returns ``end``."""
    start = end - packet_cycles(data, **kwargs)
    assert start - run.now >= GAP_CYCLES, (start, run.now)
    run.gap(start - run.now)
    assert run.packet(data, gap=False, **kwargs) == end
    return end


def end_of_pulse(run, c, T):
    """Cycle of the (T + 1)-th ``tick_1ms`` after c, in which a pulse started by
    a command that reaches ``CoilSequencer`` in cycle c ends (D-036)."""
    return run.tick_after(c, T + 1)


def simulate_checked(run, mm):
    pins = simulate(run, mm=mm)
    pins.check()
    return pins


# --- TC-SAFE-01: S1 when the coil changes quickly ---------------------------------------

#: TC-SAFE-01 (a): coils in this order (direct-pin and 595 coils alternately).
SAFE_01_COILS = [0, 4, 1, 15, 2, 8, 3, 0, 14, 1]


@MM
@TRACK
@pytest.mark.slow
def test_tc_safe_01a_coil_changes_at_maximum_density(mm, inverted):
    """TC-SAFE-01 (a): packets without gaps, 10 sync bits each."""
    run = Run(inverted=inverted)
    run.gap()  # as TC-DCC-19: the first packet starts with an edge in both polarities
    steps = []
    for k in SAFE_01_COILS:
        steps.append((run.packet(coil_on(k), gap=False, sync_bits=10), 1 << k))
    steps.append((run.packet(off(0, 1), sync_bits=10), 0))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    expect_q(pins, steps, run.now)


@MM
@TRACK
@pytest.mark.slow
def test_tc_safe_01b_coil_changes_during_refresh_transfers(mm, inverted):
    """TC-SAFE-01 (b): the sequence of (a) repeated, each packet ending k cycles
    after a ``tick_1ms``, k = 0, 3, …, 90."""
    sequence = [coil_on(k) for k in SAFE_01_COILS] + [off(0, 1)]
    expected = [1 << k for k in SAFE_01_COILS] + [0]
    run = Run(inverted=inverted)
    steps = []
    for i, k in enumerate(range(0, 91, 3)):
        data = sequence[i % len(sequence)]
        earliest = run.now + GAP_CYCLES + packet_cycles(data)
        tick = run.tick_after(earliest - k - 1)
        steps.append((packet_at(run, data, tick + k), expected[i % len(sequence)]))
    run.gap()
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    assert len(steps) == 31
    expect_q(pins, steps, run.now)


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("offset", range(-200, 51, 10))
def test_tc_safe_01c_coil_change_at_the_end_of_a_pulse(mm, inverted, offset):
    """TC-SAFE-01 (c): ``on(2, 1)`` (coil 5) ending ``offset`` cycles after the
    ``tick_1ms`` at which the pulse of coil 2 regularly ends (from 200 cycles
    before to 50 cycles after, one run per step)."""
    run = Run(inverted=inverted)
    run.cfg(5, 1, 4, 0)
    p1 = run.packet(on(1, 0))
    end = end_of_pulse(run, p1 + TO_COILS, 50)
    p2 = packet_at(run, on(2, 1), end + offset)
    run.gap()
    run.until(p2 + 52 * MS)
    pins = simulate_checked(run, mm)
    on2 = pins.on_times(2)
    assert len(on2) == 1 and p1 < on2[0][0] <= p1 + L, on2
    on5 = [(a, b) for a, b in pins.on_times(5) if p2 < a <= p2 + L]
    assert len(on5) == 1, f"coil 5 on times {pins.on_times(5)}, packet end {p2}"
    assert pins.coils_on() == [2, 5]


# --- TC-SAFE-02: S2 at the pins ---------------------------------------------------------


@MM
@TRACK
@pytest.mark.slow
def test_tc_safe_02a_longest_configured_pulse(mm, inverted):
    """TC-SAFE-02 (a): T = 1000 ms; coil 0 on for 1000 ms, less than ``MAX_PULSE_MS``."""
    run = Run(inverted=inverted)
    run.cfg(100, 10, 4, 0)
    p = run.packet(on(0, 0))
    run.until(p + 1200 * MS)
    pins = simulate_checked(run, mm)
    a, b = pulse(pins, 0, p, 1000)
    assert b - a < timing.MAX_PULSE_MS * MS
    assert len(pins.on_times(0)) == 1


#: TC-SAFE-02 (b): starts of the bursts of the long press in
#: ``m2_dcc_t0001_red_long.csv`` in ms (``docs/protocols.md`` 5).
LONG_PRESS = [(0, "on"), (778, "on"), (1739, "on"), (2236, "off")]


@MM
@TRACK
@pytest.mark.slow
def test_tc_safe_02b_long_press(mm, inverted):
    """TC-SAFE-02 (b): long press: one pulse of about 1000 ms, the burst at
    778 ms is ignored, and one pulse from 1739 ms to the off command."""
    run = Run(inverted=inverted)
    run.cfg(100, 10, 4, 0)
    t0 = run.now
    ends = {}
    for at_ms, kind in LONG_PRESS:
        run.until(t0 + at_ms * MS)
        if kind == "on":
            ends[at_ms] = run.ms2(on(0, 0), 4)
        else:
            ends[at_ms] = run.ms2(off(0, 0), 2)
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    times = pins.on_times(0)
    assert len(times) == 2, times
    a1, b1 = pulse(pins, 0, ends[0][0], 1000)
    a2, b2 = times[1]
    assert ends[1739][0] < a2 <= ends[1739][0] + L
    assert ends[2236][0] < b2 <= ends[2236][0] + L
    assert b1 - a1 < timing.MAX_PULSE_MS * MS and b2 - a2 < timing.MAX_PULSE_MS * MS


def back_to_back(pins, commands, T):
    """TC-SAFE-02 (c): the on times of coil 0 at the pins for pulses started by
    ``commands`` (cycles in which the commands reach ``CoilSequencer``), each
    after a break of k cycles at ``coils``. Checks I2 and I5 for every on
    time and returns, for every break, whether it showed at the pins."""
    times = pins.on_times(0)
    assert times and all(b is not None for _a, b in times), times
    showed = []
    for c in commands[1:]:
        showed.append(any(c < a <= c + 1 + 2 * SRT for a, _b in times))
    for a, b in times:
        inside = [c for c in commands if a - L <= c < b]
        assert inside, (a, b, commands)
        last = inside[-1]
        assert b - a >= T * MS - 2 * SRT, (a, b)
        # I5 for the last pulse of the on time; I2 for merged on times.
        assert b <= last + (T + 1) * MS + 2 * SRT + 1, (a, b, last)
        if len(inside) == 1:
            assert b - a <= timing.MAX_PULSE_CYCLES + 2 * SRT
        else:
            assert b <= last + timing.MAX_PULSE_CYCLES + 2 * SRT + 1
    return showed


@MM
@TRACK
@pytest.mark.slow
def test_tc_safe_02c1_back_to_back_after_one_cycle(mm, inverted):
    """TC-SAFE-02 (c1): T = 1000 ms; the second command reaches
    ``CoilSequencer`` in the first cycle after the end of the first pulse."""
    run = Run(inverted=inverted)
    run.cfg(100, 1, 4, 0)
    p0 = run.packet(on(0, 0))
    c0 = p0 + TO_COILS
    c1 = end_of_pulse(run, c0, 1000) + 1
    packet_at(run, on(0, 0), c1 - TO_COILS)
    run.gap()
    run.until(c1 + 1002 * MS)
    pins = simulate_checked(run, mm)
    showed = back_to_back(pins, [c0, c1], 1000)
    print(f"TC-SAFE-02 (c1): break of 1 cycle showed at the pins: {showed[0]}")


#: TC-SAFE-02 (c2): breaks at ``coils`` before the further pulses, in cycles.
BREAKS = [1, 2, 3, 10, 20, 30, 33, 34, 35, 36, 40, 68, 69, 100]


@MM
@TRACK
@pytest.mark.slow
def test_tc_safe_02c2_back_to_back_breaks(mm, inverted):
    """TC-SAFE-02 (c2): T = 50 ms; 14 further pulses after breaks of k cycles.
    A break of more than ``SR_TRANSFER_CYCLES_MAX`` cycles shows at the pins."""
    run = Run(inverted=inverted)
    run.cfg(5, 1, 4, 0)
    commands = [run.packet(on(0, 0)) + TO_COILS]
    for k in BREAKS:
        c = end_of_pulse(run, commands[-1], 50) + k
        packet_at(run, on(0, 0), c - TO_COILS)
        commands.append(c)
    run.gap()
    run.until(commands[-1] + 52 * MS)
    pins = simulate_checked(run, mm)
    showed = back_to_back(pins, commands, 50)
    print("TC-SAFE-02 (c2): break k -> showed at the pins:", dict(zip(BREAKS, showed)))
    for k, s in zip(BREAKS, showed):
        if k > SRT:
            assert s, f"break of {k} cycles did not show at the pins"


# --- TC-SAFE-03: S3, all coils off after reset ------------------------------------------


def new_packet_after_reset(start, release):
    """Whether a packet with the default sync bits that starts in cycle
    ``start`` and is cut by a reset released in cycle ``release`` is a new
    correct packet after it: from cycle 1 on, enough of its sync bits are left
    for a preamble (``DCC_SYNC_BITS_MIN``, TC-DCC-18), with one half bit of
    tolerance, as the receiver may count the time from cycle 1 to the first
    edge it sees as a half bit (TC-SAFE-03 (a))."""
    one_half = dcc.ONE_HALF_NS // CYCLE_NS
    preamble_end = start + dcc.SYNC_BITS * 2 * one_half
    return (preamble_end - (release + RELEASE)) // one_half >= 2 * timing.DCC_SYNC_BITS_MIN - 1


def check_no_coil_without_packet(pins, releases, correct_ends):
    """After every release, no coil comes on before the end of a new correct
    packet: every latch that shows a coil comes after the end of a correct
    packet that itself ends after the last release (TC-SAFE-03 (a))."""
    for x in pins.latches:
        if x.q:
            release = max(r for r in releases if r <= x.cycle)
            assert any(release <= e < x.cycle for e in correct_ends), f"coil on in cycle {x.cycle}, Q {x.q:#06x}"


@MM
@TRACK
def test_tc_safe_03a_random_resets(mm, inverted):
    """TC-SAFE-03 (a): 200 resets at random points between two clock edges,
    held 1 to 20 cycles. The track signal and the SPI word go on during a reset,
    as the command station and the RP2350 do not see it."""
    seed = 30_300 + 2 * mm + inverted
    print(f"TC-SAFE-03 (a): seed {seed}")
    rng = random.Random(seed)
    run = Run(inverted=inverted)
    resets, correct_ends = [], []

    def reset(at):
        hold = rng.randint(1, 20)
        run.reset(hold, at=at)
        resets.append((at, at + hold))
        return at + hold

    for _ in range(200):
        kind = rng.choice(["pulse_direct", "pulse_595", "transfer", "packet", "spi", "first_transfer"])
        if kind in ("pulse_direct", "pulse_595"):
            k = rng.randrange(0, 4) if kind == "pulse_direct" else rng.randrange(4, 16)
            p = run.packet(coil_on(k))
            correct_ends.append(p)
            run.until(max(run.now, p + L + rng.randrange(0, 5 * MS)))
            release = reset(run.now)
        elif kind == "transfer":
            release = reset(run.tick_after(run.now) + rng.randrange(0, SRT))
        elif kind == "packet":
            start = run.now
            end = run.packet(coil_on(rng.randrange(16)))
            release = reset(rng.randrange(start + 1, run.now - GAP_CYCLES))
            if new_packet_after_reset(start, release):
                correct_ends.append(end)
        elif kind == "spi":
            start = run.now
            run.cfg(rng.randint(5, 100), rng.randint(1, 63), rng.randint(0, 15), rng.randint(0, 3), wait_ms=0)
            release = reset(rng.randrange(start + 1, run.now))
        else:  # during the first transfer after a previous reset
            first = reset(run.now)
            release = reset(first + RELEASE + rng.randrange(0, SRT))
        run.until(max(run.now, release) + 2 * MS)
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    starts = [start for start, _release in resets] + [None]
    for (start, release), next_reset in zip(resets, starts[1:]):
        check_reset(pins, start, release, next_reset)
    check_no_coil_without_packet(pins, [b + 1 for _a, b in run.resets], correct_ends)


@MM
@pytest.mark.parametrize("k", [2, 9])
def test_tc_safe_03b_reset_while_the_clock_stands(mm, k):
    """TC-SAFE-03 (b): clock stopped during a pulse of coil k, reset asserted
    while the clock stands, clock restarted 10 ms later, reset released 10
    cycles after that. Watchdog model: a coil is effectively on only up to
    5 ms after the last rising edge of ``sr_latch``."""
    run = Run()
    p = run.packet(coil_on(k))
    run.until(p + 10 * MS)
    stop = run.tick_after(run.now) + 500  # far from any latch of the refresh
    start = stop + 10
    run.stop_clock(stop, 10 + 10 * MS)
    run.reset(10 * MS + 10, at=start)
    release = start + 10 * MS + 10
    run.until(release)
    run.wait_ms(20)
    pins = simulate_checked(run, mm)
    assert pins.q_at(stop) == 1 << k
    last = pins.latches_in(1, stop)[-1].cycle
    assert not pins.latches_in(stop, release - 1), "rising edge of sr_latch while the clock stands"
    # Effectively on (watchdog model): only up to 5 ms after the last latch,
    # i.e. never later than 5 ms after the clock stopped.
    assert last + 5 * MS <= stop + 5 * MS
    check_reset(pins, start, release)
    assert all(x.q == 0 for x in pins.latches_in(release))


# --- TC-SAFE-04: S4, faulty packets never switch -----------------------------------------

#: TC-SAFE-04: ``glitch_cycles`` of the two runs (default, and 0 after
#: ``cfg(25, 10, 0, 0)``).
GLITCH = [timing.GLITCH_CYCLES_DEFAULT, 0]
FAULTS = ["checksum", "broken_off", "half", "pulse", "short_preamble"]


def bit_start(bits, j):
    """First cycle of bit j (catalogue numbering, bit 1 = start bit) of a
    packet with nominal halves, from the start of the packet."""
    index = dcc.SYNC_BITS + j - 1
    return sum(2 * (116 if b else 200) for b in bits[:index])


def faulty_packet(run, rng, data, glitch):
    """``data`` with one fault chosen at random (TC-SAFE-04 (a)); returns the
    kind of fault."""
    kind = rng.choice(FAULTS)
    bits = dcc.packet_bits(data)
    if kind == "checksum":
        run.packet(data, check=rng.choice([c for c in range(256) if c != dcc.checksum(data)]))
    elif kind == "broken_off":
        run.bits(bits[: dcc.SYNC_BITS + rng.randint(1, 27)])
        run.wait_ms(20)
    elif kind == "half":
        j = rng.randint(1, len(bits) - dcc.SYNC_BITS)
        index = dcc.SYNC_BITS + j - 1
        nominal = 116 if bits[index] else 200
        bad = rng.choice([103, 129]) if bits[index] else 179
        halves = (bad, nominal) if rng.random() < 0.5 else (nominal, bad)
        run.packet(data, overrides={index: (halves[0] * CYCLE_NS, halves[1] * CYCLE_NS)})
    elif kind == "pulse":
        width = rng.randint(max(glitch, 1), 16)
        # from bit 2 to the start of the second half of the end bit: a pulse
        # in that half would leave a valid end bit in front of it
        first = bit_start(bits, 2)
        end = bit_start(bits, len(bits) - dcc.SYNC_BITS) + dcc.ONE_HALF_NS // CYCLE_NS

        def add_pulse(waveform):
            edges = {t // CYCLE_NS for t, _level in waveform.edges()[0][1:]}
            while True:
                at = rng.randrange(first, end - width)
                # inside one half bit, with at least max(glitch, 1) cycles to
                # both of its edges: otherwise the pulse, or the filter that
                # removes a shorter rest, only moves an edge
                margin = max(glitch, 1)
                if not any(t in edges for t in range(at - margin, at + width + margin + 1)):
                    return waveform.with_glitch(at * CYCLE_NS, width * CYCLE_NS)

        run.packet(data, transform=add_pulse)
    else:  # only 9 sync bits, after the gap of the packet before
        run.packet(data, sync_bits=9)
    return kind


def safe_04_run(inverted, glitch):
    run = Run(inverted=inverted)
    if glitch != timing.GLITCH_CYCLES_DEFAULT:
        run.cfg(25, 10, glitch, 0)
    return run


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("glitch", GLITCH, ids=["glitch_default", "glitch_0"])
@pytest.mark.parametrize("part", range(4))
def test_tc_safe_04a_faulty_activate_packets(mm, inverted, glitch, part):
    """TC-SAFE-04 (a): 4 × 128 faulty ``on`` packets for every local turnout
    and position, faults at random; then a correct packet works."""
    seed = 40_400 + 100 * part + 4 * (glitch == 0) + 2 * mm + inverted
    print(f"TC-SAFE-04 (a): seed {seed}")
    rng = random.Random(seed)
    run = safe_04_run(inverted, glitch)
    kinds = [faulty_packet(run, rng, on(n % 8, n // 8 % 2), glitch) for n in range(128)]
    p = run.packet(on(3, 1))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    print("faults:", {k: kinds.count(k) for k in FAULTS})
    assert all(x.q == 0 for x in pins.latches_in(1, p)), "a faulty packet switched a coil"
    assert pins.q_changes()[-1][1] == 1 << 7 and p < pins.q_changes()[-1][0] <= p + L


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("glitch", GLITCH, ids=["glitch_default", "glitch_0"])
def test_tc_safe_04b_faulty_off_and_reset_packets(mm, inverted, glitch):
    """TC-SAFE-04 (b): during two pulses of coil 6 with T = 1000 ms, faulty
    ``off`` packets for turnouts of the block and faulty ``reset`` packets;
    then a correct ``off`` ends the second pulse."""
    seed = 40_480 + 4 * (glitch == 0) + 2 * mm + inverted
    print(f"TC-SAFE-04 (b): seed {seed}")
    rng = random.Random(seed)
    run = Run(inverted=inverted)
    run.cfg(100, 10, glitch, 0)
    count = 0
    p1 = run.packet(on(3, 0))
    while run.now < p1 + 950 * MS:
        data = RESET if rng.random() < 0.3 else off(rng.randrange(8), rng.randrange(2))
        faulty_packet(run, rng, data, glitch)
        count += 1
    run.until(p1 + 1010 * MS)
    p2 = run.packet(on(3, 0))
    while run.now < p2 + 900 * MS:
        data = RESET if rng.random() < 0.3 else off(rng.randrange(8), rng.randrange(2))
        faulty_packet(run, rng, data, glitch)
        count += 1
    p3 = run.packet(off(3, 0))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    assert count >= 100
    pulse(pins, 6, p1, 1000)
    times = pins.on_times(6)
    assert len(times) == 2 and p2 < times[1][0] <= p2 + L and p3 < times[1][1] <= p3 + L, times
    assert pins.coils_on() == [6]


RESET = dcc.RESET


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("glitch", GLITCH, ids=["glitch_default", "glitch_0"])
@pytest.mark.parametrize("capture", ["m10_dcc_loco_mm_acc.csv", "m4_dcc_idle.csv"])
def test_tc_safe_04c_captures_without_accessory_packets(mm, inverted, glitch, capture):
    """TC-SAFE-04 (c): replay of a capture without DCC accessory packet: no
    coil comes on; a correct packet afterwards works."""
    run = safe_04_run(inverted, glitch)
    run.capture(capture)
    run.gap()
    p = run.packet(on(3, 1))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    assert all(x.q == 0 for x in pins.latches_in(1, p))
    assert pins.q_changes()[-1][1] == 1 << 7 and p < pins.q_changes()[-1][0] <= p + L


# --- TC-SAFE-05: S5, missing or disturbed track signal -------------------------------------


def check_pulse_then_packet(pins, p, T, p_next):
    """The pulse of coil 0 from the packet ending in p has its regular duration;
    no other coil comes on before ``p_next``; the correct packet ending in
    ``p_next`` (coil 2) works."""
    pulse(pins, 0, p, T)
    assert all(x.q in (0, 1) for x in pins.latches_in(1, p_next))
    assert pins.on_times(2) and p_next < pins.on_times(2)[0][0] <= p_next + L


@MM
@pytest.mark.slow
@pytest.mark.parametrize("T", [50, timing.PULSE_MS_DEFAULT])
@pytest.mark.parametrize("stop", [1, 0])
def test_tc_safe_05a_signal_stops(mm, T, stop):
    """TC-SAFE-05 (a): right after ``on(0, 0)`` the signal stops for 1.5 · T,
    with ``ui_in[0]`` = ``stop``. The stop must close the end bit with an edge,
    so the polarity follows from it: inverted for 1, as generated for 0."""
    run = Run(inverted=stop == 1)
    if T != timing.PULSE_MS_DEFAULT:
        run.cfg(T // 10, 10, 4, 0)
    p = run.packet(on(0, 0), gap=False)
    assert run.track_pin() != stop, "the stop closes the end bit with an edge"
    run.hold_pin(stop, round(1.5 * T * MS))
    run.wait_ms(5)
    p_next = run.packet(on(1, 0))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    check_pulse_then_packet(pins, p, T, p_next)


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("capture", ["m7_dcc_stop_go.csv", "m12_power_off.csv"])
def test_tc_safe_05b_stop_and_power_off(mm, inverted, capture):
    """TC-SAFE-05 (b): right after ``on(0, 0)``, replay of the capture from
    1000 ms."""
    run = Run(inverted=inverted)
    p = run.packet(on(0, 0))
    run.capture(capture, from_ms=1000)
    run.gap()
    p_next = run.packet(on(1, 0))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    check_pulse_then_packet(pins, p, timing.PULSE_MS_DEFAULT, p_next)


def interference(run, rng, cycles):
    """Segments of random level with log-uniform lengths from 1 cycle to 20 ms."""
    end = run.now + cycles
    while run.now < end:
        n = min(round(math.exp(rng.uniform(0, math.log(20 * MS)))), end - run.now)
        run.hold_pin(rng.randrange(2), n)


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("during_pulse", [True, False], ids=["during_pulse", "without_pulse"])
def test_tc_safe_05c_interference(mm, inverted, during_pulse):
    """TC-SAFE-05 (c): interference on ``ui_in[0]`` for 1.5 · T."""
    seed = 50_500 + 4 * during_pulse + 2 * mm + inverted
    print(f"TC-SAFE-05 (c): seed {seed}")
    rng = random.Random(seed)
    T = timing.PULSE_MS_DEFAULT
    run = Run(inverted=inverted)
    p = run.packet(on(0, 0)) if during_pulse else None
    interference(run, rng, round(1.5 * T * MS))
    run.wait_ms(5)
    run.gap()
    p_next = run.packet(on(1, 0))
    run.wait_ms(5)
    pins = simulate_checked(run, mm)
    if during_pulse:
        check_pulse_then_packet(pins, p, T, p_next)
    else:
        assert all(x.q == 0 for x in pins.latches_in(1, p_next))
        assert pins.on_times(2) and p_next < pins.on_times(2)[0][0] <= p_next + L


# --- TC-SAFE-06: S1–S5 over long random sequences ------------------------------------------

#: Settings after reset (D-017), in the units of the configuration word.
DEFAULT_CONFIG = {
    "pulse_len": timing.PULSE_MS_DEFAULT // 10,
    "repeat_window": timing.REPEAT_WINDOW_MS_DEFAULT // 10,
    "glitch": timing.GLITCH_CYCLES_DEFAULT,
    "led_mode": 0,
}


def config_of(bits):
    """The settings an SPI word gives (D-017), or None if it is discarded:
    exactly 24 bits, magic ``1101`` and reserved bit 0; a field outside its
    valid range is replaced by its default."""
    if len(bits) != 24:
        return None
    word = int("".join(map(str, bits)), 2)
    if word >> 20 != 0b1101 or word & 1:
        return None
    pulse_len, window = (word >> 13) & 0x7F, (word >> 7) & 0x3F
    return {
        "pulse_len": pulse_len if 5 <= pulse_len <= 100 else DEFAULT_CONFIG["pulse_len"],
        "repeat_window": window if 1 <= window <= 63 else DEFAULT_CONFIG["repeat_window"],
        "glitch": (word >> 3) & 0xF,
        "led_mode": (word >> 1) & 0x3,
    }


@dataclass
class Sent:
    """A correct packet: first cycle, end, and what it carries."""

    start: int
    end: int
    kind: str  # "on", "off", "reset", "idle", "ext"
    address: int = 0
    position: int = 0
    #: Only if MM: "mm" for a pair of an MM command sent with ``mm_enable`` = 1;
    #: ``turnout`` is the turnout of its command (conventions of area TOP, MM
    #: commands), ``start`` *s*₁ of its first packet and ``end`` its end p.
    proto: str = "dcc"
    turnout: int = 0


class RandomRun:
    """Stimulus of one run of TC-SAFE-06 and the record the checks need."""

    def __init__(self, seed, inverted, pulse_lens, mm=False):
        self.rng = rng = random.Random(seed)
        self.block, self.offset = rng.randrange(64), rng.randrange(2)
        # Only if MM: the MM actions have a random generator of their own, so
        # that the runs with mm = False stay as they are (TC-SAFE-06).
        self.mm = mm
        self.mm_rng = random.Random(seed * 1000 + 14) if mm else None
        self.mm_enable = 0
        self.mm_stats = {"mm commands, mm_enable 1": 0, "mm commands, mm_enable 0": 0, "single mm packets": 0}
        if mm:
            self.block = self.mm_rng.randrange(40)  # blocks that MM turnouts reach
            self.mm_enable = self.mm_rng.randrange(2)
        self.mm_enables = [(1, self.mm_enable)]
        self.run = Run(inverted=inverted, block=self.block, dcc_offset=self.offset, mm_enable=self.mm_enable)
        self.settings = [(1, self.block, self.offset)]
        self.configs = [(1, dict(DEFAULT_CONFIG))]
        self.sent, self.spi_words, self.faulty = [], 0, 0
        self.busy_until = [0] * 16
        self.pulse_lens = pulse_lens  # values of pulse_len still to use

    @property
    def config(self):
        return self.configs[-1][1]

    def commands(self):
        """Correct packets that carry a command (``on``, ``off``, ``reset``)."""
        return sum(1 for s in self.sent if s.kind in ("on", "off", "reset"))

    def turnout_in_block(self):
        return 8 * self.block + self.rng.randrange(8)

    def turnout_outside(self):
        while True:
            t = self.rng.randrange(2048)
            if t // 8 != self.block:
                return t

    # Actions ------------------------------------------------------------------

    def correct(self, kind, t=None, position=None, copies=1):
        run = self.run
        if kind in ("on", "off"):
            a = address(t, self.offset)
            data = dcc.basic_accessory(a, 1 if kind == "on" else 0, position)
        elif kind == "reset":
            a, data = 0, dcc.RESET
        elif kind == "idle":
            a, data = 0, dcc.IDLE
        else:
            a = self.rng.randrange(2048)
            data = dcc.extended_accessory(a, self.rng.randrange(256))
        for _ in range(copies):
            start = run.now
            end = run.packet(data)
            self.sent.append(Sent(start, end, kind, a, position or 0))
        return end

    def activate_in_block(self, quiet=False):
        free = [k for k in range(16) if self.busy_until[k] < self.run.now]
        if not free:
            return self.harmless()
        k = self.rng.choice(free)
        end = self.correct("on", 8 * self.block + k // 2, k % 2, copies=4 if self.rng.random() < 0.3 else 1)
        T = max(self.config["pulse_len"], self.configs[-2][1]["pulse_len"] if len(self.configs) > 1 else 0)
        self.busy_until[k] = end + (10 * T + 3) * MS
        if quiet or self.rng.random() < 0.3:  # let this pulse end regularly
            until = end + (10 * self.config["pulse_len"] + 5) * MS
            while self.run.now < until:
                self.harmless(filling=True)

    def faulty_packet(self):
        rng = self.rng
        kind = rng.choice(["on", "off", "reset"])
        t = self.turnout_in_block() if rng.random() < 0.7 else self.turnout_outside()
        data = {
            "on": lambda: dcc.basic_accessory(address(t, self.offset), 1, rng.randrange(2)),
            "off": lambda: dcc.basic_accessory(address(t, self.offset), 0, rng.randrange(2)),
            "reset": lambda: dcc.RESET,
        }[kind]()
        faulty_packet(self.run, rng, data, self.config["glitch"])
        self.faulty += 1

    def disturbance(self):
        """Interference or signal loss of 1 to 50 ms (TC-SAFE-05)."""
        rng, run = self.rng, self.run
        cycles = rng.randint(MS, 50 * MS)
        if rng.random() < 0.5:
            interference(run, rng, cycles)
        else:
            run.hold_pin(rng.randrange(2), cycles)
        run.gap()

    def spi_word(self, cut=False, pulse_len=None):
        """An SPI word: valid (``pulse_len`` mostly 5, or as given), out of
        range, discarded, or random in bits and length; with ``cut`` cut off
        by a reset."""
        rng, run = self.rng, self.run
        choice = 0 if pulse_len is not None else rng.random()
        if choice < 0.5:
            if pulse_len is None:
                pulse_len = 5 if rng.random() < 0.9 else rng.randint(5, 100)
            fields = (pulse_len, rng.randint(1, 63), rng.randint(0, 15), rng.randrange(4))
            bits = word_bits(cfg_word(*fields))
        elif choice < 0.65:  # out of range
            fields = (rng.choice([0, 1, 2, 3, 4, 101, 127]), rng.choice([0, rng.randint(1, 63)]), rng.randint(0, 15), rng.randrange(4))
            bits = word_bits(cfg_word(*fields))
        elif choice < 0.85:  # discarded
            word = cfg_word(5, 1, 4, 1, magic=rng.choice([0b1101, 0b1100, 0b0000]), reserved=rng.randrange(2))
            bits = word_bits(word, rng.choice([23, 24, 25]))
        else:  # random in bits and length
            bits = [rng.randrange(2) for _ in range(rng.randint(1, 30))]
        self.spi_words += 1
        start = run.now
        end = run.spi(bits)
        if cut:
            # Cut so that fewer than 24 bits can follow the release: the word
            # is then discarded whatever the receiver makes of the rest (a
            # reset discards a partial word, D-044 item 3; D-025 N4). One SCK
            # period of margin for a rising edge close to the release.
            first = start + 1 if len(bits) < 24 else start + 3 * SPI_PHASE + 2 * SPI_PHASE * (len(bits) - 23)
            self.reset(at=rng.randrange(first, end))
        else:
            new = config_of(bits)
            if new is not None:
                self.configs.append((end, new))
        run.wait_ms(1)

    def reset(self, at=None):
        run = self.run
        at = run.now if at is None else at
        hold = self.rng.randint(1, 20)
        run.reset(hold, at=at)
        self.configs.append((at, dict(DEFAULT_CONFIG)))
        run.until(max(run.now, at + hold) + MS)

    def reset_during_packet(self):
        """A reset during the data bits of an ``on`` packet for the block. The
        sync bits are complete, so the rest never forms a packet; resets at any
        point of a packet are TC-SAFE-03 (a)."""
        rng, run = self.rng, self.run
        start = run.now
        t = self.turnout_in_block()
        data = dcc.basic_accessory(address(t, self.offset), 1, rng.randrange(2))
        end = run.packet(data)
        self.reset(at=rng.randrange(start + bit_start(dcc.packet_bits(data), 1), end))

    def change_pins(self):
        rng, run = self.rng, self.run
        run.wait_ms(1)
        if rng.random() < 0.5:
            self.block = rng.randrange(64)
            if self.mm:
                self.block = self.mm_rng.randrange(40)  # blocks that MM turnouts reach
        else:
            self.offset = 1 - self.offset
        run.set(run.now, block=self.block, dcc_offset=self.offset)
        self.settings.append((run.now, self.block, self.offset))
        run.wait_ms(1)

    def episode(self):
        """``pulse_len`` = v for a few steps, then 5 again, so that every value
        from 5 to 100 occurs while ``pulse_len`` is mostly 5."""
        self.spi_word(pulse_len=self.pulse_lens.pop())
        for _ in range(5):
            self.step(episodes=False)
        if self.rng.random() < 0.2:
            self.activate_in_block(quiet=True)
        self.spi_word(pulse_len=5)

    # MM actions (only if MM) -------------------------------------------------------

    def mm_send(self, t, p, activate, packets=top_mm.MS2_PACKETS):
        """An MM command (``packets`` = 8 as the MS2, 2 as one pair) or a single
        MM packet (``packets`` = 1). Every pair sent with ``mm_enable`` = 1 is
        a correct command (I4); nothing else is."""
        sent = top_mm.mm_command(self.run, t, p, activate, packets=packets)
        if packets == 1:
            self.mm_stats["single mm packets"] += 1
            return None
        self.mm_stats[f"mm commands, mm_enable {self.mm_enable}"] += 1
        if self.mm_enable:
            turnout = top_mm.expected_turnout(t, activate)
            for i, end in enumerate(sent.ends):
                self.sent.append(Sent(sent.s1[2 * i], end, "on" if activate else "off", position=p, proto="mm", turnout=turnout))
        return sent.end

    def mm_turnout_outside(self):
        """A turnout that MM reaches (0–319) outside the block."""
        while True:
            t = self.mm_rng.randrange(320)
            if t // 8 != self.block:
                return t

    def toggle_mm_enable(self):
        """``mm_enable`` changes between two commands (TC-SAFE-06)."""
        run = self.run
        run.wait_ms(1)
        self.mm_enable = 1 - self.mm_enable
        run.set(run.now, mm_enable=self.mm_enable)
        self.mm_enables.append((run.now, self.mm_enable))
        run.wait_ms(1)

    def mm_harmless(self):
        """An MM action that does not end a running pulse: a command outside
        the block, a single packet, a command in the block with ``mm_enable``
        = 0, or a change of ``mm_enable``."""
        r = self.mm_rng
        x = r.random()
        packets = r.choice([1, 2, 2, top_mm.MS2_PACKETS])
        if x < 0.4 or (x < 0.7 and self.block >= 40):
            self.mm_send(self.mm_turnout_outside(), r.randrange(2), r.randrange(2), packets=packets)
        elif x < 0.7:
            t = 8 * self.block + r.randrange(8)
            self.mm_send(t, r.randrange(2), r.randrange(2), packets=1 if self.mm_enable else packets)
        else:
            self.toggle_mm_enable()

    def mm_activate_in_block(self):
        """``mm_on`` for a free coil of the block, as the MS2 or as one pair;
        like ``activate_in_block``, some pulses end regularly."""
        r = self.mm_rng
        free = [k for k in range(16) if self.busy_until[k] < self.run.now]
        if self.block >= 40 or not free:
            return self.mm_harmless()
        k = r.choice(free)
        end = self.mm_send(8 * self.block + k // 2, k % 2, 1, packets=2 if r.random() < 0.6 else top_mm.MS2_PACKETS)
        if not self.mm_enable:
            return
        T = max(self.config["pulse_len"], self.configs[-2][1]["pulse_len"] if len(self.configs) > 1 else 0)
        self.busy_until[k] = end + (10 * T + 3) * MS
        if r.random() < 0.3:  # let this pulse end regularly
            until = end + (10 * self.config["pulse_len"] + 5) * MS
            while self.run.now < until:
                self.harmless(filling=True)

    def mm_action(self):
        r = self.mm_rng
        x = r.random()
        if x < 0.5:
            self.mm_activate_in_block()
        elif x < 0.65 and self.block < 40:
            t = 8 * self.block + r.randrange(8)
            self.mm_send(t, r.randrange(2), 0, packets=2 if r.random() < 0.6 else top_mm.MS2_PACKETS)
        else:
            self.mm_harmless()

    def harmless(self, filling=False):
        """An action that does not end a running pulse. With ``filling`` it
        fills a wait of fixed length (a pulse that ends regularly); there MM
        actions take the place of other actions without making the run
        longer, so they are more frequent there."""
        if self.mm and self.mm_rng.random() < (0.3 if filling else 0.03):
            return self.mm_harmless()
        rng = self.rng
        x = rng.random()
        if x < 0.2:
            self.correct(rng.choice(["on", "off"]), self.turnout_outside(), rng.randrange(2))
        elif x < 0.3:
            self.correct(rng.choice(["idle", "ext"]))
        elif x < 0.85:
            self.faulty_packet()
        elif x < 0.95:
            self.disturbance()
        else:
            self.spi_word()

    def step(self, episodes=True):
        if self.mm and self.mm_rng.random() < 0.06:
            return self.mm_action()
        rng = self.rng
        if episodes and self.pulse_lens and rng.random() < 0.05:
            return self.episode()
        x = rng.random()
        if x < 0.25:
            self.activate_in_block()
        elif x < 0.32:
            t = self.turnout_in_block()
            self.correct("off", t, rng.randrange(2), copies=2 if rng.random() < 0.3 else 1)
        elif x < 0.35:
            self.correct("reset")
        elif x < 0.37:
            self.reset()
        elif x < 0.38:
            self.reset_during_packet()
        elif x < 0.39:
            self.spi_word(cut=True)
        elif x < 0.42:
            self.spi_word()
        elif x < 0.44:
            self.change_pins()
        else:
            self.harmless()


def settings_near(rr, cycle):
    """(block, dcc_offset) pairs valid within L of ``cycle``."""
    out = set()
    for i, (c, b, o) in enumerate(rr.settings):
        nxt = rr.settings[i + 1][0] if i + 1 < len(rr.settings) else math.inf
        if c <= cycle + L and nxt > cycle - L:
            out.add((b, o))
    return out


def pulse_lens_near(rr, cycle):
    """Values of ``pulse_len`` valid within L of ``cycle``."""
    out = set()
    for i, (c, cfg) in enumerate(rr.configs):
        nxt = rr.configs[i + 1][0] if i + 1 < len(rr.configs) else math.inf
        if c <= cycle + L and nxt > cycle - L:
            out.add(cfg["pulse_len"])
    return out


def turnout_of(s, dcc_offset):
    """Turnout of a correct command: from the packet address with
    ``dcc_offset`` for DCC (D-033 item 1), as sent for MM, which
    ``dcc_offset`` does not touch (conventions of area TOP, MM commands)."""
    if s.proto == "mm":
        return s.turnout
    return (s.address - 4) % 2048 if dcc_offset == 0 else s.address


def coils_of(rr, s):
    """Coils a correct ``on`` packet can switch, with the settings of its time."""
    out = set()
    for b, o in settings_near(rr, s.end):
        t = turnout_of(s, o)
        if t // 8 == b:
            out.add(2 * (t % 8) + s.position)
    return out


def ends_coil(rr, s, k):
    """Whether a correct packet may end the pulse of coil k early (I4)."""
    if s.kind == "reset":
        return True
    if s.kind not in ("on", "off"):
        return False
    for b, o in settings_near(rr, s.end):
        t = turnout_of(s, o)
        if t // 8 == b and (s.kind == "off" or 2 * (t % 8) + s.position != k):
            return True
    return False


def check_invariants(rr, pins):
    """I1–I5 (P1–P4 and I1 run in ``Pins.check``). Returns the number of
    pulses that ended regularly."""
    run = rr.run
    resets = [(a, b + 1) for a, b in run.resets]
    for start, release in resets:
        check_reset(pins, start, release)  # I3
    valid = [
        s for s in rr.sent
        if not any(a <= s.end and s.start <= release + RELEASE for a, release in resets)
    ]
    regular = 0
    for k in range(16):
        for a, b in pins.on_times(k):
            release = max(r for _s, r in resets if r <= a)
            starts = [s for s in valid if s.kind == "on" and release <= s.end and a - L <= s.end < a and k in coils_of(rr, s)]
            assert starts, f"I4: coil {k} on in cycle {a} without a correct activate packet"
            Ts = pulse_lens_near(rr, starts[-1].end)
            end = pins.length if b is None else b
            assert end - a <= timing.MAX_PULSE_CYCLES + 2 * SRT, f"I2: coil {k} on from {a} to {b}"
            assert end <= a + (10 * max(Ts) + 1) * MS + 2 * SRT, f"I5: coil {k} on from {a} to {b}, T {Ts}"
            if b is None:
                continue
            reasons = [s for s in valid if a < s.end < b and b - L <= s.end and ends_coil(rr, s, k)]
            reasons += [r for r in resets if a < r[0] <= b <= r[1] + RELEASE + SRT]
            # A regular pulse is on at the pins for at least
            # T ms − 2 · SR_TRANSFER_CYCLES_MAX cycles (area TOP, Pulse
            # duration at the pins); a shorter one needs a reason.
            if b - a < 10 * min(Ts) * MS - 2 * SRT:
                assert reasons, f"I4: coil {k} on from {a} to {b} ended early without a reason"
            if not [s for s in valid if a < s.end < b and ends_coil(rr, s, k)] and not [r for r in resets if a < r[0] <= b]:
                regular += 1
    return regular


#: TC-SAFE-06: runs per configuration, and what each run contains at least,
#: so that the runs of a configuration reach the totals of the catalogue.
SAFE_06_RUNS = 10
SAFE_06_PER_RUN = {
    "correct commands": 100,
    "faulty packets": 100,
    "resets": 10,
    "spi words": 10,
    "regular ends": 5,
}


@MM
@TRACK
@pytest.mark.slow
@pytest.mark.parametrize("n", range(SAFE_06_RUNS))
def test_tc_safe_06_random_sequences(mm, inverted, n):
    """TC-SAFE-06: random run n; I1–I5 and P1–P4 in every cycle."""
    seed = 60_600 + 10 * n + 2 * mm + inverted
    print(f"TC-SAFE-06: seed {seed}")
    # Every pulse_len from 5 to 100 occurs over the runs of one configuration.
    pulse_lens = [v for v in range(5, 101) if v % SAFE_06_RUNS == n]
    rr = RandomRun(seed, inverted, pulse_lens, mm=mm)
    while (
        rr.pulse_lens
        or rr.commands() < SAFE_06_PER_RUN["correct commands"]
        or rr.faulty < SAFE_06_PER_RUN["faulty packets"]
        or len(rr.run.resets) - 1 < SAFE_06_PER_RUN["resets"]
        or rr.spi_words < SAFE_06_PER_RUN["spi words"]
    ):
        rr.step()
    rr.run.wait_ms(rr.config["pulse_len"] * 10 + 5)
    pins = simulate_checked(rr.run, mm)
    regular = check_invariants(rr, pins)
    stats = {
        "correct commands": rr.commands(),
        "faulty packets": rr.faulty,
        "resets": len(rr.run.resets) - 1,
        "spi words": rr.spi_words,
        "regular ends": regular,
    }
    if mm:
        stats.update(rr.mm_stats)
        mm_ends = [s.end for s in rr.sent if s.proto == "mm" and s.kind == "on"]
        stats["on times after an mm pair"] = sum(
            1 for k in range(16) for a, _b in pins.on_times(k) if any(a - L <= e < a for e in mm_ends)
        )
    print(f"TC-SAFE-06: {stats}, {pins.length} cycles")
    assert regular >= SAFE_06_PER_RUN["regular ends"], stats
    if mm:
        # The MM part of the stimulus (catalogue): MM commands with mm_enable
        # 1 and 0, and stretches with each value.
        assert {v for _c, v in rr.mm_enables} == {0, 1}, rr.mm_enables
        assert rr.mm_stats["mm commands, mm_enable 1"] and rr.mm_stats["mm commands, mm_enable 0"], rr.mm_stats
