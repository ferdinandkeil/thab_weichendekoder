# SPDX-License-Identifier: Apache-2.0
"""Time constants of the design (the contract, ARCHITECTURE.md 4.2).

All times used by any module come from here, either directly or through the
strobes of ``TickGen``. Modules contain no time values as numbers. Values in
clock cycles are derived from ``F_CLK_HZ``; every derived value is checked to
be exact, so a change of ``F_CLK_HZ`` that does not divide fails at import.
The one exception is ``UART_BIT_CYCLES``: a baud rate rarely divides the
clock, so it is rounded and its error is checked against
``UART_BAUD_ERROR_MAX`` at import instead (D-025).

Each value names its source: a standard (see ``docs/protocols.md`` for the
references) or a decision in ``docs/decisions.md``.

Changes need a separate pull request without implementation code and
approval by Prof. Keil (CODEOWNERS).
"""

__all__ = [
    "F_CLK_HZ",
    "us_to_cycles",
    "TICK_1US_CYCLES",
    "TICK_1MS_TICKS_1US",
    "DCC_ONE_HALF_MIN_US",
    "DCC_ONE_HALF_MAX_US",
    "DCC_ZERO_HALF_MIN_US",
    "DCC_ZERO_HALF_MAX_US",
    "DCC_ONE_HALF_MIN_CYCLES",
    "DCC_ONE_HALF_MAX_CYCLES",
    "DCC_ZERO_HALF_MIN_CYCLES",
    "DCC_SYNC_BITS_MIN",
    "MM_SOLENOID_PULSE_US",
    "MM_LOCO_PULSE_US",
    "MM_SHORT_HIGH_EIGHTHS",
    "MM_LONG_HIGH_EIGHTHS",
    "MM_PERIOD_MIN_US",
    "MM_PERIOD_MAX_US",
    "MM_SHORT_PART_MIN_US",
    "MM_SHORT_PART_MAX_US",
    "MM_LONG_PART_MIN_US",
    "MM_LONG_PART_MAX_US",
    "MM_PAUSE_MIN_US",
    "MM_COPY_GAP_MAX_US",
    "MM_PERIOD_MIN_CYCLES",
    "MM_PERIOD_MAX_CYCLES",
    "MM_SHORT_PART_MIN_CYCLES",
    "MM_SHORT_PART_MAX_CYCLES",
    "MM_LONG_PART_MIN_CYCLES",
    "MM_LONG_PART_MAX_CYCLES",
    "MM_PAUSE_MIN_CYCLES",
    "CONFIG_TIME_STEP_MS",
    "PULSE_MS_DEFAULT",
    "PULSE_MS_MIN",
    "PULSE_MS_MAX",
    "MAX_PULSE_MS",
    "MAX_PULSE_CYCLES",
    "REPEAT_WINDOW_MS_DEFAULT",
    "REPEAT_WINDOW_MS_MIN",
    "REPEAT_WINDOW_MS_MAX",
    "GLITCH_US_DEFAULT",
    "GLITCH_CYCLES_DEFAULT",
    "GLITCH_CYCLES_MAX",
    "LED_BLINK_MS",
    "UART_BAUD",
    "UART_BIT_CYCLES",
    "UART_BAUD_ERROR_MAX",
    "SPI_SCK_MAX_HZ",
    "SR_CLK_PHASE_CYCLES",
    "SR_TRANSFER_CYCLES_MAX",
    "SR_REFRESH_MS",
]


def _exact(numerator: int, denominator: int, what: str) -> int:
    """Return numerator / denominator, which must divide without remainder."""
    if numerator % denominator:
        raise ValueError(f"{what} is not a whole number of clock cycles at {F_CLK_HZ} Hz")
    return numerator // denominator


# --------------------------------------------------------------------------
# Clock (D-011)
# --------------------------------------------------------------------------

#: Clock frequency of the ``sync`` domain, supplied by the demo board.
F_CLK_HZ = 2_000_000


def us_to_cycles(us: int) -> int:
    """Number of clock cycles in ``us`` microseconds (must be exact)."""
    return _exact(us * F_CLK_HZ, 1_000_000, f"{us} µs")


# --------------------------------------------------------------------------
# TickGen (ARCHITECTURE.md 4.2)
# --------------------------------------------------------------------------

#: Clock cycles between two ``tick_1us`` strobes.
TICK_1US_CYCLES = us_to_cycles(1)
#: ``tick_1us`` strobes between two ``tick_1ms`` strobes.
TICK_1MS_TICKS_1US = 1000


# --------------------------------------------------------------------------
# DCC half bits, decoder acceptance ranges (docs/protocols.md 2.1)
# --------------------------------------------------------------------------

