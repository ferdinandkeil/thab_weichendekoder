# SPDX-License-Identifier: Apache-2.0
"""MM commands at the pins of ``Top`` and test case TC-TOP-14 (issue #47).

``mm_command`` sends ``mm_on(t, p)`` or ``mm_off(t, p)`` of the conventions of
area TOP (MM commands, docs/test_cases.md) on a ``top_pins.Run``: the pulse
coding comes from the signal generator (``siggen.mm``), the timing is the
measured MS2 timing of area MM, Signals. Expected values come from the
catalogue, never from the implementation.

Plain Python (``siggen`` and ``timing.py`` only), like ``top_pins.py``.
"""

from dataclasses import dataclass, field

from siggen import mm as siggen_mm
from top_cases import SYNC_DELAY, expect_q, pulse, strobes_per_packet
from top_pins import (
    CYCLE_NS,
    DBG_BIT,
    DBG_ERR,
    DBG_OK,
    MS,
    RESET_PACKET,
    Run,
    off,
    on,
)
from weichendekoder import timing

# --- Timing of an MM command (area MM, Signals; docs/protocols.md 3.4) ----------

#: Pulse period, short and long away part in cycles (measured MS2 values).
PERIOD = 207
SHORT_AWAY = 26
LONG_AWAY = 181
#: *s*₁ of a copy after *s*₁₈ of the packet before: within a double packet (t1)
#: and between double packets (t2).
T1 = 1_700
T2 = 3_196
#: Rest before a command (area MM, Signals: at least 2 000 c).
LEAD = 2_000
#: Copy gap in cycles; a command is followed by rest up to twice this after
#: *s*₁₈ of its last packet (conventions of area TOP, MM commands).
COPY_GAP = timing.MM_COPY_GAP_MAX_US * timing.F_CLK_HZ // 1_000_000
TAIL = 2 * COPY_GAP
#: Track levels (GEN conventions): rest is B negative = 0, the away part of a
#: pulse is B positive = 1 (docs/protocols.md 3.1).
REST, AWAY = 0, 1
#: Packets per MS2 command (docs/protocols.md 3.4).
MS2_PACKETS = 8
PAUSE = timing.MM_PAUSE_MIN_CYCLES
#: ``MmReceiver`` outputs at most this many cycles after *s*₁₈ +
#: ``MM_PAUSE_MIN_CYCLES`` at ``track`` (area MM, Expected outputs).
MM_LATENCY = 4


def address_of(t):
    """Decoder address a = ⌊t / 4⌋ + 1 of turnout t (MS2 turnout t + 1)."""
    return t // 4 + 1


def positions(t, p, activate):
    """The 9 positions of ``mm_on(t, p)`` (``activate`` = 1) or ``mm_off(t, p)``
    (conventions of area TOP, MM commands)."""
    a = address_of(t)
    assert 1 <= a <= 80, t
    v = 0 if a == 80 else a
    # siggen coil index: bit 0 = position 6, bit 1 = position 7, bit 2 = position 8.
    coil = p | ((t % 4) << 1) if activate else p
    return siggen_mm.solenoid_positions(v, coil, activate)


def expected_turnout(t, activate):
    """Turnout of the command an MM command gives (D-045 item 3, D-014)."""
    return t if activate else 4 * (address_of(t) - 1)


@dataclass
class MmSent:
    """An MM command on the track: *s*₁ and *s*₁₈ of every packet at
    ``ui_in[0]``, and the end p of every pair (conventions, End of an MM
    command)."""

    t: int
    p: int
    activate: int
    start: int
    s1: list = field(default_factory=list)
    s18: list = field(default_factory=list)

    @property
    def ends(self):
        """End p of each pair: *s*₁₈ + ``MM_PAUSE_MIN_CYCLES`` of its second packet."""
        return [self.s18[i] + PAUSE for i in range(1, len(self.s18), 2)]

    @property
    def end(self):
        """End p of the command: that of its first pair."""
        return self.ends[0]


