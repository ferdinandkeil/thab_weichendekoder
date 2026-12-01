# SPDX-License-Identifier: Apache-2.0
"""Tests for the test signal generator ``tools/siggen/`` (issue #19).

Test cases: TC-GEN-01 to TC-GEN-31 and the reference vectors V1 to V4
(docs/test_cases.md). Expected values are copied literally from the catalogue,
which takes them from RCN-210/211/213 and the MM secondary sources. They are
never computed with the generator. Where the catalogue gives a rule instead of
a full list (the DCC half-bit rule for V1 and V2, the rate rule for V4), the
test expands the literal values with that rule in a helper of its own.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from siggen import ACTIVE_HIGH, ACTIVE_LOW, Waveform, dcc, mm

REPO = Path(__file__).resolve().parents[2]


def bits(text: str) -> list[int]:
    """Bit list from a string like '1000-0001 0 1111' (spaces and dashes ignored)."""
    return [int(c) for c in text if c in "01"]


def byte(text: str) -> int:
    return int(text.replace("-", "").replace(" ", ""), 2)


def pulses(text: str) -> list[int]:
    """Pulse list from 'LL LS SS' (L = long = 1, S = short = 0)."""
    return [1 if c == "L" else 0 for c in text if c in "LS"]


def dcc_rule(bit_text: str, start_level: int, overrides=None) -> list[tuple[int, int]]:
    """Catalogue rule for DCC waveforms (section GEN, reference vectors): a "1"
    bit is (L, 58000), (not L, 58000), a "0" bit (L, 100000), (not L, 100000)."""
    overrides = overrides or {}
    out = []
    for i, b in enumerate(bits(bit_text)):
        half = 58000 if b == 1 else 100000
        first, second = overrides.get(i, (half, half))
        out += [(start_level, first), (1 - start_level, second)]
    return out


TC_GEN_01_WAVEFORM = [(1, 58000), (0, 58000), (1, 100000), (0, 100000)]
TC_GEN_02_WAVEFORM = [(0, 58000), (1, 58000), (0, 100000), (1, 100000)]

# RCN-211 2, Bild 1: address 55, forward, speed step 14.
TC_GEN_04_DATA = [byte("00110111"), byte("01100111")]
TC_GEN_04_BITS = "11111111111111111 0 00110111 0 01100111 0 01010000 1"

# Reference vector V1 (TC-GEN-17 a).
V1_BITS = "11111111111111111 0 10000001 0 11111000 0 01111001 1"
# Reference vector V2 (TC-GEN-17 b).
V2_BITS = "111111111111 0 10000001 0 11111000 0 00000000"

# Reference vector V3 (TC-GEN-28): pulses LL LS SS LL SS LL SS SS LL at solenoid rate.
V3 = [
    (1, 91000), (0, 13000), (1, 91000), (0, 13000),  # position 1: "1"
    (1, 91000), (0, 13000), (1, 13000), (0, 91000),  # position 2: open
    (1, 13000), (0, 91000), (1, 13000), (0, 91000),  # position 3: "0"
    (1, 91000), (0, 13000), (1, 91000), (0, 13000),  # position 4: "1"
    (1, 13000), (0, 91000), (1, 13000), (0, 91000),  # position 5: 0
    (1, 91000), (0, 13000), (1, 91000), (0, 13000),  # position 6: 1
    (1, 13000), (0, 91000), (1, 13000), (0, 91000),  # position 7: 0
    (1, 13000), (0, 91000), (1, 13000), (0, 91000),  # position 8: 0
    (1, 91000), (0, 13000), (1, 91000), (0, 13000),  # position 9: 1
]
# Reference vector V4 (TC-GEN-26 b): V3 at locomotive rate.
V4 = [(level, {91000: 182000, 13000: 26000}[d]) for level, d in V3]


# --- DCC -------------------------------------------------------------------


def test_tc_gen_01_dcc_bit_timing_nominal():
    """TC-GEN-01: nominal half bits 58 µs and 100 µs, each bit starts with the same level."""
    w = dcc.bits_waveform([1, 0], start_level=1)
    assert w.as_tuples() == TC_GEN_01_WAVEFORM


def test_tc_gen_02_dcc_start_polarity():
    """TC-GEN-02: start level 0 inverts every level, durations unchanged."""
    w = dcc.bits_waveform([1, 0], start_level=0)
    assert w.as_tuples() == TC_GEN_02_WAVEFORM


def test_tc_gen_03a_dcc_half_bit_overrides():
    """TC-GEN-03 (a): per-bit half durations at and outside the tolerance limits."""
    overrides = {
        0: (52000, 64000),
        1: (51000, 65000),
        2: (90000, 10000000),
        3: (89000, 100000),
        4: (58000, 64000),
        5: (100000, 9900000),
    }
    w = dcc.bits_waveform(bits("1 1 0 0 1 0"), overrides=overrides)
    assert w.as_tuples() == [
        (1, 52000), (0, 64000),
        (1, 51000), (0, 65000),
        (1, 90000), (0, 10000000),
        (1, 89000), (0, 100000),
        (1, 58000), (0, 64000),
        (1, 100000), (0, 9900000),
    ]


def test_tc_gen_03b_dcc_overrides_leave_other_bits_nominal():
    """TC-GEN-03 (b): bits without override keep the nominal durations."""
    w = dcc.bits_waveform(bits("1 0 1"), overrides={1: (95000, 96000)})
    assert w.as_tuples() == [
        (1, 58000), (0, 58000),
        (1, 95000), (0, 96000),
        (1, 58000), (0, 58000),
    ]


def test_tc_gen_04a_dcc_packet_framing_and_checksum():
    """TC-GEN-04 (a): complete bit sequence of the RCN-211 example packet."""
    assert dcc.packet_bits(TC_GEN_04_DATA, sync_bits=17) == bits(TC_GEN_04_BITS)


def test_tc_gen_04b_dcc_default_sync_bits_is_17():
    """TC-GEN-04 (b): the default number of sync bits is the RCN-211 minimum of 17."""
    assert dcc.packet_bits(TC_GEN_04_DATA) == bits(TC_GEN_04_BITS)


@pytest.mark.parametrize("n", [9, 10, 12, 17])
def test_tc_gen_05_dcc_sync_bit_count(n):
    """TC-GEN-05: exactly n sync bits, then the packet start bit 0."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, sync_bits=n)
    assert seq[:n] == [1] * n
    assert seq[n] == 0
    assert seq[n:] == bits(TC_GEN_04_BITS)[17:]


