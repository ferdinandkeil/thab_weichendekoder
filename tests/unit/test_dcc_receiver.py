# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``DccReceiver`` (issue #39).

Test cases: TC-DCC-01 to TC-DCC-23 (docs/test_cases.md, section DCC, with its
conventions and the tables "DCC address cases" and "DCC capture cases").

``DccReceiver`` is treated as a black box: only its signature ports
``track``, ``tick_1us``, ``dcc_offset``, ``cmd``, ``debug`` and ``diag`` are
used. Stimuli come from the test signal generator ``tools/siggen/`` and from
the MS2 captures in ``tests/captures/``. Every expected value is copied from
the catalogue (which takes it from the standards, the captures, ``timing.py``,
``interfaces.py`` and the decisions); none is taken from a simulation run.

How the test works
------------------

* The module sits in a harness that defines the ``sync`` domain with an
  asynchronously asserted reset (D-008), as in ``test_tick_gen.py``.
* The harness drives ``tick_1us`` like ``TickGen``: high for one cycle every
  ``TICK_1US_CYCLES`` cycles (D-031); its phase can be shifted by one cycle.
* ``track`` changes only at clock edges: a stimulus is a list of segments
  (level, number of clock cycles). Generator waveforms are given in ns and
  are converted exactly (every duration used is a whole number of cycles).
* The strobes and the ``cmd``/``diag`` elements last one clock cycle and may
  follow the edge of ``track`` combinationally. The harness therefore records
  every clock cycle in which any output is active (``cmd.valid``,
  ``diag.valid``, ``debug.bit``, ``debug.packet_ok``, ``debug.error``): at the
  clock edge that ends such a cycle, a register in the harness takes the
  cycle number and the outputs with their payloads (the values a synchronous
  consumer sees at that edge), and an event counter counts up. A second
  testbench wakes up only when the counter changes and copies the register.
  So the outputs are checked in every clock cycle by the simulated hardware,
  while Python runs only for cycles with an output and once per piece of
  constant ``track`` (the driver waits for the end of the piece in one step).
  ``test_recorder_matches_literal_reading`` checks this against reading the
  outputs literally before every ``tick()``.
* Attribution to packets follows the catalogue conventions: an output in the
  cycle of an edge belongs to the half bit that the edge ends, i.e. to the
  piece of signal before that edge.