#: "1" half bit, shortest accepted [RCN-210 5; S-9.1 Table 2.1 tr1].
DCC_ONE_HALF_MIN_US = 52
#: "1" half bit, longest accepted [RCN-210 5; S-9.1 Table 2.1 tr1].
DCC_ONE_HALF_MAX_US = 64
# No limit for the difference between the two halves of a "1": RCN-210 2.1
# requires accepting every half of 52–64 µs (D-039).
#: "0" half bit, shortest accepted [RCN-210 5; S-9.1 Table 2.1 tr0].
DCC_ZERO_HALF_MIN_US = 90
#: "0" half bit, longest accepted, including stretched zeros
#: [RCN-210 5; S-9.1 Table 2.1 tr0]. Measured with ``tick_1us``.
DCC_ZERO_HALF_MAX_US = 10_000

DCC_ONE_HALF_MIN_CYCLES = us_to_cycles(DCC_ONE_HALF_MIN_US)
DCC_ONE_HALF_MAX_CYCLES = us_to_cycles(DCC_ONE_HALF_MAX_US)
DCC_ZERO_HALF_MIN_CYCLES = us_to_cycles(DCC_ZERO_HALF_MIN_US)

#: Fewest sync bits that start a packet. A decoder must accept ≥ 12 and must
#: not accept fewer than 10 [RCN-211 2 item 1; S-9.2]; 10 is the most tolerant
#: compliant value (not a time; kept here with the other DCC limits).
DCC_SYNC_BITS_MIN = 10


# --------------------------------------------------------------------------
# MM nominal values, secondary sources (docs/protocols.md 3.1)
# --------------------------------------------------------------------------

#: Duration of one pulse in solenoid packets [Scorzoni Definitions].
MM_SOLENOID_PULSE_US = 104
#: Duration of one pulse in locomotive packets [Scorzoni Definitions].
MM_LOCO_PULSE_US = 208
#: High time of a short pulse in eighths of the pulse duration [Scorzoni Definitions].
MM_SHORT_HIGH_EIGHTHS = 1
#: High time of a long pulse in eighths of the pulse duration [Scorzoni Definitions].
MM_LONG_HIGH_EIGHTHS = 7


# --------------------------------------------------------------------------
# MM acceptance windows for solenoid packets (D-045; measured values in
# docs/protocols.md 3.4, other signals on the track in section 4)
#
# Before every packet the track holds a rest level for at least
# MM_PAUSE_MIN_US. A pulse starts when the track leaves the rest level; its
# "away part" lasts until the track returns, its "back part" until the next
# pulse starts. Polarity does not matter (D-045).
# --------------------------------------------------------------------------

#: Pulse period, start to start of consecutive pulses of one packet. Measured
#: 103.44–103.94 µs; MM locomotive pulses (204.19 µs and more) are outside.
MM_PERIOD_MIN_US = 94
MM_PERIOD_MAX_US = 114
#: The shorter part of pulses 1–17 (the away part of a short pulse, the back
#: part of a long one) and the away part of a short 18th pulse. Measured
#: 12.78–13.15 µs. The lower limit lies about midway to the 3.8 µs pulses of
#: section 4; the upper limit rejects mfx and DCC parts (48.6 µs and more).
MM_SHORT_PART_MIN_US = 8
MM_SHORT_PART_MAX_US = 39
#: The away part of a long 18th pulse, whose back part runs into the pause
#: and cannot be measured: the period window minus the shorter-part window.
#: Measured 90.52–90.94 µs.
MM_LONG_PART_MIN_US = MM_PERIOD_MIN_US - MM_SHORT_PART_MAX_US
MM_LONG_PART_MAX_US = MM_PERIOD_MAX_US - MM_SHORT_PART_MIN_US
#: Shortest rest before a packet, and shortest time from the start of the
#: 18th pulse to the start of any further pulse. Measured: the next pulse
#: starts 849.5 µs or more after the start of the 18th; the longest away part
#: inside a packet is below 91 µs.
MM_PAUSE_MIN_US = 300
#: Longest time from the start of the 18th pulse of a packet to the start of
#: the first pulse of its copy. Measured 849.5–850.8 µs (t1) and
#: 1597.5–1598.8 µs between double packets (t2); the next command started
#: 3093.5 µs or more after the last packet of a command. Measured with
#: ``tick_1us`` (ARCHITECTURE.md 4.2), resolution 1 µs.
MM_COPY_GAP_MAX_US = 2000

