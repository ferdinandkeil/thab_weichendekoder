# SPDX-License-Identifier: Apache-2.0
"""``DiagUart``: Diagnostic UART, one text line per event (Soll, D-021).

Interface and behaviour: ``interfaces.DIAG_UART``, ARCHITECTURE.md 5.2 and
D-049. Not safety relevant (D-027).

A line has 9 ASCII characters (D-049):

====  =====================================================================
1     source: ``C`` = ``coil_diag``, ``D`` = ``dcc_diag``, ``M`` = ``mm_diag``
2     ``kind`` as one hex digit
3     space
4–7   ``data`` as four hex digits, most significant first
8–9   CR, LF
====  =====================================================================

Frame 8N1: start bit 0, 8 data bits LSB first, stop bit 1; every bit lasts
``timing.UART_BIT_CYCLES`` clock cycles, the characters follow each other
without a gap.

Timing (D-049): in a cycle *k* in which the module is idle and at least one
input is valid, the event of the input with the highest priority
(``coil_diag``, ``dcc_diag``, ``mm_diag``) is taken; all other events of
cycle *k* are discarded. ``tx`` is a register: the start bit of the first
character is on ``tx`` from cycle *k* + 1. Every event offered from *k* + 1
up to and including the last cycle of the stop bit of LF is discarded; from
the following cycle the module is idle again.

Safe state after reset: idle, ``tx`` = 1. No source ever waits: the streams
are ``always_ready`` and an event that is not taken is simply dropped.
"""

from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.lib import wiring

from . import interfaces, timing

# ----------------------------------------------------------------------------
# Line format (D-049)
# ----------------------------------------------------------------------------

#: Characters of a line: source, kind, space, 4 data digits, CR, LF.
_CHAR_SOURCE = 0
_CHAR_KIND = 1
_CHAR_SPACE = 2
_CHAR_DATA_FIRST = 3  # data[15:12]; the next three characters follow down to data[3:0]
_CHAR_CR = 7
_CHAR_LF = 8
_LINE_CHARS = 9

#: Bits of one 8N1 character: start bit, 8 data bits, stop bit.
_DATA_BITS = 8
_FRAME_BITS = 1 + _DATA_BITS + 1
_START_BIT = 0  # 0 on the line
_STOP_BIT = _FRAME_BITS - 1  # 1 on the line

#: Number of hex digits of ``DiagEvent.data``.
_DATA_DIGITS = 4
_NIBBLE_BITS = 4

#: ASCII codes (ANSI X3.4).
_ASCII_SPACE = 0x20
_ASCII_CR = 0x0D
_ASCII_LF = 0x0A
_ASCII_ZERO = 0x30
_ASCII_UPPER_A = 0x41
_ASCII_C = 0x43
_ASCII_D = 0x44
_ASCII_M = 0x4D

#: Source of the event taken, stored to print the first character.
_SOURCE_COIL = 0
_SOURCE_DCC = 1
_SOURCE_MM = 2

_EVENT_LAYOUT = interfaces.DiagEvent.as_shape()

assert _CHAR_DATA_FIRST + _DATA_DIGITS == _CHAR_CR
assert _CHAR_LF + 1 == _LINE_CHARS


def _hex_digit(nibble):
    """ASCII code of ``nibble`` (4 bits) as an upper-case hex digit."""
    return Mux(nibble < 10, nibble + _ASCII_ZERO, nibble + (_ASCII_UPPER_A - 10))