"""

from __future__ import annotations

import bisect
import enum
import functools
import random
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from amaranth.hdl import ClockDomain, Elaboratable, Module, Mux, ResetSignal, Signal
from amaranth.lib import data, wiring
from amaranth.sim import Simulator

from siggen import Waveform, dcc, mm
from weichendekoder import timing as T
from weichendekoder.dcc_receiver import DccReceiver
from weichendekoder.interfaces import (
    DCC_RECEIVER, AccessoryCommand, DiagEvent, DiagKind, Protocol,
)

REPO = Path(__file__).resolve().parents[2]
CAPTURES = REPO / "tests" / "captures"

# --------------------------------------------------------------------------
# Constants from timing.py, interfaces.py and the catalogue conventions
# --------------------------------------------------------------------------

P = T.TICK_1US_CYCLES
NS_PER_CYCLE = 1_000_000_000 // T.F_CLK_HZ
CLOCK_PERIOD_S = 1 / T.F_CLK_HZ
assert NS_PER_CYCLE * T.F_CLK_HZ == 1_000_000_000

DCC = Protocol.DCC.value
PACKET_OK = DiagKind.PACKET_OK.value
CHECKSUM_ERR = DiagKind.CHECKSUM_ERR.value
FRAMING_ERR = DiagKind.FRAMING_ERR.value
TIMING_ERR = DiagKind.TIMING_ERR.value
ERROR_KINDS = (CHECKSUM_ERR, FRAMING_ERR, TIMING_ERR)

#: Nominal half bits in cycles (catalogue conventions: 58 µs and 100 µs).
ONE_C = T.us_to_cycles(58)
ZERO_C = T.us_to_cycles(100)
#: Gap between packets (catalogue conventions: 2.5 ms).
GAP_C = T.us_to_cycles(2500)
#: Sync bits unless a case says otherwise (catalogue conventions: 17).
SYNC = 17

#: Cycles of reset at the start of every simulation.
INITIAL_RESET_CYCLES = 10

#: Data bytes (without checksum) of the packet under test in most cases,
#: ``81 F8 79``: MS2 turnout 1 red, activate.
P_81F879 = (0x81, 0xF8)
CMD_81F879 = (DCC, 0, 0, 1, 0)
#: Data bytes of the check packet of the conventions, ``81 F9 78``: MS2
#: turnout 1 green, activate.
CHECK = (0x81, 0xF9)
CHECK_CMD = (DCC, 0, 1, 1, 0)


def c2ns(cycles: int) -> int:
    """Clock cycles to ns for the generator."""
    return cycles * NS_PER_CYCLE


def cmd(turnout, position, activate, all_off=0):
    """A command tuple (proto, turnout, position, activate, all_off)."""
    return (DCC, turnout, position, activate, all_off)


def diag_word(c) -> int:
    """``DiagEvent.data`` for ``PACKET_OK`` (ARCHITECTURE.md 5.1)."""
    _, turnout, position, activate, all_off = c
    return turnout + 2048 * position + 4096 * activate + 8192 * all_off


# --------------------------------------------------------------------------
# Harness
# --------------------------------------------------------------------------

_RECORD = data.StructLayout({
    "cycle": 32,
    "rst": 1,
    "bit": 1,
    "packet_ok": 1,
    "error": 1,
    "cmd_valid": 1,
    "cmd": AccessoryCommand,
    "diag_valid": 1,
    "diag": DiagEvent,
})


class _Harness(Elaboratable):
    """``DccReceiver`` with a ``sync`` domain, a ``tick_1us`` source and a recorder."""

    def __init__(self, tick_phase=0, dut=None):
        assert 0 <= tick_phase < P
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = DccReceiver() if dut is None else dut
        self.track = Signal()
        self.dcc_offset = Signal()
        self.tick_phase = tick_phase
        # The recorder is not reset with the design, so that it also records
        # outputs during a reset (TC-DCC-20).
        self.cycle = Signal(32, reset_less=True)
        self.count = Signal(32, reset_less=True)
        self.last = Signal(_RECORD, reset_less=True)

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = dut = self.dut
        rst = ResetSignal("sync")

        # tick_1us as TickGen gives it (D-031): with phase 0 the first strobe
        # is in cycle P after the release, then every P cycles; 0 during reset.
        phase = Signal(range(P), init=self.tick_phase)
        m.d.sync += phase.eq(Mux(phase == P - 1, 0, phase + 1))
        m.d.comb += [
            dut.tick_1us.eq((phase == P - 1) & ~rst),
            dut.track.eq(self.track),
            dut.dcc_offset.eq(self.dcc_offset),
        ]

        active = (dut.cmd.valid | dut.diag.valid | dut.debug.bit
                  | dut.debug.packet_ok | dut.debug.error)
        # The record is written only in cycles with an active output; no
        # combinational record that changes in every cycle (simulation time).
        rec = self.last
        m.d.sync += self.cycle.eq(self.cycle + 1)
        with m.If(active):
            m.d.sync += [
                self.count.eq(self.count + 1),
                rec.cycle.eq(self.cycle),
                rec.rst.eq(rst),
                rec.bit.eq(dut.debug.bit),
                rec.packet_ok.eq(dut.debug.packet_ok),
                rec.error.eq(dut.debug.error),
                rec.cmd_valid.eq(dut.cmd.valid),
                rec.cmd.eq(dut.cmd.payload),
                rec.diag_valid.eq(dut.diag.valid),
                rec.diag.eq(dut.diag.payload),
            ]
        return m


def _int(value) -> int:
    return value.value if isinstance(value, enum.Enum) else int(value)


@dataclass(frozen=True)
class Event:
    """One clock cycle with at least one active output."""

    cycle: int  # counted from the first cycle after the initial reset (0-based)
    rst: int
    bit: int
    packet_ok: int
    error: int
    cmd: tuple | None
    diag: tuple | None


def _cmd_tuple(p) -> tuple:
    return (_int(p.proto), _int(p.turnout), _int(p.position), _int(p.activate), _int(p.all_off))


def _diag_tuple(p) -> tuple:
    return (_int(p.kind), _int(p.proto), _int(p.data))


def _event_from_record(r, base) -> Event:
    return Event(
        cycle=_int(r.cycle) - base,
        rst=_int(r.rst),
        bit=_int(r.bit),
        packet_ok=_int(r.packet_ok),
        error=_int(r.error),
        cmd=_cmd_tuple(r.cmd) if _int(r.cmd_valid) else None,
        diag=_diag_tuple(r.diag) if _int(r.diag_valid) else None,
    )


def _event_from_ports(ctx, h, cycle) -> Event | None:
    d = h.dut
    values = {
        "bit": ctx.get(d.debug.bit),
        "packet_ok": ctx.get(d.debug.packet_ok),
        "error": ctx.get(d.debug.error),
        "cmd_valid": ctx.get(d.cmd.valid),
        "diag_valid": ctx.get(d.diag.valid),
    }
    if not any(values.values()):
        return None
    return Event(
        cycle=cycle,
        rst=_int(ctx.get(h.cd_sync.rst)),
        bit=values["bit"],
        packet_ok=values["packet_ok"],
        error=values["error"],
        cmd=_cmd_tuple(ctx.get(d.cmd.payload)) if values["cmd_valid"] else None,
        diag=_diag_tuple(ctx.get(d.diag.payload)) if values["diag_valid"] else None,
    )


# --------------------------------------------------------------------------
# Stimulus
# --------------------------------------------------------------------------

@dataclass
class Stim:
    """``track`` as segments of whole clock cycles, with labelled pieces.

    Every piece added starts with the level opposite to the last level, so
    that its first half bit is closed by an edge (catalogue conventions).
    """

    first_level: int = 0
    segments: list = field(default_factory=list)  # [level, cycles]
    marks: list = field(default_factory=list)  # (label, start cycle)
    resets: list = field(default_factory=list)  # (start cycle, cycles)

    @property
    def length(self) -> int:
        return sum(n for _, n in self.segments)

    def next_level(self) -> int:
        return 1 - self.segments[-1][0] if self.segments else self.first_level

    def _mark(self, label):
        if label is not None:
            self.marks.append((label, self.length))

    def add(self, wf: Waveform, label=None) -> int:
        """Append a waveform, inverted if needed. Returns its start cycle."""
        tuples = wf.as_tuples()
        if tuples[0][0] != self.next_level():
            tuples = [(1 - lv, d) for lv, d in tuples]
        start = self.length
        self._mark(label)
        for level, duration in tuples:
            assert duration % NS_PER_CYCLE == 0, f"{duration} ns is not a whole number of cycles"
            self.segments.append([level, duration // NS_PER_CYCLE])
        return start

    def durations(self, cycles, label=None) -> int:
        """Append segments of alternating level with the given lengths in cycles."""
        level = self.next_level()
        wf = Waveform([((level + i) % 2, c2ns(n)) for i, n in enumerate(cycles)])
        return self.add(wf, label)

    def level(self, cycles, label=None) -> int:
        """Append a constant level (opposite to the last one)."""
        return self.durations([cycles], label)

    def gap(self, cycles=GAP_C) -> int:
        return self.level(cycles)

    def packet(self, data, label=None, **kw) -> int:
        return self.add(dcc.packet_waveform(data, start_level=self.next_level(), **kw), label)

    def reset(self, start, cycles):
        """Hold the reset of ``sync`` for ``cycles`` cycles from ``start`` on."""
        self.resets.append((start, cycles))

    def inverted(self) -> "Stim":
        return Stim(1 - self.first_level, [[1 - lv, n] for lv, n in self.segments],
                    list(self.marks), list(self.resets))


def packet_wf(data, start_level=1, **kw) -> Waveform:
    return dcc.packet_waveform(data, start_level=start_level, **kw)


def half_starts(wf: Waveform) -> list[int]:
    """Start cycle of every half bit of a generator waveform (index = half number)."""
    starts, t = [], 0
    for _, d in wf.as_tuples():
        starts.append(t // NS_PER_CYCLE)
        t += d
    return starts


def bit_index(j, sync_bits=SYNC) -> int:
    """Generator bit index of bit ``j`` of a started packet (bit 1 = start bit)."""
    return sync_bits + j - 1


def ovr(j, first_c, second_c, sync_bits=SYNC) -> dict:
    """Override of the halves of bit ``j`` (catalogue numbering) in cycles."""
    return {bit_index(j, sync_bits): (c2ns(first_c), c2ns(second_c))}


# --------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------

def simulate(stim: Stim, *, dcc_offset=0, tick_phase=0, initial_track=0, literal=False,
             dut=None):
    """Run ``stim`` and return the list of events (cycles counted from release).

    With ``literal=True`` the outputs are also read before every ``tick()``
    and returned as a second list (``test_recorder_matches_literal_reading``).
    ``dut`` replaces ``DccReceiver`` only in the self-check of the harness
    (``test_recorder_sees_outputs_while_track_is_constant``).
    """
    h = _Harness(tick_phase, dut)
    sim = Simulator(h)
    sim.add_clock(CLOCK_PERIOD_S, domain="sync")
    result = {}

    # Split the segments at the reset windows: (level, cycles, rst).
    cuts = sorted(stim.resets)
    pieces, t = [], 0
    for level, n in stim.segments:
        end = t + n
        while t < end:
            rst, nxt = 0, end
            for start, length in cuts:
                if start <= t < start + length:
                    rst, nxt = 1, min(end, start + length)
                    break
                if t < start < nxt:
                    nxt = start
            pieces.append((level, nxt - t, rst))
            t = nxt

    async def testbench(ctx):
        ctx.set(h.dcc_offset, dcc_offset)
        ctx.set(h.track, initial_track)
        ctx.set(h.cd_sync.rst, 1)
        for _ in range(INITIAL_RESET_CYCLES):
            await ctx.tick()
        ctx.set(h.cd_sync.rst, 0)
        base = ctx.get(h.cycle)  # recorder value in the first cycle after the release
        lit, cycle = [], 0
        for level, n, rst in pieces:
            ctx.set(h.track, level)
            ctx.set(h.cd_sync.rst, rst)
            if literal or rst:
                for _ in range(n):
                    if literal:
                        ev = _event_from_ports(ctx, h, cycle)
                        if ev is not None:
                            lit.append(ev)
                    await ctx.tick()
                    cycle += 1
            else:
                # Hold the level for n clock edges with one wake-up of the
                # testbench instead of n: wait to the middle of the n-th
                # cycle, then for its closing edge. The design is still
                # simulated in every cycle, and the recorder (HDL) still
                # checks the outputs in every cycle.
                if n > 1:
                    await ctx.delay((n - 1) * CLOCK_PERIOD_S + CLOCK_PERIOD_S / 2)
                await ctx.tick()
                cycle += n
        ctx.set(h.cd_sync.rst, 0)
        result["count"] = ctx.get(h.count)
        result["base"] = base
        result["literal"] = lit
        # Let the recorder take a record of the last clock edge first.
        await ctx.delay(CLOCK_PERIOD_S / 4)

    async def recorder(ctx):
        # Wakes up only at the clock edges where an event was recorded.
        while True:
            await ctx.changed(h.count)
            records.append((ctx.get(h.count), ctx.get(h.last)))

    records = []
    # The recorder is added first, so that it waits before the testbench
    # asserts the reset at time 0: in the simulator the rising edge of the
    # asynchronous reset also updates the reset-less recorder registers.
    sim.add_testbench(recorder, background=True)
    sim.add_testbench(testbench)
    sim.run()
    count, base = result["count"], result["base"]
    records = records[:count]
    assert [n for n, _ in records] == list(range(1, count + 1)), "recorder missed an event"
    result["events"] = [_event_from_record(r, base) for _, r in records]
    if literal:
        return result["events"], result["literal"]
    return result["events"]


@dataclass
class Slot:
    """Outputs that belong to one labelled piece of the stimulus."""

    bits: int = 0
    ok: int = 0
    err: int = 0
    cmds: list = field(default_factory=list)
    diags: list = field(default_factory=list)
    rst_events: int = 0

    @property
    def silent(self) -> bool:
        return not (self.bits or self.ok or self.err or self.cmds or self.diags)


def slots(stim: Stim, events) -> dict:
    """Group events by labelled piece (conventions, attribution).

    An event in the cycle of a piece's first edge belongs to the piece before.
    Events before the first labelled piece go to ``"lead"``.
    """
    labels = [lb for lb, _ in stim.marks]
    starts = [s for _, s in stim.marks]
    out = {lb: Slot() for lb in ["lead", *labels]}
    for ev in events:
        i = bisect.bisect_left(starts, ev.cycle) - 1
        s = out[labels[i]] if i >= 0 else out["lead"]
        s.bits += ev.bit
        s.ok += ev.packet_ok
        s.err += ev.error
        s.rst_events += ev.rst
        if ev.cmd is not None:
            s.cmds.append(ev.cmd)
        if ev.diag is not None:
            s.diags.append(ev.diag)
    return out


def run(stim: Stim, polarity: int, **kw) -> dict:
    """Simulate ``stim`` (polarity 1: inverted) and return the slots."""
    s = stim.inverted() if polarity else stim
    return slots(s, simulate(s, **kw))


# --------------------------------------------------------------------------
# Expected outputs (catalogue conventions)
# --------------------------------------------------------------------------

def expect_packet(s: Slot, nbytes: int, command=None, what=""):
    """Correct packet of ``nbytes`` bytes; ``command`` if it is a command."""
    assert s.bits == 9 * nbytes + 1, f"{what}: {s.bits} bit strobes, expected {9 * nbytes + 1}"
    assert s.ok == 1, f"{what}: {s.ok} packet_ok, expected 1"
    assert s.err == 0, f"{what}: {s.err} error strobes, expected 0"
    if command is None:
        assert s.cmds == [], f"{what}: unexpected commands {s.cmds}"
        assert s.diags == [], f"{what}: unexpected diag events {s.diags}"
    else:
        assert s.cmds == [command], f"{what}: commands {s.cmds}, expected [{command}]"
        assert s.diags == [(PACKET_OK, DCC, diag_word(command))], (
            f"{what}: diag {s.diags}, expected PACKET_OK {diag_word(command):#06x}")


def expect_error(s: Slot, kind: int, bits: int, what=""):
    """Started packet with an error of ``kind``; ``bits`` bits decoded before it."""
    assert s.err == 1, f"{what}: {s.err} error strobes, expected 1"
    assert s.diags == [(kind, DCC, 0)], f"{what}: diag {s.diags}, expected [({kind}, DCC, 0)]"
    assert s.ok == 0, f"{what}: {s.ok} packet_ok, expected 0"
    assert s.cmds == [], f"{what}: commands {s.cmds}, expected none"
    assert s.bits == bits, f"{what}: {s.bits} bit strobes, expected {bits}"


def expect_silent(s: Slot, what=""):
    assert s.silent, (f"{what}: expected no output, got bits={s.bits} ok={s.ok} err={s.err} "
                      f"cmds={s.cmds} diags={s.diags}")


def faulty_then_check(build, polarity, **kw):
    """Lead gap, the piece built by ``build(stim)`` as "test", gap, check packet, gap.

    Returns the slots; the check packet is always expected to be received.
    """
    st = Stim()
    st.gap()
    build(st)
    st.gap()
    st.packet(CHECK, "check")
    st.gap()
    sl = run(st, polarity, **kw)
    expect_silent(sl["lead"], "lead")
    expect_packet(sl["check"], 3, CHECK_CMD, "check packet")
    return sl


#: Tests that take more than about a minute (capture replays); registered in
#: pyproject.toml (PR #46). Deselect with ``-m "not slow"``.
SLOW = pytest.mark.slow

POLARITY = pytest.mark.parametrize("polarity", [0, 1], ids=["as_described", "inverted"])


# --------------------------------------------------------------------------
# Test method: recorder against literal reading
# --------------------------------------------------------------------------

def test_recorder_matches_literal_reading():
    """Test method (all TC-DCC): recorded outputs equal outputs read before every tick().

    Stimulus with a correct packet, a packet with a wrong checksum, a packet
    with a 75 µs half bit and the check packet, so that bit, packet_ok,
    error, cmd and diag outputs all occur.
    """
    st = Stim()
    st.gap()
    st.packet(P_81F879, "a")
    st.gap()
    st.packet((0x81, 0xF8), "b", check=0x78)
    st.gap()
    st.packet(P_81F879, "c", overrides=ovr(2, 150, ONE_C))
    st.gap()
    st.packet(CHECK, "d")
    st.gap()
    recorded, literal = simulate(st, literal=True)
    assert recorded == literal
    assert any(e.cmd for e in recorded) and any(e.error for e in recorded)


class _StrobeSource(wiring.Component):
    """Test-only stand-in with the signature of ``DccReceiver`` (harness self-check).

    It ignores its inputs and activates outputs in fixed clock cycles after
    the release of the reset, given as ``{cycle: kind}``; it is silent while
    the reset is active.
    """

    def __init__(self, strobes: dict):
        super().__init__(DCC_RECEIVER)
        self.strobes = strobes

    def elaborate(self, platform):
        m = Module()
        n = Signal(32)
        m.d.sync += n.eq(n + 1)
        for k, kind in self.strobes.items():
            with m.If((n == k) & ~ResetSignal("sync")):
                if kind == "bit":
                    m.d.comb += self.debug.bit.eq(1)
                elif kind == "packet_ok":
                    m.d.comb += self.debug.packet_ok.eq(1)
                elif kind == "error":
                    m.d.comb += [self.debug.error.eq(1), self.diag.valid.eq(1),
                                 self.diag.payload.kind.eq(DiagKind.CHECKSUM_ERR)]
                elif kind == "cmd":
                    m.d.comb += [self.cmd.valid.eq(1), self.cmd.payload.turnout.eq(5),
                                 self.cmd.payload.activate.eq(1)]
        return m


def test_recorder_sees_outputs_while_track_is_constant():
    """Test method (all TC-DCC): the fast driver cannot hide an output.

    The driver waits for the end of a constant piece of ``track`` in one step.
    A stand-in module activates each kind of output in cycles where ``track``
    does not change: inside long constant pieces, in two consecutive cycles,
    right after the release and in the last cycle of the stimulus. Every one
    of them must be recorded with its cycle, and the result must equal the
    literal reading before every ``tick()``. (Cycle 0 is not used: the
    stand-in's counter is 0 already at time 0, before the reset, and the
    recorder would rightly record that.)
    """
    strobes = {1: "bit", 1000: "packet_ok", 12_345: "error", 12_346: "cmd",
               15_000: "bit", 29_999: "error"}
    st = Stim(first_level=1)
    st.level(10_000)    # cycles 0..9 999
    st.level(1)         # 10 000
    st.level(19_999)    # 10 001..29 999
    expected = [
        Event(1, 0, 1, 0, 0, None, None),
        Event(1000, 0, 0, 1, 0, None, None),
        Event(12_345, 0, 0, 0, 1, None, (CHECKSUM_ERR, DCC, 0)),
        Event(12_346, 0, 0, 0, 0, (DCC, 5, 0, 1, 0), None),
        Event(15_000, 0, 1, 0, 0, None, None),
        Event(29_999, 0, 0, 0, 1, None, (CHECKSUM_ERR, DCC, 0)),
    ]
    assert simulate(st, initial_track=1, dut=_StrobeSource(strobes)) == expected
    recorded, literal = simulate(st, initial_track=1, dut=_StrobeSource(strobes), literal=True)
    assert recorded == literal == expected


# --------------------------------------------------------------------------
# TC-DCC-01: MM is never taken as DCC
# --------------------------------------------------------------------------

#: MS2 MM pauses after the end of the last pulse period (docs/protocols.md 3.4:
#: about 746.4 µs and 1494.4 µs), rounded to whole cycles.
MM_T1_NS = 746_500
MM_T2_NS = 1_494_500


def mm_solenoid_command() -> Waveform:
    """MS2 MM solenoid command: 4 double packets (8 packets, docs/protocols.md 3.4),
    turnout 1 red = address 1, coil 0, enable 1 (3.2, 3.4)."""
    pos = mm.solenoid_positions(1, 0, 1)
    dp = mm.double_packet_waveform(pos, pulse_ns=mm.SOLENOID_PULSE_NS, t1_ns=MM_T1_NS, t2_ns=MM_T2_NS)
    return Waveform.concat([dp] * 4)


def mm_loco_packets() -> Waveform:
    """Two MM double packets at locomotive rate (TC-GEN-26 b pauses)."""
    pos = mm.solenoid_positions(34, 1, 1)
    dp = mm.double_packet_waveform(pos, pulse_ns=mm.LOCO_PULSE_NS, t1_ns=1_525_000, t2_ns=4_025_000)
    return Waveform.concat([dp] * 2)


@POLARITY
def test_tc_dcc_01_mm_alone(polarity):
    """TC-DCC-01: MM solenoid and locomotive packets alone give no command and no packet_ok."""
    st = Stim()
    st.gap()
    st.add(mm_solenoid_command(), "mm_solenoid")
    st.add(mm_loco_packets(), "mm_loco")
    st.gap()
    sl = run(st, polarity)
    for label in ("lead", "mm_solenoid", "mm_loco"):
        assert sl[label].cmds == [], f"TC-DCC-01 command from {label}"
        assert sl[label].ok == 0, f"TC-DCC-01 packet_ok from {label}"
        # Conventions: anything outside a started packet gives no output (D-033).
        expect_silent(sl[label], f"TC-DCC-01 {label}")


@POLARITY
def test_tc_dcc_01_mm_between_dcc_packets(polarity):
    """TC-DCC-01: MM between DCC packets; the DCC packets before and after are received."""
    st = Stim()
    st.gap()
    st.packet(P_81F879, "dcc_before")
    st.add(mm_solenoid_command(), "mm_solenoid")
    st.add(mm_loco_packets(), "mm_loco")
    st.packet(CHECK, "dcc_after")
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "TC-DCC-01 lead")
    expect_packet(sl["dcc_before"], 3, CMD_81F879, "TC-DCC-01 DCC packet before MM")
    expect_silent(sl["mm_solenoid"], "TC-DCC-01 MM solenoid")
    expect_silent(sl["mm_loco"], "TC-DCC-01 MM locomotive")
    expect_packet(sl["dcc_after"], 3, CHECK_CMD, "TC-DCC-01 DCC packet after MM")


# --------------------------------------------------------------------------
# TC-DCC-02, -03: address conversion
# --------------------------------------------------------------------------

#: TC-DCC-02: packets as sent by the MS2 and the expected (turnout, position, activate).
TC_DCC_02 = [
    ((0x81, 0xF8, 0x79), (0, 0, 1)),
    ((0x81, 0xF9, 0x78), (0, 1, 1)),
    ((0x81, 0xF0, 0x71), (0, 0, 0)),
    ((0x80, 0xE8, 0x68), (252, 0, 1)),
    ((0x81, 0xE8, 0x69), (256, 0, 1)),
    ((0x8B, 0xEF, 0x64), (299, 1, 1)),
]


def run_packets(packets, polarity, **kw):
    """Lead gap, then each packet followed by a gap; slots named p0, p1, ..."""
    st = Stim()
    st.gap()
    for i, (bytes_, extra) in enumerate(packets):
        st.packet(bytes_, f"p{i}", **extra)
        st.gap()
    sl = run(st, polarity, **kw)
    expect_silent(sl["lead"], "lead")
    return sl


@POLARITY
def test_tc_dcc_02_ms2_numbering(polarity):
    """TC-DCC-02: dcc_offset = 0, MS2 packets give turnout n - 1."""
    for b, _ in TC_DCC_02:
        assert dcc.checksum(b[:2]) == b[2]
    sl = run_packets([(b[:2], {}) for b, _ in TC_DCC_02], polarity, dcc_offset=0)
    for i, (b, (t, p, a)) in enumerate(TC_DCC_02):
        expect_packet(sl[f"p{i}"], 3, cmd(t, p, a), f"TC-DCC-02 {bytes(b).hex(' ')}")


#: TC-DCC-03: A and the expected turnout for dcc_offset = 0 and 1.
TC_DCC_03 = [(0, 2044, 0), (1, 2045, 1), (2, 2046, 2), (3, 2047, 3), (4, 0, 4), (2047, 2043, 2047)]


@POLARITY
@pytest.mark.parametrize("offset", [0, 1])
def test_tc_dcc_03_wrap_around_and_offset(polarity, offset):
    """TC-DCC-03: activate packets for A = 0..4, 2047 with both dcc_offset settings.

    The catalogue entry TC-DCC-03 gives R = 0 for all packets.
    """
    assert dcc.basic_accessory(0, 1, 0) == (0x80, 0xF8), "TC-DCC-03 example packet 80 F8 78"
    packets = [(dcc.basic_accessory(a, 1, 0), {}) for a, _, _ in TC_DCC_03]
    sl = run_packets(packets, polarity, dcc_offset=offset)
    for i, (a, t0, t1) in enumerate(TC_DCC_03):
        expect_packet(sl[f"p{i}"], 3, cmd(t1 if offset else t0, 0, 1),
                      f"TC-DCC-03 A={a} dcc_offset={offset}")


# --------------------------------------------------------------------------
# TC-DCC-04: error only in a started packet
# --------------------------------------------------------------------------

def no_errors(events):
    """Events with an error strobe or a diag error event (should be none)."""
    errs = [e for e in events if e.error or (e.diag and e.diag[0] in ERROR_KINDS)]
    return errs


@POLARITY
def test_tc_dcc_04a_mm_from_generator(polarity):
    """TC-DCC-04 (a): MM packets from the signal generator give no error and no diag error."""
    st = Stim()
    st.gap()
    st.add(mm_solenoid_command(), "mm_solenoid")
    st.add(mm_loco_packets(), "mm_loco")
    st.gap()
    events = simulate(st.inverted() if polarity else st)
    assert no_errors(events) == [], "TC-DCC-04a error from MM packets"


@SLOW
def test_tc_dcc_04a_m4_dcc_idle():
    """TC-DCC-04 (a): replay of m4_dcc_idle.csv gives no error and no diag error.

    The capture contains no DCC packet (tests/captures/README.md), so by the
    conventions there is no output at all.
    """
    events = replay("m4_dcc_idle.csv")
    assert no_errors(events) == [], "TC-DCC-04a error in m4_dcc_idle.csv"
    assert events == [], f"TC-DCC-04a output in m4_dcc_idle.csv: {events[:5]}"


@POLARITY
def test_tc_dcc_04b_wrong_checksum(polarity):
    """TC-DCC-04 (b): wrong checksum: one error, one CHECKSUM_ERR, no command; next packet received."""
    sl = faulty_then_check(lambda st: st.packet((0x81, 0xF8), "test", check=0x78), polarity)
    # Fault convention: all 28 bits are decoded before the checksum is known (D-037).
    expect_error(sl["test"], CHECKSUM_ERR, 28, "TC-DCC-04b")


@POLARITY
def test_tc_dcc_04c_75us_half_after_start_bit(polarity):
    """TC-DCC-04 (c): a 75 µs half bit after the start bit: one error, one TIMING_ERR.

    As in the catalogue entry TC-DCC-04 (c), the 75 µs half is the first half
    of the first bit after the start bit (bit 2).
    """
    sl = faulty_then_check(
        lambda st: st.packet(P_81F879, "test", overrides=ovr(2, T.us_to_cycles(75), ONE_C)), polarity)
    # Fault convention: only the start bit is decoded before the faulty bit 2 (D-037).
    expect_error(sl["test"], TIMING_ERR, 1, "TC-DCC-04c")


@SLOW
@pytest.mark.parametrize("capture, packets", [
    ("m2_dcc_t0001_red_long.csv", 14),
    ("m1_dcc_t0300_red_green.csv", 12),
])
def test_tc_dcc_04d_capture_no_error(capture, packets):
    """TC-DCC-04 (d): MS2 captures: no error, no diag error, one packet_ok per DCC packet."""
    events = replay(capture)
    assert no_errors(events) == [], f"TC-DCC-04d errors in {capture}: {no_errors(events)[:5]}"
    assert sum(e.packet_ok for e in events) == packets, f"TC-DCC-04d packet_ok count in {capture}"


# --------------------------------------------------------------------------
# TC-DCC-05: short pulses of 3.8 µs
# --------------------------------------------------------------------------

#: mfx-like cells before the pulse (docs/protocols.md 4: 100 µs cells, a "1"
#: has two 50 µs halves, a "0" none). The bit pattern is arbitrary.
MFX_BITS = (0, 1, 1, 0, 1, 0, 0, 1, 1, 0)


def mfx_and_pulse(st: Stim, pulse_c: int, label=None):
    """mfx-like cells, an interval of 100 µs, the short pulse, 6.0 ms of the other level.

    Every segment has the level opposite to the one before, so the pulse is
    an excursion between the 100 µs interval and the 6.0 ms level
    (docs/protocols.md 4: pulse after an interval of about 99.7 µs, directly
    before a constant level of about 6.0 ms).
    """
    cells = []
    for b in MFX_BITS:
        cells += [ZERO_C] if b == 0 else [T.us_to_cycles(50)] * 2
    st.durations(cells + [ZERO_C, pulse_c, T.us_to_cycles(6000)], label)


#: 3.80–3.85 µs is 7.6–7.7 cycles; `track` changes only at clock edges, so the
#: whole numbers of cycles just below and above are used (catalogue entry TC-DCC-05).
PULSES_C = [7, 8]


@POLARITY
@pytest.mark.parametrize("pulse_c", PULSES_C)
def test_tc_dcc_05_short_pulse_before_packet(polarity, pulse_c):
    """TC-DCC-05: mfx cells, short pulse, 6.0 ms level, then a correct packet."""
    st = Stim()
    st.gap()
    mfx_and_pulse(st, pulse_c, "pulse")
    st.packet(P_81F879, "packet")
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["pulse"], "TC-DCC-05 short pulse")
    expect_packet(sl["packet"], 3, CMD_81F879, "TC-DCC-05 packet after the pulse")


@POLARITY
@pytest.mark.parametrize("pulse_c", PULSES_C)
def test_tc_dcc_05_short_pulse_between_copies(polarity, pulse_c):
    """TC-DCC-05: the short pulse between two copies of a command; both copies received."""
    st = Stim()
    st.gap()
    st.packet(P_81F879, "copy1")
    mfx_and_pulse(st, pulse_c, "pulse")
    st.packet(P_81F879, "copy2")
    st.gap()
    sl = run(st, polarity)
    expect_packet(sl["copy1"], 3, CMD_81F879, "TC-DCC-05 first copy")
    expect_silent(sl["pulse"], "TC-DCC-05 short pulse")
    expect_packet(sl["copy2"], 3, CMD_81F879, "TC-DCC-05 second copy")


# --------------------------------------------------------------------------
# TC-DCC-06: block boundaries, both dcc_offset settings
# --------------------------------------------------------------------------

#: Table "DCC address cases": A, bytes for D = 1, R = 0, turnout for dcc_offset 0 and 1.
ADDRESS_CASES = [
    (11, (0x82, 0xFE, 0x7C), 7, 11),
    (12, (0x83, 0xF8, 0x7B), 8, 12),
    (15, (0x83, 0xFE, 0x7D), 11, 15),
    (19, (0x84, 0xFE, 0x7A), 15, 19),
    (20, (0x85, 0xF8, 0x7D), 16, 20),
    (251, (0xBE, 0xFE, 0x40), 247, 251),
    (252, (0xBF, 0xF8, 0x47), 248, 252),
    (255, (0xBF, 0xFE, 0x41), 251, 255),
    (256, (0x80, 0xE8, 0x68), 252, 256),
    (259, (0x80, 0xEE, 0x6E), 255, 259),
    (260, (0x81, 0xE8, 0x69), 256, 260),
    (507, (0xBE, 0xEE, 0x50), 503, 507),
    (508, (0xBF, 0xE8, 0x57), 504, 508),
    (511, (0xBF, 0xEE, 0x51), 507, 511),
    (512, (0x80, 0xD8, 0x58), 508, 512),
    (515, (0x80, 0xDE, 0x5E), 511, 515),
    (516, (0x81, 0xD8, 0x59), 512, 516),
]
DR_COMBOS = [(1, 0), (1, 1), (0, 0), (0, 1)]


def test_tc_dcc_06_table_bytes_match_generator():
    """TC-DCC-06 (stimulus check): the table bytes equal the generator's bytes and checksum."""
    for a, b, _, _ in ADDRESS_CASES:
        assert dcc.basic_accessory(a, 1, 0) == b[:2], f"A={a}"
        assert dcc.checksum(b[:2]) == b[2], f"A={a} checksum"


