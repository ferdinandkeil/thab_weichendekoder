# SPDX-License-Identifier: Apache-2.0
"""UART lines at ``uio_out[4]`` for the variants of area TOP with ``uart`` = True
(issue #62, D-046).

Contains the 8N1 receiver model, the pin check P5 and the test case TC-TOP-15
(docs/test_cases.md, area TOP: conventions "UART lines at ``uio_out[4]``" and
"P5"). Expected values come from the catalogue and D-049, never from the
implementation.

Plain Python (``siggen`` and ``timing.py`` only), like ``top_pins.py`` and
``top_cases.py``, so that both benches use it: ``test_top.py`` (Icarus) and
``test/test.py`` (cocotb, TC-TOP-16).
"""

import re
from bisect import bisect_left

from siggen import dcc
from top_cases import expect_q, pulse
from top_mm import MM_LATENCY, mm_off, mm_on
from top_pins import (
    DBG_ERR,
    IDLE_PACKET,
    MS,
    RESET_PACKET,
    UART_TX,
    Run,
    bit,
    off,
    on,
)
from weichendekoder import timing

# --- Receiver model -------------------------------------------------------------------

#: Bit time of the receiver model in cycles. It knows only ``UART_BAUD`` and
#: ``F_CLK_HZ`` (conventions, UART lines), so this is not rounded.
RX_BIT = timing.F_CLK_HZ / timing.UART_BAUD
#: Bit time of the line in cycles (D-049: every bit lasts exactly
#: ``UART_BIT_CYCLES``); used only for the timing of the characters.
B = timing.UART_BIT_CYCLES
#: Characters per line and bits per character (D-049).
LINE_CHARS = 9
CHAR_BITS = 10
#: Cycles of a line, the "L" of area UART (90 · B, D-049).
LINE_CYCLES = LINE_CHARS * CHAR_BITS * B
#: A line taken in cycle k starts at the pins in cycle p + this, where p is the
#: cycle of the edge at ``ui_in[0]`` that shows the event: InputSync
#: 2 + ``glitch_cycles`` (D-030 A2), DccReceiver in the cycle of the edge
#: (D-035; conventions of area DCC, Attribution), DiagUart one more cycle
#: (D-049). Default ``glitch_cycles`` (D-017).
LINE_DELAY = 3 + timing.GLITCH_CYCLES_DEFAULT
#: A line of D-049: source, kind, space, four hex digits, CR LF.
LINE_FORMAT = re.compile(r"[CDM][0-9A-F] [0-9A-F]{4}\r\n")


def tx(pins, cycle):
    """``uio_out[4]`` in ``cycle``."""
    return bit(pins.uio(cycle), UART_TX)


def _sample(start, j):
    """The cycle in which the receiver samples bit j of a character whose start
    bit begins in cycle ``start``: the middle of the bit."""
    return start + int((j + 0.5) * RX_BIT)


def _falling_edges(pins, first, last):
    """Cycles f in ``first`` … ``last`` in which ``uio_out[4]`` is 0 and was 1
    in the cycle before (or f = ``first`` with 0)."""
    i = bisect_left(pins._cycles, first)
    edges = []
    if tx(pins, first) == 0:
        edges.append(first)
    for cycle, _uo, uio, _oe in pins.changes[i:]:
        if cycle > last:
            break
        if cycle > first and not bit(uio, UART_TX) and tx(pins, cycle - 1):
            edges.append(cycle)
    return edges


def characters(pins, first, last):
    """Decode ``uio_out[4]`` from ``first`` to ``last`` as a standard 8N1
    receiver does: wait for a falling edge, sample the 10 bits at their
    middles, check start bit 0 and stop bit 1, then wait for the next falling
    edge after the middle of the stop bit.

    Returns (characters, cut): characters as (start cycle, code, framing
    error), and the start cycle of a character whose stop bit is not sampled
    up to ``last`` (None if there is none)."""
    chars = []
    edges = _falling_edges(pins, first, last)
    after = first
    for f in edges:
        if f < after:
            continue
        if _sample(f, CHAR_BITS - 1) > last:
            return chars, f
        bits = [tx(pins, _sample(f, j)) for j in range(CHAR_BITS)]
        code = sum(b << i for i, b in enumerate(bits[1:9]))
        chars.append((f, code, bits[0] != 0 or bits[9] != 1))
        after = _sample(f, CHAR_BITS - 1) + 1
    return chars, None


def lines(chars):
    """Group characters into lines ending with CR LF. Returns (complete lines
    as (characters, text), characters of an unfinished last line)."""
    out, cur = [], []
    for c in chars:
        cur.append(c)
        if len(cur) >= 2 and cur[-2][1] == 0x0D and cur[-1][1] == 0x0A:
            out.append((cur, "".join(chr(x[1]) for x in cur)))
            cur = []
    return out, cur