MM_PERIOD_MIN_CYCLES = us_to_cycles(MM_PERIOD_MIN_US)
MM_PERIOD_MAX_CYCLES = us_to_cycles(MM_PERIOD_MAX_US)
MM_SHORT_PART_MIN_CYCLES = us_to_cycles(MM_SHORT_PART_MIN_US)
MM_SHORT_PART_MAX_CYCLES = us_to_cycles(MM_SHORT_PART_MAX_US)
MM_LONG_PART_MIN_CYCLES = us_to_cycles(MM_LONG_PART_MIN_US)
MM_LONG_PART_MAX_CYCLES = us_to_cycles(MM_LONG_PART_MAX_US)
MM_PAUSE_MIN_CYCLES = us_to_cycles(MM_PAUSE_MIN_US)


# --------------------------------------------------------------------------
# Coil and repetition times (D-016, D-017, D-018)
# --------------------------------------------------------------------------

#: Step of the configurable times in ``Config`` (D-017).
CONFIG_TIME_STEP_MS = 10

#: Pulse duration after reset (D-016).
PULSE_MS_DEFAULT = 250
#: Range of ``PULSE_MS`` settable via SPI (D-016).
PULSE_MS_MIN = 50
PULSE_MS_MAX = 1000
#: Hard limit of every coil pulse, not configurable (S2, D-016).
MAX_PULSE_MS = 1200
#: The same limit in clock cycles. ``CoilSequencer`` counts it directly from
#: the clock, not from ``tick_1ms``, so a fault in ``TickGen`` cannot disable
#: both the normal switch-off and the hard limit (D-024).
MAX_PULSE_CYCLES = us_to_cycles(MAX_PULSE_MS * 1000)

#: Repetition window after reset (D-018).
REPEAT_WINDOW_MS_DEFAULT = 100
#: Range of ``REPEAT_WINDOW_MS`` settable via SPI (D-017).
REPEAT_WINDOW_MS_MIN = 10
REPEAT_WINDOW_MS_MAX = 630


# --------------------------------------------------------------------------
# Glitch filter of InputSync (D-017)
# --------------------------------------------------------------------------

#: Glitch filter length after reset (D-017).
GLITCH_US_DEFAULT = 2
GLITCH_CYCLES_DEFAULT = us_to_cycles(GLITCH_US_DEFAULT)
#: Largest settable glitch filter length (4-bit field, D-017).
GLITCH_CYCLES_MAX = 15


# --------------------------------------------------------------------------
# Status LED (D-020)
# --------------------------------------------------------------------------

#: Shortest time the LED stays on after an event in modes 0, 2 and 3.
LED_BLINK_MS = 200


# --------------------------------------------------------------------------
# Diagnostic UART (Soll)
# --------------------------------------------------------------------------

#: Baud rate of ``DiagUart``, 8N1.
UART_BAUD = 19_200
#: Clock cycles per UART bit, rounded to the nearest whole cycle (the only
#: rounded value in this file, D-025).
UART_BIT_CYCLES = round(F_CLK_HZ / UART_BAUD)
#: Largest allowed relative deviation of the real baud rate (D-025).
UART_BAUD_ERROR_MAX = 0.01


def _check_baud(f_clk_hz: int, baud: int, bit_cycles: int, error_max: float) -> None:
    """Fail if ``bit_cycles`` gives a baud rate more than ``error_max`` off."""
    error = abs(f_clk_hz / bit_cycles - baud) / baud
    if error > error_max:
        raise ValueError(f"UART baud error {error:.2%} exceeds {error_max:.0%}")


_check_baud(F_CLK_HZ, UART_BAUD, UART_BIT_CYCLES, UART_BAUD_ERROR_MAX)


# --------------------------------------------------------------------------
# SPI configuration (D-017)
# --------------------------------------------------------------------------

#: Highest SCK frequency the RP2350 may use (at most this value). SCK is
#: sampled in the ``sync`` domain through two flip-flops and an edge detector,
#: so each SCK phase must last at least four clock cycles (D-025).
SPI_SCK_MAX_HZ = _exact(F_CLK_HZ, 8, "SPI_SCK_MAX_HZ")


# --------------------------------------------------------------------------
# Shift register 74HCT595 (D-023)
# --------------------------------------------------------------------------

#: Clock cycles per ``sr_clk`` phase (high or low): 0.5 µs at 2 MHz, so
#: ``sr_clk`` runs at 1 MHz, far below the limits of the 74HCT595.
SR_CLK_PHASE_CYCLES = 1
#: Longest time of one transfer: 16 bits of two phases, one cycle for the
#: latch pulse and one cycle to take the snapshot.
SR_TRANSFER_CYCLES_MAX = 16 * 2 * SR_CLK_PHASE_CYCLES + 2
#: Longest time between two latch pulses while the clock runs: ``ShiftOut``
#: refreshes the 595 at every ``tick_1ms`` (watchdog on the board, D-023).
SR_REFRESH_MS = 1