@POLARITY
@pytest.mark.parametrize("offset", [0, 1])
def test_tc_dcc_06_block_boundaries(polarity, offset):
    """TC-DCC-06: 17 addresses x 4 (D, R); turnout per table, position R, activate D."""
    packets, expected = [], []
    for a, _, t0, t1 in ADDRESS_CASES:
        for d, r in DR_COMBOS:
            packets.append((dcc.basic_accessory(a, d, r), {}))
            expected.append((a, d, r, cmd(t1 if offset else t0, r, d)))
    sl = run_packets(packets, polarity, dcc_offset=offset)
    for i, (a, d, r, c) in enumerate(expected):
        expect_packet(sl[f"p{i}"], 3, c, f"TC-DCC-06 A={a} D={d} R={r} dcc_offset={offset}")


# --------------------------------------------------------------------------
# TC-DCC-07: command fields and diag word
# --------------------------------------------------------------------------

@POLARITY
def test_tc_dcc_07_fields_and_diag_word(polarity):
    """TC-DCC-07: commands and PACKET_OK data words for A = 4 and A = 2047."""
    cases0 = [
        ((0x81, 0xF8, 0x79), cmd(0, 0, 1), 0x1000),
        ((0x81, 0xF9, 0x78), cmd(0, 1, 1), 0x1800),
        ((0x81, 0xF0, 0x71), cmd(0, 0, 0), 0x0000),
        ((0x81, 0xF1, 0x70), cmd(0, 1, 0), 0x0800),
    ]
    sl = run_packets([(b[:2], {}) for b, _, _ in cases0], polarity, dcc_offset=0)
    for i, (b, c, word) in enumerate(cases0):
        assert dcc.checksum(b[:2]) == b[2]
        assert diag_word(c) == word
        expect_packet(sl[f"p{i}"], 3, c, f"TC-DCC-07 {bytes(b).hex(' ')}")
    sl = run_packets([((0xBF, 0x8E), {})], polarity, dcc_offset=1)
    assert dcc.checksum((0xBF, 0x8E)) == 0x31 and diag_word(cmd(2047, 0, 1)) == 0x17FF
    expect_packet(sl["p0"], 3, cmd(2047, 0, 1), "TC-DCC-07 BF 8E 31 dcc_offset=1")


