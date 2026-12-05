# SPDX-License-Identifier: Apache-2.0
"""Module tests of ``MmReceiver`` (issue #60): TC-MM-01 to TC-MM-14.

``MmReceiver`` is tested as a black box through its signature ports. Signals,
windows and expected outputs follow the conventions of the catalogue area MM
(``docs/test_cases.md``, D-045); the helpers are in ``mm_bench.py``. Every
case with a generated signal runs as described and inverted.
"""

import pytest

import mm_bench as B
from mm_bench import Expect, MmTrack, apply_pair_rule, check, coil_positions, positions
from weichendekoder import interfaces as I
from weichendekoder import timing as T

POLARITY = pytest.mark.parametrize("invert", [False, True], ids=["as_is", "inverted"])

TIMING_ERR = I.DiagKind.TIMING_ERR
FRAMING_ERR = I.DiagKind.FRAMING_ERR
CHECKSUM_ERR = I.DiagKind.CHECKSUM_ERR


def run(track: MmTrack, invert: bool, **kw) -> B.Obs:
    return B.simulate(track.runs(invert), **kw)


def commands_of(track: MmTrack, cmds) -> list:
    """Place the commands one after another; return their packet lists."""
    out = []
    for pos in cmds:
        start = None if not out else out[-1][-1].s18 + B.NEXT_COMMAND
        out.append(track.command(pos, start=start))
    return out


def expect_commands(groups, exp: Expect) -> None:
    """Each group of 8 packets gives 4 commands, 8 packet_ok, 72 bit."""
    for i, packets in enumerate(groups):
        assert apply_pair_rule(exp, packets, f"command {i + 1} ") == 4


# --------------------------------------------------------------------------
# Decoding rule used for the expected values (no DUT)
# --------------------------------------------------------------------------


def test_tc_mm_02_decoding_rule_matches_measured_examples():
    """TC-MM-02 (source): the decoding rule of the catalogue gives the MS2
    turnout numbers measured in ``docs/protocols.md`` 3.4: turnout 1 → *v* 1,
    5 → 2, 9 → 3, 256 → 64, 257 → 65, 320 → 0, and turnout *n* gives
    ``turnout`` = *n* − 1 (positions 7, 8 = (*n* − 1) mod 4)."""
    for n, v in [(1, 1), (5, 2), (9, 3), (256, 64), (257, 65), (320, 0)]:
        k = (n - 1) % 4
        pos = positions(v, 0, 0, k & 1, k >> 1, 1)
        assert B.expected_command(pos) == B.Command(n - 1, 0, 1)
    # measured trits (docs/protocols.md 3.4)
    assert positions(64)[:4] == (1, 0, 1, B.OPEN)
    assert positions(65)[:4] == (B.OPEN, 0, 1, B.OPEN)
    assert positions(2)[:4] == (B.OPEN, 0, 0, 0)
    # measured off packet of turnout 4 green: 1 0 0 0 | 0 1 0 0 0
    assert B.expected_command((1, 0, 0, 0, 0, 1, 0, 0, 0)) == B.Command(0, 1, 0)


def test_bench_applies_inputs_in_their_cycle():
    """Bench self-check (all MM cases): a ``track`` level given for cycle c,
    ``mm_enable`` changed for cycle c and ``tick_1us`` are seen by the module
    at edge c; ``tick_1us`` is 1 in the cycles P, 2P, … (``TickGen``, D-031),
    also while and after the reset is held."""
    runs = [(0, 9), (1, 3), (0, 20)]  # track = 1 in cycles 10, 11, 12
    obs = B.simulate(runs, enable=[(15, 0), (17, 1)], reset=[(20, 1), (25, 0)],
                     record_inputs=True)
    seen = {}
    level = (0, 0, 1)
    changes = dict((c, v) for c, *v in [(c, *rest) for c, *rest in obs.inputs])
    for c in range(1, B.runs_length(runs) + 1):
        if c in changes:
            level = tuple(changes[c])
        seen[c] = level
    p = T.TICK_1US_CYCLES
    for c, (track, tick, enable) in seen.items():
        assert track == (1 if 10 <= c <= 12 else 0), c
        assert enable == (0 if 15 <= c <= 16 else 1), c
        assert tick == (1 if c % p == 0 else 0), c


# --------------------------------------------------------------------------
# TC-MM-02, TC-MM-07 (a): addresses and coils
# --------------------------------------------------------------------------

#: Fast subset of TC-MM-02 (a); the other values are marked slow.
TC_MM_02A_FAST = (0, 1, 2, 3, 13, 26, 40, 53, 64, 79)


@POLARITY
@pytest.mark.parametrize(
    "v", [v if v in TC_MM_02A_FAST else pytest.param(v, marks=pytest.mark.slow) for v in range(80)]
)
def test_tc_mm_02a_every_address_value(v, invert):
    """TC-MM-02 (a): address value *v* with coil (0, 0, 0) and (1, 1, 1),
    position 9 = 1: per command 4 ``cmd`` elements of the decoding rule,
    8 ``packet_ok``, 72 ``bit``, no error."""
    track = MmTrack()
    groups = commands_of(track, [coil_positions(v, 0), coil_positions(v, 7)])
    exp = Expect()
    expect_commands(groups, exp)
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("v", [1, 2, 3, 64, 65, 0])
def test_tc_mm_02b_07a_all_coils(v, invert):
    """TC-MM-02 (b), and TC-MM-07 (a) in the inverted run: *v* = 1, 2, 3,
    64, 65, 0 with all 8 coils, position 9 = 1: per command 4 ``cmd``
    elements, 8 ``packet_ok``, 72 ``bit``, no error."""
    track = MmTrack()
    groups = commands_of(track, [coil_positions(v, coil) for coil in range(8)])
    exp = Expect()
    expect_commands(groups, exp)
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-03: off packets
# --------------------------------------------------------------------------


@POLARITY
@pytest.mark.parametrize("v", [1, 2, 64, 0])
def test_tc_mm_03_off_packet_names_first_turnout(v, invert):
    """TC-MM-03: position 9 = 0 for *v* = 1, 2, 64, 0 and all 8
    combinations of positions 6–8 (for *v* = 1 among them the measured off
    packet of turnout 4 green ``1 0 0 0 | 0 1 0 0 0``): ``turnout`` = 4 (*a* −
    1), ``position`` = position 6, ``activate`` = 0, 4 elements per command."""
    a = 80 if v == 0 else v
    cmds = [coil_positions(v, coil, pos9=0) for coil in range(8)]
    if v == 1:
        assert (1, 0, 0, 0, 0, 1, 0, 0, 0) in cmds
    track = MmTrack()
    groups = commands_of(track, cmds)
    exp = Expect()
    expect_commands(groups, exp)
    for (_, _, cmd, _), pos in zip(exp.cmds, [p for p in cmds for _ in range(4)]):
        assert cmd == B.Command(4 * (a - 1), pos[5], 0)  # catalogue values
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-04: pairs and copy gap
# --------------------------------------------------------------------------

