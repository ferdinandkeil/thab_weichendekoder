# SPDX-License-Identifier: Apache-2.0
"""Replay of the M14 MS2 captures through both receivers (issue #68).

Test case: TC-CAP-01 (``docs/test_cases.md``, area CAP). Every record
``tests/captures/m14_*.csv`` is replayed in full, once as captured and once
inverted, at the ``raw`` pin of ``InputSync`` (default glitch filter), whose
``track`` drives ``DccReceiver`` (``dcc_offset`` = 0) and ``MmReceiver``
(``mm_enable`` = 1) side by side with the ticks of ``TickGen`` (CAP
conventions, "Chain and level"; bench ``capture_bench.PairHarness``).

The expected commands and ``packet_ok`` counts are copied by hand from the
table *CAP capture cases (TC-CAP-01)* of the catalogue (approved by Prof.
Keil on 2026-12-05). They come from the notes taken while recording and an
independent decode of the captures, never from a simulation of the design.
The decode script is neither imported nor run here.

One test per record and polarity, so that the 36 long runs spread over the
CI shards and the ``pytest-xdist`` workers; all are marked ``slow``.
"""

from __future__ import annotations

import pytest

import capture_bench as B

# --------------------------------------------------------------------------
# Expected values: table "CAP capture cases (TC-CAP-01)", docs/test_cases.md
# --------------------------------------------------------------------------
# A command is (proto, turnout, position, activate, all_off); turnout is
# 0-based (MS2 turnout n gives n - 1). Each list entry is (command, count):
# the command appears exactly ``count`` times in a row on ``cmd``.

DCC, MM = B.DCC, B.MM


def _d(turnout, position, activate):
    return (DCC, turnout, position, activate, 0)


def _m(turnout, position, activate):
    return (MM, turnout, position, activate, 0)


#: record -> (DccReceiver commands, MmReceiver commands, DCC packet_ok count)
CAP_CASES = {
    "m14_dcc_01.csv": ([(_d(0, 0, 1), 4), (_d(0, 0, 0), 2), (_d(0, 1, 1), 4), (_d(0, 1, 0), 2)],
                       [], 12),
    "m14_dcc_02.csv": ([(_d(4, 0, 1), 4), (_d(4, 0, 0), 2), (_d(19, 1, 1), 4), (_d(19, 1, 0), 2)],
                       [], 12),
    "m14_dcc_03.csv": ([(_d(256, 0, 1), 16), (_d(256, 0, 0), 2),
                        (_d(257, 1, 1), 4), (_d(257, 1, 0), 2)],
                       [], 24),
    "m14_dcc_04.csv": ([(_d(1, 0, 1), 4), (_d(1, 0, 0), 2), (_d(2, 1, 1), 4), (_d(2, 1, 0), 2)],
                       [], 12),
    "m14_dcc_05.csv": ([], [], 2),
    "m14_dcc_06.csv": ([], [], 0),
    "m14_dcc_07.csv": ([(_d(7, 0, 1), 4), (_d(7, 0, 0), 2), (_d(8, 0, 1), 4), (_d(8, 0, 0), 2)],
                       [], 12),
    "m14_dcc_08.csv": ([(_d(2, 0, 1), 4), (_d(2, 0, 0), 2), (_d(2, 1, 1), 4), (_d(2, 1, 0), 2),
                        (_d(2, 0, 1), 4), (_d(2, 0, 0), 2)],
                       [], 18),
    "m14_dcc_09.csv": ([], [], 0),
    "m14_dcc_10.csv": ([(_d(252, 0, 1), 4), (_d(252, 0, 0), 2),
                        (_d(253, 1, 1), 12), (_d(253, 1, 0), 2)],
                       [], 20),
    "m14_mm_01.csv": ([],
                      [(_m(0, 0, 1), 4), (_m(0, 0, 0), 4), (_m(0, 1, 1), 4), (_m(0, 1, 0), 4)], 0),
    "m14_mm_02.csv": ([],
                      [(_m(3, 0, 1), 4), (_m(0, 0, 0), 4), (_m(98, 1, 1), 4), (_m(96, 1, 0), 4)], 0),
    "m14_mm_03.csv": ([],
                      [(_m(256, 0, 1), 12), (_m(256, 0, 0), 4),
                       (_m(277, 1, 1), 4), (_m(276, 1, 0), 4)], 0),
    "m14_mm_04.csv": ([], [], 0),
    "m14_mm_05.csv": ([],
                      [(_m(0, 0, 1), 4), (_m(0, 0, 0), 4), (_m(1, 1, 1), 4), (_m(0, 1, 0), 4)], 0),
    "m14_mm_06.csv": ([],
                      [(_m(4, 1, 1), 12), (_m(4, 1, 0), 4), (_m(8, 0, 1), 4), (_m(8, 0, 0), 4)], 0),
    "m14_mm_07.csv": ([],
                      [(_m(2, 0, 1), 4), (_m(0, 0, 0), 4), (_m(2, 1, 1), 4), (_m(0, 1, 0), 4),
                       (_m(2, 0, 1), 4), (_m(0, 0, 0), 4)], 0),
    "m14_mm_08.csv": ([], [], 0),
}

# Allowed error windows (CAP conventions, "Allowed errors"): the table allows
# none, for both receivers in every record and both polarities, so the test
# accepts no error strobe and no diag error event at all.


def _expand(entries) -> list:
    return [cmd for cmd, n in entries for _ in range(n)]


# --------------------------------------------------------------------------
# Transcription check (fast)
# --------------------------------------------------------------------------