# --------------------------------------------------------------------------
# TC-DCC-08: reset packet
# --------------------------------------------------------------------------

ALL_OFF = (DCC, 0, 0, 0, 1)


@POLARITY
@pytest.mark.parametrize("offset", [0, 1])
def test_tc_dcc_08_reset_packet(polarity, offset):
    """TC-DCC-08: 00 00 00 alone and between two accessory packets gives all_off."""
    assert diag_word(ALL_OFF) == 0x2000
    sl = run_packets([((0, 0), {}), ((0x81, 0xF8), {}), ((0, 0), {}), ((0x81, 0xF0), {})],
                     polarity, dcc_offset=offset)
    expect_packet(sl["p0"], 3, ALL_OFF, f"TC-DCC-08 reset alone dcc_offset={offset}")
    t = 4 if offset else 0  # A = 4
    expect_packet(sl["p1"], 3, cmd(t, 0, 1), "TC-DCC-08 81 F8 79 before reset")
    expect_packet(sl["p2"], 3, ALL_OFF, f"TC-DCC-08 reset between dcc_offset={offset}")
    expect_packet(sl["p3"], 3, cmd(t, 0, 0), "TC-DCC-08 81 F0 71 after reset")


# --------------------------------------------------------------------------
# TC-DCC-09: ignored packet types
# --------------------------------------------------------------------------

