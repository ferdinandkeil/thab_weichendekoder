# SPDX-License-Identifier: Apache-2.0
"""DCC signal generator.

Builds DCC packets from bytes and turns bit sequences into waveforms. Every
constant names its source; see ``docs/protocols.md`` section 2 and the test
cases TC-GEN-01 to TC-GEN-12, TC-GEN-17 and TC-GEN-19 in ``docs/test_cases.md``.

Locomotive packets are built from raw bytes with :func:`packet_bits` or
:func:`packet_waveform`; there is no function that encodes locomotive commands
(TC-GEN-19), because their instruction bytes are not documented in
``docs/protocols.md``.

This module is independent of the HDL sources (ARCHITECTURE.md 7.3).
"""

from __future__ import annotations

from typing import Iterable, Mapping

from .waveform import Waveform, check_flag, is_int

__all__ = [
    "ONE_HALF_NS",
    "ZERO_HALF_NS",
    "SYNC_BITS",
    "IDLE",
    "RESET",
    "checksum",
    "packet_bits",
    "bits_waveform",
    "packet_waveform",
    "basic_accessory",
    "extended_accessory",
]

#: Nominal duration of each half of a "1" bit [RCN-210 2.1, 5].
ONE_HALF_NS = 58_000
#: Nominal duration of each half of a "0" bit [RCN-210 2.2, 5].
ZERO_HALF_NS = 100_000
#: Minimum number of sync bits a command station sends [RCN-211 2, item 1].
SYNC_BITS = 17

#: Idle packet data bytes; the checksum is ``0xFF`` [RCN-211 4.2].
IDLE = (0xFF, 0x00)
#: Reset packet data bytes; the checksum is ``0x00`` [RCN-211 4.1].
RESET = (0x00, 0x00)

#: A packet has at least 3 bytes including the checksum [RCN-211 2], i.e. at
#: least 2 data bytes.
_MIN_DATA_BYTES = 2
#: Largest 11-bit accessory address A10...A0 [RCN-213 2.1].
_MAX_ACCESSORY_ADDRESS = 0x7FF


def _check_byte(value) -> int:
    if not is_int(value) or not 0 <= value <= 0xFF:
        raise ValueError(f"byte value must be an integer 0..255, got {value!r}")
    return value


def _check_bit(name: str, value) -> int:
    if not is_int(value) or value not in (0, 1):
        raise ValueError(f"{name} must be the integer 0 or 1, got {value!r}")
    return value


def checksum(data: Iterable[int]) -> int:
    """XOR of all data bytes [RCN-211 2]."""
    result = 0
    for byte in data:
        result ^= _check_byte(byte)
    return result


def _byte_bits(value: int) -> list[int]:
    """The 8 bits of ``value``, MSB first [RCN-211 1.3]."""
    return [(value >> i) & 1 for i in range(7, -1, -1)]


def packet_bits(
    data: Iterable[int],
    *,
    sync_bits: int = SYNC_BITS,
    check: int | None = None,
    end_bit: bool = True,
    allow_short: bool = False,
) -> list[int]:
    """Bit sequence of a DCC packet [RCN-211 2].

    ``sync_bits`` ones, packet start bit ``0``, then every data byte and the
    checksum byte, each preceded by a ``0``, then the end bit ``1``.

    Deliberate violations must be asked for explicitly:

    - ``check`` replaces the computed checksum (TC-GEN-06)
    - ``end_bit=False`` omits the end bit (TC-GEN-07). If the next bit on the
      track is a ``1``, for example the first sync bit of a packet that
      follows directly, the omission is not visible: the signal equals a
      complete packet followed by one sync bit less [RCN-211 2, item 6]. For
      a ``0`` in place of the end bit, append ``0`` to the sequence without
      end bit.
    - ``sync_bits`` below the standard minimum (TC-GEN-05)
    - ``allow_short=True`` allows a single data byte, i.e. a packet of 2 bytes
      below the minimum of 3 (TC-GEN-07); without it this is an error

    ``end_bit`` and ``allow_short`` must be ``True`` or ``False``; ``0`` and
    ``1`` are rejected, so that ``end_bit=0`` is not mistaken for an end bit
    of value 0 (TC-GEN-12).
    """
    check_flag("end_bit", end_bit)
    check_flag("allow_short", allow_short)
    data = list(data)
    if not data:
        raise ValueError("a packet needs data bytes")
    if len(data) < _MIN_DATA_BYTES and not allow_short:
        raise ValueError(
            f"a packet has at least {_MIN_DATA_BYTES} data bytes plus checksum "
            "[RCN-211 2]; pass allow_short=True to produce a short packet deliberately"
        )
    if not is_int(sync_bits) or sync_bits < 0:
        raise ValueError(f"sync_bits must be a non-negative integer, got {sync_bits!r}")
    data = [_check_byte(b) for b in data]
    check = checksum(data) if check is None else _check_byte(check)

    bits = [1] * sync_bits
    for byte in [*data, check]:
        bits.append(0)
        bits.extend(_byte_bits(byte))
    if end_bit:
        bits.append(1)
    return bits


