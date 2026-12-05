# SPDX-License-Identifier: Apache-2.0
"""``MmReceiver``: MM receiver for solenoid packets (Soll).

Interface and behaviour: ``interfaces.MM_RECEIVER``, ARCHITECTURE.md 5.2,
D-014, D-033 and D-045 in ``docs/decisions.md``; protocol in
``docs/protocols.md`` 3. Test cases: area MM in ``docs/test_cases.md``.

Behaviour:

* **Rest level and start (D-045 item 2).** A packet starts with an edge of
  ``track`` that leaves a level held for at least ``MM_PAUSE_MIN_CYCLES``;
  that level is the rest level of the packet. So the receiver works in both
  polarities.
* **Pulses.** Pulse *k* starts when ``track`` leaves rest (cycle *s*ₖ) and
  has an away part (until ``track`` returns) and a back part (until *s*ₖ₊₁).
  For pulses 1–17 the period *s*ₖ₊₁ − *s*ₖ must be in ``MM_PERIOD_*`` and
  either the away part (short pulse) or the back part (long pulse) in
  ``MM_SHORT_PART_*``. For pulse 18 the away part must be in
  ``MM_SHORT_PART_*`` (short) or ``MM_LONG_PART_*`` (long), judged by its
  away part only, and no pulse may
  start within ``MM_PAUSE_MIN_CYCLES`` after *s*₁₈; the packet is complete in
  cycle *s*₁₈ + ``MM_PAUSE_MIN_CYCLES``.
* **Positions.** Pulses 2i − 1 and 2i form position i. Positions 1–4 are
  trits (short-short 0, long-long 1, long-short open, short-long invalid),
  5–9 binary (both pulses equal). Each valid position gives a ``bit`` strobe.
* **Errors (D-033).** A packet has started once pulse 1 is valid. Faults
  before that are ignored silently. Afterwards a pulse outside the windows
  is ``TIMING_ERR`` (a missing next start is found in cycle
  *s*ₖ + ``MM_PERIOD_MAX_CYCLES`` + 1), an invalid position or an early
  19th pulse is ``FRAMING_ERR``. Every error gives one ``error`` strobe and a
  diagnostic event, and the receiver waits for the next start.
* **Pairs (D-045 item 4).** A valid packet gives ``packet_ok``. It is compared
  with the directly preceding valid packet if that one gave no command yet
  and the new packet started at most ``MM_COPY_GAP_MAX_US`` after its
  *s*₁₈ (counted with ``tick_1us``): equal gives the command, different gives ``CHECKSUM_ERR``. Otherwise
  it is kept as the unused preceding packet.
* **Command (D-045 item 3).** Address value v from the trits (position 1 the
  lowest digit); address a = v for v = 1–79 and 80 for v = 0; v = 80 and
  packets with position 5 = 1 give no command. ``turnout`` = 4 (a − 1) +
  position 7 + 2 · position 8 for an activate command, 4 (a − 1) for an off
  packet (position 9 = 0, D-014); ``position`` = position 6.
* ``mm_enable`` = 0: no outputs; a partial packet and the unused preceding
  packet are discarded.

All outputs are registered. Safe state after reset: no command, no strobe,
no diagnostic event, no stored packet.
"""

from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.lib import wiring

from . import interfaces, timing
from .interfaces import DiagKind, Protocol

_PULSES = 18
_TRIT_POSITIONS = 4
_ADDRESS_LAST = 80          # address for trit value 0 (measured, D-045)
_TRIT_VALUE_UNUSED = 80     # all four trits open: no effect (D-045)
_TURNOUTS_PER_ADDRESS = 4

_PERIOD_MIN = timing.MM_PERIOD_MIN_CYCLES
_PERIOD_MAX = timing.MM_PERIOD_MAX_CYCLES
_SHORT_MIN = timing.MM_SHORT_PART_MIN_CYCLES
_SHORT_MAX = timing.MM_SHORT_PART_MAX_CYCLES
_LONG_MIN = timing.MM_LONG_PART_MIN_CYCLES
_LONG_MAX = timing.MM_LONG_PART_MAX_CYCLES
_PAUSE = timing.MM_PAUSE_MIN_CYCLES
_GAP_MAX_US = timing.MM_COPY_GAP_MAX_US
_PAUSE_US = timing.MM_PAUSE_MIN_US


def _in(value, low, high):
    return (value >= low) & (value <= high)