def mm_command(run, t, p, activate, packets=MS2_PACKETS):
    """Append ``mm_on(t, p)`` (``activate`` = 1) or ``mm_off(t, p)`` with
    ``packets`` packets at ``run.now``: 2 000 c of rest, the packets with the
    MS2 timing, then rest up to ``TAIL`` cycles after *s*₁₈ of the last one."""
    pulses = siggen_mm.positions_pulses(positions(t, p, activate))
    sent = MmSent(t, p, activate, run.now)
    segments = [(REST, LEAD)]
    now = run.now + LEAD
    for j in range(packets):
        sent.s1.append(now)
        for k, kind in enumerate(pulses):
            away = LONG_AWAY if kind == siggen_mm.LONG else SHORT_AWAY
            segments.append((AWAY, away))
            if k < len(pulses) - 1:
                segments.append((REST, PERIOD - away))
        s18 = now + 17 * PERIOD
        sent.s18.append(s18)
        after = TAIL if j == packets - 1 else (T1 if j % 2 == 0 else T2)
        segments.append((REST, s18 + after - (s18 + (LONG_AWAY if pulses[-1] else SHORT_AWAY))))
        now = s18 + after
    run._segments((level, cycles * CYCLE_NS) for level, cycles in segments)
    assert run.now == now
    return sent


def mm_on(run, t, p, **kwargs):
    return mm_command(run, t, p, 1, **kwargs)


def mm_off(run, t, p, **kwargs):
    return mm_command(run, t, p, 0, **kwargs)


# --- TC-TOP-14 ---------------------------------------------------------------------------

#: TC-TOP-14 (a): (kind, turnout, position) of steps 1–13 and Q after each step
#: with ``mm_enable`` = 1 and = 0 (catalogue).
TOP_14A = [
    ("mm_on", 2, 0),
    ("on", 3, 1),
    ("mm_on", 0, 1),
    ("mm_off", 0, 1),
    ("on", 6, 0),
    ("mm_on", 8, 0),
    ("mm_off", 8, 0),
    ("mm_off", 1, 0),
    ("mm_on", 7, 1),
    ("off", 7, 1),
    ("on", 1, 0),
    ("mm_on", 5, 1),
    ("reset", None, None),
]
TOP_14A_COILS = {
    1: [4, 7, 1, None, 12, 12, 12, None, 15, None, 2, 11, None],
    0: [None, 7, 7, 7, 12, 12, 12, 12, 12, None, 2, 2, None],
}


def q_of(k):
    return 0 if k is None else 1 << k


def step(run, kind, t, p, dcc_offset=0):
    """Send one step; return (end, the step as sent)."""
    if kind == "mm_on":
        sent = mm_on(run, t, p)
        return sent.end, sent
    if kind == "mm_off":
        sent = mm_off(run, t, p)
        return sent.end, sent
    data = RESET_PACKET if kind == "reset" else (on if kind == "on" else off)(t, p, dcc_offset)
    start = run.now
    end = run.packet(data)
    return end, (start, end, len(data) + 1)


def check_mm_strobes(pins, sent_mm):
    """Debug pins with ``mm_enable`` = 1 (D-019; area MM, Expected outputs,
    delayed by ``InputSync``): per MM packet 9 ``bit`` strobes and one
    ``packet_ok`` strobe in its window, no ``error``, no other strobe; every
    strobe one cycle long."""
    bits, oks, errs = (pins.strobes(n) for n in (DBG_BIT, DBG_OK, DBG_ERR))
    for n in (bits, oks, errs):
        assert all(a == b for a, b in n), "strobe longer than one cycle"
    assert not errs, f"error strobes {errs}"
    packets = [(s1, s18) for m in sent_mm for s1, s18 in zip(m.s1, m.s18)]
    for s1, s18 in packets:
        first, last = s1 + SYNC_DELAY, s18 + PAUSE + SYNC_DELAY + MM_LATENCY
        in_bits = [a for a, _b in bits if first < a <= last]
        in_ok = [a for a, _b in oks if first < a <= last]
        assert len(in_bits) == 9, f"packet s1 = {s1}: bit strobes {in_bits}"
        assert len(in_ok) == 1 and s18 + PAUSE + SYNC_DELAY <= in_ok[0] <= last, f"packet s1 = {s1}: packet_ok {in_ok}"
    assert len(bits) == 9 * len(packets) and len(oks) == len(packets), (len(bits), len(oks), len(packets))