class DiagUart(wiring.Component):
    """Diagnostic UART, one text line per event (Soll, D-021, D-049)."""

    def __init__(self):
        super().__init__(interfaces.DIAG_UART)

    def elaborate(self, platform):
        m = Module()

        # -------------------------------------------------------- state
        busy = Signal()
        source = Signal(range(_SOURCE_MM + 1))
        kind = Signal(interfaces.DiagKind.as_shape())
        data = Signal(_EVENT_LAYOUT.members["data"])
        char = Signal(range(_LINE_CHARS))
        bit = Signal(range(_FRAME_BITS))
        baud = Signal(range(timing.UART_BIT_CYCLES))

        # ------------------------------------------- the next bit on tx
        # tx is a register, so it is loaded with the bit that belongs to the
        # position the counters move to: at the end of a bit, or when a new
        # line is taken (then the start bit of the first character).
        last_bit = bit == _STOP_BIT
        next_char = Signal.like(char)
        next_bit = Signal.like(bit)
        m.d.comb += [
            next_char.eq(Mux(last_bit, char + 1, char)),
            next_bit.eq(Mux(last_bit, _START_BIT, bit + 1)),
        ]

        # Nibble shown by a hex character of next_char.
        nibble = Signal(_NIBBLE_BITS)
        with m.Switch(next_char):
            with m.Case(_CHAR_KIND):
                m.d.comb += nibble.eq(kind)
            for digit in range(_DATA_DIGITS):
                with m.Case(_CHAR_DATA_FIRST + digit):
                    shift = (_DATA_DIGITS - 1 - digit) * _NIBBLE_BITS
                    m.d.comb += nibble.eq(data[shift:shift + _NIBBLE_BITS])

        source_letter = Mux(
            source == _SOURCE_COIL,
            _ASCII_C,
            Mux(source == _SOURCE_DCC, _ASCII_D, _ASCII_M),
        )

        code = Signal(_DATA_BITS)
        with m.Switch(next_char):
            with m.Case(_CHAR_SOURCE):
                m.d.comb += code.eq(source_letter)
            with m.Case(_CHAR_SPACE):
                m.d.comb += code.eq(_ASCII_SPACE)
            with m.Case(_CHAR_CR):
                m.d.comb += code.eq(_ASCII_CR)
            with m.Case(_CHAR_LF):
                m.d.comb += code.eq(_ASCII_LF)
            with m.Default():
                m.d.comb += code.eq(_hex_digit(nibble))

        # 8N1 frame of the character, bit 0 (start bit) first.
        frame = Cat(Const(0, 1), code, Const(1, 1))
        next_tx = Signal()
        m.d.comb += next_tx.eq(frame.bit_select(next_bit, 1))

        # ----------------------------------------------- taking an event
        inputs = [
            (self.coil_diag, _SOURCE_COIL),
            (self.dcc_diag, _SOURCE_DCC),
            (self.mm_diag, _SOURCE_MM),
        ]

        with m.If(~busy):
            # Highest priority first: the first valid input wins (D-021).
            with m.If(self.coil_diag.valid | self.dcc_diag.valid | self.mm_diag.valid):
                m.d.sync += [
                    busy.eq(1),
                    char.eq(_CHAR_SOURCE),
                    bit.eq(_START_BIT),
                    baud.eq(0),
                    self.tx.eq(0),  # start bit of the first character from k + 1
                ]
            for index, (stream, source_code) in enumerate(inputs):
                higher_valid = Const(0, 1)
                for other, _ in inputs[:index]:
                    higher_valid = higher_valid | other.valid
                with m.If(stream.valid & ~higher_valid):
                    m.d.sync += [
                        source.eq(source_code),
                        kind.eq(stream.payload.kind),
                        data.eq(stream.payload.data),
                    ]

        # ----------------------------------------------- sending a line
        with m.Else():
            with m.If(baud == timing.UART_BIT_CYCLES - 1):
                m.d.sync += baud.eq(0)
                with m.If(last_bit & (char == _CHAR_LF)):
                    # End of the stop bit of LF: idle from the next cycle.
                    m.d.sync += [busy.eq(0), self.tx.eq(1)]
                with m.Else():
                    m.d.sync += [
                        char.eq(next_char),
                        bit.eq(next_bit),
                        self.tx.eq(next_tx),
                    ]
            with m.Else():
                m.d.sync += baud.eq(baud + 1)

        return m
