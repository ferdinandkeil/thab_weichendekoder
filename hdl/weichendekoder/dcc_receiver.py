# SPDX-License-Identifier: Apache-2.0
"""``DccReceiver``: DCC receiver for basic accessory packets and reset packets.

Interface and behaviour: ``interfaces.DCC_RECEIVER`` and ARCHITECTURE.md 5.2.

How it works, in plain words
----------------------------

1. **Half bits.** Every change of ``track`` ends a half bit. Its length is
   counted in clock cycles and, for long "0" halves, in ``tick_1us``. A half is
   a **"1" half** if it lasts ``DCC_ONE_HALF_MIN_CYCLES`` …
   ``DCC_ONE_HALF_MAX_CYCLES`` (52–64 µs), a **"0" half** if it lasts at least
   ``DCC_ZERO_HALF_MIN_CYCLES`` (90 µs) and at most ``DCC_ZERO_HALF_MAX_US``
   (10 000 µs, measured with ``tick_1us``), and **invalid** otherwise
   [RCN-210 5; S-9.1 Table 2.1]. Both polarities are treated alike.
2. **Searching for a packet.** Consecutive "1" halves are counted. When a "0"
   half follows at least ``2 × DCC_SYNC_BITS_MIN`` "1" halves (at least 10
   sync bits), and a second "0" half follows directly, this is the packet
   start bit [RCN-211 2]. From then on the packet **has started**. Anything
   else while searching (an invalid half, a "0" half after too few "1"
   halves, a single "0" half) only restarts the search and is **no error**
   (D-033): the MS2 puts MM and mfx signals between DCC packets.
3. **Bits.** After the start bit, two halves form one bit: two "1" halves
   are a "1", whatever the difference of their lengths (D-039, C1), two "0"
   halves are a "0". Eight bits form a byte (MSB first), the
   ninth bit is the separator: "0" = another byte follows, "1" = end bit
   [RCN-211 1.3, 2].
4. **End of a packet.** At the end bit the packet is complete. It is
   **correct** if it has at least 3 bytes and the XOR of all its bytes is 0
   [RCN-211 2]. Then ``debug.packet_ok`` strobes, whatever the packet type.
   Only two kinds of correct packet give a command:

   * a **basic accessory packet**: exactly 3 bytes, first byte ``10xx-xxxx``,
     second byte bit 7 = 1 [RCN-213 2.1; protocols.md 2.4, 2.5]. The 11-bit
     address A is A7–A2 = byte 1 bits 5–0, A10–A8 = byte 2 bits 6–4 inverted,
     A1–A0 = byte 2 bits 2–1. ``turnout`` = (A − 4) mod 2048 with
     ``dcc_offset`` = 0 and A with ``dcc_offset`` = 1 (D-033);
     ``activate`` = D (byte 2 bit 3), ``position`` = R (byte 2 bit 0);
   * a **reset packet** ``00 00 00``: a command with ``all_off`` = 1 and all
     other fields 0 (D-012).

   Every other correct packet (idle, locomotive, extended accessory, NOP,
   longer packets) gives no command.
5. **Errors** (D-033), only in a started packet: an invalid half → ``TIMING_ERR``; a "1" half and a "0" half in
   one bit, or an end bit after fewer than 3 bytes → ``FRAMING_ERR``; a wrong
   checksum → ``CHECKSUM_ERR``. Each error strobes ``debug.error`` once,
   emits one ``diag`` event and ends the packet; then the search restarts.
   S4: nothing but a correct packet ever gives a command.
6. **Next packet.** The run of consecutive valid "1" halves is counted also
   inside a packet (D-039, C3). After an error it is kept, so "1" halves that
   were read as data count towards the next preamble [RCN-211 6]; the half
   that caused the error counts only if it is a valid "1" half. After a
   correct packet the run is set to the end bit only (2 halves): the end bit
   may count as the first sync bit of the next packet [RCN-211 2 item 6],
   the "1" bits of its checksum never count.

Outputs
-------

* ``cmd``: one element (``valid`` for one clock cycle) per command, in the
  clock cycle of the edge that ends the end bit.
* ``debug.bit``: one strobe per bit of a started packet, from the start bit
  to the end bit. Sync bits give no strobe, because their pairing into bits is
  only known once the start bit arrives.
* ``debug.packet_ok``: one strobe per correct packet of any type.
* ``debug.error``: one strobe per error as in item 5.
* ``diag``: ``PACKET_OK`` with the command in ``data`` together with every
  ``cmd`` element; one error event together with every ``debug.error``.

Safe state after reset: no packet has started, the half-bit counters are
saturated (so the first half after reset is invalid and only restarts the
search); no command, no strobe, no event.
"""

