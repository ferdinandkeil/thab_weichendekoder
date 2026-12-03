# SPDX-License-Identifier: Apache-2.0
"""Interfaces of all modules (the contract, ARCHITECTURE.md section 5).

This file defines every data type passed between modules and the signature of
every module. A module implements exactly its signature from here and talks to
other modules only through it (CLAUDE.md). Changes need a separate pull
request without implementation code and approval by Prof. Keil (CODEOWNERS).

Conventions (ARCHITECTURE.md 4.3):

* All streams are ``always_ready``: a sink takes every element in the cycle it
  is offered, so a sender is never blocked. An element is one cycle with
  ``valid = 1``.
* Layouts list their fields from the least significant bit upwards
  (``amaranth.lib.data.StructLayout`` order).
* All units of time are given in the field names or docstrings; the values
  belong in ``timing.py``.
"""

from amaranth.lib import data, enum, stream, wiring
from amaranth.lib.wiring import In, Out

from . import timing

__all__ = [
    "Protocol",
    "DiagKind",
    "LedMode",
    "AccessoryCommand",
    "LocalCommand",
    "DiagEvent",
    "ReceiverDebug",
    "Config",
    "ConfigWord",
    "CONFIG_MAGIC",
    "CONFIG_WORD_BITS",
    "CONFIG_DEFAULT",
    "COIL_COUNT",
    "TURNOUTS_PER_BLOCK",
    "CommandStream",
    "LocalStream",
    "DiagStream",
    "TICK_GEN",
    "INPUT_SYNC",
    "DCC_RECEIVER",
    "MM_RECEIVER",
    "PROTOCOL_MUX",
    "STATUS_LED",
    "ADDRESS_FILTER",
    "COIL_SEQUENCER",
    "SHIFT_OUT",
    "DEBUG_MUX",
    "DIAG_UART",
    "CONFIG_SPI",
    "TOP",
]


# --------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------


class Protocol(enum.Enum, shape=1):
    """Track format a command was received in."""

    DCC = 0
    MM = 1


class DiagKind(enum.Enum, shape=4):
    """Kind of a diagnostic event (``DiagEvent.kind``); values 5–15 are reserved."""

    #: A turnout command was received. ``data``: see ``DiagEvent``.
    PACKET_OK = 0
    #: A complete packet had a wrong checksum (DCC) or two different copies (MM).
    CHECKSUM_ERR = 1
    #: The bit sequence did not match the packet structure.
    FRAMING_ERR = 2
    #: A half bit or pulse was outside the accepted time window.
    #: All three error kinds occur only in a packet that had started, together
    #: with ``ReceiverDebug.error`` (D-033).
    TIMING_ERR = 3
    #: ``CoilSequencer`` switched a coil off at ``MAX_PULSE_MS`` (S2). ``data[3:0]``: coil.
    COIL_TIMEOUT = 4


class LedMode(enum.Enum, shape=2):
    """What the status LED ``uo_out[3]`` shows (D-020)."""

    #: Every received turnout command, any address (default after reset).
    COMMAND = 0
    #: A coil is on.
    COIL = 1
    #: Every packet without error, including locomotive and idle packets.
    PACKET = 2
    #: A receive error (checksum, framing or timing) in a packet that had
    #: started; a signal in another format or without a preamble is no error
    #: (D-033).
    ERROR = 3


# --------------------------------------------------------------------------
# Data types
# --------------------------------------------------------------------------

#: Number of turnouts per decoder block and coils (two per turnout).
TURNOUTS_PER_BLOCK = 8
COIL_COUNT = 2 * TURNOUTS_PER_BLOCK


class AccessoryCommand(data.Struct):
    """A turnout command received on the track (output of the receivers).

    ``turnout`` is the turnout number as shown on the MS2, minus 1. The
    receivers convert the packet address (DCC: depending on ``dcc_offset``,
    0: ``turnout`` = (A - 4) mod 2048, 1: ``turnout`` = A, D-033).
    ``position``: 0 = round/diverging (red button), 1 = straight (green button).
    ``activate``: 1 = switch the coil on, 0 = off command (ends the running
    pulse if the turnout is in this decoder's block, D-014).
    ``all_off``: 1 = switch off the running coil regardless of address (DCC
    reset packet, D-012); ``turnout``, ``position`` and ``activate`` are then 0.
    """

    proto: Protocol
    turnout: 11
    position: 1
    activate: 1
    all_off: 1


class LocalCommand(data.Struct):
    """A command for one turnout of this decoder (output of ``AddressFilter``).

    ``index`` is the local turnout 0–7; the other fields as in
    ``AccessoryCommand``. With ``all_off = 1``, ``index``, ``position`` and
    ``activate`` are 0.
    """

    index: 3
    position: 1
    activate: 1
    all_off: 1


class DiagEvent(data.Struct):
    """A diagnostic event for ``DiagUart`` (D-021).

    ``data`` depends on ``kind``:

    * ``PACKET_OK``: bits 10–0 turnout, 11 position, 12 activate, 13 all_off,
      15–14 zero (same order as ``AccessoryCommand`` without ``proto``).
    * ``COIL_TIMEOUT``: bits 3–0 coil number (see ``COIL_SEQUENCER``), rest zero.
    * all other kinds: zero.
    """

    kind: DiagKind
    proto: Protocol
    data: 16


