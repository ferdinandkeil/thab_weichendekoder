# SPDX-License-Identifier: Apache-2.0
"""Test cases TC-TOP-01 to TC-TOP-13 at the pins of ``Top`` (issue #47).

Stimulus and expected results as in docs/test_cases.md, section TOP. Every
case is a function that returns the runs to simulate (``top_pins.Run``) and a
check that gets the resulting ``top_pins.Pins``, one per run. The pin checks
P1–P4 are not part of the check: the bench runs them for every run
(``Pins.check``). Both benches use these cases: ``test_top.py`` (exported
Verilog in Icarus) and ``test/test.py`` (cocotb on the RTL of ``src/`` and on
the gate-level netlist, TC-TOP-16). This module is plain Python.
"""

from siggen import dcc
from top_pins import (
    DBG_BIT,
    DBG_ERR,
    DBG_OK,
    IDLE_PACKET,
    L,
    MS,
    RELEASE,
    RESET_PACKET,
    SRT,
    UART_TX,
    Run,
    bit,
    cfg_word,
    coil,
    off,
    on,
    word_bits,
)
from weichendekoder import timing

#: Delay of ``InputSync`` with the default ``glitch_cycles`` (D-030 A2, D-017).
SYNC_DELAY = 2 + timing.GLITCH_CYCLES_DEFAULT
#: LED on time of D-044 item 1 in cycles: more than ``LED_BLINK_MS``, at most
#: ``LED_BLINK_MS`` + 1 ms (TC-TOP-12).
LED_MIN = timing.LED_BLINK_MS * MS + 1
LED_MAX = (timing.LED_BLINK_MS + 1) * MS


# --- Checks shared by several cases ---------------------------------------------------


def pulse(pins, k, p, T):
    """The on time of coil k that starts within L after the packet end p.
    Checks its start and its duration (conventions, Pulse duration at the
    pins) and returns (on, off)."""
    times = [(a, b) for a, b in pins.on_times(k) if p < a <= p + L]
    assert len(times) == 1, f"coil {k}: on times {pins.on_times(k)}, packet end {p}"
    a, b = times[0]
    assert b is not None, f"coil {k} is still on at the end of the run"
    assert T * MS - 2 * SRT <= b - a <= (T + 1) * MS + 2 * SRT, f"coil {k} on for {b - a} cycles, T = {T} ms"
    return a, b


def expect_q(pins, steps, end, q_before=0):
    """Q after each step. ``steps``: (packet end p, expected Q after it). Up to
    p + L the latches may still show the Q before; the new Q appears with one
    rising edge of ``sr_latch`` and stays up to the next step (or ``end``)."""
    for i, (p, q) in enumerate(steps):
        nxt = steps[i + 1][0] if i + 1 < len(steps) else end
        latches = pins.latches_in(p + 1, nxt)
        seen = [x.q for x in latches]
        assert all(x.q == q for x in latches if x.cycle > p + L), f"step {i} (p = {p}): Q {seen}, expected {q:#06x}"
        early = [x.q for x in latches if x.cycle <= p + L]
        n = early.index(q) if q in early else len(early)
        assert early[:n] == [q_before] * n and early[n:] == [q] * (len(early) - n), (
            f"step {i} (p = {p}): Q {seen}, expected {q_before:#06x} then {q:#06x}"
        )
        if q != q_before:
            assert q in early, f"step {i} (p = {p}): {q:#06x} not latched within L"
        q_before = q


def led_once(pins, p):
    """The LED goes on within L after p, once, for LED_MIN to LED_MAX cycles
    without a break (D-044 item 1)."""
    times = [(a, b) for a, b in pins.led_times() if a > p]
    assert len(times) == 1, f"LED on times {pins.led_times()} after {p}"
    a, b = times[0]
    assert a <= p + L, f"LED on {a - p} cycles after {p}"
    assert b is not None and LED_MIN <= b - a + 1 <= LED_MAX, f"LED on from {a} to {b}"
    return a, b


def no_led(pins, first, last):
    """The LED is off in every cycle from ``first`` to ``last``."""
    lit = [(a, b) for a, b in pins.led_times() if a <= last and (b is None or b >= first)]
    assert not lit, f"LED on between {first} and {last}: {lit}"


