# SPDX-License-Identifier: Apache-2.0
"""Time constants of the design (the contract, ARCHITECTURE.md 4.2).

All times used by any module come from here, either directly or through the
strobes of ``TickGen``. Modules contain no time values as numbers. Values in
clock cycles are derived from ``F_CLK_HZ``; every derived value is checked to
be exact, so a change of ``F_CLK_HZ`` that does not divide fails at import.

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
    "DCC_ONE_HALF_DIFF_MAX_US",
    "DCC_ZERO_HALF_MIN_US",
    "DCC_ZERO_HALF_MAX_US",
    "DCC_ONE_HALF_MIN_CYCLES",
    "DCC_ONE_HALF_MAX_CYCLES",
    "DCC_ONE_HALF_DIFF_MAX_CYCLES",
    "DCC_ZERO_HALF_MIN_CYCLES",
    "DCC_SYNC_BITS_MIN",
    "MM_SOLENOID_PULSE_US",
    "MM_LOCO_PULSE_US",
    "MM_SHORT_HIGH_EIGHTHS",
    "MM_LONG_HIGH_EIGHTHS",
    "CONFIG_TIME_STEP_MS",
    "PULSE_MS_DEFAULT",
    "PULSE_MS_MIN",
    "PULSE_MS_MAX",
    "MAX_PULSE_MS",
    "REPEAT_WINDOW_MS_DEFAULT",
    "REPEAT_WINDOW_MS_MIN",
    "REPEAT_WINDOW_MS_MAX",
    "GLITCH_US_DEFAULT",
    "GLITCH_CYCLES_DEFAULT",
    "GLITCH_CYCLES_MAX",
    "LED_BLINK_MS",
    "UART_BAUD",
    "UART_BIT_CYCLES",
    "SPI_SCK_MAX_HZ",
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
#: Largest accepted difference between the two halves of a "1" [S-9.1 Table 2.1 tr1d].
DCC_ONE_HALF_DIFF_MAX_US = 6
#: "0" half bit, shortest accepted [RCN-210 5; S-9.1 Table 2.1 tr0].
DCC_ZERO_HALF_MIN_US = 90
#: "0" half bit, longest accepted, including stretched zeros
#: [RCN-210 5; S-9.1 Table 2.1 tr0]. Measured with ``tick_1us``.
DCC_ZERO_HALF_MAX_US = 10_000

DCC_ONE_HALF_MIN_CYCLES = us_to_cycles(DCC_ONE_HALF_MIN_US)
DCC_ONE_HALF_MAX_CYCLES = us_to_cycles(DCC_ONE_HALF_MAX_US)
DCC_ONE_HALF_DIFF_MAX_CYCLES = us_to_cycles(DCC_ONE_HALF_DIFF_MAX_US)
DCC_ZERO_HALF_MIN_CYCLES = us_to_cycles(DCC_ZERO_HALF_MIN_US)

#: Fewest sync bits that start a packet. A decoder must accept ≥ 12 and must
#: not accept fewer than 10 [RCN-211 2 item 1; S-9.2]; 10 is the most tolerant
#: compliant value (not a time; kept here with the other DCC limits).
DCC_SYNC_BITS_MIN = 10


# --------------------------------------------------------------------------
# MM nominal values, secondary sources (docs/protocols.md 3.1)
# Acceptance windows follow with the MM decision on Thu 03.12. (O4, M8).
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
#: Clock cycles per UART bit, rounded to the nearest whole cycle.
UART_BIT_CYCLES = round(F_CLK_HZ / UART_BAUD)


# --------------------------------------------------------------------------
# SPI configuration (D-017)
# --------------------------------------------------------------------------

#: Highest SCK frequency the RP2350 may use. SCK is sampled in the ``sync``
#: domain through two flip-flops, so each SCK phase must last at least four
#: clock cycles.
SPI_SCK_MAX_HZ = _exact(F_CLK_HZ, 8, "SPI_SCK_MAX_HZ")
