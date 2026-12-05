# SPDX-License-Identifier: Apache-2.0
"""Integration tests ``InputSync`` -> ``DccReceiver`` (issue #75).

Test cases: integration part of TC-DCC-05 (``docs/test_cases.md``, section
DCC). The unit part of TC-DCC-05 is in ``tests/unit/test_dcc_receiver.py``.

The bench (``capture_bench.py``) replays a window of an MS2 capture at the
``raw`` pin of ``InputSync`` with the default glitch filter
(``timing.GLITCH_CYCLES_DEFAULT``), feeds ``InputSync.track`` to
``DccReceiver`` and records the receiver outputs. Both ways of connecting the
optocoupler are tested. Every expected value comes from the catalogue, its
DCC conventions, ``docs/protocols.md`` 4 or the capture itself, none from a
simulation run.
"""

from __future__ import annotations

import pytest

import capture_bench as B
from weichendekoder import timing as T

# --------------------------------------------------------------------------
# TC-DCC-05 (integration): m4_dcc_idle.csv around 993.954 ms
# --------------------------------------------------------------------------

#: Window of the catalogue entry TC-DCC-05: from the edge before a 6 ms level
#: to the end of the 6.0 ms level after the pulse. The 16 µs of level after
#: 999.983905 ms are the end of the record, not track signal; they are left out.
CAPTURE = "m4_dcc_idle.csv"
WINDOW_BEGIN_NS = 987_177_187
WINDOW_END_NS = 999_983_905
#: The short pulse (docs/protocols.md 4: m4_dcc_idle.csv at 993.954 ms).
PULSE_BEGIN_NS = 993_954_317

#: Packet after the window: ``81 F8 79`` (MS2 turnout 1 red, activate) with the
#: generator defaults (17 sync bits, nominal halves; DCC conventions) gives the
#: command (DCC, 0, 0, 1, 0) with dcc_offset = 0 (TC-DCC-02, TC-DCC-07).
PACKET = (0x81, 0xF8)
PACKET_CMD = (B.DCC, 0, 0, 1, 0)
#: Gap after the packet that closes its end bit (DCC conventions: 2.5 ms).
GAP_C = T.us_to_cycles(2500)


def tc_dcc_05_stim() -> B.Stim:
    st = B.Stim()
    st.capture(CAPTURE, WINDOW_BEGIN_NS, WINDOW_END_NS, "capture")
    st.packet(PACKET, "packet")
    st.level(GAP_C, "after")
    return st


def test_tc_dcc_05_integration_stimulus():
    """TC-DCC-05 (integration), stimulus check: the window holds what the
    catalogue and docs/protocols.md 4 describe.

    Values from the capture and docs/protocols.md 4: the window starts with a
    constant level of about 6.0 ms, the 3.80–3.85 µs pulse (7.6–7.7 c, so 7 or
    8 c after rounding to the nearest clock edge) comes after an interval of
    about 99.7 µs and before a constant level of about 6.0 ms; no other
    interval below 10 µs occurs. The packet starts with the level opposite to
    the last level of the window (DCC conventions).
    """
    st = tc_dcc_05_stim()
    capture_c = st.marks[1][1]
    segs = []  # (start cycle, level, cycles) inside the window
    t = 0
    for level, n in st.segments:
        if t >= capture_c:
            break
        segs.append((t, level, n))
        t += n
    assert t == capture_c, "the window and the packet share no segment"
    # Window starts with the edge before a constant level of about 6.0 ms.
    assert segs[0][1] == 1 and 5900 <= segs[0][2] / 2 <= 6100, segs[0]
    # The pulse: the only segment below 10 µs.
    short = [s for s in segs if s[2] < T.us_to_cycles(10)]
    assert len(short) == 1, short
    i = segs.index(short[0])
    start, level, n = short[0]
    assert n in (7, 8), n
    assert start == B.ns_to_edge(PULSE_BEGIN_NS) - B.ns_to_edge(WINDOW_BEGIN_NS)
    assert 99 <= segs[i - 1][2] / 2 <= 101, segs[i - 1]
    # After the pulse the opposite level for about 6.0 ms, the last segment.
    assert i == len(segs) - 2
    assert segs[-1][1] == 1 - level and 5900 <= segs[-1][2] / 2 <= 6100, segs[-1]
    # The packet starts with the opposite level of the 6.0 ms level.
    assert st.segments[len(segs)][0] == 1 - segs[-1][1]


@pytest.mark.parametrize("opto", B.OPTO)
def test_tc_dcc_05_capture_pulse_then_packet(opto):
    """TC-DCC-05 (integration): ``m4_dcc_idle.csv`` from 987.177 ms to
    999.984 ms (mfx-like cells, the 3.83 µs pulse at 993.954 ms, the 6.0 ms
    level), then ``81 F8 79``, through ``InputSync`` (default filter) and
    ``DccReceiver``.

    Expected (catalogue TC-DCC-05 and DCC conventions): the packet is received
    (command (DCC, 0, 0, 1, 0), 28 bit strobes, one packet_ok, PACKET_OK with
    data 0x1000, no error); the window, which contains no DCC packet
    (tests/captures/README.md), gives no output at all, in particular no
    command, no error strobe and no diag error event.
    """
    st = tc_dcc_05_stim()
    events = B.simulate(st, opto)
    sl = B.slots(st, events, B.sync_delay())
    B.expect_silent(sl["lead"], "TC-DCC-05 before the window")
    B.expect_silent(sl["capture"], "TC-DCC-05 capture window with the 3.83 µs pulse")
    B.expect_packet(sl["packet"], 3, PACKET_CMD, "TC-DCC-05 packet after the window")
    B.expect_silent(sl["after"], "TC-DCC-05 gap after the packet")


# --------------------------------------------------------------------------
# Test method: bench self-checks
# --------------------------------------------------------------------------

@pytest.mark.parametrize("opto", B.OPTO)
def test_bench_recorder_matches_literal_reading(opto):
    """Test method: recorded outputs equal outputs read before every clock edge.

    Stimulus with a correct packet and one with a wrong checksum, so that
    bit, packet_ok, error, cmd and diag outputs all occur.
    """
    st = B.Stim()
    st.level(GAP_C)
    st.packet(PACKET, "a")
    st.level(GAP_C)
    st.packet(PACKET, "b", check=0x78)
    st.level(GAP_C)
    recorded, literal = B.simulate(st, opto, literal=True)
    assert recorded == literal
    assert any(e.cmd for e in recorded) and any(e.error for e in recorded)


def test_bench_line_level_to_raw():
    """Test method: line level to ``raw`` for both optocouplers.

    ``InputSync`` inverts ``raw`` (interfaces.INPUT_SYNC: ``track`` = 1 while
    the optocoupler conducts); ``Z`` means the optocoupler does not conduct
    (DCC conventions, "Captures").
    """
    st = B.Stim(segments=[[1, 3], [0, 4], ["Z", 5]])
    assert st.raw_runs("as_described") == [(0, 3), (1, 4), (1, 5)]
    assert st.raw_runs("inverted") == [(1, 3), (0, 4), (1, 5)]