def check_reset(pins, start, release, next_reset=None):
    """While ``rst_n`` = 0 (``start`` … ``release`` − 1): ``uo_out[7:4]`` = 0
    from the first cycle on, no rising edge of ``sr_latch``, ``uio_out[3:1]`` = 0.
    After the release: the first latch comes at the latest in cycle
    ``SR_TRANSFER_CYCLES_MAX`` and gives Q = 0 (``uo_out[7:4]`` = 0 until then: P1).
    If the next reset starts (``next_reset``) before that bound, every latch
    up to it gives Q = 0."""
    for c in range(start, release):
        assert pins.direct(c) == 0, f"uo_out[7:4] in cycle {c} of the reset"
        assert pins.uio(c) & 0b1110 == 0, f"uio_out[3:1] in cycle {c} of the reset"
    assert not pins.latches_in(start, release - 1)
    cycle1 = release + RELEASE
    if next_reset is not None and next_reset <= cycle1 - 1 + SRT:
        assert all(x.q == 0 for x in pins.latches_in(release, next_reset - 1))
        return
    first = pins.latches_in(release)[0]
    assert first.cycle <= cycle1 - 1 + SRT, f"first latch in cycle {first.cycle - cycle1 + 1}"
    assert first.q == 0


def check_refresh(pins, first, last):
    """At least one rising edge of ``sr_latch`` in every stretch of 1 ms +
    2 · ``SR_TRANSFER_CYCLES_MAX`` cycles from ``first`` to ``last``."""
    cycles = [first - 1] + [x.cycle for x in pins.latches_in(first, last)] + [last + 1]
    gaps = [b - a for a, b in zip(cycles, cycles[1:])]
    assert max(gaps) <= MS + 2 * SRT, f"largest distance between latches {max(gaps)}"


# --- TC-TOP-01 to TC-TOP-03: pins, reset, refresh ----------------------------------------


def tc_top_01():
    """TC-TOP-01: P4 and ``uio_out[4]`` = 1 in every cycle, also during reset;
    Q = 0 and ``uo_out[7:4]`` = 0."""
    run = Run(settle_ms=5)

    def check(pins):
        assert all(bit(uio, UART_TX) for _c, _uo, uio, _oe in pins.changes)
        assert pins.latches and all(x.q == 0 for x in pins.latches)
        assert all(uo >> 4 == 0 for _c, uo, _uio, _oe in pins.changes)

    return [run], check