class MmReceiver(wiring.Component):
    """MM receiver for solenoid packets (D-045)."""

    def __init__(self):
        super().__init__(interfaces.MM_RECEIVER)

    def elaborate(self, platform):
        m = Module()

        # ------------------------------------------------------- edges
        prev = Signal()
        m.d.sync += prev.eq(self.track)
        edge = self.track != prev

        # Cycles the current level has lasted before this cycle, minus one,
        # saturating: a level held for N cycles reads N - 1 at the edge that
        # ends it.
        # The level before reset is unknown, so the first cycle after reset
        # starts the count like an edge, whatever the level (both polarities
        # alike).
        first = Signal(init=1)
        m.d.sync += first.eq(0)
        held = Signal(range(_PAUSE))
        with m.If(edge | first):
            m.d.sync += held.eq(0)
        with m.Elif(held != _PAUSE - 1):
            m.d.sync += held.eq(held + 1)
        pause_before = held == _PAUSE - 1

        # ------------------------------------------------------- state
        rest = Signal()
        away = self.track != rest
        k = Signal(range(_PULSES + 1))         # number of the running pulse
        per = Signal(range(_PAUSE + 1))         # cycles since s_k
        away_len = Signal(range(_PERIOD_MAX + 1))
        returned = Signal()                     # away part of pulse k ended
        symbols = Signal(_PULSES)               # 1 = long, pulse 1 in bit 0

        gap = Signal(range(_GAP_MAX_US + 2))    # µs since s18 of the stored packet
        gap_ok = Signal()                       # this packet started within the gap
        stored = Signal(_PULSES)
        stored_unused = Signal()

        bit_strobe = Signal()
        ok_strobe = Signal()
        err_strobe = Signal()
        err_kind = Signal(DiagKind)
        give_cmd = Signal()
        cmd_payload = Signal(interfaces.AccessoryCommand)

        # Defaults: strobes for one cycle only.
        m.d.sync += [
            bit_strobe.eq(0), ok_strobe.eq(0), err_strobe.eq(0), give_cmd.eq(0),
        ]
        with m.If(self.tick_1us & (gap <= _GAP_MAX_US)):
            m.d.sync += gap.eq(gap + 1)

        # Classification of the pulse that is finished now.
        back_len = per - away_len
        short_k = _in(away_len, _SHORT_MIN, _SHORT_MAX)
        long_k = _in(back_len, _SHORT_MIN, _SHORT_MAX)
        pulse_ok = _in(per, _PERIOD_MIN, _PERIOD_MAX) & (short_k | long_k)
        short_18 = _in(per, _SHORT_MIN, _SHORT_MAX)
        long_18 = _in(per, _LONG_MIN, _LONG_MAX)

        # Position check of the pair (k - 1, k) when k is even, with the
        # symbol of pulse k given as `sym`.
        def position_ok(sym):
            first = symbols.bit_select((k - 2)[:len(k)], 1)
            trit = k <= 2 * _TRIT_POSITIONS
            return Mux(trit, ~(~first & sym), first == sym)

        def error(kind):
            m.d.sync += [err_strobe.eq(1), err_kind.eq(kind)]
            m.next = "IDLE"

        def take(sym, next_state):
            """Store the symbol of pulse k; check the position if complete."""
            m.d.sync += symbols.bit_select((k - 1)[:len(k)], 1).eq(sym)
            with m.If(k[0] | position_ok(sym)):
                m.d.sync += bit_strobe.eq(~k[0])
                m.next = next_state
            with m.Else():
                error(DiagKind.FRAMING_ERR)

        with m.FSM():
            with m.State("IDLE"):
                with m.If(self.mm_enable & edge & pause_before):
                    m.d.sync += [
                        rest.eq(prev), k.eq(1), per.eq(1), returned.eq(0),
                        gap_ok.eq(gap <= _GAP_MAX_US),
                    ]
                    m.next = "PULSE"

            with m.State("PULSE"):
                with m.If(~self.mm_enable):
                    m.next = "IDLE"
                with m.Elif(k == _PULSES):
                    # Pulse 18: only its away part can be measured.
                    m.d.sync += per.eq(per + 1)
                    with m.If(edge):
                        with m.If(short_18 | long_18):
                            take(long_18, "LAST")
                        with m.Else():
                            error(DiagKind.TIMING_ERR)
                    with m.Elif(per == _LONG_MAX + 1):
                        error(DiagKind.TIMING_ERR)
                with m.Else():
                    m.d.sync += per.eq(per + 1)
                    with m.If(per == _PERIOD_MAX + 1):
                        # Timeout first, whatever the track does in this
                        # cycle (also when the away part ends just now).
                        with m.If(k == 1):
                            m.next = "IDLE"            # not started: silent
                        with m.Else():
                            error(DiagKind.TIMING_ERR)
                    with m.Elif(edge & ~away):
                        # Away part ends.
                        m.d.sync += [away_len.eq(per), returned.eq(1)]
                    with m.Elif(edge & away):
                        # Next pulse starts: pulse k is complete.
                        with m.If(pulse_ok & returned):
                            take(long_k & ~short_k, "PULSE")
                            m.d.sync += [k.eq(k + 1), per.eq(1), returned.eq(0)]
                        with m.Elif(k == 1):
                            m.next = "IDLE"            # not started: silent
                        with m.Else():
                            error(DiagKind.TIMING_ERR)

            with m.State("LAST"):
                # Pulse 18 complete; no pulse may start before s18 + _PAUSE.
                with m.If(~self.mm_enable):
                    m.next = "IDLE"
                with m.Elif(per == _PAUSE):
                    m.d.sync += [ok_strobe.eq(1), gap.eq(_PAUSE_US)]
                    with m.If(stored_unused & gap_ok):
                        with m.If(stored == symbols):
                            m.d.sync += [give_cmd.eq(1), stored_unused.eq(0)]
                        with m.Else():
                            m.d.sync += [
                                err_strobe.eq(1),
                                err_kind.eq(DiagKind.CHECKSUM_ERR),
                                stored.eq(symbols), stored_unused.eq(1),
                            ]
                    with m.Else():
                        m.d.sync += [stored.eq(symbols), stored_unused.eq(1)]
                    m.next = "IDLE"
                with m.Elif(edge):
                    error(DiagKind.FRAMING_ERR)
                with m.Else():
                    m.d.sync += per.eq(per + 1)

        with m.If(~self.mm_enable):
            m.d.sync += [
                bit_strobe.eq(0), ok_strobe.eq(0), err_strobe.eq(0), give_cmd.eq(0),
                stored_unused.eq(0),
            ]

        # ------------------------------------------------------- decoding
        # Position i (1-based) is pulses 2i - 1, 2i: bits 2i - 2, 2i - 1.
        def pos(i):
            return symbols[2 * i - 2], symbols[2 * i - 1]

        trit_values = []
        for i in range(1, _TRIT_POSITIONS + 1):
            first, second = pos(i)
            # short-short 0, long-long 1, long-short open (2).
            trit_values.append(Mux(first & ~second, 2, Mux(first, 1, 0)))
        value = Signal(range(3 ** _TRIT_POSITIONS))
        m.d.comb += value.eq(trit_values[0] + 3 * trit_values[1]
                             + 9 * trit_values[2] + 27 * trit_values[3])
        address_index = Signal(range(_ADDRESS_LAST))     # a - 1
        m.d.comb += address_index.eq(Mux(value == 0, _ADDRESS_LAST - 1, value - 1))
        pos5 = pos(5)[0]
        pos6 = pos(6)[0]
        pos7 = pos(7)[0]
        pos8 = pos(8)[0]
        pos9 = pos(9)[0]
        effective = ~pos5 & (value != _TRIT_VALUE_UNUSED)
        coil_offset = Mux(pos9, Cat(pos7, pos8), 0)
        m.d.comb += [
            cmd_payload.proto.eq(Protocol.MM),
            cmd_payload.turnout.eq(address_index * _TURNOUTS_PER_ADDRESS + coil_offset),
            cmd_payload.position.eq(pos6),
            cmd_payload.activate.eq(pos9),
            cmd_payload.all_off.eq(0),
        ]

        # ------------------------------------------------------- outputs
        # Nothing leaves the module in a cycle with mm_enable = 0 (D-045
        # item 6), also not a strobe registered in the cycle before.
        enable = self.mm_enable
        out_cmd = Signal()
        out_err = Signal()
        m.d.comb += [
            out_cmd.eq(give_cmd & effective & enable),
            out_err.eq(err_strobe & enable),
        ]
        m.d.comb += [
            self.cmd.valid.eq(out_cmd),
            self.cmd.payload.eq(cmd_payload),
            self.debug.bit.eq(bit_strobe & enable),
            self.debug.packet_ok.eq(ok_strobe & enable),
            self.debug.error.eq(out_err),
        ]
        diag = self.diag.payload
        m.d.comb += [
            self.diag.valid.eq(out_cmd | out_err),
            diag.proto.eq(Protocol.MM),
            diag.kind.eq(Mux(err_strobe, err_kind, DiagKind.PACKET_OK)),
            diag.data.eq(Mux(err_strobe, Const(0, 16),
                             Cat(cmd_payload.turnout, cmd_payload.position,
                                 cmd_payload.activate, cmd_payload.all_off,
                                 Const(0, 2)))),
        ]
        return m