POS_A = coil_positions(1, 0)  # turnout 1 red, on
POS_B = coil_positions(2, 3)  # turnout 6 green, on


@POLARITY
def test_tc_mm_04a_one_command(invert):
    """TC-MM-04 (a): one command of 8 packets gives 4 commands."""
    track = MmTrack()
    packets = track.command(POS_A)
    exp = Expect()
    assert apply_pair_rule(exp, packets) == 4
    check(run(track, invert), exp)


@POLARITY
def test_tc_mm_04b_single_packet(invert):
    """TC-MM-04 (b): a single valid packet gives 1 ``packet_ok``, no command,
    no error."""
    track = MmTrack()
    packets = [track.packet(POS_A)]
    exp = Expect()
    assert apply_pair_rule(exp, packets) == 0
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("tick_phase", [0, 1])
@pytest.mark.parametrize("gap_us, paired", [(T.MM_COPY_GAP_MAX_US - 1, True),
                                            (T.MM_COPY_GAP_MAX_US + 2, False)],
                         ids=["inside", "outside"])
def test_tc_mm_04c_copy_gap(gap_us, paired, tick_phase, invert):
    """TC-MM-04 (c): two equal packets, the copy *s*₁ at
    ``MM_COPY_GAP_MAX_US`` − 1 µs (command) and + 2 µs (no command, no
    error) after *s*₁₈; both phases of ``tick_1us``."""
    track = MmTrack()
    first = track.packet(POS_A)
    second = track.packet(POS_A, start=first.s18 + T.us_to_cycles(gap_us))
    exp = Expect()
    assert apply_pair_rule(exp, [first, second]) == (1 if paired else 0)
    check(run(track, invert, tick_phase=tick_phase), exp)


@POLARITY
def test_tc_mm_04d_three_equal_packets(invert):
    """TC-MM-04 (d): 3 equal packets give 1 command."""
    track = MmTrack()
    packets = track.command(POS_A, packets=3)
    exp = Expect()
    assert apply_pair_rule(exp, packets) == 1
    check(run(track, invert), exp)


@POLARITY
def test_tc_mm_04e_next_command_after_t1(invert):
    """TC-MM-04 (e): two commands for different turnouts, the second
    starting 1700 c after the last packet of the first: 4 + 4 commands, no
    error (the last packet of the first command was used)."""
    track = MmTrack()
    first = track.command(POS_A)
    second = track.command(POS_B, start=first[-1].s18 + B.T1)
    exp = Expect()
    assert apply_pair_rule(exp, first + second) == 8
    assert not exp.errors
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-05: different copies
# --------------------------------------------------------------------------


def differ_in(pos, i):
    """``pos`` with position ``i`` (1–9) changed: trits to the next value,
    binary positions flipped."""
    p = list(pos)
    p[i - 1] = (p[i - 1] + 1) % 3 if i <= 4 else 1 - p[i - 1]
    return tuple(p)


@POLARITY
def test_tc_mm_05a_different_copy_then_repeat(invert):
    """TC-MM-05 (a): packet A, then B ≠ A within the copy gap, then B again:
    ``CHECKSUM_ERR`` at the second packet (with its ``packet_ok``), then one
    command B."""
    track = MmTrack()
    a = track.packet(POS_A)
    b1 = track.packet(POS_B, start=a.s18 + B.T1)
    b2 = track.packet(POS_B, start=b1.s18 + B.T2)
    exp = Expect()
    assert apply_pair_rule(exp, [a, b1, b2]) == 1
    assert [e[3] for e in exp.errors] == ["packet 2"]
    assert exp.cmds[0][3] == "packet 3"
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("i", range(1, 10))
def test_tc_mm_05b_alternating_copies(i, invert):
    """TC-MM-05 (b): A, B, A, B, … for 8 packets, B differing from A in
    position ``i``: no command; a ``CHECKSUM_ERR`` for each packet from the
    second on."""
    pos_b = differ_in(POS_A, i)
    track = MmTrack()
    packets = []
    for n in range(8):
        start = None if not packets else packets[-1].s18 + (B.T1 if n % 2 == 1 else B.T2)
        packets.append(track.packet(POS_A if n % 2 == 0 else pos_b, start=start))
    exp = Expect()
    assert apply_pair_rule(exp, packets) == 0
    assert len(exp.errors) == 7 and not exp.cmds
    check(run(track, invert), exp)


#: TC-MM-05 (c): (pulse that differs, positions of A, positions of B). Both
#: give a command (v = 1-79, position 5 = 0).
ONE_PULSE_CASES = {
    # (i) pulse 1, position 1: short-short (trit 0, v = 3) <-> long-short (open, v = 5)
    "i_pulse1": (1, coil_positions(3, 0), coil_positions(5, 0)),
    # (ii) pulse 2, position 1: long-long (trit 1, v = 4) <-> long-short (open, v = 5)
    "ii_pulse2": (2, coil_positions(4, 0), coil_positions(5, 0)),
    # (iii) the same at position 4: trit 0 (v = 1) <-> open (v = 55) ...
    "iii_pulse7": (7, coil_positions(1, 0), coil_positions(55, 0)),
    # ... and trit 1 (v = 28) <-> open (v = 55)
    "iii_pulse8": (8, coil_positions(28, 0), coil_positions(55, 0)),
}


@POLARITY
@pytest.mark.parametrize("direction", ["forward", "backward"])
@pytest.mark.parametrize("case", sorted(ONE_PULSE_CASES))
def test_tc_mm_05c_copies_differing_in_one_pulse(case, direction, invert):
    """TC-MM-05 (c): A, then B differing from A in exactly one pulse, then B
    again, A and B both giving a command: ``CHECKSUM_ERR`` at the second
    packet (with its ``packet_ok``), then one command B, never a command A.
    The "↔" of the catalogue is run in both directions."""
    k, pos_a, pos_b = ONE_PULSE_CASES[case]
    if direction == "backward":
        pos_a, pos_b = pos_b, pos_a
    ta, tb = B.pulse_types(pos_a), B.pulse_types(pos_b)
    assert [i + 1 for i in range(18) if ta[i] != tb[i]] == [k]
    pair = (k + 1) // 2 * 2
    want = {(S, S), (L, S)} if k % 2 == 1 else {(L, L), (L, S)}
    assert {tuple(ta[pair - 2:pair]), tuple(tb[pair - 2:pair])} == want
    cmd_a, cmd_b = B.expected_command(pos_a), B.expected_command(pos_b)
    assert cmd_a is not None and cmd_b is not None and cmd_a != cmd_b
    track = MmTrack()
    a = track.packet(pos_a)
    b1 = track.packet(pos_b, start=a.s18 + B.T1)
    b2 = track.packet(pos_b, start=b1.s18 + B.T2)
    exp = Expect()
    assert apply_pair_rule(exp, [a, b1, b2]) == 1
    assert [e[3] for e in exp.errors] == ["packet 2"]
    assert exp.cmds[0][2] == cmd_b and exp.cmds[0][3] == "packet 3"
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-06: valid packets without effect
# --------------------------------------------------------------------------