# --- Pin check P5 ---------------------------------------------------------------------


def _clock_stops(run):
    """Cycles in which the clock of ``run`` stops."""
    return sorted(c for c, v in run.changes.items() if v.get("clk") == 0)


def segments(pins):
    """Stretches in which lines are checked: from the cycle after a reset is
    released (``rst_n`` = 1 again) up to the cycle before the next reset or
    clock stop, or to the end of the run, as (first, last). A line still being
    sent at the end of a stretch is not checked for its format (P5)."""
    run = pins.run
    stops = sorted([a for a, _b in run.resets] + _clock_stops(run))
    out = []
    for _a, b in run.resets:
        first = b + 1
        later = [s for s in stops if s > first]
        last = (later[0] - 1) if later else pins.length
        if first <= last:
            out.append((first, last))
    return out


def _decoded(pins):
    """Every stretch of ``segments`` with what the decoder reads in it, as
    (first, last, characters, cut) with characters and cut of ``characters``."""
    out = []
    for first, last in segments(pins):
        chars, cut = characters(pins, first, last)
        out.append((first, last, chars, cut))
    return out


def _line_errors(decoded):
    """Breaches of P5 in what the decoder reads: a framing error in any
    character, and characters after the last CR LF of a stretch whose line is
    no longer being sent at its end (P5: only a line still being sent when
    ``rst_n`` goes to 0, the clock is stopped or the run ends is cut, and a
    line lasts 90 · B cycles, D-049)."""
    errors = []
    for _first, last, chars, _cut in decoded:
        for f, _code, bad in chars:
            if bad:
                errors.append(f"framing error in the character starting in cycle {f}")
        _complete, rest = lines(chars)
        if rest and rest[0][0] + LINE_CYCLES <= last:
            text = "".join(chr(c[1]) for c in rest)
            errors.append(
                f"characters {text!r} from cycle {rest[0][0]} on do not end with CR LF,"
                f" and their line would have ended before cycle {last}"
            )
    return errors


def _level_errors(pins, decoded):
    """Breaches of P5 in the level: ``uio_out[4]`` = 0 in a cycle of a stretch
    that does not lie in a character read by the decoder, from the falling edge
    of its start bit to the middle of its stop bit (or to the end of the
    stretch for a character that is cut)."""
    errors = []
    zeros = pins._runs(lambda _uo, uio: not bit(uio, UART_TX))
    for first, last, chars, cut in decoded:
        spans = [(f, _sample(f, CHAR_BITS - 1)) for f, _code, _bad in chars]
        if cut is not None:
            spans.append((cut, last))
        for a, b in zeros:
            a, b = max(a, first), min(last if b is None else b, last)
            for s_first, s_last in spans:
                if s_first <= a <= s_last:
                    a = s_last + 1
            if a <= b:
                errors.append(f"uio_out[4] = 0 in cycle {a} outside a character")
    return errors


def decoded_lines(pins, decoded=None):
    """All complete lines in all stretches, as (characters, text), and every
    breach of P5 in the characters read (``_line_errors``), as text.
    ``decoded``: the result of ``_decoded(pins)`` if already at hand."""
    decoded = _decoded(pins) if decoded is None else decoded
    found = []
    for _first, _last, chars, _cut in decoded:
        complete, _rest = lines(chars)
        found += complete
    return found, _line_errors(decoded)


def check_p5(pins):
    """P5: ``uio_out[4]`` = 1 in every cycle of every reset; outside a reset no
    framing error in any character, every complete line has the format of
    D-049, characters after the last CR LF only in a line cut by a reset, a
    clock stop or the end of the run, and ``uio_out[4]`` = 1 outside the
    characters. A cut line is not checked for its format."""
    bad = []
    for a, b in pins.run.resets:
        zero = [c for c in range(a, b + 1) if c <= pins.length and not tx(pins, c)]
        if zero:
            bad.append(f"uio_out[4] = 0 during the reset in cycles {zero[:3]}")
    decoded = _decoded(pins)
    found, errors = decoded_lines(pins, decoded)
    bad += errors
    for line_chars, text in found:
        if not LINE_FORMAT.fullmatch(text):
            bad.append(f"line {text!r} starting in cycle {line_chars[0][0]} is not a line of D-049")
    bad += _level_errors(pins, decoded)
    assert not bad, f"{len(bad)} breaches of P5, first: {bad[:5]}"


# --- Checks of TC-TOP-15 ----------------------------------------------------------------


def check_line_timing(line_chars, start):
    """The line starts in cycle ``start`` and its characters follow each other
    without a gap, every bit B cycles long (D-049)."""
    got = [c[0] for c in line_chars]
    expected = [start + CHAR_BITS * B * i for i in range(len(line_chars))]
    assert got == expected, f"start bits in cycles {got}, expected {expected}"