IGNORED = {
    "idle": (0xFF, 0x00, 0xFF),
    "loco7": (0x37, 0x67, 0x50),
    "loco14": (0xC3, 0xE8, 0x67, 0x4C),
    "ext_a4": (0x81, 0x71, 0x00, 0xF0),
    "ext_a1365": (0x95, 0x23, 0xCA, 0x7C),
    "nop_a4": (0x81, 0x78, 0xF9),
    "basic_plus_byte": (0x81, 0xF8, 0x00, 0x79),
}


@POLARITY
def test_tc_dcc_09_ignored_packets(polarity):
    """TC-DCC-09: packet_ok and 28/37 bit strobes, no command, no diag, no error."""
    items = list(IGNORED.items())
    for name, b in items:
        assert dcc.checksum(b[:-1]) == b[-1], f"TC-DCC-09 checksum of {name}"
    sl = run_packets([(b[:-1], {}) for _, b in items], polarity)
    for i, (name, b) in enumerate(items):
        expect_packet(sl[f"p{i}"], len(b), None, f"TC-DCC-09 {name}")


# --------------------------------------------------------------------------
# TC-DCC-10: preamble length
# --------------------------------------------------------------------------

@POLARITY
@pytest.mark.parametrize("sync_bits", [9, 10, 12, 17, 20])
def test_tc_dcc_10_preamble_length(polarity, sync_bits):
    """TC-DCC-10: 9 sync bits: no output at all; 10, 12, 17, 20: received."""
    sl = faulty_then_check(lambda st: st.packet(P_81F879, "test", sync_bits=sync_bits), polarity)
    if sync_bits == 9:
        expect_silent(sl["test"], "TC-DCC-10 9 sync bits")
    else:
        expect_packet(sl["test"], 3, CMD_81F879, f"TC-DCC-10 {sync_bits} sync bits")


# --------------------------------------------------------------------------
# TC-DCC-11 to -13: half-bit limits
# --------------------------------------------------------------------------

ONE_MIN = T.DCC_ONE_HALF_MIN_CYCLES
ONE_MAX = T.DCC_ONE_HALF_MAX_CYCLES
ZERO_MIN = T.DCC_ZERO_HALF_MIN_CYCLES


def test_tc_dcc_11_to_13_limits_in_cycles():
    """TC-DCC-11 to -13 (stimulus check): limits in cycles as written in the catalogue.

    There is no limit for the difference of the two halves of a "1" (D-039).
    """
    assert (ONE_MIN, ONE_MAX, ZERO_MIN) == (104, 128, 180)
    assert T.us_to_cycles(T.DCC_ZERO_HALF_MAX_US) == 20_000


TC_DCC_11 = {
    "a_104_104": ((104, 104), True),
    "b_128_128": ((128, 128), True),
    "c_103_103": ((103, 103), False),
    "d_129_129": ((129, 129), False),
}


@POLARITY
@pytest.mark.parametrize("case", TC_DCC_11)
def test_tc_dcc_11_one_half_limits(polarity, case):
    """TC-DCC-11 (a)-(d): bit 2 at and just outside the "1" half limits."""
    (h1, h2), ok = TC_DCC_11[case]
    sl = faulty_then_check(lambda st: st.packet(P_81F879, "test", overrides=ovr(2, h1, h2)), polarity)
    if ok:
        expect_packet(sl["test"], 3, CMD_81F879, f"TC-DCC-11 {case}")
    else:
        expect_error(sl["test"], TIMING_ERR, 1, f"TC-DCC-11 {case}")


@POLARITY
@pytest.mark.parametrize("case", ["e_all_min", "f_one_max"])
def test_tc_dcc_11_whole_packet_at_limits(polarity, case):
    """TC-DCC-11 (e): every "1" half 104 c, every "0" half 180 c; (f) every "1" half 128 c."""
    if case == "e_all_min":
        kw = dict(one_half_ns=c2ns(104), zero_half_ns=c2ns(180))
    else:
        kw = dict(one_half_ns=c2ns(128))
    sl = faulty_then_check(lambda st: st.packet(P_81F879, "test", **kw), polarity)
    expect_packet(sl["test"], 3, CMD_81F879, f"TC-DCC-11 {case}")


#: TC-DCC-12: halves of bit 2 in cycles and their difference as written in the catalogue.
TC_DCC_12 = {
    "a_110_122": ((110, 122), 12),
    "b_122_110": ((122, 110), 12),
    "c_104_116": ((104, 116), 12),
    "d_128_116": ((128, 116), 12),
    "e_110_123": ((110, 123), 13),
    "f_123_110": ((123, 110), 13),
    "g_104_117": ((104, 117), 13),
    "h_128_115": ((128, 115), 13),
    "i_104_128": ((104, 128), 24),
    "j_128_104": ((128, 104), 24),
}


@POLARITY
@pytest.mark.parametrize("case", TC_DCC_12)
def test_tc_dcc_12_one_half_difference(polarity, case):
    """TC-DCC-12 (D-039): any difference of the two "1" halves of bit 2 is accepted.

    Every case gives command (0, 0, 1) and the outputs of a correct packet,
    with no error strobe; the check packet is received.
    """
    (h1, h2), diff = TC_DCC_12[case]
    assert abs(h1 - h2) == diff
    assert ONE_MIN <= h1 <= ONE_MAX and ONE_MIN <= h2 <= ONE_MAX
    sl = faulty_then_check(lambda st: st.packet(P_81F879, "test", overrides=ovr(2, h1, h2)), polarity)
    expect_packet(sl["test"], 3, CMD_81F879, f"TC-DCC-12 {case}")


TC_DCC_13_MIN = {
    "a_180_180": ((3, 180, 180), None),
    "b_179_200": ((3, 179, 200), 2),
    "c_200_179": ((3, 200, 179), 2),
}
TC_DCC_13_MAX = {
    "d_20000_200": ((10, 20_000, 200), None),
    "e_200_20000": ((10, 200, 20_000), None),
    "f_20004_200": ((10, 20_004, 200), 9),
    "g_200_20004": ((10, 200, 20_004), 9),
}


@POLARITY
@pytest.mark.parametrize("case", TC_DCC_13_MIN)
def test_tc_dcc_13_zero_half_min(polarity, case):
    """TC-DCC-13 (a)-(c): bit 3 at and just below the "0" half minimum."""
    (j, h1, h2), err_bits = TC_DCC_13_MIN[case]
    sl = faulty_then_check(lambda st: st.packet(P_81F879, "test", overrides=ovr(j, h1, h2)), polarity)
    if err_bits is None:
        expect_packet(sl["test"], 3, CMD_81F879, f"TC-DCC-13 {case}")
    else:
        expect_error(sl["test"], TIMING_ERR, err_bits, f"TC-DCC-13 {case}")


@POLARITY
@pytest.mark.parametrize("tick_phase", range(P))
@pytest.mark.parametrize("case", TC_DCC_13_MAX)
def test_tc_dcc_13_zero_half_max(polarity, tick_phase, case):
    """TC-DCC-13 (d)-(g): separator bit 10 stretched to 10 000 µs and 10 002 µs,
    with both phases of tick_1us."""
    (j, h1, h2), err_bits = TC_DCC_13_MAX[case]
    sl = faulty_then_check(lambda st: st.packet(P_81F879, "test", overrides=ovr(j, h1, h2)),
                           polarity, tick_phase=tick_phase)
    if err_bits is None:
        expect_packet(sl["test"], 3, CMD_81F879, f"TC-DCC-13 {case} tick phase {tick_phase}")
    else:
        expect_error(sl["test"], TIMING_ERR, err_bits, f"TC-DCC-13 {case} tick phase {tick_phase}")


