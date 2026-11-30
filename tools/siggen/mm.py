# SPDX-License-Identifier: Apache-2.0
"""Märklin-Motorola (MM) signal generator.

Everything here comes from secondary sources (``docs/protocols.md`` section 3)
and is a hypothesis until capture M8 confirms it. If a capture disagrees, the
capture wins (CLAUDE.md, Tests). Test cases: TC-GEN-20 to TC-GEN-27.

This module is independent of the HDL sources (ARCHITECTURE.md 7.3).
"""

from __future__ import annotations

from typing import Sequence

from .waveform import Waveform

__all__ = [
    "SOLENOID_PULSE_NS",
    "LOCO_PULSE_NS",
    "OPEN",
    "TRIT_PULSES",
    "address_trits",
    "solenoid_positions",
    "positions_pulses",
    "pulses_waveform",
    "packet_waveform",
    "double_packet_waveform",
]

#: Duration of one pulse in solenoid packets: 8 half clocks of 13 µs [Scorzoni Definitions].
SOLENOID_PULSE_NS = 104_000
#: Duration of one pulse in locomotive packets: 8 base clocks of 26 µs [Scorzoni Definitions].
LOCO_PULSE_NS = 208_000

#: A pulse is divided into 8 clocks; a long pulse is high for 7, a short one
#: for 1, the high part first [Scorzoni Definitions, drawings].
_CLOCKS_PER_PULSE = 8
_LONG_HIGH_CLOCKS = 7
_SHORT_HIGH_CLOCKS = 1

#: Pulse values: 1 = long, 0 = short.
LONG, SHORT = 1, 0

#: Trit value "open"; counts as digit 2 in the address arithmetic
#: [Scorzoni "Address part"].
OPEN = 2

#: Pulses of the trits [Meyer digit_1; Scorzoni Definitions]:
#: "0" = two short, "1" = two long, open = long then short.
TRIT_PULSES = {0: (SHORT, SHORT), 1: (LONG, LONG), OPEN: (LONG, SHORT)}

#: Level during a pulse's high part and at rest [Meyer digit_1]: terminal B is
#: at about -15 V at rest and +15 V during a pulse.
_HIGH, _REST = 1, 0

#: Number of addresses with four trits: 3**4 [Scorzoni "Address part"].
_ADDRESS_COUNT = 81
#: Coils per solenoid decoder address [Meyer digit_5].
_COIL_COUNT = 8


def address_trits(address: int) -> tuple[int, int, int, int]:
    """The four address trits A1...A4 in transmission order (TC-GEN-23).

    ``address`` is the value of the trits as digits 0, 1, 2 (open = 2) with A1
    as the least significant digit [Scorzoni "Address part", example 34]. The
    mapping to MS2 turnout numbers is not done here (capture M8).
    """
    if (
        not isinstance(address, int)
        or isinstance(address, bool)
        or not 0 <= address < _ADDRESS_COUNT
    ):
        raise ValueError(f"MM address value must be 0..80, got {address!r}")
    trits = []
    for _ in range(4):
        trits.append(address % 3)
        address //= 3
    return tuple(trits)


def _check_flag(name: str, value: int) -> int:
    if value not in (0, 1) or isinstance(value, bool):
        raise ValueError(f"{name} must be 0 or 1, got {value!r}")
    return value


def solenoid_positions(address: int, coil: int, enable: int) -> tuple[int, ...]:
    """The nine positions of a solenoid packet (TC-GEN-24).

    Positions 1-4: address trits; 5: always 0; 6, 7, 8: coil index, position 6
    = LSB; 9: enable [Meyer digit_2, digit_5; Scorzoni "About the trits"].
    """
    if not isinstance(coil, int) or isinstance(coil, bool) or not 0 <= coil < _COIL_COUNT:
        raise ValueError(f"coil index must be 0..7, got {coil!r}")
    _check_flag("enable", enable)
    return (
        *address_trits(address),
        0,
        coil & 1,
        (coil >> 1) & 1,
        (coil >> 2) & 1,
        enable,
    )


def positions_pulses(positions: Sequence[int]) -> list[int]:
    """The 18 pulses (1 = long, 0 = short) of nine positions (TC-GEN-22)."""
    if len(positions) != 9:
        raise ValueError(f"an MM packet has 9 positions, got {len(positions)}")
    pulses: list[int] = []
    for value in positions:
        if value not in TRIT_PULSES or isinstance(value, bool):
            raise ValueError(f"trit value must be 0, 1 or OPEN (2), got {value!r}")
        pulses.extend(TRIT_PULSES[value])
    return pulses


def pulses_waveform(pulses: Sequence[int], pulse_ns: int) -> Waveform:
    """Waveform of a pulse sequence (TC-GEN-20, TC-GEN-21)."""
    if pulse_ns % _CLOCKS_PER_PULSE:
        raise ValueError(f"pulse duration {pulse_ns} ns is not a multiple of 8 clocks")
    clock = pulse_ns // _CLOCKS_PER_PULSE
    segments: list[tuple[int, int]] = []
    for pulse in pulses:
        _check_flag("pulse", pulse)
        high = _LONG_HIGH_CLOCKS if pulse == LONG else _SHORT_HIGH_CLOCKS
        segments.append((_HIGH, high * clock))
        segments.append((_REST, (_CLOCKS_PER_PULSE - high) * clock))
    return Waveform(segments)


def packet_waveform(positions: Sequence[int], pulse_ns: int = SOLENOID_PULSE_NS) -> Waveform:
    """Waveform of one packet of nine positions (TC-GEN-25)."""
    return pulses_waveform(positions_pulses(positions), pulse_ns)


def double_packet_waveform(
    positions: Sequence[int],
    *,
    t1_ns: int,
    t2_ns: int,
    pulse_ns: int = SOLENOID_PULSE_NS,
) -> Waveform:
    """Packet, rest level for ``t1_ns``, the same packet, rest level for ``t2_ns``
    [Scorzoni Definitions, "double packet"] (TC-GEN-26).

    ``t1_ns`` and ``t2_ns`` have no default: the pauses of MS2 solenoid packets
    are not known from any source (``docs/protocols.md`` 3.3, capture M8). The
    pauses are added after the last pulse, which itself ends at rest level.
    """
    packet = packet_waveform(positions, pulse_ns)
    return packet + Waveform([(_REST, t1_ns)]) + packet + Waveform([(_REST, t2_ns)])