def expect_lines(pins, expected):
    """The complete lines of the run are exactly ``expected``, in this order:
    (text without CR LF, set of allowed start cycles), each with the timing of
    ``check_line_timing``."""
    found, errors = decoded_lines(pins)
    assert not errors, errors
    texts = [text for _c, text in found]
    assert texts == [t + "\r\n" for t, _s in expected], f"lines {texts}, expected {[t for t, _s in expected]}"
    for (line_chars, text), (_t, starts) in zip(found, expected):
        assert line_chars[0][0] in starts, f"line {text!r} starts in cycle {line_chars[0][0]}, expected {sorted(starts)}"
        check_line_timing(line_chars, line_chars[0][0])


def tx_high(pins, first, last):
    """``uio_out[4]`` = 1 in every cycle from ``first`` to ``last``."""
    zero = [c for c in range(first, last + 1) if not tx(pins, c)]
    assert not zero, f"uio_out[4] = 0 in cycles {zero[:3]} … between {first} and {last}"


def segment_starts(run, start, count):
    """The first ``count`` cycles from ``start`` on in which a piece of track
    signal begins (one per half bit of a packet): segment j of the packet that
    starts in ``start`` begins in the j-th of them."""
    cycles = sorted(c for c in run.changes if c >= start and "track" in run.changes[c])
    return cycles[:count]


# --- TC-TOP-15 ------------------------------------------------------------------------

#: Faulty half bit of 103 c ("1" half just too short, TC-DCC-11 (c)).
SHORT_HALF_NS = 103 * 500


def short_bit(n):
    """``overrides`` of ``siggen.dcc.packet_waveform`` that make bit n (bit 1 is
    the start bit) of 103 + 103 c."""
    return {dcc.SYNC_BITS + n - 1: (SHORT_HALF_NS, SHORT_HALF_NS)}


def tc_top_15a(inverted):
    """TC-TOP-15 (a): ``on(5, 1)``, then 260 ms without signal: one line
    ``D0 1805``, a pulse of coil 11 of 250 ms, no line at its end."""
    assert on(5, 1) == (0x82, 0xFB) and dcc.checksum(on(5, 1)) == 0x79
    run = Run(inverted=inverted)
    p = run.packet(on(5, 1))
    run.until(p + 260 * MS)

    def check(pins):
        expect_lines(pins, [("D0 1805", {p + LINE_DELAY})])
        pulse(pins, 11, p, timing.PULSE_MS_DEFAULT)
        assert pins.coils_on() == [11]

    return [run], check


def tc_top_15b(inverted):
    """TC-TOP-15 (b): ``on(683, 1)`` (outside the block), ``off(5, 1)`` and
    ``reset``: three lines, no coil."""
    assert on(683, 1) == (0xAB, 0xDF) and dcc.checksum(on(683, 1)) == 0x74
    assert off(5, 1) == (0x82, 0xF3) and dcc.checksum(off(5, 1)) == 0x71
    run = Run(inverted=inverted)
    ends = [run.packet(on(683, 1)), run.packet(off(5, 1)), run.packet(RESET_PACKET)]
    run.wait_ms(10)

    def check(pins):
        texts = ["D0 1AAB", "D0 0805", "D0 2000"]
        expect_lines(pins, [(t, {p + LINE_DELAY}) for t, p in zip(texts, ends)])
        assert pins.coils_on() == []

    return [run], check


def tc_top_15c(inverted):
    """TC-TOP-15 (c): wrong checksum gives ``D1 0000``, a "1" of 103 + 103 c
    gives ``D3 0000``; ``idle`` and 9 sync bits give no line; no coil."""
    run = Run(inverted=inverted)
    p_checksum = run.packet(on(5, 1), check=dcc.checksum(on(5, 1)) ^ 0x01)
    start = run.now
    run.packet(on(5, 1), overrides=short_bit(12))
    # Segment 2i (first half) and 2i + 1 (second half) of bit index i; the
    # edges that end them begin segments 2i + 1 and 2i + 2.
    i = dcc.SYNC_BITS + 12 - 1
    seg = segment_starts(run, start, 2 * i + 3)
    e_first, e_second = seg[2 * i + 1], seg[2 * i + 2]
    run.packet(IDLE_PACKET)
    run.packet(on(5, 1), sync_bits=9)
    run.wait_ms(10)

    def check(pins):
        expect_lines(
            pins,
            [
                ("D1 0000", {p_checksum + LINE_DELAY}),
                ("D3 0000", {e_first + LINE_DELAY, e_second + LINE_DELAY}),
            ],
        )
        assert pins.coils_on() == []

    return [run], check