# --------------------------------------------------------------------------
# TC-DCC-14: faults before the packet has started
# --------------------------------------------------------------------------

TC_DCC_14 = {
    "a_sync_103": {i: (c2ns(103), c2ns(103)) for i in range(SYNC)},
    "b_sync_129": {i: (c2ns(129), c2ns(129)) for i in range(SYNC)},
    "c_start_179": ovr(1, 179, 179),
    "d_sync9_150": {8: (c2ns(150), c2ns(150))},
}


@POLARITY
@pytest.mark.parametrize("case", TC_DCC_14)
def test_tc_dcc_14_faults_before_start(polarity, case):
    """TC-DCC-14: halves outside the windows before the packet has started: no output."""
    sl = faulty_then_check(
        lambda st: st.packet(P_81F879, "test", overrides=TC_DCC_14[case]), polarity)
    expect_silent(sl["test"], f"TC-DCC-14 {case}")


# --------------------------------------------------------------------------
# TC-DCC-15: wrong checksum
# --------------------------------------------------------------------------

TC_DCC_15 = {
    "a_81_F8_78": ((0x81, 0xF8), 0x78),
    "b_83_F8_79": ((0x83, 0xF8), 0x79),
    "c_81_F9_79": ((0x81, 0xF9), 0x79),
    "d_81_F0_79": ((0x81, 0xF0), 0x79),
    "e_00_00_01": ((0x00, 0x00), 0x01),
    "f_81_F8_00_78": ((0x81, 0xF8, 0x00), 0x78),
}


@POLARITY
@pytest.mark.parametrize("case", TC_DCC_15)
def test_tc_dcc_15_wrong_checksum(polarity, case):
    """TC-DCC-15: CHECKSUM_ERR with all bits decoded, no packet_ok, no command."""
    b, chk = TC_DCC_15[case]
    assert dcc.checksum(b) != chk
    sl = faulty_then_check(lambda st: st.packet(b, "test", check=chk), polarity)
    expect_error(sl["test"], CHECKSUM_ERR, 9 * (len(b) + 1) + 1, f"TC-DCC-15 {case}")


# --------------------------------------------------------------------------
# TC-DCC-16: aborted packet
# --------------------------------------------------------------------------