from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.lib import wiring

from . import interfaces, timing
from .interfaces import DiagKind, Protocol

# Packet structure [RCN-211 1.3, 2]: 8 data bits and one separator per byte.
_BITS_PER_BYTE = 8
_BIT_SLOTS = _BITS_PER_BYTE + 1
_MIN_BYTES = 3
# Basic accessory packet [RCN-213 2.1]: first byte 10xx-xxxx, second byte bit 7 = 1.
_ACC_PREFIX = 0b10
# Turnout numbers are 11 bits wide (``AccessoryCommand.turnout``).
_TURNOUT_BITS = 11
# Address of MS2 turnout 1 (A = n + 3, ``turnout`` = n − 1, D-033).
_MS2_FIRST_ADDRESS = 4


class DccReceiver(wiring.Component):
    """DCC receiver for basic accessory packets and reset packets."""

    def __init__(self):
        super().__init__(interfaces.DCC_RECEIVER)

    def elaborate(self, platform):
        m = Module()

        one_min = timing.DCC_ONE_HALF_MIN_CYCLES
        one_max = timing.DCC_ONE_HALF_MAX_CYCLES
        zero_min = timing.DCC_ZERO_HALF_MIN_CYCLES
        zero_max_us = timing.DCC_ZERO_HALF_MAX_US
        sync_halves = 2 * timing.DCC_SYNC_BITS_MIN

        # ---------------------------------------------------------- half bits
        prev = Signal()
        edge = Signal()
        m.d.sync += prev.eq(self.track)
        m.d.comb += edge.eq(self.track != prev)

        # Clock cycles since the last edge, saturating at ``zero_min`` (any
        # longer half is a "0" candidate; its upper limit is checked in µs).
        cycles = Signal(range(zero_min + 1), init=zero_min)
        # tick_1us strobes since the last edge, saturating one above the limit.
        micros = Signal(range(zero_max_us + 2), init=zero_max_us + 1)

        with m.If(edge):
            m.d.sync += [cycles.eq(1), micros.eq(0)]
        with m.Else():
            with m.If(cycles != zero_min):
                m.d.sync += cycles.eq(cycles + 1)
            with m.If(self.tick_1us & (micros != zero_max_us + 1)):
                m.d.sync += micros.eq(micros + 1)

        is_one = Signal()
        is_zero = Signal()
        m.d.comb += [
            is_one.eq((cycles >= one_min) & (cycles <= one_max)),
            is_zero.eq((cycles == zero_min) & (micros <= zero_max_us)),
        ]

        # ------------------------------------------------------------ search
        # Unbroken run of valid "1" halves ending at the current half,
        # saturating at sync_halves; counted also inside a packet (D-039, C3).
        ones = Signal(range(sync_halves + 1))
        # 0 = searching, 1 = first half of the start bit seen, 2 = in a packet.
        state = Signal(range(3))
        SEARCH, START, PACKET = 0, 1, 2

        # ------------------------------------------------------------ packet
        first_half = Signal()  # 1 while waiting for the second half of a bit
        first_is_one = Signal()
        slot = Signal(range(_BIT_SLOTS))  # bit position within the byte, 8 = separator
        shift = Signal(_BITS_PER_BYTE)
        xor = Signal(_BITS_PER_BYTE)
        nbytes = Signal(range(_MIN_BYTES + 2))  # saturating: 4 means "more than 3"
        byte1 = Signal(_BITS_PER_BYTE)
        byte2 = Signal(_BITS_PER_BYTE)

        # Strobes of this cycle (combinational, one cycle at an edge).
        bit_strobe = Signal()
        ok_strobe = Signal()
        err_kind = Signal(DiagKind)
        err_strobe = Signal()
        cmd_strobe = Signal()

        bit_value = Signal()
        m.d.comb += bit_value.eq(first_is_one)

        def fail(kind):
            # The run of "1" halves is kept (D-039, C3).
            m.d.comb += [err_strobe.eq(1), err_kind.eq(kind)]
            m.d.sync += state.eq(SEARCH)

        with m.If(edge):
            with m.Switch(state):
                with m.Case(SEARCH):
                    with m.If(is_one):
                        with m.If(ones != sync_halves):
                            m.d.sync += ones.eq(ones + 1)
                    with m.Elif(is_zero & (ones == sync_halves)):
                        m.d.sync += [state.eq(START), ones.eq(0)]
                    with m.Else():
                        m.d.sync += ones.eq(0)

                with m.Case(START):
                    with m.If(is_zero):
                        # Start bit complete: the packet has started.
                        m.d.comb += bit_strobe.eq(1)
                        m.d.sync += [
                            state.eq(PACKET),
                            first_half.eq(1),
                            slot.eq(0),
                            xor.eq(0),
                            nbytes.eq(0),
                        ]
                    with m.Else():
                        m.d.sync += [state.eq(SEARCH), ones.eq(Mux(is_one, 1, 0))]

                with m.Case(PACKET):
                    # Run of "1" halves (D-039, C3); a correct end bit below
                    # sets it to 2.
                    with m.If(~is_one):
                        m.d.sync += ones.eq(0)
                    with m.Elif(ones != sync_halves):
                        m.d.sync += ones.eq(ones + 1)
                    with m.If(~is_one & ~is_zero):
                        fail(DiagKind.TIMING_ERR)
                    with m.Elif(first_half):
                        m.d.sync += [
                            first_half.eq(0),
                            first_is_one.eq(is_one),
                        ]
                    with m.Elif(first_is_one != is_one):
                        fail(DiagKind.FRAMING_ERR)
                    with m.Else():
                        # A complete bit with value ``bit_value``.
                        m.d.comb += bit_strobe.eq(1)
                        m.d.sync += first_half.eq(1)
                        with m.If(slot != _BITS_PER_BYTE):
                            m.d.sync += [
                                shift.eq(Cat(bit_value, shift[:-1])),
                                slot.eq(slot + 1),
                            ]
                        with m.Else():
                            # Separator: the byte in ``shift`` is complete.
                            m.d.sync += slot.eq(0)
                            with m.If(nbytes != _MIN_BYTES + 1):
                                m.d.sync += nbytes.eq(nbytes + 1)
                            with m.If(nbytes == 0):
                                m.d.sync += byte1.eq(shift)
                            with m.If(nbytes == 1):
                                m.d.sync += byte2.eq(shift)
                            with m.If(bit_value == 0):
                                m.d.sync += xor.eq(xor ^ shift)
                            with m.Else():
                                # End bit: the packet is complete.
                                with m.If(nbytes < _MIN_BYTES - 1):
                                    fail(DiagKind.FRAMING_ERR)
                                with m.Elif((xor ^ shift) != 0):
                                    fail(DiagKind.CHECKSUM_ERR)
                                with m.Else():
                                    m.d.comb += ok_strobe.eq(1)
                                    m.d.comb += cmd_strobe.eq(nbytes == _MIN_BYTES - 1)
                                    # The end bit counts as the first sync bit.
                                    m.d.sync += [state.eq(SEARCH), ones.eq(2)]

        # ----------------------------------------------------------- command
        # At the end bit, ``byte1`` and ``byte2`` hold the first two bytes of a
        # 3-byte packet (the third is the checksum).
        is_reset = (byte1 == 0) & (byte2 == 0)
        is_basic = (byte1[6:8] == _ACC_PREFIX) & byte2[7]
        address = Signal(_TURNOUT_BITS)
        m.d.comb += address.eq(Cat(byte2[1:3], byte1[0:6], ~byte2[4:7]))
        turnout = Signal(_TURNOUT_BITS)
        m.d.comb += turnout.eq(Mux(self.dcc_offset, address,
                                   (address - _MS2_FIRST_ADDRESS)[:_TURNOUT_BITS]))

        give_cmd = Signal()
        m.d.comb += give_cmd.eq(cmd_strobe & (is_reset | is_basic))

        payload = self.cmd.payload
        m.d.comb += [
            self.cmd.valid.eq(give_cmd),
            payload.proto.eq(Protocol.DCC),
            payload.turnout.eq(Mux(is_reset, 0, turnout)),
            payload.position.eq(~is_reset & byte2[0]),
            payload.activate.eq(~is_reset & byte2[3]),
            payload.all_off.eq(is_reset),
        ]

        # ------------------------------------------------- debug and diag
        m.d.comb += [
            self.debug.bit.eq(bit_strobe),
            self.debug.packet_ok.eq(ok_strobe),
            self.debug.error.eq(err_strobe),
        ]

        diag = self.diag.payload
        m.d.comb += [
            self.diag.valid.eq(give_cmd | err_strobe),
            diag.proto.eq(Protocol.DCC),
            diag.kind.eq(Mux(err_strobe, err_kind, DiagKind.PACKET_OK)),
            diag.data.eq(Mux(err_strobe, Const(0, 16),
                             Cat(payload.turnout, payload.position, payload.activate,
                                 payload.all_off, Const(0, 2)))),
        ]

        return m