class ReceiverDebug(data.Struct):
    """Debug signals of a receiver, on ``uio[1..3]`` (D-019).

    Each bit is a strobe, high for exactly one clock cycle per event.
    """

    #: A bit (DCC) or position (MM) was decoded.
    bit: 1
    #: A complete packet without error, of any type (locomotive, idle, accessory, ...).
    packet_ok: 1
    #: A receive error: checksum, framing or timing, only in a packet that had
    #: started (DCC: after preamble and start bit). A signal in another format
    #: or without a preamble is no error (D-033).
    error: 1


class Config(data.Struct):
    """Validated configuration from ``ConfigSpi`` (D-017).

    Every field is always inside its valid range; after reset all fields hold
    their default (``CONFIG_DEFAULT``).
    """

    #: ``PULSE_MS`` in units of ``timing.CONFIG_TIME_STEP_MS``.
    pulse_len: 7
    #: ``REPEAT_WINDOW_MS`` in units of ``timing.CONFIG_TIME_STEP_MS``.
    repeat_window: 6
    #: Glitch filter length in clock cycles (0 = no filter).
    glitch_cycles: 4
    #: Status LED mode.
    led_mode: LedMode


class ConfigWord(data.Struct):
    """The 24-bit SPI configuration word as received, MSB first (D-017).

    Bit 23 is the first bit on the wire. Field order here is from bit 0 up.
    """

    reserved: 1  # bit 0, must be 0
    led_mode: 2  # bits 2–1
    glitch_cycles: 4  # bits 6–3
    repeat_window: 6  # bits 12–7
    pulse_len: 7  # bits 19–13
    magic: 4  # bits 23–20


#: Magic code in ``ConfigWord.magic`` (D-017).
CONFIG_MAGIC = 0b1101
#: Exact number of bits of a configuration word.
CONFIG_WORD_BITS = 24

#: Defaults of ``Config`` after reset (D-016, D-017, D-018, D-020).
CONFIG_DEFAULT = {
    "pulse_len": timing.PULSE_MS_DEFAULT // timing.CONFIG_TIME_STEP_MS,
    "repeat_window": timing.REPEAT_WINDOW_MS_DEFAULT // timing.CONFIG_TIME_STEP_MS,
    "glitch_cycles": timing.GLITCH_CYCLES_DEFAULT,
    "led_mode": LedMode.COMMAND,
}


# --------------------------------------------------------------------------
# Streams
# --------------------------------------------------------------------------

#: Turnout commands from the receivers (``always_ready``, ARCHITECTURE.md 4.3).
CommandStream = stream.Signature(AccessoryCommand, always_ready=True)
#: Commands for this decoder's turnouts.
LocalStream = stream.Signature(LocalCommand, always_ready=True)
#: Diagnostic events.
DiagStream = stream.Signature(DiagEvent, always_ready=True)


# --------------------------------------------------------------------------
# Module signatures (ARCHITECTURE.md 5.2)
# --------------------------------------------------------------------------

#: Time base. Each tick is high for exactly one clock cycle; every ``tick_1ms``
#: coincides with a ``tick_1us``.
TICK_GEN = wiring.Signature({
    "tick_1us": Out(1),
    "tick_1ms": Out(1),
})

#: Synchroniser and glitch filter for the track input ``ui_in[0]``.
#: ``track`` = inverted ``raw`` (1 = optocoupler conducting), after two
#: flip-flops; a change is passed on only after it has been stable for
#: ``glitch_cycles`` clock cycles.
INPUT_SYNC = wiring.Signature({
    "raw": In(1),
    "glitch_cycles": In(4),
    "track": Out(1),
})

#: DCC receiver: basic accessory packets and reset packets only.
DCC_RECEIVER = wiring.Signature({
    "track": In(1),
    "tick_1us": In(1),
    "dcc_offset": In(1),
    "cmd": Out(CommandStream),
    "debug": Out(ReceiverDebug),
    "diag": Out(DiagStream),
})

#: MM receiver (Soll): solenoid packets only; silent while ``mm_enable = 0``.
MM_RECEIVER = wiring.Signature({
    "track": In(1),
    "tick_1us": In(1),
    "mm_enable": In(1),
    "cmd": Out(CommandStream),
    "debug": Out(ReceiverDebug),
    "diag": Out(DiagStream),
})

#: Merges both receivers and discards repetitions (D-018). If both inputs are
#: valid in the same cycle, ``dcc_cmd`` is taken and ``mm_cmd`` discarded.
#: ``repeat_window`` in units of ``timing.CONFIG_TIME_STEP_MS``; a value
#: outside the valid range (0) acts like the default (D-025).
PROTOCOL_MUX = wiring.Signature({
    "dcc_cmd": In(CommandStream),
    "mm_cmd": In(CommandStream),
    "tick_1ms": In(1),
    "repeat_window": In(6),
    "cmd": Out(CommandStream),
})