def test_tc_gen_06a_dcc_wrong_checksum():
    """TC-GEN-06 (a): an explicitly given checksum is used verbatim."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, check=byte("01010001"))
    assert seq == bits("11111111111111111 0 00110111 0 01100111 0 01010001 1")
    assert byte("00110111") ^ byte("01100111") ^ byte("01010001") != 0


def test_tc_gen_06b_dcc_explicit_zero_checksum():
    """TC-GEN-06 (b): an explicit checksum of 0 is not replaced by the computed one."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, check=byte("00000000"))
    assert seq == bits("11111111111111111 0 00110111 0 01100111 0 00000000 1")


def test_tc_gen_07a_dcc_packet_without_end_bit():
    """TC-GEN-07 (a): omitting the end bit removes exactly the last 1."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, end_bit=False)
    assert seq == bits(TC_GEN_04_BITS)[:-1]


def test_tc_gen_07b_dcc_short_packet_on_request():
    """TC-GEN-07 (b): one data byte only with an explicit request."""
    seq = dcc.packet_bits([byte("1000-0001")], allow_short=True)
    assert seq == bits("11111111111111111 0 10000001 0 10000001 1")


# RCN-213 2.1: A10...A0 -> byte 1, byte 2 with D and R as letters.
TC_GEN_08_TABLE = {
    4: ("1000-0001", "1111-D00R"),
    5: ("1000-0001", "1111-D01R"),
    8: ("1000-0010", "1111-D00R"),
    255: ("1011-1111", "1111-D11R"),
    256: ("1000-0000", "1110-D00R"),
    259: ("1000-0000", "1110-D11R"),
    260: ("1000-0001", "1110-D00R"),
    511: ("1011-1111", "1110-D11R"),
    512: ("1000-0000", "1101-D00R"),
    2047: ("1011-1111", "1000-D11R"),
    0: ("1000-0000", "1111-D00R"),
    3: ("1000-0000", "1111-D11R"),
}


@pytest.mark.parametrize("address", sorted(TC_GEN_08_TABLE))
@pytest.mark.parametrize("d", [0, 1])
@pytest.mark.parametrize("r", [0, 1])
def test_tc_gen_08_dcc_basic_accessory_address(address, d, r):
    """TC-GEN-08: address encoding as in the RCN-213 2.1 tables."""
    b1, b2 = TC_GEN_08_TABLE[address]
    expected = (byte(b1), byte(b2.replace("D", str(d)).replace("R", str(r))))
    assert dcc.basic_accessory(address, activate=d, output=r) == expected


def test_tc_gen_09_dcc_d_and_r_bits():
    """TC-GEN-09: D = byte 2 bit 3, R = byte 2 bit 0; checksums."""
    data_10 = dcc.basic_accessory(4, activate=1, output=0)
    data_01 = dcc.basic_accessory(4, activate=0, output=1)
    assert data_10 == (byte("1000-0001"), byte("1111-1000"))
    assert data_01 == (byte("1000-0001"), byte("1111-0001"))
    assert dcc.checksum(data_10) == byte("0111-1001")
    assert dcc.checksum(data_01) == byte("0111-0000")


def test_tc_gen_10a_dcc_extended_accessory():
    """TC-GEN-10 (a): first extended accessory address 4 = 1000-0001 0111-0001."""
    assert dcc.extended_accessory(4, byte("0000-0000")) == (
        byte("1000-0001"),
        byte("0111-0001"),
        byte("0000-0000"),
    )


def test_tc_gen_10b_dcc_extended_accessory_all_address_parts():
    """TC-GEN-10 (b): A = 1365, data 1100-1010 (derived by hand from RCN-213 2.2)."""
    assert dcc.extended_accessory(1365, byte("1100-1010")) == (
        byte("1001-0101"),
        byte("0010-0011"),
        byte("1100-1010"),
    )


def test_tc_gen_11_dcc_idle_and_reset():
    """TC-GEN-11: idle and reset packets after the sync bits."""
    idle = dcc.packet_bits(dcc.IDLE)
    reset = dcc.packet_bits(dcc.RESET)
    assert idle[17:] == bits("0 11111111 0 00000000 0 11111111 1")
    assert reset[17:] == bits("0 00000000 0 00000000 0 00000000 1")


@pytest.mark.parametrize(
    "call",
    [
        lambda: dcc.basic_accessory(-1, 1, 0),
        lambda: dcc.basic_accessory(2048, 1, 0),
        lambda: dcc.basic_accessory(4.0, 1, 0),
        lambda: dcc.basic_accessory(4, 2, 0),
        lambda: dcc.basic_accessory(4, 1.0, 0),
        lambda: dcc.basic_accessory(4, 1, 2),
        lambda: dcc.extended_accessory(2048, 0),
        lambda: dcc.extended_accessory(4, 256),
        lambda: dcc.packet_bits([256, 0]),
        lambda: dcc.packet_bits([-1, 0]),
        lambda: dcc.packet_bits([]),
        lambda: dcc.packet_bits(iter([])),
        lambda: dcc.packet_bits([], allow_short=True),
        lambda: dcc.packet_bits([byte("1000-0001")]),
        lambda: dcc.packet_bits(TC_GEN_04_DATA, sync_bits=-1),
        lambda: dcc.packet_bits(TC_GEN_04_DATA, sync_bits=True),
        lambda: dcc.packet_bits(TC_GEN_04_DATA, check=256),
        lambda: dcc.packet_bits(TC_GEN_04_DATA, end_bit=0),
        lambda: dcc.packet_bits(TC_GEN_04_DATA, end_bit=1),
        lambda: dcc.packet_waveform(TC_GEN_04_DATA, end_bit=0),
        lambda: dcc.packet_bits([byte("1000-0001")], allow_short=1),
        lambda: dcc.packet_bits(TC_GEN_04_DATA, allow_short="no"),
        lambda: dcc.bits_waveform([1], start_level=2),
        lambda: dcc.bits_waveform([2]),
        lambda: dcc.bits_waveform([1.0]),
        lambda: dcc.bits_waveform([1, 0], overrides={2: (58000, 58000)}),
    ],
    ids=[
        "A=-1", "A=2048", "A=4.0", "D=2", "D=1.0", "R=2", "ext A=2048",
        "ext data=256", "byte=256", "byte=-1", "no data", "empty iterator",
        "no data although short allowed",
        "one byte not requested", "sync=-1", "sync=True", "check=256",
        "end bit 0", "end bit 1", "end bit 0 in waveform", "short allowed as 1",
        "short allowed as 'no'", "start level 2",
        "bit 2", "bit 1.0", "override beyond bits",
    ],
)
def test_tc_gen_12_dcc_invalid_input(call):
    """TC-GEN-12: invalid input raises an error instead of producing a signal."""
    with pytest.raises(ValueError):
        call()


# --- Waveform functions ----------------------------------------------------


def test_tc_gen_13_glitch_insertion():
    """TC-GEN-13: level inverted exactly inside the glitches, duration unchanged."""
    g = Waveform(TC_GEN_01_WAVEFORM).with_glitch(20000, 2000).with_glitch(57000, 2000)
    assert g.duration_ns == 316000
    assert g.merged().as_tuples() == [
        (1, 20000), (0, 2000), (1, 35000), (0, 1000), (1, 1000), (0, 57000),
        (1, 100000), (0, 100000),
    ]


def test_tc_gen_14_truncation():
    """TC-GEN-14: truncation at 150000 ns."""
    w = Waveform(TC_GEN_01_WAVEFORM).truncated(150000)
    assert w.as_tuples() == [(1, 58000), (0, 58000), (1, 34000)]
    assert w.duration_ns == 150000


TC_GEN_15_WAVEFORM = [(1, 58000), (0, 58000), (0, 100000), (1, 100000)]


def test_tc_gen_15a_edge_list():
    """TC-GEN-15 (a): edge list with merged equal levels and end time."""
    edges, end = Waveform(TC_GEN_15_WAVEFORM).edges(start_ns=0)
    assert edges == [(0, 1), (58000, 0), (216000, 1)]
    assert end == 316000
    assert all(type(t) is int and type(level) is int for t, level in edges)


def test_tc_gen_15b_edge_list_with_start_time():
    """TC-GEN-15 (b): a start time shifts every entry and the end time."""
    edges, end = Waveform(TC_GEN_15_WAVEFORM).edges(start_ns=1000)
    assert edges == [(1000, 1), (59000, 0), (217000, 1)]
    assert end == 317000


def test_tc_gen_16_pin_mapping():
    """TC-GEN-16: active low inverts every level, active high keeps it."""
    w = Waveform(TC_GEN_01_WAVEFORM)
    assert w.to_pin(ACTIVE_LOW).as_tuples() == TC_GEN_02_WAVEFORM
    assert w.to_pin(ACTIVE_HIGH) == w


# --- Complete DCC packets (reference vectors V1, V2) -------------------------


def test_tc_gen_17a_dcc_complete_packet_waveform():
    """TC-GEN-17 (a): reference vector V1."""
    data = dcc.basic_accessory(4, activate=1, output=0)
    assert dcc.packet_bits(data, sync_bits=17) == bits(V1_BITS)
    assert len(bits(V1_BITS)) == 45 and sum(bits(V1_BITS)) == 30

    w = dcc.packet_waveform(data, sync_bits=17, start_level=1)
    assert len(w.segments) == 90
    assert w.duration_ns == 6480000
    assert w.as_tuples() == dcc_rule(V1_BITS, start_level=1)

    edges, end = w.edges()
    assert len(edges) == 90
    assert edges[:3] == [(0, 1), (58000, 0), (116000, 1)]
    start_bit = edges.index((1972000, 1))
    assert edges[start_bit + 1] == (2072000, 0)
    assert edges[-4:] == [(6248000, 1), (6306000, 0), (6364000, 1), (6422000, 0)]
    assert end == 6480000


def test_tc_gen_17b_dcc_complete_packet_waveform_with_faults():
    """TC-GEN-17 (b): reference vector V2."""
    data = dcc.basic_accessory(4, activate=1, output=0)
    options = dict(sync_bits=12, check=byte("0000-0000"), end_bit=False)
    assert dcc.packet_bits(data, **options) == bits(V2_BITS)
    assert len(bits(V2_BITS)) == 39 and sum(bits(V2_BITS)) == 19

    w = dcc.packet_waveform(
        data, **options, start_level=0, overrides={13: (52000, 64000)}
    )
    assert len(w.segments) == 78
    assert w.duration_ns == 6204000
    assert w.as_tuples() == dcc_rule(V2_BITS, start_level=0, overrides={13: (52000, 64000)})

    edges, end = w.edges()
    assert edges[:2] == [(0, 0), (58000, 1)]
    bit13 = edges.index((1592000, 0))
    assert edges[bit13 + 1 : bit13 + 3] == [(1644000, 1), (1708000, 0)]
    assert edges[-2:] == [(6004000, 0), (6104000, 1)]
    assert end == 6204000


@pytest.mark.parametrize(
    "call",
    [
        lambda: Waveform([(2, 5)]),
        lambda: Waveform([(True, 5)]),
        lambda: Waveform([(1.0, 5)]),
        lambda: Waveform([(1, 0)]),
        lambda: Waveform([(1, -5)]),
        lambda: Waveform([(1, 1.5)]),
        lambda: Waveform([(1, True)]),
        lambda: Waveform(TC_GEN_01_WAVEFORM).truncated(0),
        lambda: Waveform(TC_GEN_01_WAVEFORM).truncated(316001),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(-1, 2),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(315000, 2000),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(1000, 0),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(58000, 2000),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(56000, 2000),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(58000, 2000, allow_edge=1),
        lambda: Waveform(TC_GEN_01_WAVEFORM).with_glitch(20000, 2000, allow_edge="no"),
        lambda: Waveform(TC_GEN_01_WAVEFORM).edges(start_ns=-1),
        lambda: Waveform(TC_GEN_01_WAVEFORM).edges(start_ns=0.5),
        lambda: Waveform(TC_GEN_01_WAVEFORM).to_pin("unknown"),
    ],
    ids=[
        "level 2", "level True", "level 1.0", "duration 0", "duration -5",
        "duration 1.5", "duration True", "truncate at 0", "truncate after end",
        "glitch before 0", "glitch after end", "glitch width 0",
        "glitch starts on edge", "glitch ends on edge", "edge permission 1",
        "edge permission 'no'", "start time -1",
        "start time 0.5", "unknown pin mapping",
    ],
)
def test_tc_gen_18_invalid_waveform_input(call):
    """TC-GEN-18: invalid waveform input raises an error."""
    with pytest.raises(ValueError):
        call()


@pytest.mark.parametrize(
    "call",
    [
        lambda: Waveform.concat([Waveform(TC_GEN_01_WAVEFORM), 5]),
        lambda: Waveform(TC_GEN_01_WAVEFORM) + 5,
    ],
    ids=["join in one step", "join with +"],
)
def test_tc_gen_18_join_with_non_waveform(call):
    """TC-GEN-18: joining a waveform with something that is not a waveform is an error."""
    with pytest.raises(TypeError):
        call()


def test_tc_gen_18_glitch_on_edge_with_permission():
    """TC-GEN-18: with explicit permission a glitch on an edge moves the edge."""
    w = Waveform(TC_GEN_01_WAVEFORM).with_glitch(58000, 2000, allow_edge=True)
    assert w.merged().as_tuples() == [(1, 60000), (0, 56000), (1, 100000), (0, 100000)]


def test_tc_gen_19_dcc_packet_with_three_data_bytes():
    """TC-GEN-19: 14-bit locomotive address range, raw bytes, checksum over three bytes."""
    data = [byte("1100-0011"), byte("1110-1000"), byte("0110-0111")]
    assert dcc.packet_bits(data) == bits(
        "11111111111111111 0 11000011 0 11101000 0 01100111 0 01001100 1"
    )
    assert 192 <= data[0] <= 231


# --- MM (secondary sources) ------------------------------------------------


def test_tc_gen_20_mm_pulse_shapes():
    """TC-GEN-20: long/short pulse at solenoid and locomotive rate."""
    assert mm.pulses_waveform([1], mm.SOLENOID_PULSE_NS).as_tuples() == [(1, 91000), (0, 13000)]
    assert mm.pulses_waveform([0], mm.SOLENOID_PULSE_NS).as_tuples() == [(1, 13000), (0, 91000)]
    assert mm.pulses_waveform([1], mm.LOCO_PULSE_NS).as_tuples() == [(1, 182000), (0, 26000)]
    assert mm.pulses_waveform([0], mm.LOCO_PULSE_NS).as_tuples() == [(1, 26000), (0, 182000)]


def test_tc_gen_21a_mm_rest_level_in_double_packet():
    """TC-GEN-21 (a): pulses start with 1, pauses and the end are at level 0."""
    p = mm.solenoid_positions(34, 1, 1)
    segs = mm.double_packet_waveform(
        p, pulse_ns=mm.SOLENOID_PULSE_NS, t1_ns=600000, t2_ns=2000000
    ).as_tuples()
    pulse_starts = [segs[i] for i in range(0, 36, 2)] + [segs[i] for i in range(37, 73, 2)]
    assert all(level == 1 for level, _ in pulse_starts)
    assert segs[36] == (0, 600000)
    assert segs[73] == (0, 2000000)


def test_tc_gen_21b_mm_rest_before_packet():
    """TC-GEN-21 (b): rest level is put in front of a packet explicitly."""
    p = mm.solenoid_positions(34, 1, 1)
    w = mm.rest(500000) + mm.packet_waveform(p, pulse_ns=mm.SOLENOID_PULSE_NS)
    edges, _ = w.edges()
    assert edges[:2] == [(0, 0), (500000, 1)]


def test_tc_gen_22_mm_trits():
    """TC-GEN-22: '0' = S S, '1' = L L, open = L S."""
    assert mm.TRIT_PULSES[0] == tuple(pulses("SS"))
    assert mm.TRIT_PULSES[1] == tuple(pulses("LL"))
    assert mm.TRIT_PULSES[mm.OPEN] == tuple(pulses("LS"))


def test_tc_gen_23_mm_address_trits():
    """TC-GEN-23: address 34 -> 1, open, 0, 1; 0 -> 0000; 80 -> open x4."""
    assert mm.address_trits(34) == (1, mm.OPEN, 0, 1)
    assert mm.address_trits(0) == (0, 0, 0, 0)
    assert mm.address_trits(80) == (mm.OPEN,) * 4
    first_four = mm.positions_pulses(mm.solenoid_positions(34, 0, 0))[:8]
    assert first_four == pulses("LL LS SS LL")


def test_tc_gen_24_mm_solenoid_packet_layout():
    """TC-GEN-24: positions and pulses of a solenoid packet."""
    p = mm.solenoid_positions(34, 1, 1)
    assert p == (1, mm.OPEN, 0, 1, 0, 1, 0, 0, 1)
    assert mm.positions_pulses(p) == pulses("LL LS SS LL SS LL SS SS LL")
    q = mm.solenoid_positions(34, 6, 0)
    assert q[5:9] == (0, 1, 1, 0)


def test_tc_gen_25_mm_packet_duration():
    """TC-GEN-25: 18 pulses; 1872000 ns solenoid, 3744000 ns locomotive rate."""
    p = mm.solenoid_positions(34, 1, 1)
    assert len(mm.positions_pulses(p)) == 18
    assert mm.packet_waveform(p, pulse_ns=mm.SOLENOID_PULSE_NS).duration_ns == 1872000
    assert mm.packet_waveform(p, pulse_ns=mm.LOCO_PULSE_NS).duration_ns == 3744000


def test_tc_gen_26a_mm_double_packet_solenoid_rate():
    """TC-GEN-26 (a): V3, pause t1, V3, pause t2."""
    p = mm.solenoid_positions(34, 1, 1)
    w = mm.double_packet_waveform(
        p, pulse_ns=mm.SOLENOID_PULSE_NS, t1_ns=600000, t2_ns=2000000
    )
    assert w.as_tuples() == V3 + [(0, 600000)] + V3 + [(0, 2000000)]
    assert len(w.segments) == 74
    assert w.duration_ns == 6344000


def test_tc_gen_26b_mm_double_packet_locomotive_rate():
    """TC-GEN-26 (b): V4, pause t1, V4, pause t2."""
    p = mm.solenoid_positions(34, 1, 1)
    w = mm.double_packet_waveform(
        p, pulse_ns=mm.LOCO_PULSE_NS, t1_ns=1525000, t2_ns=4025000
    )
    assert w.as_tuples() == V4 + [(0, 1525000)] + V4 + [(0, 4025000)]
    assert w.duration_ns == 13038000


@pytest.mark.parametrize(
    "call",
    [
        lambda p: mm.packet_waveform(p),
        lambda p: mm.double_packet_waveform(p, t1_ns=600000, t2_ns=2000000),
        lambda p: mm.double_packet_waveform(p, pulse_ns=mm.SOLENOID_PULSE_NS),
    ],
    ids=["packet without rate", "double packet without rate", "double packet without pauses"],
)
def test_tc_gen_25_26_mm_no_defaults(call):
    """TC-GEN-25/-26/-27: data rate and pauses have no default."""
    with pytest.raises(TypeError):
        call(mm.solenoid_positions(34, 1, 1))


@pytest.mark.parametrize(
    "call",
    [
        lambda: mm.address_trits(-1),
        lambda: mm.address_trits(81),
        lambda: mm.address_trits(4.0),
        lambda: mm.solenoid_positions(34, -1, 1),
        lambda: mm.solenoid_positions(34, 8, 1),
        lambda: mm.solenoid_positions(34, 1, 2),
        lambda: mm.positions_pulses((3, 0, 0, 0, 0, 0, 0, 0, 0)),
        lambda: mm.positions_pulses((1.0, 0, 0, 0, 0, 0, 0, 0, 0)),
        lambda: mm.positions_pulses((0,) * 8),
        lambda: mm.positions_pulses((0,) * 10),
        lambda: mm.pulses_waveform([2], mm.SOLENOID_PULSE_NS),
        lambda: mm.pulses_waveform([1], 100001),
        lambda: mm.pulses_waveform([1], 0),
    ],
    ids=[
        "address=-1", "address=81", "address=4.0", "coil=-1", "coil=8",
        "enable=2", "trit=3", "trit=1.0", "8 positions", "10 positions",
        "pulse=2", "pulse 100001 ns", "pulse 0 ns",
    ],
)
def test_tc_gen_27_mm_invalid_input(call):
    """TC-GEN-27: invalid input raises an error instead of producing a signal."""
    with pytest.raises(ValueError):
        call()


def test_tc_gen_28_mm_complete_packet_waveform():
    """TC-GEN-28: reference vector V3, all 36 segments."""
    p = mm.solenoid_positions(34, 1, 1)
    assert mm.packet_waveform(p, pulse_ns=mm.SOLENOID_PULSE_NS).as_tuples() == V3


# --- Joining and independence ----------------------------------------------


def test_tc_gen_29a_join_in_one_step():
    """TC-GEN-29 (a): joining in one step equals joining with '+'."""
    parts = [
        Waveform(TC_GEN_01_WAVEFORM),
        Waveform(TC_GEN_02_WAVEFORM),
        Waveform([(1, 58000), (0, 58000), (1, 34000)]),
    ]
    joined = Waveform.concat(parts)
    assert joined.as_tuples() == (
        TC_GEN_01_WAVEFORM + TC_GEN_02_WAVEFORM + [(1, 58000), (0, 58000), (1, 34000)]
    )
    assert joined == parts[0] + parts[1] + parts[2]


def test_tc_gen_29b_join_many_packets():
    """TC-GEN-29 (b): 2000 copies of V1."""
    v1 = dcc.packet_waveform(dcc.basic_accessory(4, activate=1, output=0))
    joined = Waveform.concat([v1] * 2000)
    assert len(joined.segments) == 180000
    assert joined.duration_ns == 12960000000


def test_tc_gen_30_independent_of_hdl():
    """TC-GEN-30: importing the generator loads no Amaranth or HDL module."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import siggen; "
        "print(sorted(m for m in sys.modules "
        "if m.split('.')[0] in ('amaranth', 'weichendekoder')))"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(REPO / "tools")],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "[]"


@pytest.mark.parametrize(
    "time_ns, level",
    [(0, 1), (57999, 1), (58000, 0), (115999, 0), (116000, 1), (315999, 0)],
)
def test_tc_gen_31_level_at(time_ns, level):
    """TC-GEN-31: level at a given time; a segment includes its start, excludes its end."""
    assert Waveform(TC_GEN_01_WAVEFORM).level_at(time_ns) == level


@pytest.mark.parametrize("time_ns", [-1, 316000, 0.5])
def test_tc_gen_31_level_at_outside(time_ns):
    """TC-GEN-31: times outside the waveform or not integer raise an error."""
    with pytest.raises(ValueError):
        Waveform(TC_GEN_01_WAVEFORM).level_at(time_ns)
