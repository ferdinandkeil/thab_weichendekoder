# SPDX-License-Identifier: Apache-2.0
"""Tests for the test signal generator ``tools/siggen/`` (issue #19).

Test cases: TC-GEN-01 to TC-GEN-16 and TC-GEN-20 to TC-GEN-27
(docs/test_cases.md). Expected values are copied literally from the catalogue,
which takes them from RCN-210/211/213 and the MM secondary sources; they are
never computed with the generator's own logic.
"""

import pytest

from siggen import ACTIVE_HIGH, ACTIVE_LOW, Waveform, dcc, mm


def bits(text: str) -> list[int]:
    """Bit list from a string like '1000-0001 0 1111' (spaces and dashes ignored)."""
    return [int(c) for c in text if c in "01"]


def byte(text: str) -> int:
    return int(text.replace("-", "").replace(" ", ""), 2)


def pulses(text: str) -> list[int]:
    """Pulse list from 'LL LS SS' (L = long = 1, S = short = 0)."""
    return [1 if c == "L" else 0 for c in text if c in "LS"]


TC_GEN_01_WAVEFORM = [(1, 58000), (0, 58000), (1, 100000), (0, 100000)]

# RCN-211 2, Bild 1: address 55, forward, speed step 14.
TC_GEN_04_DATA = [byte("00110111"), byte("01100111")]
TC_GEN_04_BITS = "11111111111111111 0 00110111 0 01100111 0 01010000 1"


# --- DCC -------------------------------------------------------------------


def test_tc_gen_01_dcc_bit_timing_nominal():
    """TC-GEN-01: nominal half bits 58 µs and 100 µs, each bit starts with the same level."""
    w = dcc.bits_waveform([1, 0], start_level=1)
    assert w.as_tuples() == TC_GEN_01_WAVEFORM


def test_tc_gen_02_dcc_start_polarity():
    """TC-GEN-02: start level 0 inverts every level, durations unchanged."""
    w = dcc.bits_waveform([1, 0], start_level=0)
    assert w.as_tuples() == [(0, 58000), (1, 58000), (0, 100000), (1, 100000)]


def test_tc_gen_03_dcc_half_bit_overrides():
    """TC-GEN-03: per-bit half durations at and outside the tolerance limits."""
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


def test_tc_gen_03_dcc_overrides_leave_other_bits_nominal():
    """TC-GEN-03: bits without override keep the nominal durations."""
    w = dcc.bits_waveform(bits("1 0 1"), overrides={1: (95000, 96000)})
    assert w.as_tuples() == [
        (1, 58000), (0, 58000),
        (1, 95000), (0, 96000),
        (1, 58000), (0, 58000),
    ]


def test_tc_gen_04_dcc_packet_framing_and_checksum():
    """TC-GEN-04: complete bit sequence of the RCN-211 example packet."""
    assert dcc.packet_bits(TC_GEN_04_DATA, sync_bits=17) == bits(TC_GEN_04_BITS)


def test_tc_gen_04_dcc_default_sync_bits_is_17():
    """TC-GEN-04: the default number of sync bits is the RCN-211 minimum of 17."""
    assert dcc.packet_bits(TC_GEN_04_DATA) == bits(TC_GEN_04_BITS)


@pytest.mark.parametrize("n", [9, 10, 12, 17])
def test_tc_gen_05_dcc_sync_bit_count(n):
    """TC-GEN-05: exactly n sync bits, then the packet start bit 0."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, sync_bits=n)
    assert seq[:n] == [1] * n
    assert seq[n] == 0
    assert seq[n:] == bits(TC_GEN_04_BITS)[17:]


def test_tc_gen_06_dcc_wrong_checksum():
    """TC-GEN-06: an explicitly given checksum is used verbatim."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, check=byte("01010001"))
    assert seq == bits("11111111111111111 0 00110111 0 01100111 0 01010001 1")
    assert byte("00110111") ^ byte("01100111") ^ byte("01010001") != 0


def test_tc_gen_07_dcc_packet_without_end_bit():
    """TC-GEN-07: omitting the end bit removes exactly the last 1."""
    seq = dcc.packet_bits(TC_GEN_04_DATA, end_bit=False)
    assert seq == bits(TC_GEN_04_BITS)[:-1]


# RCN-213 2.1, linear column: A10...A0 -> byte 1, byte 2 with D and R as letters.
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
    """TC-GEN-08: address encoding as in the RCN-213 2.1 table."""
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


def test_tc_gen_10_dcc_extended_accessory():
    """TC-GEN-10: first extended accessory address 4 = 1000-0001 0111-0001."""
    assert dcc.extended_accessory(4, byte("0000-0000")) == (
        byte("1000-0001"),
        byte("0111-0001"),
        byte("0000-0000"),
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
        lambda: dcc.basic_accessory(4, 2, 0),
        lambda: dcc.basic_accessory(4, 1, 2),
        lambda: dcc.packet_bits([256, 0]),
        lambda: dcc.extended_accessory(2048, 0),
        lambda: dcc.extended_accessory(4, 256),
    ],
    ids=["A=-1", "A=2048", "D=2", "R=2", "byte=256", "ext A=2048", "ext data=256"],
)
def test_tc_gen_12_dcc_invalid_input(call):
    """TC-GEN-12: invalid input raises an error instead of producing a signal."""
    with pytest.raises(ValueError):
        call()


# --- Waveform functions ----------------------------------------------------