def tc_top_15d(inverted):
    """TC-TOP-15 (d): a "1" of 103 + 103 c in bit 2 of ``81 F8 79`` directly
    after ``on(5, 1)``: its error event comes during the line of ``on(5, 1)``
    and is discarded."""
    assert on(0, 0) == (0x81, 0xF8) and dcc.checksum(on(0, 0)) == 0x79
    run = Run(inverted=inverted)
    p = run.packet(on(5, 1), gap=False)
    run.packet(on(0, 0), overrides=short_bit(2))
    p_reset = run.packet(RESET_PACKET)
    run.wait_ms(10)

    def check(pins):
        expect_lines(pins, [("D0 1805", {p + LINE_DELAY}), ("D0 2000", {p_reset + LINE_DELAY})])
        line_end = p + LINE_DELAY + LINE_CYCLES - 1
        errors = [a for a, _b in pins.strobes(DBG_ERR) if p < a <= p_reset]
        assert len(errors) == 1, f"error strobes {errors} after {p}"
        assert errors[0] < line_end, f"error strobe in cycle {errors[0]}, line ends in {line_end}"
        expect_q(pins, [(p, 1 << 11), (p_reset, 0)], pins.length)

    return [run], check


def tc_top_15e(inverted):
    """TC-TOP-15 (e): reset held for 10 ms with ``on(5, 1)`` on the track, then
    ``on(683, 1)``: ``uio_out[4]`` = 1 up to its line, the only one."""
    run = Run(inverted=inverted, reset=10 * MS, settle_ms=5)
    release = 10 * MS + 1
    after = run.now
    run.goto(1000)
    run.packet(on(5, 1))
    assert run.now < release
    run.until(after)
    p = run.packet(on(683, 1))
    run.wait_ms(10)

    def check(pins):
        tx_high(pins, 1, p + LINE_DELAY - 1)
        expect_lines(pins, [("D0 1AAB", {p + LINE_DELAY})])

    return [run], check


def tc_top_15f(inverted):
    """TC-TOP-15 (f): reset in the start bit of the fourth character of the
    line of ``on(5, 1)``; the line is not resumed; ``on(683, 1)`` gives one
    complete line."""
    run = Run(inverted=inverted)
    p = run.packet(on(5, 1), gap=False)
    start = p + LINE_DELAY
    cut = start + 3 * CHAR_BITS * B  # first cycle of the start bit of character 4
    run.gap(cut - run.now)  # constant level up to the reset; its edge ends the packet
    run.reset(10, wait_ms=10)
    p2 = run.packet(on(683, 1))
    run.wait_ms(10)

    def check(pins):
        # Before the reset: the first three characters, as expected.
        chars, _cut = characters(pins, start, cut - 1)
        assert [(f, chr(c), e) for f, c, e in chars] == [
            (start + CHAR_BITS * B * i, ch, False) for i, ch in enumerate("D0 ")
        ], chars
        tx_high(pins, start - 100, start - 1)
        # Characters 1-3 start exactly every 10 · B cycles, so cycle ``cut``
        # is the first cycle of the start bit of character 4 (D-049); with
        # the asynchronous reset, ``uio_out[4]`` is already 1 there.
        # From the reset on: 1 up to the next line, which is complete.
        tx_high(pins, cut, p2 + LINE_DELAY - 1)
        expect_lines(pins, [("D0 1AAB", {p2 + LINE_DELAY})])

    return [run], check


def tc_top_15g(inverted, mm_enable):
    """TC-TOP-15 (g), only with ``mm`` = True: ``mm_on(5, 1)``, then
    ``mm_off(5, 1)``. With ``mm_enable`` = 1 one line per pair: four times
    ``M0 1805``, then four times ``M0 0804``, each starting in p + 7 … p + 11
    of its pair (``MmReceiver`` 0 to 4 cycles late); none is discarded. With
    ``mm_enable`` = 0 no line."""
    run = Run(inverted=inverted, mm_enable=mm_enable)
    sent_on = mm_on(run, 5, 1)
    sent_off = mm_off(run, 5, 1)
    run.wait_ms(10)
    assert len(sent_on.ends) == len(sent_off.ends) == 4

    def window(p):
        return {p + LINE_DELAY + d for d in range(MM_LATENCY + 1)}

    def check(pins):
        if mm_enable:
            expected = [("M0 1805", window(p)) for p in sent_on.ends]
            expected += [("M0 0804", window(p)) for p in sent_off.ends]
            expect_lines(pins, expected)
            expect_q(pins, [(sent_on.end, 1 << 11), (sent_off.end, 0)], pins.length)
        else:
            expect_lines(pins, [])
            assert pins.coils_on() == []

    return [run], check