def bits_waveform(
    bits: Iterable[int],
    *,
    start_level: int = 1,
    one_half_ns: int = ONE_HALF_NS,
    zero_half_ns: int = ZERO_HALF_NS,
    overrides: Mapping[int, tuple[int, int]] | None = None,
) -> Waveform:
    """Waveform of a DCC bit sequence [RCN-210 2].

    Every bit consists of two halves of opposite level; the first half of every
    bit has ``start_level``, so two consecutive zero crossings in the same
    direction separate the bits (TC-GEN-01, TC-GEN-02).

    ``overrides`` maps a bit index to the durations of its first and second
    half, for tolerance, asymmetry and stretched-zero tests (TC-GEN-03). An
    index beyond the sequence is an error.
    """
    _check_bit("start_level", start_level)
    overrides = dict(overrides or {})
    segments: list[tuple[int, int]] = []
    count = 0
    for index, bit in enumerate(bits):
        _check_bit("bit", bit)
        half = one_half_ns if bit else zero_half_ns
        first, second = overrides.pop(index, (half, half))
        segments.append((start_level, first))
        segments.append((1 - start_level, second))
        count = index + 1
    if overrides:
        raise ValueError(
            f"overrides for bit indices {sorted(overrides)} beyond the {count} bits"
        )
    return Waveform(segments)


def packet_waveform(
    data: Iterable[int],
    *,
    sync_bits: int = SYNC_BITS,
    check: int | None = None,
    end_bit: bool = True,
    allow_short: bool = False,
    **waveform_args,
) -> Waveform:
    """Waveform of a complete DCC packet (TC-GEN-17).

    Combines :func:`packet_bits` and :func:`bits_waveform`; the bit indices in
    ``overrides`` count from the first sync bit.
    """
    bits = packet_bits(
        data, sync_bits=sync_bits, check=check, end_bit=end_bit, allow_short=allow_short
    )
    return bits_waveform(bits, **waveform_args)


def _check_address(address) -> int:
    if not is_int(address) or not 0 <= address <= _MAX_ACCESSORY_ADDRESS:
        raise ValueError(f"accessory address must be an integer 0..2047, got {address!r}")
    return address


def _address_bytes(address: int, byte2_bit7: int) -> tuple[int, int]:
    """Address part of an accessory packet [RCN-213 2.1, 2.2].

    Byte 1: ``10`` + A7...A2. Byte 2: bit 7 as given, bits 6-4 = A10...A8
    inverted (ones' complement), bits 2-1 = A1...A0. Bits 3 and 0 are left 0
    for the caller.
    """
    a = _check_address(address)
    byte1 = 0b1000_0000 | ((a >> 2) & 0b11_1111)
    byte2 = (byte2_bit7 << 7) | ((~(a >> 8) & 0b111) << 4) | ((a & 0b11) << 1)
    return byte1, byte2


def basic_accessory(address: int, activate: int, output: int) -> tuple[int, int]:
    """Data bytes ``10AA-AAAA 1AAA-DAAR`` of a basic accessory packet [RCN-213 2.1].

    ``address`` is A10...A0 (0...2047), ``activate`` is D, ``output`` is R
    (0 = diverging, 1 = straight). The mapping of MS2 turnout numbers to
    A10...A0 is not done here (open point O3).
    """
    _check_bit("activate (D)", activate)
    _check_bit("output (R)", output)
    byte1, byte2 = _address_bytes(address, 1)
    return byte1, byte2 | (activate << 3) | output


def extended_accessory(address: int, data: int) -> tuple[int, int, int]:
    """Data bytes ``10AA-AAAA 0AAA-0AA1 DDDD-DDDD`` of an extended accessory
    packet [RCN-213 2.2]; the address bits have the same positions as in the
    basic packet (``docs/protocols.md`` 2.5)."""
    byte1, byte2 = _address_bytes(address, 0)
    return byte1, byte2 | 1, _check_byte(data)