def test_tc_gen_13_glitch_insertion():
    """TC-GEN-13: level inverted exactly inside the glitch, duration unchanged."""
    w = Waveform(TC_GEN_01_WAVEFORM)
    g = w.with_glitch(20000, 2000).with_glitch(57000, 2000)
    assert g.duration_ns == 316000
    inverted = [(20000, 22000), (57000, 59000)]
    for t in [0, 19999, 20000, 21999, 22000, 56999, 57000, 57999, 58000, 58999, 59000,
              115999, 116000, 215999, 216000, 315999]:
        inside = any(lo <= t < hi for lo, hi in inverted)
        expected = 1 - w.level_at(t) if inside else w.level_at(t)
        assert g.level_at(t) == expected, t
    assert g.merged().as_tuples() == [
        (1, 20000), (0, 2000), (1, 35000), (0, 1000), (1, 1000), (0, 57000),
        (1, 100000), (0, 100000),
    ]


def test_tc_gen_14_truncation():
    """TC-GEN-14: truncation at 150000 ns."""
    w = Waveform(TC_GEN_01_WAVEFORM).truncated(150000)
    assert w.as_tuples() == [(1, 58000), (0, 58000), (1, 34000)]
    assert w.duration_ns == 150000


def test_tc_gen_15_edge_list():
    """TC-GEN-15: edge list with merged equal levels and end time."""
    w = Waveform([(1, 58000), (0, 58000), (0, 100000), (1, 100000)])
    edges, end = w.edges(start_ns=0)
    assert edges == [(0, 1), (58000, 0), (216000, 1)]
    assert end == 316000
    assert all(isinstance(t, int) for t, _ in edges)


def test_tc_gen_16_pin_mapping():
    """TC-GEN-16: active low inverts every level, active high keeps it."""
    w = Waveform(TC_GEN_01_WAVEFORM)
    assert w.to_pin(ACTIVE_LOW).as_tuples() == [
        (0, 58000), (1, 58000), (0, 100000), (1, 100000)
    ]
    assert w.to_pin(ACTIVE_HIGH) == w


# --- MM (secondary sources) ------------------------------------------------


def test_tc_gen_20_mm_pulse_shapes():
    """TC-GEN-20: long/short pulse at solenoid and locomotive rate."""
    assert mm.pulses_waveform([1], mm.SOLENOID_PULSE_NS).as_tuples() == [(1, 91000), (0, 13000)]
    assert mm.pulses_waveform([0], mm.SOLENOID_PULSE_NS).as_tuples() == [(1, 13000), (0, 91000)]
    assert mm.pulses_waveform([1], mm.LOCO_PULSE_NS).as_tuples() == [(1, 182000), (0, 26000)]
    assert mm.pulses_waveform([0], mm.LOCO_PULSE_NS).as_tuples() == [(1, 26000), (0, 182000)]


def test_tc_gen_21_mm_rest_level():
    """TC-GEN-21: rest level 0 before, between and after the packets; pulses start with 1."""
    positions = mm.solenoid_positions(34, 1, 1)
    w = mm.double_packet_waveform(positions, t1_ns=600000, t2_ns=2000000)
    segs = w.as_tuples()
    # Each pulse is (1, high), (0, low); the pauses are level-0 segments.
    assert segs[0][0] == 1
    assert segs[-1][0] == 0
    assert w.level_at(1872000) == 0  # first instant of pause t1
    assert w.level_at(w.duration_ns - 1) == 0  # end of pause t2
    assert segs[36] == (0, 600000)  # pause t1 directly after the 18 pulses
    assert segs[37][0] == 1  # second packet starts with a pulse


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
    """TC-GEN-25: 18 pulses; 1872000 ns solenoid, 3744000 ns locomotive."""
    p = mm.solenoid_positions(34, 1, 1)
    assert len(mm.positions_pulses(p)) == 18
    assert mm.packet_waveform(p, mm.SOLENOID_PULSE_NS).duration_ns == 1872000
    assert mm.packet_waveform(p, mm.LOCO_PULSE_NS).duration_ns == 3744000


def test_tc_gen_26_mm_double_packet():
    """TC-GEN-26: packet, pause t1, identical packet, pause t2."""
    p = mm.solenoid_positions(34, 1, 1)
    w = mm.double_packet_waveform(p, t1_ns=600000, t2_ns=2000000)
    assert w.duration_ns == 2 * 1872000 + 600000 + 2000000
    single = mm.packet_waveform(p).as_tuples()
    segs = w.as_tuples()
    assert segs[:36] == single
    assert segs[36] == (0, 600000)
    assert segs[37:73] == single
    assert segs[73] == (0, 2000000)
    assert len(segs) == 74


def test_tc_gen_26_mm_double_packet_has_no_default_pauses():
    """TC-GEN-26: t1 and t2 must be given explicitly (open until capture M8)."""
    p = mm.solenoid_positions(34, 1, 1)
    with pytest.raises(TypeError):
        mm.double_packet_waveform(p)


@pytest.mark.parametrize(
    "call",
    [
        lambda: mm.address_trits(-1),
        lambda: mm.address_trits(81),
        lambda: mm.solenoid_positions(34, 8, 1),
        lambda: mm.solenoid_positions(34, 1, 2),
        lambda: mm.positions_pulses((3, 0, 0, 0, 0, 0, 0, 0, 0)),
    ],
    ids=["address=-1", "address=81", "coil=8", "enable=2", "trit=3"],
)
def test_tc_gen_27_mm_invalid_input(call):
    """TC-GEN-27: invalid input raises an error instead of producing a signal."""
    with pytest.raises(ValueError):
        call()