def tc_top_14a(inverted, mm_enable):
    """TC-TOP-14 (a): DCC and MM commands directly after each other, block 0,
    ``mm_enable`` constant 1 or 0."""
    run = Run(inverted=inverted, mm_enable=mm_enable)
    run.cfg(100, 10, 4, 0)
    steps, sent_mm, sent_dcc = [], [], []
    for (kind, t, p), k in zip(TOP_14A, TOP_14A_COILS[mm_enable]):
        end, sent = step(run, kind, t, p)
        (sent_mm if kind.startswith("mm") else sent_dcc).append(sent)
        steps.append((end, q_of(k)))
    run.wait_ms(5)
    assert len(sent_mm) == 8 and len(sent_dcc) == 5

    def check(pins):
        expect_q(pins, steps, run.now)
        if mm_enable:
            latch = [x for x in pins.latches_in(steps[2][0] + 1) if x.q == 1 << 1][0]
            assert pins.direct(latch.cycle) == 0b0010, "coil 1 at uo_out[5]"
            check_mm_strobes(pins, sent_mm)
        else:
            for (b, ok, err), _packet in zip(strobes_per_packet(pins, sent_dcc, SYNC_DELAY), sent_dcc):
                assert (len(b), len(ok), len(err)) == (28, 1, 0), (b, ok, err)
            for n in (DBG_BIT, DBG_OK, DBG_ERR):
                assert all(a == b for a, b in pins.strobes(n)), "strobe longer than one cycle"
            assert len(pins.strobes(DBG_BIT)) == 5 * 28 and len(pins.strobes(DBG_OK)) == 5
            assert not pins.strobes(DBG_ERR)

    return [run], check


def tc_top_14b(inverted):
    """TC-TOP-14 (b): ``cfg(5, 10, 4, 0)``, ``mm_on(4, 1)``: one pulse of coil 9
    of 50 ms; ``mm_off(4, 1)`` 300 ms after its start changes nothing."""
    run = Run(inverted=inverted, mm_enable=1)
    run.cfg(5, 10, 4, 0)
    sent = mm_on(run, 4, 1)
    run.until(sent.start + 300 * MS)
    mm_off(run, 4, 1)
    run.wait_ms(5)

    def check(pins):
        pulse(pins, 9, sent.end, 50)
        assert pins.coils_on() == [9] and len(pins.on_times(9)) == 1

    return [run], check


#: TC-TOP-14 (c): steps and the coil after each (block 39, ``dcc_offset`` = 1).
TOP_14C = [
    (("mm_on", 311, 1), None),
    (("mm_on", 319, 1), 15),
    (("mm_on", 312, 0), 0),
    (("on", 319, 0), 14),
    (("mm_off", 319, 0), None),
]


def tc_top_14c(inverted):
    """TC-TOP-14 (c): block 39, ``dcc_offset`` = 1: MM addresses 78, 80, 79."""
    assert positions(319, 1, 1)[:4] == (0, 0, 0, 0) and address_of(312) == 79 and address_of(311) == 78
    assert expected_turnout(319, 0) == 316
    run = Run(inverted=inverted, block=39, dcc_offset=1, mm_enable=1)
    run.cfg(100, 10, 4, 0)
    steps = []
    for (kind, t, p), k in TOP_14C:
        end, _sent = step(run, kind, t, p, dcc_offset=1)
        steps.append((end, q_of(k)))
    run.wait_ms(5)

    def check(pins):
        expect_q(pins, steps, run.now)
        latch = [x for x in pins.latches_in(steps[2][0] + 1) if x.q == 1][0]
        assert pins.direct(latch.cycle) == 0b0001, "coil 0 at uo_out[4]"

    return [run], check