def test_tc_cap_01_table_totals():
    """TC-CAP-01, test method: the copied table matches the totals the
    catalogue states below it.

    Catalogue: 18 records (D-047); 112 DCC packets (110 basic accessory, 2
    idle) in the 10 DCC records; 240 MM accessory packets (120 commands) in the
    8 MM records; each record gives commands only on the receiver of its
    protocol.
    """
    assert len(CAP_CASES) == 18
    assert sorted(CAP_CASES) == sorted(p.name for p in B.CAPTURES.glob("m14_*.csv"))
    dcc_records = [r for r in CAP_CASES if r.startswith("m14_dcc_")]
    mm_records = [r for r in CAP_CASES if r.startswith("m14_mm_")]
    assert len(dcc_records) == 10 and len(mm_records) == 8
    assert sum(CAP_CASES[r][2] for r in dcc_records) == 112
    assert sum(len(_expand(CAP_CASES[r][0])) for r in dcc_records) == 110
    assert sum(len(_expand(CAP_CASES[r][1])) for r in mm_records) == 120
    for r in mm_records:
        assert CAP_CASES[r][0] == [] and CAP_CASES[r][2] == 0, r
    for r in dcc_records:
        assert CAP_CASES[r][1] == [], r
    for r, (dcc_cmds, mm_cmds, _) in CAP_CASES.items():
        assert all(c[0] == DCC for c, _ in dcc_cmds), r
        assert all(c[0] == MM for c, _ in mm_cmds), r


def test_tc_cap_01_whole_capture_stimulus():
    """TC-CAP-01, test method: the stimulus of a record covers the record from
    its first to its last row (CAP conventions, "Start and end"), with edges
    on the nearest clock edge, and maps the levels as the conventions say.

    Values from the capture file itself: first row at 0 ns, end at the time
    of the last row.
    """
    name = "m14_dcc_01.csv"
    rows, end_ns = B.read_capture(name)
    st = B.whole_capture(name)
    assert rows[0][0] == 0
    assert st.length == B.ns_to_edge(end_ns)
    assert st.segments[0][0] == rows[0][1]
    # As captured: level 1 gives raw = 0, level 0 gives raw = 1; inverted
    # swaps them; Z gives raw = 1 in both (CAP conventions).
    probe = B.Stim()
    probe.segments = [[1, 3], [0, 4], ["Z", 5]]
    assert probe.raw_runs("as_described") == [(0, 3), (1, 4), (1, 5)]
    assert probe.raw_runs("inverted") == [(1, 3), (0, 4), (1, 5)]


@pytest.mark.parametrize("opto", B.OPTO)
def test_pair_bench_recorder_matches_literal_reading(opto):
    """Test method: the recorders of ``PairHarness`` give the same outputs as
    reading both receivers before every clock edge.

    Stimulus: ``m14_mm_01.csv`` from 1420 to 1455 ms (MM traffic of the MS2
    with the command "turnout 1 red on" from 1427 ms, README entry; an MM
    command lasts 22.4 ms, ``docs/protocols.md`` 3.4), then a correct DCC
    packet and one with a wrong checksum from the signal generator, so that
    bit, packet_ok, error, cmd and diag outputs occur on both receivers.
    """
    st = B.Stim()
    st.capture("m14_mm_01.csv", 1_420_000_000, 1_455_000_000)
    gap = B.T.us_to_cycles(2500)
    st.level(gap)
    st.packet((0x81, 0xF8))
    st.level(gap)
    st.packet((0x81, 0xF8), check=0x78)
    st.level(gap)
    recorded, literal = B.simulate_pair(st, opto, literal=True)
    assert recorded == literal
    assert any(e.cmd for e in recorded["dcc"]) and any(e.error for e in recorded["dcc"])
    assert any(e.cmd for e in recorded["mm"]) and any(e.bit for e in recorded["mm"])


# --------------------------------------------------------------------------
# TC-CAP-01: replay of every M14 record, both polarities
# --------------------------------------------------------------------------

@pytest.mark.slow
@pytest.mark.parametrize("opto", B.OPTO)
@pytest.mark.parametrize("record", sorted(CAP_CASES))
def test_tc_cap_01_replay(record, opto):
    """TC-CAP-01: replay of one M14 record in one polarity.

    Expected (catalogue TC-CAP-01, table *CAP capture cases*), for each
    receiver: (a) exactly the commands of the table, in this order and
    number, and no other element on ``cmd``; (b) ``DccReceiver``: as many
    ``packet_ok`` strobes as the column *DCC packets*; (c) no ``error`` strobe
    and no ``diag`` error event (the table allows no error window).
    """
    dcc_cmds, mm_cmds, dcc_packets = CAP_CASES[record]
    expected = {"dcc": _expand(dcc_cmds), "mm": _expand(mm_cmds)}
    events = B.simulate_pair(B.whole_capture(record), opto)
    problems = []
    for rx in B.RECEIVERS:
        evs = events[rx]
        cmds = [e.cmd for e in evs if e.cmd is not None]
        if cmds != expected[rx]:
            problems.append(f"{rx}: commands {cmds}, expected {expected[rx]}")
        errors = [(e.cycle, e.diag) for e in evs if e.error]
        if errors:
            problems.append(f"{rx}: error strobes at cycles {errors}")
        diag_errors = [(e.cycle, e.diag) for e in evs
                       if e.diag is not None and e.diag[0] in B.ERROR_KINDS]
        if diag_errors:
            problems.append(f"{rx}: diag error events {diag_errors}")
    ok = sum(e.packet_ok for e in events["dcc"])
    if ok != dcc_packets:
        problems.append(f"dcc: {ok} packet_ok strobes, expected {dcc_packets}")
    assert not problems, f"TC-CAP-01 {record} ({opto}):\n" + "\n".join(problems)