def tc_top_02a(inverted):
    """TC-TOP-02 (a): ``on(0, 0)`` and ``cfg(5, 1, 0, 1)`` during 10 ms of reset
    have no effect; ``on(100, 0)`` afterwards lights the LED as in mode 0."""
    run = Run(inverted=inverted, reset=10 * MS, settle_ms=5)
    release = 10 * MS + 1
    after = run.now
    run.goto(1000)
    run.packet(on(0, 0))
    run.cfg(5, 1, 0, 1, at=3000)
    assert run.now < release
    run.until(after)
    p = run.packet(on(100, 0))
    run.wait_ms(LED_MAX // MS + 1)

    def check(pins):
        check_reset(pins, 1, release)
        assert all(x.q == 0 for x in pins.latches)
        no_led(pins, 1, p)
        led_once(pins, p)

    return [run], check


def tc_top_02b(inverted):
    """TC-TOP-02 (b): reset for 10 cycles during a pulse of coil 1."""
    run = Run(inverted=inverted)
    p = run.packet(on(0, 1))
    run.wait_ms(10)
    start = run.now
    run.reset(10, wait_ms=20)

    def check(pins):
        assert pins.latches_in(p + 1, p + L)[0].q == 1 << 1
        assert pins.direct(start - 1) == 0b0010, "coil 1 on at uo_out[5] before the reset"
        check_reset(pins, start, start + 10)
        assert all(x.q == 0 for x in pins.latches_in(start))

    return [run], check


def tc_top_02c(inverted):
    """TC-TOP-02 (c): clock stopped, reset asserted without a clock edge, clock
    restarted 1 ms later, reset released 10 cycles after that."""
    run = Run(inverted=inverted)
    run.packet(on(0, 1))
    run.wait_ms(10)
    stop = run.tick_after(run.now) + 500  # far from any latch of the refresh
    start = stop + 10
    run.stop_clock(stop, 10 + MS)
    run.reset(MS + 10, at=start)
    run.until(start + MS + 10)
    run.wait_ms(20)

    def check(pins):
        assert pins.direct(start - 1) == 0b0010, "coil 1 on at uo_out[5] before the reset"
        check_reset(pins, start, start + MS + 10)
        assert all(x.q == 0 for x in pins.latches_in(start))

    return [run], check


def tc_top_03a():
    """TC-TOP-03 (a): one latch per period of 2000 cycles, always d ≤
    ``SR_TRANSFER_CYCLES_MAX`` − 1 after a ``tick_1ms``, Q = 0."""
    run = Run(settle_ms=21)

    def check(pins):
        first_tick = run.tick_after(run.cycle1(run.now))
        distances = set()
        for j in range(20):
            tick = first_tick + j * MS
            latches = pins.latches_in(tick, tick + MS - 1)
            assert len(latches) == 1, f"period {j}: latches {latches}"
            distances.add(latches[0].cycle - tick)
            assert latches[0].q == 0
        assert len(distances) == 1 and max(distances) <= SRT - 1, distances

    return [run], check


def tc_top_03b(inverted):
    """TC-TOP-03 (b): refresh during a pulse of coil 9; every word is coil 9."""
    run = Run(inverted=inverted)
    p = run.packet(on(4, 1))
    run.until(p + L + 21 * MS)

    def check(pins):
        on_latch = pins.latches_in(p + 1, p + L)[0]
        assert on_latch.q == 1 << 9
        check_refresh(pins, on_latch.cycle, on_latch.cycle + 20 * MS)
        assert all(x.q == 1 << 9 for x in pins.latches_in(on_latch.cycle))

    return [run], check


def tc_top_03c(inverted):
    """TC-TOP-03 (c): refresh during 20 ms of ``idle`` packets without gaps,
    10 sync bits each; every word is 0."""
    run = Run(inverted=inverted)
    run.gap()  # so that the first packet starts with an edge in both polarities
    start = run.now
    while run.now < start + 20 * MS:
        run.packet(IDLE_PACKET, gap=False, sync_bits=10)
    end = run.now
    run.gap()

    def check(pins):
        check_refresh(pins, start, end)
        assert all(x.q == 0 for x in pins.latches)

    return [run], check


# --- TC-TOP-04 to TC-TOP-06: coils, blocks, dcc_offset -------------------------------------


def tc_top_04(inverted, coils=range(16)):
    """TC-TOP-04: block 21, ``on(168 + i, p)`` for coils 0 … 15 in turn, then
    ``off(175, 1)``. ``coils`` selects a subset in the same order (TC-TOP-16:
    coils 0–4 and 15)."""
    run = Run(inverted=inverted, block=21)
    steps = []
    for k in coils:
        t, p = 168 + k // 2, k % 2
        assert coil(t, p, block=21) == k
        steps.append((run.packet(on(t, p)), 1 << k))
    steps.append((run.packet(off(175, 1)), 0))
    run.wait_ms(5)

    def check(pins):
        expect_q(pins, steps, run.now)
        for k, (p, q) in zip(coils, steps):
            latch = [x for x in pins.latches_in(p + 1, p + L) if x.q == q][0]
            assert pins.direct(latch.cycle) == (1 << k if k < 4 else 0)

    return [run], check


#: TC-TOP-05: the blocks, and the turnouts that match a block in bits 8–3 but
#: not in bits 10–9, sent first.
BLOCKS = [0, 1, 2, 4, 8, 16, 32, 63]
BLOCK_EXTRA = {0: [512, 1024, 1536], 63: [1016, 2044]}


def tc_top_05(inverted, b):
    """TC-TOP-05: block b; turnouts outside the block change nothing."""
    run = Run(inverted=inverted, block=b)
    steps = []
    for t in BLOCK_EXTRA.get(b, []):
        steps.append((run.packet(on(t, 0)), 0))
    if b > 0:
        steps.append((run.packet(on(8 * b - 1, 1)), 0))
    steps.append((run.packet(on(8 * b, 0)), 1 << 0))
    steps.append((run.packet(on(8 * b + 8, 0)), 1 << 0))
    steps.append((run.packet(on(8 * b + 7, 1)), 1 << 15))
    steps.append((run.packet(off(8 * b + 7, 1)), 0))
    run.wait_ms(5)

    def check(pins):
        expect_q(pins, steps, run.now)

    return [run], check


#: TC-TOP-06: (bytes including the checksum, A, R, coil with ``dcc_offset`` 0,
#: coil with ``dcc_offset`` 1); D = 1.
TOP_06 = [
    ((0x81, 0xF8, 0x79), 4, 0, 0, 8),
    ((0x80, 0xFF, 0x7F), 3, 1, None, 7),
    ((0x82, 0xFF, 0x7D), 11, 1, 15, None),
]


def tc_top_06(inverted, dcc_offset):
    """TC-TOP-06: the three packets of the catalogue, each followed by its off
    packet, with ``dcc_offset`` 0 or 1."""
    run = Run(inverted=inverted, dcc_offset=dcc_offset)
    steps = []
    for packet, a, r, coil0, coil1 in TOP_06:
        data = dcc.basic_accessory(a, 1, r)
        assert (*data, dcc.checksum(data)) == packet
        k = coil1 if dcc_offset else coil0
        steps.append((run.packet(data), 0 if k is None else 1 << k))
        steps.append((run.packet(dcc.basic_accessory(a, 0, r)), 0))
    run.wait_ms(5)

    def check(pins):
        expect_q(pins, steps, run.now)

    return [run], check


# --- TC-TOP-07 to TC-TOP-09: pulses and commands -----------------------------------------


def tc_top_07a(inverted):
    """TC-TOP-07 (a): ``on(0, 0)`` without SPI word gives 250 ms on coil 0."""
    run = Run(inverted=inverted)
    p = run.packet(on(0, 0))
    run.until(p + 252 * MS)

    def check(pins):
        a, _b = pulse(pins, 0, p, timing.PULSE_MS_DEFAULT)
        assert pins.direct(a) == 0b0001
        assert pins.coils_on() == [0] and len(pins.on_times(0)) == 1

    return [run], check


def tc_top_07b(inverted):
    """TC-TOP-07 (b): ``cfg(5, 10, 4, 0)``, then ``on(4, 1)``: 50 ms on coil 9."""
    run = Run(inverted=inverted)
    run.cfg(5, 10, 4, 0)
    p = run.packet(on(4, 1))
    run.until(p + 52 * MS)

    def check(pins):
        pulse(pins, 9, p, 50)
        assert pins.coils_on() == [9] and len(pins.on_times(9)) == 1

    return [run], check


def tc_top_08a(inverted):
    """TC-TOP-08 (a): ``on(0, 1)`` and 300 ms later ``off(0, 1)``, as the MS2:
    one pulse of 250 ms."""
    run = Run(inverted=inverted)
    ends = run.ms2(on(0, 1), 4)
    run.wait_ms(300)
    run.ms2(off(0, 1), 2)
    run.wait_ms(5)

    def check(pins):
        pulse(pins, 1, ends[0], timing.PULSE_MS_DEFAULT)
        assert pins.coils_on() == [1] and len(pins.on_times(1)) == 1

    return [run], check


def tc_top_08b(inverted):
    """TC-TOP-08 (b): ``cfg(30, 1, 4, 0)``; a second burst after the window
    while coil 1 is on is ignored: one pulse of 300 ms."""
    run = Run(inverted=inverted)
    run.cfg(30, 1, 4, 0)
    start = run.now
    ends = run.ms2(on(0, 1), 4)
    run.until(start + 100 * MS)
    run.ms2(on(0, 1), 4)
    run.until(ends[0] + 302 * MS)

    def check(pins):
        pulse(pins, 1, ends[0], 300)
        assert pins.coils_on() == [1] and len(pins.on_times(1)) == 1

    return [run], check


def tc_top_09(inverted):
    """TC-TOP-09 (a)–(c): off commands inside and outside the block and the
    reset packet."""
    run = Run(inverted=inverted)
    steps = [(run.packet(on(3, 0)), 1 << 6), (run.packet(off(5, 1)), 0)]  # (a)
    steps += [(run.packet(on(3, 0)), 1 << 6), (run.packet(off(8, 0)), 1 << 6)]  # (b)
    steps.append((run.packet(RESET_PACKET), 0))
    steps.append((run.packet(RESET_PACKET), 0))  # (c)
    p = run.packet(on(3, 0))
    run.until(p + 252 * MS)

    def check(pins):
        expect_q(pins, steps, p)
        pulse(pins, 6, p, timing.PULSE_MS_DEFAULT)

    return [run], check


# --- TC-TOP-10 to TC-TOP-12: faults, debug pins, LED -----------------------------------


def broken_off(data, after=20):
    """The bits of a packet up to and including bit ``after`` (bit 1 is the
    start bit; area DCC, Bit numbers)."""
    return dcc.packet_bits(data)[: dcc.SYNC_BITS + after]


def faulty(run, data, fault):
    """Send ``data`` with fault (a), (b), (c) or (d) of TC-TOP-10; return the
    first cycle of this piece of signal and the first cycle after it."""
    start = run.now
    if fault == "a":
        run.packet(data, check=dcc.checksum(data) ^ 0x01)
    elif fault == "b":
        run.bits(broken_off(data))
        run.wait_ms(20)
    elif fault == "c":
        half = 103 * 500
        run.packet(data, overrides={dcc.SYNC_BITS + 12 - 1: (half, half)})
    elif fault == "d":
        run.packet(data, sync_bits=9)
    return start, run.now


def tc_top_10(inverted):
    """TC-TOP-10 (a)–(e): faulty packets switch nothing and end no pulse; an
    ``error`` strobe for every packet with fault (a), (b) or (c)."""
    assert on(2, 1) == (0x81, 0xFD) and dcc.checksum(on(2, 1)) == 0x7C
    run = Run(inverted=inverted)
    steps, faults = [], []
    for fault in "abcd":
        faults.append((fault, *faulty(run, on(2, 1), fault)))
        steps.append((faults[-1][1], 0))
        steps.append((run.packet(on(2, 1)), 1 << 5))
        steps.append((run.packet(off(2, 1)), 0))
    p = run.packet(on(2, 1))  # (e)
    steps.append((p, 1 << 5))
    for data in (off(2, 1), RESET_PACKET):
        for fault in "abc":
            faults.append((fault, *faulty(run, data, fault)))
    run.until(p + 252 * MS)

    def check(pins):
        expect_q(pins, steps, faults[4][1])
        pulse(pins, 5, p, timing.PULSE_MS_DEFAULT)
        # Outputs belong to a piece of signal from its first edge (exclusive) up
        # to the first edge of the next piece (inclusive), both delayed by
        # InputSync (conventions, Attribution).
        errors = pins.strobes(DBG_ERR)
        for fault, start, end in faults:
            first, last = run.first_edge(start), run.first_edge(end) or pins.length
            n = len([a for a, _b in errors if first + SYNC_DELAY < a <= last + SYNC_DELAY])
            assert n == (0 if fault == "d" else 1), f"fault ({fault}) from {start} to {end}: error strobes {n}"
        assert len(errors) == 9

    return [run], check


def dbg_run(inverted, *, mm_enable=0, glitch=None):
    """TC-TOP-11: ``on(100, 0)``, ``81 71 00 F0`` and ``idle``. Returns the run
    and (first cycle, end, bytes including the checksum) of each packet."""
    run = Run(inverted=inverted, mm_enable=mm_enable)
    if glitch is not None:
        run.cfg(25, 10, glitch, 0)
    packets = []
    for data in (on(100, 0), (0x81, 0x71, 0x00), IDLE_PACKET):
        start = run.now
        end = run.packet(data)
        packets.append((start, end, len(data) + 1))
    assert dcc.checksum((0x81, 0x71, 0x00)) == 0xF0
    run.wait_ms(5)
    return run, packets


def strobes_per_packet(pins, packets, delay):
    """For every packet: the cycles of the strobes of ``bit``, ``packet_ok``
    and ``error`` that belong to it (conventions, Attribution), relative to its
    first cycle."""
    first = {start: pins.run.first_edge(start) for start, _end, _n in packets}
    return [
        tuple(
            [a - start for a, _b in pins.strobes(n) if first[start] + delay < a <= end + delay]
            for n in (DBG_BIT, DBG_OK, DBG_ERR)
        )
        for start, end, _n in packets
    ]


def check_dbg_a(pins, packets):
    """TC-TOP-11 (a): 9n + 1 ``bit`` strobes and one ``packet_ok`` per packet of
    n bytes, no ``error``, every strobe one cycle long; no coil changes."""
    for (bits, ok, err), (_s, _e, n) in zip(strobes_per_packet(pins, packets, SYNC_DELAY), packets):
        assert (len(bits), len(ok), len(err)) == (9 * n + 1, 1, 0)
    for n in (DBG_BIT, DBG_OK, DBG_ERR):
        assert all(a == b for a, b in pins.strobes(n))
    assert len(pins.strobes(DBG_BIT)) == 28 + 37 + 28 and len(pins.strobes(DBG_OK)) == 3
    assert not pins.strobes(DBG_ERR) and pins.coils_on() == []


def tc_top_11a(inverted):
    """TC-TOP-11 (a): the debug pins for three packets."""
    run, packets = dbg_run(inverted)
    return [run], lambda pins: check_dbg_a(pins, packets)


def tc_top_11b(inverted, mm):
    """TC-TOP-11 (b): ``mm_enable`` = 1. Without MM as (a); with MM no strobes
    from the DCC packets (the pins show the MM receiver, D-019)."""
    run, packets = dbg_run(inverted, mm_enable=1)

    def check(pins):
        if mm:
            assert not pins.strobes(DBG_BIT) and not pins.strobes(DBG_OK) and not pins.strobes(DBG_ERR)
            assert pins.coils_on() == []
        else:
            check_dbg_a(pins, packets)

    return [run], check


def tc_top_11c(inverted):
    """TC-TOP-11 (c): after ``cfg(25, 10, 15, 0)`` every strobe comes exactly
    11 cycles later than in (a)."""
    run_a, packets_a = dbg_run(inverted)
    run_c, packets_c = dbg_run(inverted, glitch=15)

    def check(pins_a, pins_c):
        a = strobes_per_packet(pins_a, packets_a, SYNC_DELAY)
        c = strobes_per_packet(pins_c, packets_c, 2 + 15)
        assert [tuple([x + 11 for x in s] for s in per) for per in a] == c
        assert sum(len(bits) for bits, _ok, _err in c) == 28 + 37 + 28

    return [run_a, run_c], check


def tc_top_12a(inverted):
    """TC-TOP-12 (a): mode 0, ``on(100, 0)``: LED on for 400 001 to 402 000 cycles."""
    run = Run(inverted=inverted)
    p = run.packet(on(100, 0))
    run.wait_ms(LED_MAX // MS + 1)

    def check(pins):
        no_led(pins, 1, p)
        led_once(pins, p)

    return [run], check


def tc_top_12b(inverted):
    """TC-TOP-12 (b): mode 1, the LED follows coil 1 within L."""
    run = Run(inverted=inverted)
    run.cfg(5, 10, 4, 1)
    p = run.packet(on(0, 1))
    run.until(p + 60 * MS)

    def check(pins):
        a, b = pulse(pins, 1, p, 50)
        no_led(pins, 1, p)
        assert len(pins.led_times()) == 1
        led_on, led_last = pins.led_times()[0]
        assert abs(led_on - a) <= L and abs(led_last + 1 - b) <= L

    return [run], check


def tc_top_12c(inverted):
    """TC-TOP-12 (c): mode 2, ``idle`` lights the LED as in (a)."""
    run = Run(inverted=inverted)
    run.cfg(25, 10, 4, 2)
    p = run.packet(IDLE_PACKET)
    run.wait_ms(LED_MAX // MS + 1)

    def check(pins):
        no_led(pins, 1, p)
        led_once(pins, p)

    return [run], check


def tc_top_12d(inverted):
    """TC-TOP-12 (d): mode 3, only the packet with a wrong checksum lights the LED."""
    run = Run(inverted=inverted)
    run.cfg(25, 10, 4, 3)
    run.packet(on(100, 0))
    run.packet(IDLE_PACKET)
    p = run.packet(on(100, 0), check=dcc.checksum(on(100, 0)) ^ 0x01)
    run.wait_ms(LED_MAX // MS + 1)

    def check(pins):
        no_led(pins, 1, p)
        led_once(pins, p)

    return [run], check


# --- TC-TOP-13: SPI configuration word ---------------------------------------------


def two_pulses_80ms_apart(run, data):
    start = run.now
    p1 = run.packet(data)
    run.until(start + 80 * MS)
    p2 = run.packet(data)
    return p1, p2


def check_13a(pins, p1, p2):
    """Two pulses of coil 1 of 50 ms; the LED follows the coil."""
    for p in (p1, p2):
        a, b = pulse(pins, 1, p, 50)
        led = [(x, y) for x, y in pins.led_times() if abs(x - a) <= L]
        assert len(led) == 1 and abs(led[0][1] + 1 - b) <= L, (pins.led_times(), a, b)


def tc_top_13a(inverted, phase=None):
    """TC-TOP-13 (a), or (f) with ``phase`` = 100 (SCK at 10 kHz):
    ``cfg(5, 1, 4, 1)``, then ``on(0, 1)`` twice, 80 ms apart."""
    run = Run(inverted=inverted)
    run.cfg(5, 1, 4, 1, **({} if phase is None else {"phase": phase}))
    p1, p2 = two_pulses_80ms_apart(run, on(0, 1))
    run.until(p2 + 60 * MS)
    return [run], lambda pins: check_13a(pins, p1, p2)


def tc_top_13a_to_d(inverted):
    """TC-TOP-13 (a)–(d) in one run, in this order."""
    run = Run(inverted=inverted)
    run.cfg(5, 1, 4, 1)  # (a)
    p1, p2 = two_pulses_80ms_apart(run, on(0, 1))
    run.until(p2 + 60 * MS)
    # (b) four words that are discarded, each followed by on(0, 0) and 60 ms
    word = cfg_word(100, 1, 4, 1)
    pulses_b = []
    for bits in (
        word_bits(word, 23),
        word_bits(word, 25),
        word_bits(cfg_word(100, 1, 4, 1, magic=0b1100)),
        word_bits(cfg_word(100, 1, 4, 1, reserved=1)),
    ):
        run.spi(bits)
        run.wait_ms(1)
        pulses_b.append(run.packet(on(0, 0)))
        run.wait_ms(60)
    # (c) out-of-range fields replaced by their defaults
    run.cfg(4, 0, 4, 0)
    p_c_led = run.packet(on(100, 0))
    p_c = run.packet(on(0, 0))
    run.until(p_c + 260 * MS)
    # (d) window back at its default 100 ms
    run.cfg(5, 0, 4, 1)
    p_d1, p_d2 = two_pulses_80ms_apart(run, on(0, 1))
    run.until(p_d2 + 60 * MS)

    def check(pins):
        check_13a(pins, p1, p2)
        for p in pulses_b:
            pulse(pins, 0, p, 50)
        assert [a for a, _b in pins.led_times() if p_c_led < a <= p_c_led + L], "(c) LED for on(100, 0)"
        pulse(pins, 0, p_c, timing.PULSE_MS_DEFAULT)
        pulse(pins, 1, p_d1, 50)
        assert not [a for a, _b in pins.on_times(1) if a > p_d2], "(d) the second command is discarded"

    return [run], check


def tc_top_13e(inverted):
    """TC-TOP-13 (e): after (a), a reset; ``on(100, 0)`` lights the LED as in mode 0."""
    run = Run(inverted=inverted)
    run.cfg(5, 1, 4, 1)
    p1, p2 = two_pulses_80ms_apart(run, on(0, 1))
    run.until(p2 + 60 * MS)
    run.reset(10)
    p = run.packet(on(100, 0))
    run.wait_ms(LED_MAX // MS + 1)

    def check(pins):
        check_13a(pins, p1, p2)
        led_once(pins, p)

    return [run], check


def tc_top_13f(inverted):
    """TC-TOP-13 (f): as (a), with SCK at 10 kHz."""
    return tc_top_13a(inverted, phase=timing.F_CLK_HZ // 10_000 // 2)