@POLARITY
@pytest.mark.parametrize("pos", [positions(1, pos5=1, pos6=1, pos9=1), positions(80)],
                         ids=["position5", "v80"])
def test_tc_mm_06_valid_packets_without_effect(pos, invert):
    """TC-MM-06: commands with (a) position 5 = 1, (b) *v* = 80 (``open open
    open open``): 8 ``packet_ok``, 72 ``bit``, no command, no error."""
    assert B.expected_command(pos) is None
    track = MmTrack()
    packets = track.command(pos)
    exp = Expect()
    assert apply_pair_rule(exp, packets) == 0
    assert not exp.errors and len(exp.oks) == 8
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-07: polarity and rest level
# --------------------------------------------------------------------------


def mfx_like(cells: int, seed: int = 7, half: int = 100) -> list[tuple[int, int]]:
    """Runs of an mfx-like biphase mark signal ("100 µs cells, 50 µs
    halves", ``docs/protocols.md`` 4): every cell starts with a change, a "1"
    has another in the middle; the sync pattern 0 1 1 1 0 without the
    changes between its 2nd and 3rd and its 3rd and 4th bit is sent every 32
    cells. Level 1 first; relative levels (1 = away from rest)."""
    import random

    rng = random.Random(seed)
    halves: list[int] = []
    level = 0
    n = 0
    while n < cells:
        if n % 32 == 0 and n + 5 <= cells:
            bits, keep = [0, 1, 1, 1, 0], {2, 3}  # no change at the start of bits 3 and 4
        else:
            bits, keep = [rng.randint(0, 1)], set()
        for j, bit in enumerate(bits):
            if j not in keep:
                level ^= 1
            halves.append(level)
            if bit:
                level ^= 1
            halves.append(level)
        n += len(bits)
    return B.concat_runs([(lv, half) for lv in halves])


@POLARITY
@pytest.mark.parametrize("rest, accepted", [(T.MM_PAUSE_MIN_CYCLES - 1, False),
                                            (T.MM_PAUSE_MIN_CYCLES, True)],
                         ids=["rest_minus_1", "rest_exact"])
def test_tc_mm_07bc_rest_after_other_signal(rest, accepted, invert):
    """TC-MM-07 (b), (c) after other signal: the first packet follows a rest
    of ``MM_PAUSE_MIN_CYCLES`` − 1 cycles (no output for it; packets 2–8 give
    3 commands) or exactly ``MM_PAUSE_MIN_CYCLES`` (all 4 commands). The
    other signal is an mfx-like burst that ends at the rest level."""
    track = MmTrack()
    burst = mfx_like(40)
    while burst[-1][0] == 0:  # end with an away run, rest follows
        burst.pop()
    track.level_runs(burst)
    last_away_end = track.cursor - 1  # first cycle back at rest
    assert track.runs(invert=False)[-1][0] == 0
    packets = track.command(POS_A, start=last_away_end + rest)
    exp = Expect()
    exp.silent(1, packets[0].s1 - 1, "other signal")
    if accepted:
        assert apply_pair_rule(exp, packets) == 4
    else:
        exp.silent(packets[0].s1, packets[1].s1 - 1, "packet 1")
        assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("rest, accepted", [(T.MM_PAUSE_MIN_CYCLES - 1, False),
                                            (T.MM_PAUSE_MIN_CYCLES, True)],
                         ids=["rest_minus_1", "rest_exact"])
def test_tc_mm_07bc_rest_after_reset(rest, accepted, invert):
    """TC-MM-07 (b), (c) after reset: reset for 5 cycles with ``track`` at
    rest, released so that cycle R is the first cycle without reset; the
    first packet starts in cycle R + ``rest``, so the rest after reset lasts
    ``MM_PAUSE_MIN_CYCLES`` − 1 cycles (no output for packet 1; packets 2–8
    give 3 commands) or exactly ``MM_PAUSE_MIN_CYCLES`` (4 commands)."""
    track = MmTrack()
    release = B.LEAD
    packets = track.command(POS_A, start=release + rest)
    exp = Expect()
    if accepted:
        assert apply_pair_rule(exp, packets) == 4
    else:
        exp.silent(1, packets[1].s1 - 1, "reset and packet 1")
        assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    check(run(track, invert, reset=[(release - 5, 1), (release, 0)]), exp)


@POLARITY
def test_tc_mm_07d_polarity_change(invert):
    """TC-MM-07 (d): a command, then 10 ms of the opposite level, then a
    command in the opposite polarity: both commands are received."""
    first = MmTrack()
    p1 = first.command(POS_A)
    runs1 = first.runs(invert, end=p1[-1].s18 + B.T2)
    hold = T.us_to_cycles(10_000)
    second = MmTrack(lead=0)
    p2 = second.command(POS_B, start=1)
    offset = B.runs_length(runs1) + hold
    away_level = 0 if invert else 1
    runs = B.concat_runs(runs1, [(away_level, hold)], second.runs(not invert))
    exp = Expect()
    assert apply_pair_rule(exp, p1, "first ") == 4
    assert apply_pair_rule(exp, B.shift_packets(p2, offset), "second ") == 4
    check(B.simulate(runs), exp)


# --------------------------------------------------------------------------
# TC-MM-08: window limits
# --------------------------------------------------------------------------

#: Pulses 1, 5, 17 and 18 short: trit 1 = 0, trit 3 = 0, position 9 = 0.
POS_SHORT = positions(3, pos9=0)
#: Pulses 1, 5, 17 and 18 long: trit 1 = 1, trit 3 = 1, position 9 = 1.
POS_LONG = coil_positions(10, 5)

S, L = B.SHORT, B.LONG
N = B.NOM_PERIOD


def pulse_case(kind, variant, value):
    """(away part, period) of pulse k for a window case, keeping the other
    part nominal: a period changes the longer part; a short pulse's shorter
    part is its away part, a long pulse's its back part."""
    nom_short = B.NOM_SHORT_AWAY
    if variant == "period":
        return (nom_short, value) if kind == S else (value - nom_short, value)
    if variant == "shorter":
        return (value, N) if kind == S else (N - value, N)
    raise AssertionError(variant)


#: Window cases at pulse k: (variant, type of pulse k, value, inside?).
WINDOW_CASES = [
    ("period", S, 188, True), ("period", S, 228, True),
    ("period", L, 188, True), ("period", L, 228, True),
    ("period", S, 187, False), ("period", S, 229, False),
    ("period", L, 187, False), ("period", L, 229, False),
    ("shorter", S, 16, True), ("shorter", S, 78, True),
    ("shorter", L, 16, True), ("shorter", L, 78, True),
    ("shorter", S, 15, False), ("shorter", S, 79, False),
    ("shorter", L, 15, False), ("shorter", L, 79, False),
]


def judged_cycle(variant, value, sk):
    """Cycle in which pulse k of a case outside the windows is judged: a
    pulse k < 18 when it is complete, at s_k+1, or at s_k +
    ``MM_PERIOD_MAX_CYCLES`` + 1 if no pulse has started by then ("Started
    packet with an error"). Period 187: s_k + 187; period 229: s_k + 229;
    every part case keeps the period 207: s_k + 207."""
    if variant == "period":
        return sk + min(value, T.MM_PERIOD_MAX_CYCLES + 1)
    return sk + N