def _bit_end_cycle(wf: Waveform, j, sync_bits=SYNC) -> int:
    """Cycle at which bit ``j`` (catalogue numbering) ends in a generator waveform."""
    starts = half_starts(wf) + [wf.duration_ns // NS_PER_CYCLE]
    return starts[2 * bit_index(j, sync_bits) + 2]


@POLARITY
def test_tc_dcc_16a_aborted_then_long_level(polarity):
    """TC-DCC-16 (a): cut after bit 14, 20 ms constant level: TIMING_ERR with 14 bit strobes."""
    wf = packet_wf(P_81F879)
    cut = _bit_end_cycle(wf, 14)

    def build(st):
        st.add(wf.truncated(c2ns(cut)), "test")
        st.level(T.us_to_cycles(20_000))
    sl = faulty_then_check(build, polarity)
    expect_error(sl["test"], TIMING_ERR, 14, "TC-DCC-16a")


@POLARITY
def test_tc_dcc_16b_aborted_mid_half_then_packet(polarity):
    """TC-DCC-16 (b): cut 50 c into bit 15, check packet directly after: TIMING_ERR, 14 bits."""
    wf = packet_wf(P_81F879)
    cut = _bit_end_cycle(wf, 14) + 50
    st = Stim()
    st.gap()
    st.add(wf.truncated(c2ns(cut)), "test")
    st.packet(CHECK, "check")  # directly, no gap
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    expect_error(sl["test"], TIMING_ERR, 14, "TC-DCC-16b")
    expect_packet(sl["check"], 3, CHECK_CMD, "TC-DCC-16b check packet")


# --------------------------------------------------------------------------
# TC-DCC-17: framing errors
# --------------------------------------------------------------------------

@POLARITY
@pytest.mark.parametrize("case, j, halves, bits", [
    ("a_bit2_116_200", 2, (ONE_C, ZERO_C), 1),
    ("b_bit3_200_116", 3, (ZERO_C, ONE_C), 2),
])
def test_tc_dcc_17_mixed_bit(polarity, case, j, halves, bits):
    """TC-DCC-17 (a), (b): a bit of one "1" and one "0" half is a FRAMING_ERR (D-035)."""
    sl = faulty_then_check(
        lambda st: st.packet(P_81F879, "test", overrides=ovr(j, *halves)), polarity)
    expect_error(sl["test"], FRAMING_ERR, bits, f"TC-DCC-17 {case}")


@POLARITY
def test_tc_dcc_17c_two_byte_packet(polarity):
    """TC-DCC-17 (c): packet 81 81 (19 bits) is a FRAMING_ERR, no packet_ok, no command."""
    sl = faulty_then_check(lambda st: st.packet((0x81,), "test", allow_short=True), polarity)
    expect_error(sl["test"], FRAMING_ERR, 19, "TC-DCC-17c")


# --------------------------------------------------------------------------
# TC-DCC-18: interference pulses
# --------------------------------------------------------------------------

def _glitched_packet(where: str, width_c: int) -> Waveform:
    wf = packet_wf(P_81F879)
    hs = half_starts(wf)
    if where == "a_sync7":
        at = hs[2 * 6 + 1] + 40  # second half of sync bit 7
    elif where == "b_sync8":
        at = hs[2 * 7 + 1] + 40  # second half of sync bit 8
    elif where == "c_bit3":
        at = hs[2 * bit_index(3)] + 100  # first half of bit 3
    elif where == "d_end_bit":
        at = hs[2 * bit_index(28) + 1] + 40  # second half of the end bit
    else:
        raise ValueError(where)
    return wf.with_glitch(c2ns(at), c2ns(width_c))


@POLARITY
@pytest.mark.parametrize("width_c", [1, 8])
@pytest.mark.parametrize("where", ["a_sync7", "b_sync8", "c_bit3", "d_end_bit", "e_gap"])
def test_tc_dcc_18_interference_pulse(polarity, width_c, where):
    """TC-DCC-18: interference pulse of 1 c and 8 c at five places."""
    def build(st):
        if where == "e_gap":
            gap = Waveform([(st.next_level(), c2ns(GAP_C))])
            st.add(gap.with_glitch(c2ns(GAP_C // 2), c2ns(width_c)), "gap")
            st.packet(P_81F879, "test")
        else:
            st.add(_glitched_packet(where, width_c), "test")

    sl = faulty_then_check(build, polarity)
    s, what = sl["test"], f"TC-DCC-18 {where} width {width_c} c"
    if where == "a_sync7":
        expect_packet(s, 3, CMD_81F879, what)
    elif where == "b_sync8":
        expect_silent(s, what)
    elif where == "c_bit3":
        expect_error(s, TIMING_ERR, 2, what)
    elif where == "d_end_bit":
        expect_error(s, TIMING_ERR, 27, what)
    else:
        expect_silent(sl["gap"], what + " (gap)")
        expect_packet(s, 3, CMD_81F879, what)


# --------------------------------------------------------------------------
# TC-DCC-19: maximum density
# --------------------------------------------------------------------------

@POLARITY
def test_tc_dcc_19a_back_to_back_10_sync_bits(polarity):
    """TC-DCC-19 (a): 16 accessory packets without gap, 10 sync bits each."""
    st = Stim()
    st.gap()
    expected = []
    for i in range(16):
        a = 4 + i
        d, r = DR_COMBOS[i % 4]
        st.packet(dcc.basic_accessory(a, d, r), f"p{i}", sync_bits=10)
        expected.append(cmd(a - 4, r, d))
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    for i, c in enumerate(expected):
        expect_packet(sl[f"p{i}"], 3, c, f"TC-DCC-19a packet {i}")
    events = [e for s in sl.values() for e in s.cmds]
    assert len(events) == 16
    assert sum(s.bits for s in sl.values()) == 448


@POLARITY
def test_tc_dcc_19b_back_to_back_mixed(polarity):
    """TC-DCC-19 (b): eight packets of different types without gap, 17 sync bits."""
    seq = [
        ((0x81, 0xF8, 0x79), cmd(0, 0, 1)),
        ((0xFF, 0x00, 0xFF), None),
        ((0x00, 0x00, 0x00), ALL_OFF),
        ((0x37, 0x67, 0x50), None),
        ((0x81, 0xF9, 0x78), cmd(0, 1, 1)),
        ((0x81, 0x71, 0x00, 0xF0), None),
        ((0xC3, 0xE8, 0x67, 0x4C), None),
        ((0x81, 0xF0, 0x71), cmd(0, 0, 0)),
    ]
    st = Stim()
    st.gap()
    for i, (b, _) in enumerate(seq):
        assert dcc.checksum(b[:-1]) == b[-1]
        st.packet(b[:-1], f"p{i}")
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    for i, (b, c) in enumerate(seq):
        expect_packet(sl[f"p{i}"], len(b), c, f"TC-DCC-19b packet {i}")
    assert [c for s in sl.values() for c in s.cmds] == [cmd(0, 0, 1), ALL_OFF, cmd(0, 1, 1), cmd(0, 0, 0)]
    assert sum(s.ok for s in sl.values()) == 8
    assert sum(s.bits for s in sl.values()) == 242


# --------------------------------------------------------------------------
# TC-DCC-20: reset
# --------------------------------------------------------------------------

@pytest.mark.parametrize("initial_track", [0, 1])
def test_tc_dcc_20a_no_output_during_reset_constant(initial_track):
    """TC-DCC-20 (a): reset held 10 c with track 0 and with track 1: no output."""
    st = Stim(first_level=initial_track)
    st.level(T.us_to_cycles(1000))
    st.reset(0, 10)
    events = simulate(st, initial_track=initial_track)
    assert [e for e in events if e.rst] == [], "TC-DCC-20a output during reset"


def _reset_points_in_packet() -> list:
    """Reset starts (cycles from the packet start) for TC-DCC-20 (a), packet variant.

    Returns ``(name, start, bits_before)``. The first three windows of 10 c
    contain an edge of the started packet: the edge that ends bit 14, the
    edge between the halves of the end bit (bit 28) and the edge that ends the
    end bit. Each window starts 5 c before its edge. ``bits_before`` is the
    number of bit strobes before the window: the strobe of bit j comes with
    the edge that ends bit j (conventions, attribution), so bits 1–13 and
    1–27 are complete before these windows. The further points sweep the
    whole packet, 970 c apart from 50 c on (the preamble included); for them
    only the outputs during the reset are checked.
    """
    wf = packet_wf(P_81F879)
    hs = half_starts(wf)
    wf_len = wf.duration_ns // NS_PER_CYCLE
    edges = [
        ("edge after bit 14", hs[2 * bit_index(15)], 13),
        ("end bit middle edge", hs[2 * bit_index(28) + 1], 27),
        ("edge after end bit", wf_len, 27),
    ]
    points = [(name, e - 5, bits) for name, e, bits in edges]
    points += [(f"sweep {t} c", t, None) for t in range(50, wf_len, 970)]
    return points


@POLARITY
def test_tc_dcc_20a_no_output_during_reset_packet(polarity):
    """TC-DCC-20 (a): reset held for 10 c while 81 F8 79 is on track.

    Each reset hits its own copy of the packet, so that the packet is started
    when the reset comes; the copies are separated by the gap.
    """
    points = _reset_points_in_packet()
    st = Stim()
    st.gap()
    for i, (_, r, _) in enumerate(points):
        start = st.packet(P_81F879, f"copy{i}")
        st.reset(start + r, 10)
        st.marks.append((f"reset{i}", start + r))
        st.gap()
    st.marks.sort(key=lambda m: m[1])
    s = st.inverted() if polarity else st
    events = simulate(s)
    assert [e for e in events if e.rst] == [], (
        f"TC-DCC-20a output during reset: {[e for e in events if e.rst][:5]}")
    sl = slots(s, events)
    expect_silent(sl["lead"], "lead")
    for i, (name, _, bits) in enumerate(points):
        if bits is None:
            continue
        c = sl[f"copy{i}"]
        assert (c.bits, c.ok, c.err, c.cmds, c.diags) == (bits, 0, 0, [], []), (
            f"TC-DCC-20a {name}: before the reset bits={c.bits} ok={c.ok} err={c.err} "
            f"cmds={c.cmds} diags={c.diags}, expected {bits} bit strobes only")


@POLARITY
def test_tc_dcc_20b_reset_in_packet(polarity):
    """TC-DCC-20 (b): 1 c reset in bit 15: 14 bit strobes before, nothing after; check received."""
    wf = packet_wf(P_81F879)
    mid15 = half_starts(wf)[2 * bit_index(15)] + 50
    st = Stim()
    st.gap()
    start = st.packet(P_81F879, "test")
    st.reset(start + mid15, 1)
    st.marks.append(("after_reset", start + mid15))
    st.gap()
    st.packet(CHECK, "check")
    st.gap()
    st.marks.sort(key=lambda m: m[1])
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    s = sl["test"]
    assert (s.bits, s.ok, s.err, s.cmds, s.diags) == (14, 0, 0, [], []), (
        f"TC-DCC-20b before reset: bits={s.bits} ok={s.ok} err={s.err} cmds={s.cmds} diags={s.diags}")
    expect_silent(sl["after_reset"], "TC-DCC-20b after reset")
    expect_packet(sl["check"], 3, CHECK_CMD, "TC-DCC-20b check packet")


@POLARITY
def test_tc_dcc_20c_track_high_after_release(polarity):
    """TC-DCC-20 (c): track = 1 for 1 ms after the release, then 81 F8 79 is received.

    Inverted (conventions): track = 0 during the reset and for 1 ms after it.
    """
    st = Stim(first_level=1)
    st.level(T.us_to_cycles(1000))
    st.packet(P_81F879, "test")
    st.gap()
    if polarity:
        st = st.inverted()
    sl = slots(st, simulate(st, initial_track=st.first_level))
    expect_silent(sl["lead"], "TC-DCC-20c lead")
    expect_packet(sl["test"], 3, CMD_81F879, "TC-DCC-20c")


# --------------------------------------------------------------------------
# TC-DCC-21: random faults
# --------------------------------------------------------------------------

def _random_fault(rng: random.Random, wf: Waveform):
    """One random fault: ('glitch' | 'half' | 'cut', waveform, cut?)."""
    kind = rng.choice(["glitch", "half", "cut"])
    total = wf.duration_ns // NS_PER_CYCLE
    if kind == "glitch":
        while True:
            at, width = rng.randrange(1, total - 31), rng.randint(1, 30)
            try:
                return kind, wf.with_glitch(c2ns(at), c2ns(width))
            except ValueError:  # touches an edge; draw again
                continue
    if kind == "half":
        tuples = wf.as_tuples()
        i = rng.randrange(len(tuples))
        tuples[i] = (tuples[i][0], c2ns(rng.randint(1, 300)))
        return kind, Waveform(tuples)
    return kind, wf.truncated(c2ns(rng.randrange(1, total)))


@POLARITY
def test_tc_dcc_21_random_faults(polarity):
    """TC-DCC-21: 60 copies with one random fault each (fixed seed); S4 properties."""
    rng = random.Random(2026_12_03)
    st = Stim()
    st.gap()
    for i in range(60):
        kind, wf = _random_fault(rng, packet_wf(P_81F879))
        st.add(wf, f"copy{i}")
        if kind != "cut":
            st.gap()
    st.gap()
    st.packet(CHECK, "check")
    st.gap()
    s = st.inverted() if polarity else st
    events = simulate(s)
    sl = slots(s, events)
    for ev in events:
        diag_error = ev.diag is not None and ev.diag[0] in ERROR_KINDS
        assert bool(ev.error) == diag_error, (
            f"TC-DCC-21 cycle {ev.cycle}: error strobe and diag error event not in the same cycle "
            f"(error={ev.error}, diag={ev.diag})")
    for i in range(60):
        s = sl[f"copy{i}"]
        assert all(c == CMD_81F879 for c in s.cmds), f"TC-DCC-21 copy {i}: foreign command {s.cmds}"
        assert len(s.cmds) <= 1, f"TC-DCC-21 copy {i}: {len(s.cmds)} commands"
        diag_errors = [d for d in s.diags if d[0] in ERROR_KINDS]
        assert s.err == len(diag_errors), f"TC-DCC-21 copy {i}: {s.err} error strobes, diag {s.diags}"
        if s.err:
            assert s.ok == 0, f"TC-DCC-21 copy {i}: packet_ok together with error"
    expect_packet(sl["check"], 3, CHECK_CMD, "TC-DCC-21 check packet")


# --------------------------------------------------------------------------
# Capture replay (TC-DCC-04 a, d; TC-DCC-22; TC-DCC-23)
# --------------------------------------------------------------------------

def load_capture(name: str) -> Stim:
    """Edge list -> segments of whole cycles (conventions: Z as track = 0)."""
    rows = []
    for line in (CAPTURES / name).read_text().splitlines():
        if line.startswith("#") or line.startswith("time_ns"):
            continue
        t, level = line.split(",")
        rows.append((int(t), 0 if level == "Z" else int(level)))
    st = Stim(first_level=rows[0][1])
    to_c = lambda t: (t + NS_PER_CYCLE // 2) // NS_PER_CYCLE  # nearest clock edge
    for (t0, lv), (t1, _) in zip(rows, rows[1:]):
        n = to_c(t1) - to_c(t0)
        if n > 0:
            st.segments.append([lv, n])
    return st


@functools.lru_cache(maxsize=None)
def replay(name: str) -> list:
    st = load_capture(name)
    return simulate(st, initial_track=st.first_level)


def _red_green(t):
    return [cmd(t, 0, 1)] * 4 + [cmd(t, 0, 0)] * 2 + [cmd(t, 1, 1)] * 4 + [cmd(t, 1, 0)] * 2


#: Table "DCC capture cases": capture -> (commands, DCC packets).
CAPTURE_CASES = {
    "m1_dcc_t0001_red_green.csv": ([cmd(0, 1, 1)] * 4 + [cmd(0, 1, 0)] * 2, 6),
    "m1_dcc_t0002_red_green.csv": (_red_green(1), 12),
    "m1_dcc_t0004_red_green.csv": (_red_green(3), 12),
    "m1_dcc_t0005_red_green.csv": (_red_green(4), 12),
    "m1_dcc_t0008_red_green.csv": (_red_green(7), 12),
    "m1_dcc_t0009_red_green.csv": (_red_green(8), 12),
    "m1_dcc_t0253_red_green.csv": (_red_green(252), 12),
    "m1_dcc_t0254_red_green.csv": (_red_green(253), 12),
    "m1_dcc_t0255_red_green.csv": (_red_green(254), 12),
    "m1_dcc_t0256_red_green.csv": (_red_green(255), 12),
    "m1_dcc_t0257_red_green.csv": ([cmd(256, 0, 1)] * 4 + [cmd(256, 0, 0)] * 2
                                   + [cmd(256, 1, 1)] * 4 + [cmd(256, 1, 0)] * 6, 16),
    "m1_dcc_t0300_red_green.csv": (_red_green(299), 12),
    "m2_dcc_t0001_red_short.csv": ([cmd(0, 0, 1)] * 4 + [cmd(0, 0, 0)] * 2, 6),
    "m2_dcc_t0001_red_long.csv": ([cmd(0, 0, 1)] * 12 + [cmd(0, 0, 0)] * 2, 14),
    "m3_dcc_t0001_green_repeat.csv": ([cmd(0, 1, 1)] * 4 + [cmd(0, 1, 0)] * 2, 6),
    "m3_dcc_t0001_t0002_interleave.csv": ([cmd(0, 0, 1)] * 4 + [cmd(0, 0, 0)] * 2
                                          + [cmd(1, 0, 1)] * 4 + [cmd(1, 0, 0)] * 2, 12),
    "m10_mm_loco_dcc_acc.csv": ([cmd(0, 0, 1)] * 4 + [cmd(0, 0, 0)] * 2
                                + [cmd(0, 1, 1)] * 4 + [cmd(0, 1, 0)] * 2, 12),
    "m7_dcc_stop_go.csv": ([], 2),
}


def test_tc_dcc_22_table_adds_up_to_194():
    """TC-DCC-22 (table check): the packet counts add up to the 194 measured packets."""
    assert sum(n for _, n in CAPTURE_CASES.values()) == 194


@SLOW
@pytest.mark.parametrize("capture", CAPTURE_CASES)
def test_tc_dcc_22_capture_replay(capture):
    """TC-DCC-22: replay of a DCC capture: commands in order, packet_ok and bits per packet."""
    commands, packets = CAPTURE_CASES[capture]
    events = replay(capture)
    assert no_errors(events) == [], f"TC-DCC-22 errors in {capture}: {no_errors(events)[:5]}"
    assert [e.cmd for e in events if e.cmd] == commands, f"TC-DCC-22 commands of {capture}"
    assert [e.diag for e in events if e.diag] == [(PACKET_OK, DCC, diag_word(c)) for c in commands], (
        f"TC-DCC-22 diag events of {capture}")
    assert sum(e.packet_ok for e in events) == packets, f"TC-DCC-22 packet_ok count of {capture}"
    assert sum(e.bit for e in events) == 28 * packets, f"TC-DCC-22 bit strobes of {capture}"


@SLOW
def test_tc_dcc_23_capture_without_dcc():
    """TC-DCC-23: m10_dcc_loco_mm_acc.csv (no DCC packet) gives no output at all."""
    events = replay("m10_dcc_loco_mm_acc.csv")
    assert events == [], f"TC-DCC-23 output: {events[:5]}"


# --------------------------------------------------------------------------
# TC-DCC-24: sync bits after an aborted packet (RCN-211 6, D-039 C3)
# --------------------------------------------------------------------------

#: TC-DCC-24 (c), (d): ``8E F1 7F``, A = 56, D = 0, R = 1: command (52, 1, 0)
#: with dcc_offset = 0 (turnout = A - 4, D-033).
P_8EF1 = (0x8E, 0xF1)
CMD_8EF1 = cmd(52, 1, 0)


def test_tc_dcc_24_stimulus():
    """TC-DCC-24 (stimulus check): bytes and checksum as written in the catalogue."""
    assert dcc.basic_accessory(56, 0, 1) == P_8EF1
    assert dcc.checksum(P_8EF1) == 0x7F
    assert dcc.checksum(P_81F879) == 0x79 and dcc.checksum(CHECK) == 0x78


@POLARITY
@pytest.mark.parametrize("case, cut_after, kind, bits", [
    ("a", 10, FRAMING_ERR, 19),
    ("b", 19, CHECKSUM_ERR, 28),
])
def test_tc_dcc_24ab_aborted_then_check_packet(polarity, case, cut_after, kind, bits):
    """TC-DCC-24 (a), (b): 81 F8 79 cut after a separator, check packet directly after.

    (a) Cut after bit 10: the receiver reads 8 sync bits of the check packet
    as a second byte and the 9th as end bit: FRAMING_ERR with 19 bit strobes.
    (b) Cut after bit 19: 8 sync bits as a third byte, the 9th as end bit:
    CHECKSUM_ERR with 28 bit strobes. Then the check packet is received:
    command (0, 1, 1).
    """
    wf = packet_wf(P_81F879)
    st = Stim()
    st.gap()
    st.add(wf.truncated(c2ns(_bit_end_cycle(wf, cut_after))), "test")
    start = st.packet(CHECK)  # directly, its first half closes the cut bit
    # The aborted packet ends with the edge that ends sync bit 9 of the check
    # packet (read as end bit); outputs in that edge's cycle belong to it
    # (attribution), so the check packet's piece starts there.
    st.marks.append(("check", start + half_starts(packet_wf(CHECK))[2 * 9]))
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    expect_error(sl["test"], kind, bits, f"TC-DCC-24{case}")
    expect_packet(sl["check"], 3, CHECK_CMD, f"TC-DCC-24{case} check packet")


@POLARITY
@pytest.mark.parametrize("case, sync_bits, received", [("c", 8, False), ("d", 9, True)])
def test_tc_dcc_24cd_sync_bits_after_checksum_ones(polarity, case, sync_bits, received):
    """TC-DCC-24 (c), (d): 8E F1 7F, then 81 F8 79 with 8 or 9 sync bits directly after.

    The "1" bits of the checksum 7F do not count as sync bits; the end bit
    may. (c) end bit + 8 = 9 < 10: no output at all for the second packet.
    (d) end bit + 9 = 10: command (0, 0, 1).
    """
    st = Stim()
    st.gap()
    st.packet(P_8EF1, "first")
    st.packet(P_81F879, "second", sync_bits=sync_bits)  # directly after the end bit
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    expect_packet(sl["first"], 3, CMD_8EF1, f"TC-DCC-24{case} 8E F1 7F")
    if received:
        expect_packet(sl["second"], 3, CMD_81F879, f"TC-DCC-24{case} second packet")
    else:
        expect_silent(sl["second"], f"TC-DCC-24{case} second packet")


@POLARITY
@pytest.mark.parametrize("case, sync_bits, received", [("e", 8, False), ("f", 9, True)])
def test_tc_dcc_24ef_sync_bits_after_wrong_checksum(polarity, case, sync_bits, received):
    """TC-DCC-24 (e), (f): 81 F8 78, then 81 F8 79 with 8 or 9 sync bits directly after.

    CHECKSUM_ERR with 28 bit strobes. The "0" halves inside the faulty packet
    set the run to 0, so only the end bit counts: (e) end bit + 8 = 9 < 10,
    no output at all for the second packet; (f) end bit + 9 = 10, command
    (0, 0, 1).
    """
    st = Stim()
    st.gap()
    st.packet(P_81F879, "test", check=0x78)
    st.packet(P_81F879, "second", sync_bits=sync_bits)  # directly after the end bit
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    expect_error(sl["test"], CHECKSUM_ERR, 28, f"TC-DCC-24{case} 81 F8 78")
    if received:
        expect_packet(sl["second"], 3, CMD_81F879, f"TC-DCC-24{case} second packet")
    else:
        expect_silent(sl["second"], f"TC-DCC-24{case} second packet")


@POLARITY
def test_tc_dcc_24g_sync_bits_after_error_on_zero_half(polarity):
    """TC-DCC-24 (g): TC-DCC-17 (a), then 81 F8 79 with 9 sync bits directly after.

    The packet of TC-DCC-17 (a) (bit 2 made of 116 + 200 c) ends with the
    "0" half that causes the FRAMING_ERR (1 bit strobe); the sync bits of the
    next packet follow directly after that half. The "0" half does not count,
    so 9 sync bits < 10: no output at all for the next packet.
    """
    wf = packet_wf(P_81F879, overrides=ovr(2, 116, 200))
    st = Stim()
    st.gap()
    st.add(wf.truncated(c2ns(_bit_end_cycle(wf, 2))), "test")
    st.packet(P_81F879, "next", sync_bits=9)
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    expect_error(sl["test"], FRAMING_ERR, 1, "TC-DCC-24g")
    expect_silent(sl["next"], "TC-DCC-24g next packet")


@POLARITY
def test_tc_dcc_24h_error_half_counts_as_sync(polarity):
    """TC-DCC-24 (h): the valid "1" half that causes a FRAMING_ERR counts as sync half.

    ``81 F8 79`` cut after the first half of bit 3 (a "0" half of 200 c),
    then exactly 20 "1" halves of 116 c, then the start bit and the rest of
    ``81 F8 79``. The first 116 c half makes bit 3 a mixed bit: FRAMING_ERR,
    with the bit strobes of bits 1 and 2 (conventions, D-037). With it the
    20 "1" halves are 10 sync bits: command (0, 0, 1).
    """
    wf = packet_wf(P_81F879)
    hs = half_starts(wf)
    first_half_3 = 2 * bit_index(3)
    assert hs[first_half_3 + 1] - hs[first_half_3] == 200, "first half of bit 3 is a 200 c 0 half"
    one_116 = c2ns(116)
    rest = packet_wf(P_81F879, sync_bits=10, overrides={i: (one_116, one_116) for i in range(10)})
    st = Stim()
    st.gap()
    st.add(wf.truncated(c2ns(hs[first_half_3 + 1])), "test")
    start = st.add(rest)
    # The aborted packet ends with the edge after the first 116 c half (the
    # half that causes the error); the next packet's piece starts there.
    st.marks.append(("next", start + 116))
    st.gap()
    sl = run(st, polarity)
    expect_silent(sl["lead"], "lead")
    expect_error(sl["test"], FRAMING_ERR, 2, "TC-DCC-24h")
    expect_packet(sl["next"], 3, CMD_81F879, "TC-DCC-24h next packet")