#: Status LED (D-020). Passes ``cmd_in`` to ``cmd_out`` unchanged and without
#: delay, in every LED mode (it is in the command path, D-025);
#: ``coil_active`` from ``CoilSequencer``; ``debug`` from ``DebugMux``. In mode
#: ``COMMAND`` every element of ``cmd_in`` counts, including ``all_off``.
STATUS_LED = wiring.Signature({
    "cmd_in": In(CommandStream),
    "cmd_out": Out(CommandStream),
    "coil_active": In(1),
    "debug": In(ReceiverDebug),
    "tick_1ms": In(1),
    "led_mode": In(LedMode),
    "led": Out(1),
})

#: Forwards commands for turnouts ``block × 8`` to ``block × 8 + 7`` as local
#: commands, and every command with ``all_off = 1``.
ADDRESS_FILTER = wiring.Signature({
    "cmd": In(CommandStream),
    "block": In(6),
    "local": Out(LocalStream),
})

#: Coil control (S1, S2, S3, D-013 to D-016). ``coils[2 × index + position]``
#: is the coil of local turnout ``index`` and ``position``; at most one bit is
#: 1. ``active`` = 1 while a coil is on. ``pulse_len`` in units of
#: ``timing.CONFIG_TIME_STEP_MS``, taken over at the start of a pulse; a value
#: outside the valid range acts like the default (D-025). The hard limit
#: ``MAX_PULSE_MS`` is counted in clock cycles, independent of ``tick_1ms``
#: (D-024); the count starts when a coil is switched on and is not restarted
#: while the same coil stays on (D-026).
COIL_SEQUENCER = wiring.Signature({
    "local": In(LocalStream),
    "tick_1ms": In(1),
    "pulse_len": In(7),
    "coils": Out(COIL_COUNT),
    "active": Out(1),
    "diag": Out(DiagStream),
})

#: Drives two chained 74HCT595 and the direct coil pins (D-023).
#:
#: * A transfer takes a snapshot of ``coils`` and shifts it, ``coils[15]``
#:   first, then pulses ``sr_latch``; so ``coils[0]`` ends up at output QA of
#:   the first 595 and ``coils[15]`` at QH of the second. The 595 takes data on
#:   the rising edge of ``sr_clk`` and copies it to its outputs on the rising
#:   edge of ``sr_latch``.
#: * A transfer starts after reset, at every ``tick_1ms`` (refresh for the
#:   external watchdog) and whenever ``coils`` differs from the last latched
#:   snapshot, also if it changed during a transfer.
#: * ``direct`` = bits 3–0 of the latched snapshot (``direct[0]`` = coil 0 =
#:   turnout 0 round, on ``uo_out[4]``). It changes in the same clock cycle as
#:   ``sr_latch`` rises, so the direct pins and the 595 outputs switch
#:   together (S1).
#: * Each ``sr_clk`` phase lasts ``timing.SR_CLK_PHASE_CYCLES`` clock cycles.
SHIFT_OUT = wiring.Signature({
    "coils": In(COIL_COUNT),
    "tick_1ms": In(1),
    "sr_data": Out(1),
    "sr_clk": Out(1),
    "sr_latch": Out(1),
    "direct": Out(4),
})

#: Selects the receiver whose debug signals go to ``uio[1..3]`` and to
#: ``StatusLed`` (D-019): ``select_mm`` = 1 shows MM, 0 shows DCC.
DEBUG_MUX = wiring.Signature({
    "dcc_debug": In(ReceiverDebug),
    "mm_debug": In(ReceiverDebug),
    "select_mm": In(1),
    "debug": Out(ReceiverDebug),
})

#: Diagnostic UART (Soll), 8N1 at ``timing.UART_BAUD``, one text line per
#: event (D-021). Priority: ``coil_diag``, then ``dcc_diag``, then ``mm_diag``.
#: ``tx`` is 1 while idle.
DIAG_UART = wiring.Signature({
    "coil_diag": In(DiagStream),
    "dcc_diag": In(DiagStream),
    "mm_diag": In(DiagStream),
    "tx": Out(1, init=1),
})

#: Configuration via SPI from the demo board's RP2350 (D-017). Mode 0, MSB
#: first, ``cs_n`` active low. The raw pins are synchronised inside; the
#: synchroniser of ``cs_n`` is 1 (inactive) after reset, so the release of
#: reset never looks like a CS edge (D-025).
CONFIG_SPI = wiring.Signature({
    "sck": In(1),
    "mosi": In(1),
    "cs_n": In(1),
    "config": Out(Config, init=CONFIG_DEFAULT),
})

#: Tiny Tapeout user module interface (fixed by Tiny Tapeout).
TOP = wiring.Signature({
    "ui_in": In(8),  # dedicated inputs
    "uo_out": Out(8),  # dedicated outputs
    "uio_in": In(8),  # bidirectional pins: input path
    "uio_out": Out(8),  # bidirectional pins: output path
    "uio_oe": Out(8),  # bidirectional pins: output enable (1 = output)
    "ena": In(1),  # high while the design is selected
    "clk": In(1),  # clock
    "rst_n": In(1),  # reset, active low
})