@POLARITY
@pytest.mark.parametrize("k", [1, 5, 17])
@pytest.mark.parametrize("variant, kind, value, inside", WINDOW_CASES,
                         ids=[f"{v}-{'long' if t else 'short'}-{x}" for v, t, x, _ in WINDOW_CASES])
def test_tc_mm_08abcd_window_limits(k, variant, kind, value, inside, invert):
    """TC-MM-08 (a)–(d): in packet 1, at pulse k = 1, 5, 17: period 188 c
    and 228 c, shorter part 16 c and 78 c (short away part, long back part)
    give all 4 commands; 187 c, 229 c, 15 c and 79 c give a ``TIMING_ERR``
    in packet 1 with the ``bit`` strobes of the positions complete before the
    fault (k ≥ 2), or no output for packet 1 (k = 1). Packets 2–8 then give
    3 commands, no further error."""
    pos = POS_SHORT if kind == S else POS_LONG
    assert B.pulse_types(pos)[k - 1] == kind
    track = MmTrack()
    packets = track.command(pos, first_overrides={k: pulse_case(kind, variant, value)})
    exp = Expect()
    if inside:
        assert apply_pair_rule(exp, packets) == 4
    else:
        p1 = packets[0]
        judged = judged_cycle(variant, value, p1.s(k))
        if k == 1:
            exp.silent(p1.s1, packets[1].s1 - 1, "packet 1")
        else:
            exp.error(p1, TIMING_ERR, judged, (k - 1) // 2, "packet 1")
        assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    check(run(track, invert), exp)


#: Cases of pulse 18 (judged by its away part only): (type, away, inside?).
PULSE18_CASES = [
    (L, 110, True), (L, 212, True), (S, 16, True), (S, 78, True),
    (L, 109, False), (L, 213, False), (S, 15, False), (S, 79, False),
]


@POLARITY
@pytest.mark.parametrize("kind, away, inside", PULSE18_CASES,
                         ids=[f"{'long' if t else 'short'}-{a}" for t, a, _ in PULSE18_CASES])
def test_tc_mm_08ef_pulse_18(kind, away, inside, invert):
    """TC-MM-08 (e), (f): pulse 18 of packet 1 with a long away part of
    110 c and 212 c or a short one of 16 c and 78 c gives all 4 commands;
    109 c, 213 c, 15 c and 79 c give a ``TIMING_ERR`` with 8 ``bit``.
    Packets 2–8 then give 3 commands, no further error."""
    pos = POS_SHORT if kind == S else POS_LONG
    track = MmTrack()
    packets = track.command(pos, first_overrides={18: (away, None)})
    exp = Expect()
    if inside:
        assert apply_pair_rule(exp, packets) == 4
    else:
        p1 = packets[0]
        # pulse 18 is judged when its away part ends, or at
        # s18 + MM_LONG_PART_MAX_CYCLES + 1 if it has not ended by then
        judged = p1.s18 + min(away, T.MM_LONG_PART_MAX_CYCLES + 1)
        exp.error(p1, TIMING_ERR, judged, 8, "packet 1")
        assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("k", [1, 5, 17])
def test_tc_mm_08g_away_part_ends_at_timeout(k, invert):
    """TC-MM-08 (g): in packet 1 the away part of pulse k ends exactly
    ``MM_PERIOD_MAX_CYCLES`` + 1 = 229 c after s_k and no further pulse
    starts before the rest. For k ≥ 2 a ``TIMING_ERR`` at most 4 cycles after
    s_k + 229 (the pulse is judged at its timeout) with the ``bit`` strobes
    of the positions complete before the fault; for k = 1 no output for
    packet 1. Packets 2–8 give 3 commands (pairs 2–3, 4–5, 6–7), no further
    error."""
    timeout = T.MM_PERIOD_MAX_CYCLES + 1
    track = MmTrack()
    p1 = track.packet(POS_09, overrides={k: (timeout, None)}, count=k)
    assert p1.starts[-1] + p1.aways[-1] == p1.s(k) + timeout
    rest = []
    s1 = p1.s1 + 17 * N + B.T1
    for i in range(7):
        rest.append(track.packet(POS_09, start=s1))
        s1 = rest[-1].s18 + (B.T2 if i % 2 == 0 else B.T1)
    exp = Expect()
    if k == 1:
        exp.silent(p1.s1, rest[0].s1 - 1, "packet 1")
    else:
        exp.error(p1, TIMING_ERR, p1.s(k) + timeout, (k - 1) // 2, "packet 1")
    assert apply_pair_rule(exp, rest, "after packet 1: ") == 3
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-09: faulty packets
# --------------------------------------------------------------------------

POS_09 = coil_positions(1, 0)  # 1 0 0 0 | 0 0 0 0 1


@POLARITY
@pytest.mark.parametrize("case", ["a_pos2_short_long", "b_pos6_long_short", "g_pos5_long_short"])
def test_tc_mm_09abg_invalid_position(case, invert):
    """TC-MM-09 (a): position 2 short-long gives ``FRAMING_ERR`` with 1
    ``bit``; (b): position 6 long-short gives ``FRAMING_ERR`` with 5 ``bit``;
    (g): position 5 long-short (a mixed binary position) gives
    ``FRAMING_ERR`` with 4 ``bit``. Packets 2–8 per the pair rule (3
    commands)."""
    types = B.pulse_types(POS_09)
    track = MmTrack()
    if case.startswith("a"):
        types[2:4] = [S, L]
        packets = track.command(POS_09, first_types=types)
        p1 = packets[0]
        # pulse 4 (long) is judged when complete, at s5
        judged, bits = p1.s(5), 1
    elif case.startswith("g"):
        types[8:10] = [L, S]
        packets = track.command(POS_09, first_types=types)
        p1 = packets[0]
        # pulse 10 (short) is judged when complete, at s11
        judged, bits = p1.s(11), 4
    else:
        types[10:12] = [L, S]
        packets = track.command(POS_09, first_types=types)
        p1 = packets[0]
        # pulse 12 (short) is judged when complete, at s13
        judged, bits = p1.s(13), 5
    exp = Expect()
    exp.error(p1, FRAMING_ERR, judged, bits, "packet 1")
    assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    check(run(track, invert), exp)


@POLARITY
def test_tc_mm_09c_cut_packet(invert):
    """TC-MM-09 (c): packet 1 cut after 10 pulses (rest follows):
    ``TIMING_ERR`` (pulse 10 judged at s10 + ``MM_PERIOD_MAX_CYCLES`` + 1)
    with 4 ``bit`` (pulse 10 is never complete). Packets 2–8 per the pair
    rule (3 commands)."""
    track = MmTrack()
    p1 = track.packet(POS_09, count=10)
    nominal_s18 = p1.s1 + 17 * N
    rest = []
    s1 = nominal_s18 + B.T1
    for i in range(7):
        rest.append(track.packet(POS_09, start=s1))
        s1 = rest[-1].s18 + (B.T2 if i % 2 == 0 else B.T1)
    exp = Expect()
    exp.error(p1, TIMING_ERR, p1.s(10) + T.MM_PERIOD_MAX_CYCLES + 1, 4, "packet 1")
    assert apply_pair_rule(exp, rest, "after packet 1: ") == 3
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("after", [300, T.MM_PAUSE_MIN_CYCLES - 1, T.MM_PAUSE_MIN_CYCLES])
def test_tc_mm_09def_nineteenth_pulse(after, invert):
    """TC-MM-09 (d): a 19th pulse 300 c after s18 gives ``FRAMING_ERR`` with
    9 ``bit`` and no ``packet_ok``; packets 2–8 give 3 commands. (f): the
    same 599 c after s18, as (d). (e): the same 600 c after s18: packet 1 is
    valid, the extra pulse gives no output; 4 commands."""
    track = MmTrack()
    p1 = track.packet(POS_09)
    extra = track.pulses([(B.NOM_SHORT_AWAY, None)], start=p1.s18 + after)
    packets = [p1]
    s1 = p1.s18 + B.T1
    for i in range(7):
        packets.append(track.packet(POS_09, start=s1))
        s1 = packets[-1].s18 + (B.T2 if i % 2 == 0 else B.T1)
    exp = Expect()
    if after < T.MM_PAUSE_MIN_CYCLES:
        exp.error(p1, FRAMING_ERR, extra.s1, 9, "packet 1")
        assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    else:
        assert apply_pair_rule(exp, packets) == 4
    check(run(track, invert), exp)


# --------------------------------------------------------------------------
# TC-MM-11: mm_enable
# --------------------------------------------------------------------------


@POLARITY
def test_tc_mm_11a_disabled(invert):
    """TC-MM-11 (a): ``mm_enable`` = 0 during a whole command: no output."""
    track = MmTrack()
    track.command(POS_A)
    exp = Expect()
    exp.silent(1, track.end, "whole signal")
    check(run(track, invert, enable=[(1, 0)]), exp)


@POLARITY
def test_tc_mm_11b_disabled_during_packet_3(invert):
    """TC-MM-11 (b): ``mm_enable`` = 0 for 100 c during packet 3: one command
    from packets 1–2; for packet 3 only the ``bit`` strobes of the positions
    judged before ``mm_enable`` goes to 0 (1–4), no output from then on;
    packets 4–8 give 2 commands (pairs 4–5, 6–7)."""
    track = MmTrack()
    packets = track.command(POS_A)
    off = packets[2].s(9) + 50
    exp = Expect()
    assert apply_pair_rule(exp, packets[:2]) == 1
    # Positions 1-4 of packet 3 are judged before mm_enable falls (pulse 8
    # at s9); their bit strobes are expected, nothing else for packet 3.
    exp.spans.append((packets[2].s1, off - 1, 4, "packet 3 before mm_enable = 0"))
    exp.silent(off, packets[3].s1 - 1, "packet 3 from mm_enable = 0")
    assert apply_pair_rule(exp, packets[3:], "after packet 3: ") == 2
    check(run(track, invert, enable=[(off, 0), (off + 100, 1)]), exp)


@POLARITY
def test_tc_mm_11c_disabled_after_stored_packet(invert):
    """TC-MM-11 (c): ``mm_enable`` = 0 for 100 c from s18 + 700 of packet 1
    (packet 1 complete and stored, before s1 of packet 2): packet 1 is
    discarded; packets 2–8 give 3 commands (pairs 2–3, 4–5, 6–7), no
    error."""
    track = MmTrack()
    packets = track.command(POS_A)
    off = packets[0].s18 + 700
    on = off + 100
    assert on < packets[1].s1
    exp = Expect()
    assert apply_pair_rule(exp, packets[:1]) == 0  # packet 1 valid, then stored
    exp.silent(off, on - 1, "mm_enable = 0")
    assert apply_pair_rule(exp, packets[1:], "after packet 1: ") == 3
    assert not exp.errors
    check(run(track, invert, enable=[(off, 0), (on, 1)]), exp)


#: TC-MM-11 (d): first cycle with mm_enable = 0, relative to s18 of packet 2.
DISABLE_AT_COMMAND = range(T.MM_PAUSE_MIN_CYCLES - 1, T.MM_PAUSE_MIN_CYCLES + B.LATENCY + 2)


@POLARITY
@pytest.mark.parametrize("delta", DISABLE_AT_COMMAND)
def test_tc_mm_11d_disabled_at_command(delta, invert):
    """TC-MM-11 (d): for each cycle c from s18 + 599 to s18 + 605 of packet
    2, ``mm_enable`` = 0 from c on until after the cycles in which the
    command of packets 1–2 may appear (s18 + 600 … s18 + 604): no output at
    all in any cycle in which ``mm_enable`` = 0, in particular no ``cmd``,
    ``packet_ok`` or ``diag`` in cycle c. Every such cycle is checked; the
    catalogue states nothing for the cycles before c and after mm_enable
    returns to 1."""
    track = MmTrack()
    p1, p2 = track.command(POS_A, packets=2)
    off = p2.s18 + delta
    on = p2.s18 + T.MM_PAUSE_MIN_CYCLES + B.LATENCY + 100  # well after the command window
    obs = run(track, invert, enable=[(off, 0), (on, 1)], record_inputs=True)
    # mm_enable as the module saw it in every cycle (the bench records
    # changes of its inputs only)
    changes = {c: enable for c, _track, _tick, enable in obs.inputs}
    enable, disabled_set = 1, set()
    for c in range(1, track.end + 1):
        enable = changes.get(c, enable)
        if enable == 0:
            disabled_set.add(c)
    assert disabled_set == set(range(off, on)), "bench: mm_enable = 0 exactly from c to on - 1"
    problems = []
    for name, cycles in [("bit", obs.bits), ("packet_ok", obs.oks), ("error", obs.errors),
                         ("cmd", [x[0] for x in obs.cmds]), ("diag", [d[0] for d in obs.diags])]:
        hits = sorted(c for c in cycles if c in disabled_set)
        if hits:
            problems.append(f"{name} in cycles {hits} with mm_enable = 0 (c = {off})")
    assert not problems, "\n".join(problems)


# --------------------------------------------------------------------------
# TC-MM-12: safe state after reset
# --------------------------------------------------------------------------


@POLARITY
def test_tc_mm_12a_reset_during_packet_2(invert):
    """TC-MM-12 (a): reset for 5 cycles in the middle of packet 2: no output
    during the reset and for packet 2 only the ``bit`` strobes of the
    positions judged before the reset (1–4), none for the rest of packet 2
    (packet 1 is forgotten);
    packets 3–8 give 3 commands."""
    track = MmTrack()
    packets = track.command(POS_A)
    at = packets[1].s(9) + 50
    exp = Expect()
    assert apply_pair_rule(exp, packets[:1]) == 0
    # Positions 1-4 of packet 2 are judged before the reset (pulse 8 at
    # s9); their bit strobes are expected, nothing else for packet 2.
    exp.spans.append((packets[1].s1, at - 1, 4, "packet 2 before the reset"))
    exp.silent(at, packets[2].s1 - 1, "reset and packet 2")
    assert apply_pair_rule(exp, packets[2:], "after packet 2: ") == 3
    check(run(track, invert, reset=[(at, 1), (at + 5, 0)]), exp)


@POLARITY
def test_tc_mm_12b_track_toggling_during_reset(invert):
    """TC-MM-12 (b): reset held while a whole command is on the track: no
    output during the reset."""
    track = MmTrack()
    packets = track.command(POS_A)
    release = packets[-1].s18 + B.T2
    exp = Expect()
    exp.silent(1, track.end, "reset and after")
    check(run(track, invert, reset=[(1, 1), (release, 0)]), exp)


# --------------------------------------------------------------------------
# TC-MM-10: other signals are ignored (S4)
# --------------------------------------------------------------------------


def waveform_runs(wf) -> list[tuple[int, int]]:
    """Runs in cycles of a generator waveform whose durations are whole
    cycles (DCC: 58 µs = 116 c, 100 µs = 200 c)."""
    out = []
    for seg in wf.merged().segments:
        assert seg.duration_ns % B.CYCLE_NS == 0
        out.append((seg.level, seg.duration_ns // B.CYCLE_NS))
    return out


def loco_command_runs() -> MmTrack:
    """An MM locomotive command: the solenoid coding at period 416 c
    (208 µs, ``docs/protocols.md`` 3.1), away parts scaled with it, 4 double
    packets with the 6021 pauses t1 = 1525 µs and t2 = 4025 µs
    (``docs/protocols.md`` 3.3, counted here from s18)."""
    period = 2 * B.NOM_PERIOD + 2  # 416 c
    short, long_ = 2 * B.NOM_SHORT_AWAY, 2 * B.NOM_LONG_AWAY + 2
    t1, t2 = T.us_to_cycles(1525), T.us_to_cycles(4025)
    track = MmTrack()
    pos = positions(24, 1, 0, 1, 1, 0)
    start = None
    for i in range(8):
        specs = [(long_ if kind == L else short, period) for kind in B.pulse_types(pos)]
        specs[-1] = (specs[-1][0], None)
        p = track.pulses(specs, start=start)
        start = p.s18 + (t1 if i % 2 == 0 else t2)
    return track


@POLARITY
def test_tc_mm_10a_loco_command(invert):
    """TC-MM-10 (a): an MM locomotive command (period 416 c, same coding, 4
    double packets): no output at all."""
    track = loco_command_runs()
    exp = Expect()
    exp.silent(1, track.end, "whole signal")
    check(run(track, invert), exp)


@POLARITY
def test_tc_mm_10b_mfx_like(invert):
    """TC-MM-10 (b): 100 ms of mfx-like biphase cells (100 µs cells, 50 µs
    halves, random bits, sync pattern): no output at all."""
    cells = T.us_to_cycles(100_000) // 200
    track = MmTrack()
    track.level_runs(mfx_like(cells, seed=3))
    exp = Expect()
    exp.silent(1, track.end, "whole signal")
    check(run(track, invert), exp)


@POLARITY
def test_tc_mm_10c_dcc_accessory_packets(invert):
    """TC-MM-10 (c): DCC basic accessory packets (generator, 17 sync bits):
    no output at all."""
    from siggen import dcc

    track = MmTrack()
    for address, activate, output in [(4, 1, 0), (4, 0, 0), (5, 1, 1), (2047, 1, 1), (0, 0, 0)]:
        wf = dcc.packet_waveform(dcc.basic_accessory(address, activate, output))
        track.level_runs(waveform_runs(wf))
    exp = Expect()
    exp.silent(1, track.end, "whole signal")
    check(run(track, invert), exp)


def capture_raw_runs(name: str, active_low: bool):
    """Runs of ``raw`` for a capture: active low (``raw`` = inverted level,
    so ``track`` shows the capture level) or active high."""
    rows, end = B.read_edge_list(B.CAPTURES / name)
    runs = B.capture_cycle_runs(rows, end)
    return B.invert_runs(runs) if active_low else runs


OPTO = pytest.mark.parametrize("active_low", [True, False], ids=["active_low", "active_high"])


@pytest.mark.slow
@OPTO
@pytest.mark.parametrize("name", ["m4_mm_idle.csv", "m13_mfx_loco.csv"])
def test_tc_mm_10d_capture_without_solenoid_packets(name, active_low):
    """TC-MM-10 (d): ``m4_mm_idle.csv`` and ``m13_mfx_loco.csv`` replayed
    through ``InputSync`` with the default filter: no output at all."""
    runs = capture_raw_runs(name, active_low)
    obs = B.simulate(runs, with_sync=True)
    exp = Expect()
    exp.silent(1, B.runs_length(runs), "whole capture")
    check(obs, exp)


# --------------------------------------------------------------------------
# TC-MM-14: long random run (S4)
# --------------------------------------------------------------------------


def random_track(seed: int, total: int) -> list[tuple[int, int]]:
    """Random pulse trains (levels of ``track``) of about ``total`` cycles.

    Packets of 1–20 pulses (mostly 18) with periods and parts drawn inside
    the windows and, in some packets, just outside them; groups of equal
    packets with t1/t2 and random pauses (also near the pause limit and the
    copy gap), noise bursts and changes of the rest level.
    """
    import random

    rng = random.Random(seed)
    runs: list[tuple[int, int]] = []
    rest = rng.randint(0, 1)
    length = 0

    def emit(level, n):
        nonlocal length
        assert n > 0
        runs.append((level, n))
        length += n

    def pulse(kind, last):
        """One pulse; returns its away part and period (None if last)."""
        p = rng.randint(B.PERIOD_MIN, B.PERIOD_MAX)
        short = rng.randint(B.SHORT_MIN, B.SHORT_MAX)
        if deviate():
            what = rng.choice(["period", "part"])
            if what == "period":
                p = rng.choice([B.PERIOD_MIN - 1, B.PERIOD_MAX + 1, rng.randint(120, 300)])
            else:
                short = rng.choice([B.SHORT_MIN - 1, B.SHORT_MAX + 1, rng.randint(4, 110)])
        if last:
            if kind == S:
                return short, None
            a = rng.randint(B.LONG18_MIN, B.LONG18_MAX)
            if deviate():
                a = rng.choice([B.LONG18_MIN - 1, B.LONG18_MAX + 1, rng.randint(80, 260)])
            return a, None
        a = short if kind == S else max(1, p - short)
        return a, max(p, a + 1)

    pool = [B.pulse_types(coil_positions(v, c, e)) for v, c, e in
            [(1, 0, 1), (1, 0, 0), (2, 5, 1), (80, 0, 1), (0, 7, 1)]]
    emit(rest, B.LEAD)
    clean = True

    def deviate():
        return not clean and rng.random() < 0.08

    while length < total:
        r = rng.random()
        if r < 0.75:
            types = list(rng.choice(pool)) if rng.random() < 0.8 else [rng.randint(0, 1) for _ in range(18)]
            for n in range(rng.randint(1, 8)):
                ptypes = list(types)
                if rng.random() < 0.1:
                    k = rng.randrange(18)
                    ptypes[k] ^= 1
                count = 18 if rng.random() < 0.8 else rng.randint(1, 20)
                ptypes = (ptypes + [rng.randint(0, 1), rng.randint(0, 1)])[:count]
                clean = rng.random() < 0.6
                for k, kind in enumerate(ptypes):
                    last = k == len(ptypes) - 1
                    a, p = pulse(kind, last)
                    emit(1 - rest, a)
                    if not last:
                        emit(rest, p - a)
                gap = rng.choice([
                    B.T1 + rng.randint(-3, 3), B.T2 + rng.randint(-3, 3),
                    rng.randint(B.PAUSE - 30, B.PAUSE + 300),
                    B.COPY_GAP + rng.randint(-6, 6),
                    rng.randint(B.COPY_GAP, 3 * B.COPY_GAP), rng.randint(100, 1200),
                ])
                emit(rest, max(1, gap - a))
        elif r < 0.85:
            burst = rng.randint(200, 3000)
            level = 1 - rest
            done = 0
            while done < burst:
                n = rng.randint(1, 300)
                emit(level, n)
                done += n
                level ^= 1
            if level != rest:
                emit(level, rng.randint(1, 100))
            emit(rest, rng.randint(100, 2000))
        elif r < 0.92:
            rest = 1 - rest
            emit(rest, rng.randint(B.PAUSE, 3000))
        else:
            emit(rest, rng.randint(B.PAUSE, 5000))
    emit(rest, B.TAIL)
    return B.concat_runs(runs)


def test_tc_mm_14_reference_model_on_catalogue_cases():
    """TC-MM-14 (reference model): the model written from the conventions
    gives the commands the catalogue states for TC-MM-04 (a), (c), (d),
    TC-MM-05 (a), TC-MM-07 (b), (c), TC-MM-08 and TC-MM-09 (d), (e)."""

    def count(track):
        required, allowed = B.model_commands(track.runs())
        assert required == allowed
        return len(required)

    t = MmTrack()
    t.command(POS_A)
    assert count(t) == 4  # TC-MM-04 (a)
    for gap, n in [(T.us_to_cycles(T.MM_COPY_GAP_MAX_US - 1), 1),
                   (T.us_to_cycles(T.MM_COPY_GAP_MAX_US + 2), 0)]:  # TC-MM-04 (c)
        t = MmTrack()
        first = t.packet(POS_A)
        t.packet(POS_A, start=first.s18 + gap)
        assert count(t) == n
    t = MmTrack()
    t.command(POS_A, packets=3)
    assert count(t) == 1  # TC-MM-04 (d)
    t = MmTrack()
    a = t.packet(POS_A)
    b = t.packet(POS_B, start=a.s18 + B.T1)
    t.packet(POS_B, start=b.s18 + B.T2)
    assert count(t) == 1  # TC-MM-05 (a)
    for rest, n in [(T.MM_PAUSE_MIN_CYCLES - 1, 3), (T.MM_PAUSE_MIN_CYCLES, 4)]:  # TC-MM-07
        t = MmTrack()
        t.level_runs([(1, 50)])
        t.command(POS_A, start=t.cursor - 1 + rest)
        assert count(t) == n
    for k in (1, 5, 17):  # TC-MM-08 (a)-(d)
        for variant, kind, value, inside in WINDOW_CASES:
            t = MmTrack()
            pos = POS_SHORT if kind == S else POS_LONG
            t.command(pos, first_overrides={k: pulse_case(kind, variant, value)})
            assert count(t) == (4 if inside else 3), (k, variant, kind, value)
    for kind, away, inside in PULSE18_CASES:  # TC-MM-08 (e), (f)
        t = MmTrack()
        t.command(POS_SHORT if kind == S else POS_LONG, first_overrides={18: (away, None)})
        assert count(t) == (4 if inside else 3)
    for after, n in [(300, 3), (600, 4)]:  # TC-MM-09 (d), (e)
        t = MmTrack()
        p1 = t.packet(POS_09)
        t.pulses([(B.NOM_SHORT_AWAY, None)], start=p1.s18 + after)
        s1 = p1.s18 + B.T1
        for i in range(7):
            p = t.packet(POS_09, start=s1)
            s1 = p.s18 + (B.T2 if i % 2 == 0 else B.T1)
        assert count(t) == n


@pytest.mark.slow
@POLARITY
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_tc_mm_14_long_random_run(seed, invert):
    """TC-MM-14: 2 s of random pulse trains: every ``cmd`` element
    corresponds to two equal valid packets per the pair rule (reference
    model from the conventions, ``mm_bench.model_commands``); never a
    ``cmd`` element otherwise."""
    runs = random_track(seed, T.us_to_cycles(2_000_000))
    if invert:
        runs = B.invert_runs(runs)
    required, _ = B.model_commands(runs)
    assert len(required) >= 20  # the signal does exercise the pair rule
    obs = B.simulate(runs)
    check_commands = B.check_commands_against_model(obs, runs)
    assert check_commands[0] >= 20


# --------------------------------------------------------------------------
# TC-MM-13: MS2 captures
# --------------------------------------------------------------------------

#: Turnout numbers n of each capture (tests/captures/README.md, "Action").
CAPTURE_TURNOUTS = {
    "m8_mm_t0001_sequence.csv": {1},
    "m8_mm_t0002_sequence.csv": {2},
    **{f"m8_mm_t{n:04d}_red_green.csv": {n} for n in (1, 2, 4, 5, 8, 9, 256, 257, 320)},
    "m9_mm_t0001_red_long.csv": {1},
    "m9_mm_t0001_red_short.csv": {1},
    "m9_mm_t0001_t0002.csv": {1, 2},
    "m10_dcc_loco_mm_acc.csv": {1},
}

#: InputSync delay with the default filter: 2 + N cycles (TC-SYNC-04).
SYNC_DELAY = 2 + T.GLITCH_CYCLES_DEFAULT


def capture_expectations(name):
    """The commands of a capture with the command each must give
    (``docs/protocols.md`` 3.4): MS2 turnout n gives ``turnout`` n − 1 for an
    activate command and 4 (⌈n / 4⌉ − 1), the first turnout of the address,
    for an off packet; ``position`` 0 red, 1 green."""
    rows, end = B.read_edge_list(B.CAPTURES / name)
    commands = B.capture_commands(rows, end)
    allowed = set()
    for n in CAPTURE_TURNOUTS[name]:
        for colour in (0, 1):
            allowed.add(B.Command(n - 1, colour, 1))
            allowed.add(B.Command(4 * ((n - 1) // 4), colour, 0))
    out = []
    for c in commands:
        cmd = B.expected_command(c.pos)
        assert cmd in allowed, (name, c)
        out.append((c, cmd))
    return rows, end, out


def test_tc_mm_13_capture_commands_match_protocols():
    """TC-MM-13 (expected values): the solenoid commands found in the
    captures with the D-045 windows are those of ``docs/protocols.md`` 3.4:
    59 commands of 8 packets (472 packets) in ``m8_*``, ``m9_*`` and
    ``m10_dcc_loco_mm_acc.csv``, each for the turnout of the README, 31
    activate commands and 28 off packets; the long press gives three
    activate commands followed by one off packet."""
    total = packets = on = 0
    for name in CAPTURE_TURNOUTS:
        _, _, cmds = capture_expectations(name)
        total += len(cmds)
        packets += sum(c.packets for c, _ in cmds)
        on += sum(cmd.activate for _, cmd in cmds)
        if name == "m9_mm_t0001_red_long.csv":
            assert [cmd.activate for _, cmd in cmds] == [1, 1, 1, 0]
    assert (total, packets, on, total - on) == (59, 472, 31, 28)


def capture_cycle(t_ns: int) -> int:
    """First cycle whose clock edge samples the capture at or after t_ns
    (edges at 250 ns + k · 500 ns, ``mm_bench.capture_cycle_runs``)."""
    return -(-(t_ns - B.CYCLE_NS // 2) // B.CYCLE_NS) + 1


@pytest.mark.slow
@OPTO
@pytest.mark.parametrize("name", sorted(CAPTURE_TURNOUTS))
def test_tc_mm_13_capture_replay(name, active_low):
    """TC-MM-13: the capture replayed through ``InputSync`` (default filter)
    and ``MmReceiver``, both polarities of the optocoupler: 4 ``cmd``
    elements for each command whose 8 packets lie inside the record, at
    least 1 for one cut by the record start or end, with the command of
    ``docs/protocols.md`` 3.4; no ``error`` strobe."""
    rows, end, cmds = capture_expectations(name)
    runs = capture_raw_runs(name, active_low)
    obs = B.simulate(runs, with_sync=True)
    problems = []
    if obs.errors:
        problems.append(f"error strobes in cycles {obs.errors[:10]}")
    used = set()
    for c, cmd in cmds:
        lo = capture_cycle(c.first_ns) + SYNC_DELAY
        hi = capture_cycle(c.last_ns) + SYNC_DELAY + B.PAUSE + B.LATENCY + 1
        hits = [x for x in obs.cmds if lo <= x[0] <= hi]
        used.update(hits)
        want = (I.Protocol.MM, cmd.turnout, cmd.position, cmd.activate, 0)
        if any(x[1:] != want for x in hits):
            problems.append(f"command at {c.first_ns} ns: elements {hits}, expected {want}")
        if c.packets == 8 and not c.cut:
            if len(hits) != 4:
                problems.append(f"command at {c.first_ns} ns: {len(hits)} elements (expected 4)")
        elif not hits:
            problems.append(f"cut command at {c.first_ns} ns: no element (expected at least 1)")
    stray = [x for x in obs.cmds if x not in used]
    if stray:
        problems.append(f"cmd elements outside every command: {stray[:10]}")
    assert not problems, "\n".join(problems)


# --------------------------------------------------------------------------
# TC-MM-01: short pulses of 3.8 µs
# --------------------------------------------------------------------------

#: 3.8 µs are 7.6 cycles; at module level the pulse lasts 7 or 8 cycles.
GLITCH_WIDTHS = [7, 8]
#: The interval before the 3.8 µs pulse, about 99.7 µs (docs/protocols.md 4).
BEFORE_GLITCH = 200
#: The constant level after it, 6.0 ms.
AFTER_GLITCH = T.us_to_cycles(6000)


@POLARITY
@pytest.mark.parametrize("width", GLITCH_WIDTHS)
def test_tc_mm_01_short_pulse_before_command(width, invert):
    """TC-MM-01 (module level): a segment of 100 µs cells with 50 µs halves,
    a 3.8 µs pulse, 6.0 ms of the opposite level, then an MM solenoid
    command of 8 packets: the command is received (4 commands); the 3.8 µs
    pulse gives no command and no ``error`` strobe (no output before the
    command)."""
    track = MmTrack()
    burst = mfx_like(30)
    while burst[-1][0] == 0:
        burst.pop()
    track.level_runs(burst + [(0, BEFORE_GLITCH), (1, width)])
    packets = track.command(POS_A, start=track.cursor - 1 + AFTER_GLITCH)
    exp = Expect()
    exp.silent(1, packets[0].s1 - 1, "cells and 3.8 µs pulse")
    assert apply_pair_rule(exp, packets) == 4
    check(run(track, invert), exp)


@POLARITY
@pytest.mark.parametrize("width", GLITCH_WIDTHS)
def test_tc_mm_01_short_pulse_between_copies(width, invert):
    """TC-MM-01 (module level): the 3.8 µs pulse between the two copies of
    the first double packet of a command (850 c after s18, more than
    ``MM_PAUSE_MIN_CYCLES`` from both packets): 4 commands, no error."""
    track = MmTrack()
    first = track.packet(POS_A)
    track.pulses([(width, None)], start=first.s18 + 850)
    packets = [first]
    s1 = first.s18 + B.T1
    for i in range(7):
        packets.append(track.packet(POS_A, start=s1))
        s1 = packets[-1].s18 + (B.T2 if i % 2 == 0 else B.T1)
    exp = Expect()
    assert apply_pair_rule(exp, packets) == 4
    check(run(track, invert), exp)


@OPTO
def test_tc_mm_01_capture_short_pulse_then_command(active_low):
    """TC-MM-01 (integration level, ``InputSync`` with the default filter):
    ``m4_dcc_idle.csv`` from 988.0 ms to the end of the 6 ms level after the
    3.8 µs pulse at 993.954 ms, followed by an MM solenoid command (rest
    level B negative): the command is received (4 commands); no output
    before it, no ``error`` strobe."""
    rows, end = B.read_edge_list(B.CAPTURES / "m4_dcc_idle.csv")
    pulse = [(t, lv) for t, lv in rows if 993_950_000 <= t <= 993_960_000]
    assert [lv for _, lv in pulse] == [1, 0] and 3800 <= pulse[1][0] - pulse[0][0] <= 3850
    stop = next(t for t, _ in rows if t > pulse[1][0])  # end of the 6 ms level 0
    level_runs = B.capture_cycle_runs(rows, end, begin_ns=988_000_000, stop_ns=stop)
    assert level_runs[-1][0] == 0 and level_runs[-1][1] >= AFTER_GLITCH - 100
    track = MmTrack(lead=0)
    packets = track.command(POS_A, start=1)
    offset = B.runs_length(level_runs)
    levels = B.concat_runs(level_runs, track.runs())
    runs = B.invert_runs(levels) if active_low else levels
    exp = Expect()
    exp.silent(1, offset + SYNC_DELAY, "capture")
    assert apply_pair_rule(exp, B.shift_packets(packets, offset + SYNC_DELAY)) == 4
    check(B.simulate(runs, with_sync=True), exp)
