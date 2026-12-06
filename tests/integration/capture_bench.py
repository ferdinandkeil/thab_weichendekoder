# SPDX-License-Identifier: Apache-2.0
"""Integration bench: MS2 capture -> ``InputSync`` -> ``DccReceiver`` (issue #75).

Used by the integration part of TC-DCC-05 and meant to be reused for
TC-CAP-01 (#68). The modules are black boxes: the bench drives only the
signature ports of ``InputSync`` (``raw``, ``glitch_cycles``) and
``DccReceiver`` (``tick_1us``, ``dcc_offset``), connects ``InputSync.track``
to ``DccReceiver.track`` and reads only ``cmd``, ``debug`` and ``diag``.
A further receiver with the same outputs (``MmReceiver`` for TC-CAP-01) can be
added to ``Harness`` and gets its own recorder.

Signal levels
-------------

A stimulus is a list of segments of the *line level* as in the captures: 1 =
B positive, 0 = B negative, ``"Z"`` = no voltage (``tests/captures/README.md``).
Generator waveforms are appended in the same terms. Only when the bench is
built, the line level is turned into the level at the ``raw`` pin, for one of
the two ways the optocoupler can be connected:

* ``as_described``: the optocoupler conducts while the line level is 1, so
  ``track`` shows the line level (DCC conventions, "Captures": level 1 as
  ``track`` = 1).
* ``inverted``: the optocoupler conducts while the line level is 0 (the
  signal inverted, DCC conventions: the decoder does not know the polarity,
  RCN-210 2).

In both cases ``Z`` means "optocoupler does not conduct", i.e. ``track`` = 0
(DCC conventions, "Captures"). ``InputSync`` inverts the pin: ``raw`` = 1
while the optocoupler does not conduct (``interfaces.INPUT_SYNC``; D-030 A4).

Time
----

One cycle is ``1 / F_CLK_HZ`` (0.5 µs, D-011). Capture edge times are
rounded to the nearest clock edge (DCC conventions, "Captures"); the grid is
the absolute capture time, clock edge k at k · 0.5 µs. Cycle 0 is the first
cycle after the initial reset; a segment that starts in cycle s is the value
of ``raw`` at the clock edge that ends cycle s.

``InputSync`` passes a change of ``raw`` to ``track`` exactly 2 + N cycles
later with N = ``glitch_cycles`` constant (D-030 A2). The attribution of
outputs to labelled pieces (DCC conventions, "Attribution") is therefore
made with the piece boundaries shifted by 2 + N cycles.

Expected values never come from the simulation; the tests take them from the
catalogue, the conventions and the captures.
"""

from __future__ import annotations

import bisect
import enum
from dataclasses import dataclass, field
from pathlib import Path

from amaranth.hdl import ClockDomain, Elaboratable, Module, Mux, ResetSignal, Signal
from amaranth.lib import data
from amaranth.sim import Simulator

from siggen import Waveform, dcc
from weichendekoder import timing as T
from weichendekoder.dcc_receiver import DccReceiver
from weichendekoder.input_sync import InputSync
from weichendekoder.interfaces import AccessoryCommand, DiagEvent, DiagKind, Protocol
from weichendekoder.mm_receiver import MmReceiver
from weichendekoder.tick_gen import TickGen

REPO = Path(__file__).resolve().parents[2]
CAPTURES = REPO / "tests" / "captures"

P = T.TICK_1US_CYCLES
NS_PER_CYCLE = 1_000_000_000 // T.F_CLK_HZ
CLOCK_PERIOD_S = 1 / T.F_CLK_HZ
assert NS_PER_CYCLE * T.F_CLK_HZ == 1_000_000_000

#: Cycles of reset at the start of every simulation.
INITIAL_RESET_CYCLES = 10

#: Ways the optocoupler can be connected (see module docstring).
OPTO = ("as_described", "inverted")

DCC = Protocol.DCC.value
PACKET_OK = DiagKind.PACKET_OK.value
ERROR_KINDS = (DiagKind.CHECKSUM_ERR.value, DiagKind.FRAMING_ERR.value,
               DiagKind.TIMING_ERR.value)


def sync_delay(glitch_cycles: int = T.GLITCH_CYCLES_DEFAULT) -> int:
    """Cycles from a change of ``raw`` to the change of ``track`` (D-030 A2)."""
    return 2 + glitch_cycles


def ns_to_edge(t_ns: int) -> int:
    """Number of the clock edge nearest to ``t_ns`` (k · 0.5 µs)."""
    return (t_ns + NS_PER_CYCLE // 2) // NS_PER_CYCLE


# --------------------------------------------------------------------------
# Captures
# --------------------------------------------------------------------------

def read_capture(name: str) -> tuple[list, int]:
    """Edge list of a capture: rows (time_ns, level) with level 0, 1 or "Z",
    and the end of the record (the time of the last row, which repeats the
    level, ``tests/captures/README.md``)."""
    rows = []
    for line in (CAPTURES / name).read_text().splitlines():
        if not line or line.startswith("#") or line.startswith("time_ns"):
            continue
        t, level = line.split(",")
        rows.append((int(t), level if level == "Z" else int(level)))
    return rows[:-1], rows[-1][0]


# --------------------------------------------------------------------------
# Stimulus
# --------------------------------------------------------------------------

@dataclass
class Stim:
    """Line level as segments of whole clock cycles, with labelled pieces."""

    segments: list = field(default_factory=list)  # [line level, cycles]
    marks: list = field(default_factory=list)  # (label, start cycle)

    @property
    def length(self) -> int:
        return sum(n for _, n in self.segments)

    @property
    def last_level(self):
        return self.segments[-1][0] if self.segments else None

    def _put(self, level, n: int) -> None:
        if n <= 0:
            return
        if self.segments and self.segments[-1][0] == level:
            self.segments[-1][1] += n
        else:
            self.segments.append([level, n])

    def _mark(self, label) -> int:
        start = self.length
        if label is not None:
            self.marks.append((label, start))
        return start

    def capture(self, name: str, begin_ns: int, end_ns: int, label=None) -> int:
        """Append the capture from ``begin_ns`` to ``end_ns`` (edges rounded to
        the nearest clock edge). Returns the start cycle of the piece."""
        rows, record_end = read_capture(name)
        assert rows[0][0] <= begin_ns < end_ns <= record_end, (begin_ns, end_ns)
        start = self._mark(label)
        bounds = [t for t, _ in rows[1:]] + [record_end]
        for (t0, level), t1 in zip(rows, bounds):
            lo, hi = max(t0, begin_ns), min(t1, end_ns)
            if hi > lo:
                self._put(level, ns_to_edge(hi) - ns_to_edge(lo))
        return start

    def add(self, wf: Waveform, label=None) -> int:
        """Append a generator waveform, inverted if needed so that it starts
        with the level opposite to the last level (DCC conventions)."""
        tuples = wf.as_tuples()
        if self.last_level is not None and tuples[0][0] == self.last_level:
            tuples = [(1 - lv, d) for lv, d in tuples]
        start = self._mark(label)
        for level, duration in tuples:
            assert duration % NS_PER_CYCLE == 0, f"{duration} ns is not a whole number of cycles"
            self.segments.append([level, duration // NS_PER_CYCLE])
        return start

    def packet(self, data_bytes, label=None, **kw) -> int:
        """Append a DCC packet from the signal generator (17 sync bits and
        nominal halves unless ``kw`` says otherwise)."""
        return self.add(dcc.packet_waveform(data_bytes, **kw), label)

    def level(self, cycles: int, label=None) -> int:
        """Append a constant level opposite to the last one."""
        level = 1 if self.last_level in (None, 0, "Z") else 0
        return self.add(Waveform([(level, cycles * NS_PER_CYCLE)]), label)

    def raw_runs(self, opto: str) -> list:
        """Segments as levels of the ``raw`` pin for the given optocoupler."""
        assert opto in OPTO, opto
        out = []
        for level, n in self.segments:
            if level == "Z":
                conducts = 0
            else:
                conducts = level if opto == "as_described" else 1 - level
            out.append((1 - conducts, n))
        return out


# --------------------------------------------------------------------------
# Harness and simulation
# --------------------------------------------------------------------------

_RECORD = data.StructLayout({
    "cycle": 32,
    "bit": 1,
    "packet_ok": 1,
    "error": 1,
    "cmd_valid": 1,
    "cmd": AccessoryCommand,
    "diag_valid": 1,
    "diag": DiagEvent,
})


class Harness(Elaboratable):
    """``InputSync`` -> ``DccReceiver`` in a ``sync`` domain with asynchronous
    reset (D-008), ``tick_1us`` as ``TickGen`` gives it (D-031) and a
    recorder for the receiver outputs (as in ``tests/unit/test_dcc_receiver.py``).
    """

    def __init__(self, *, glitch_cycles=T.GLITCH_CYCLES_DEFAULT, dcc_offset=0, tick_phase=0):
        assert 0 <= tick_phase < P
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.input_sync = InputSync()
        self.dcc = DccReceiver()
        self.raw = Signal(init=1)
        self.glitch_cycles = glitch_cycles
        self.dcc_offset = dcc_offset
        self.tick_phase = tick_phase
        # Recorder, not reset with the design.
        self.cycle = Signal(32, reset_less=True)
        self.count = Signal(32, reset_less=True)
        self.last = Signal(_RECORD, reset_less=True)

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.input_sync = sync = self.input_sync
        m.submodules.dcc = dut = self.dcc
        rst = ResetSignal("sync")

        phase = Signal(range(P), init=self.tick_phase)
        m.d.sync += phase.eq(Mux(phase == P - 1, 0, phase + 1))
        m.d.comb += [
            sync.raw.eq(self.raw),
            sync.glitch_cycles.eq(self.glitch_cycles),
            dut.track.eq(sync.track),
            dut.tick_1us.eq((phase == P - 1) & ~rst),
            dut.dcc_offset.eq(self.dcc_offset),
        ]

        active = (dut.cmd.valid | dut.diag.valid | dut.debug.bit
                  | dut.debug.packet_ok | dut.debug.error)
        rec = self.last
        m.d.sync += self.cycle.eq(self.cycle + 1)
        with m.If(active):
            m.d.sync += [
                self.count.eq(self.count + 1),
                rec.cycle.eq(self.cycle),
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
    """One clock cycle with at least one active receiver output."""

    cycle: int  # counted from the first cycle after the initial reset (0-based)
    bit: int
    packet_ok: int
    error: int
    cmd: tuple | None  # (proto, turnout, position, activate, all_off)
    diag: tuple | None  # (kind, proto, data)


def _cmd_tuple(p) -> tuple:
    return (_int(p.proto), _int(p.turnout), _int(p.position), _int(p.activate), _int(p.all_off))


def _diag_tuple(p) -> tuple:
    return (_int(p.kind), _int(p.proto), _int(p.data))


def _event_from_record(r, base) -> Event:
    return Event(
        cycle=_int(r.cycle) - base,
        bit=_int(r.bit),
        packet_ok=_int(r.packet_ok),
        error=_int(r.error),
        cmd=_cmd_tuple(r.cmd) if _int(r.cmd_valid) else None,
        diag=_diag_tuple(r.diag) if _int(r.diag_valid) else None,
    )


def _event_from_ports(ctx, d, cycle) -> Event | None:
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
        bit=values["bit"],
        packet_ok=values["packet_ok"],
        error=values["error"],
        cmd=_cmd_tuple(ctx.get(d.cmd.payload)) if values["cmd_valid"] else None,
        diag=_diag_tuple(ctx.get(d.diag.payload)) if values["diag_valid"] else None,
    )


def simulate(stim: Stim, opto: str, *, glitch_cycles=T.GLITCH_CYCLES_DEFAULT, dcc_offset=0,
             tick_phase=0, literal=False):
    """Run ``stim`` for the optocoupler ``opto`` and return the receiver events.

    During the initial reset ``raw`` has the level of the first segment.
    With ``literal=True`` the outputs are also read before every clock edge
    and returned as a second list (self-check of the recorder).
    """
    h = Harness(glitch_cycles=glitch_cycles, dcc_offset=dcc_offset, tick_phase=tick_phase)
    runs = stim.raw_runs(opto)
    sim = Simulator(h)
    sim.add_clock(CLOCK_PERIOD_S, domain="sync")
    result = {}
    records = []

    async def testbench(ctx):
        ctx.set(h.raw, runs[0][0])
        ctx.set(h.cd_sync.rst, 1)
        for _ in range(INITIAL_RESET_CYCLES):
            await ctx.tick()
        ctx.set(h.cd_sync.rst, 0)
        base = ctx.get(h.cycle)
        lit, cycle = [], 0
        for level, n in runs:
            ctx.set(h.raw, level)
            if literal:
                for _ in range(n):
                    ev = _event_from_ports(ctx, h.dcc, cycle)
                    if ev is not None:
                        lit.append(ev)
                    await ctx.tick()
                    cycle += 1
            else:
                # Hold the level for n clock edges with one wake-up; the
                # design and the recorder still run in every cycle.
                if n > 1:
                    await ctx.delay((n - 1) * CLOCK_PERIOD_S + CLOCK_PERIOD_S / 2)
                await ctx.tick()
                cycle += n
        result["count"] = ctx.get(h.count)
        result["base"] = base
        result["literal"] = lit
        await ctx.delay(CLOCK_PERIOD_S / 4)

    async def recorder(ctx):
        while True:
            await ctx.changed(h.count)
            records.append((ctx.get(h.count), ctx.get(h.last)))

    # Recorder first, so that it waits before the reset is asserted at time 0
    # (the asynchronous reset edge also updates the reset-less recorder).
    sim.add_testbench(recorder, background=True)
    sim.add_testbench(testbench)
    sim.run()
    count, base = result["count"], result["base"]
    records = records[:count]
    assert [n for n, _ in records] == list(range(1, count + 1)), "recorder missed an event"
    events = [_event_from_record(r, base) for _, r in records]
    if literal:
        return events, result["literal"]
    return events


# --------------------------------------------------------------------------
# Attribution and expected outputs (DCC conventions)
# --------------------------------------------------------------------------

@dataclass
class Slot:
    """Outputs that belong to one labelled piece of the stimulus."""

    bits: int = 0
    ok: int = 0
    err: int = 0
    cmds: list = field(default_factory=list)
    diags: list = field(default_factory=list)

    @property
    def silent(self) -> bool:
        return not (self.bits or self.ok or self.err or self.cmds or self.diags)


def slots(stim: Stim, events, delay: int) -> dict:
    """Group events by labelled piece (DCC conventions, "Attribution").

    The piece boundaries are shifted by ``delay`` (``sync_delay``), the
    cycles between a change of ``raw`` and the change of ``track``. An event
    in the cycle of a piece's first edge on ``track`` belongs to the piece
    before. Events before the first labelled piece go to ``"lead"``.
    """
    labels = [lb for lb, _ in stim.marks]
    starts = [s + delay for _, s in stim.marks]
    out = {lb: Slot() for lb in ["lead", *labels]}
    for ev in events:
        i = bisect.bisect_left(starts, ev.cycle) - 1
        s = out[labels[i]] if i >= 0 else out["lead"]
        s.bits += ev.bit
        s.ok += ev.packet_ok
        s.err += ev.error
        if ev.cmd is not None:
            s.cmds.append(ev.cmd)
        if ev.diag is not None:
            s.diags.append(ev.diag)
    return out


def diag_word(c) -> int:
    """``DiagEvent.data`` for ``PACKET_OK`` (ARCHITECTURE.md 5.1)."""
    _, turnout, position, activate, all_off = c
    return turnout + 2048 * position + 4096 * activate + 8192 * all_off


def expect_packet(s: Slot, nbytes: int, command=None, what=""):
    """Correct packet of ``nbytes`` bytes; ``command`` if it is a command
    (DCC conventions, "Expected outputs")."""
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


def expect_silent(s: Slot, what=""):
    """No output at all (DCC conventions: anything outside a started packet)."""
    assert s.silent, (f"{what}: expected no output, got bits={s.bits} ok={s.ok} err={s.err} "
                      f"cmds={s.cmds} diags={s.diags}")


# --------------------------------------------------------------------------
# Both receivers side by side (TC-CAP-01, issue #68)
# --------------------------------------------------------------------------

MM = Protocol.MM.value

#: Receivers of ``PairHarness``, in the order of ``simulate_pair``'s result.
RECEIVERS = ("dcc", "mm")


def whole_capture(name: str) -> Stim:
    """The whole record ``name`` as stimulus, from its first row to its last
    row, nothing appended (CAP conventions, "Start and end")."""
    rows, record_end = read_capture(name)
    st = Stim()
    st.capture(name, rows[0][0], record_end, "record")
    return st


class PairHarness(Elaboratable):
    """``InputSync`` -> ``DccReceiver`` and ``MmReceiver`` side by side (CAP
    conventions, "Chain and level").

    ``InputSync.track`` drives both receivers; ``tick_1us`` comes from a
    ``TickGen`` in the same ``sync`` domain (asynchronous reset, D-008).
    ``dcc_offset`` and ``mm_enable`` are constant. Each receiver has its own
    recorder of the same kind as in ``Harness``. Only signature ports are
    used.
    """

    def __init__(self, *, glitch_cycles=T.GLITCH_CYCLES_DEFAULT, dcc_offset=0, mm_enable=1):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.input_sync = InputSync()
        self.tick_gen = TickGen()
        self.receivers = {"dcc": DccReceiver(), "mm": MmReceiver()}
        self.raw = Signal(init=1)
        self.glitch_cycles = glitch_cycles
        self.dcc_offset = dcc_offset
        self.mm_enable = mm_enable
        # Recorders, not reset with the design.
        self.cycle = Signal(32, reset_less=True)
        self.count = {k: Signal(32, reset_less=True, name=f"count_{k}") for k in RECEIVERS}
        self.last = {k: Signal(_RECORD, reset_less=True, name=f"last_{k}") for k in RECEIVERS}

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.input_sync = sync = self.input_sync
        m.submodules.tick_gen = ticks = self.tick_gen
        dcc_rx, mm_rx = self.receivers["dcc"], self.receivers["mm"]
        m.submodules.dcc = dcc_rx
        m.submodules.mm = mm_rx

        m.d.comb += [
            sync.raw.eq(self.raw),
            sync.glitch_cycles.eq(self.glitch_cycles),
            dcc_rx.track.eq(sync.track),
            dcc_rx.tick_1us.eq(ticks.tick_1us),
            dcc_rx.dcc_offset.eq(self.dcc_offset),
            mm_rx.track.eq(sync.track),
            mm_rx.tick_1us.eq(ticks.tick_1us),
            mm_rx.mm_enable.eq(self.mm_enable),
        ]

        m.d.sync += self.cycle.eq(self.cycle + 1)
        for key in RECEIVERS:
            dut, rec, count = self.receivers[key], self.last[key], self.count[key]
            active = (dut.cmd.valid | dut.diag.valid | dut.debug.bit
                      | dut.debug.packet_ok | dut.debug.error)
            with m.If(active):
                m.d.sync += [
                    count.eq(count + 1),
                    rec.cycle.eq(self.cycle),
                    rec.bit.eq(dut.debug.bit),
                    rec.packet_ok.eq(dut.debug.packet_ok),
                    rec.error.eq(dut.debug.error),
                    rec.cmd_valid.eq(dut.cmd.valid),
                    rec.cmd.eq(dut.cmd.payload),
                    rec.diag_valid.eq(dut.diag.valid),
                    rec.diag.eq(dut.diag.payload),
                ]
        return m


def simulate_pair(stim: Stim, opto: str, *, glitch_cycles=T.GLITCH_CYCLES_DEFAULT, dcc_offset=0,
                  mm_enable=1, literal=False):
    """Run ``stim`` for the optocoupler ``opto`` through ``PairHarness`` and
    return ``{"dcc": events, "mm": events}``.

    Reset as in ``simulate`` (CAP conventions, "Start and end"). With
    ``literal=True`` the outputs are also read before every clock edge and
    returned as a second dict (self-check of the recorders).
    """
    h = PairHarness(glitch_cycles=glitch_cycles, dcc_offset=dcc_offset, mm_enable=mm_enable)
    runs = stim.raw_runs(opto)
    sim = Simulator(h)
    sim.add_clock(CLOCK_PERIOD_S, domain="sync")
    result = {}
    records = {k: [] for k in RECEIVERS}

    async def testbench(ctx):
        ctx.set(h.raw, runs[0][0])
        ctx.set(h.cd_sync.rst, 1)
        for _ in range(INITIAL_RESET_CYCLES):
            await ctx.tick()
        ctx.set(h.cd_sync.rst, 0)
        base = ctx.get(h.cycle)
        lit, cycle = {k: [] for k in RECEIVERS}, 0
        for level, n in runs:
            ctx.set(h.raw, level)
            if literal:
                for _ in range(n):
                    for k in RECEIVERS:
                        ev = _event_from_ports(ctx, h.receivers[k], cycle)
                        if ev is not None:
                            lit[k].append(ev)
                    await ctx.tick()
                    cycle += 1
            else:
                # As in ``simulate``: one wake-up per segment.
                if n > 1:
                    await ctx.delay((n - 1) * CLOCK_PERIOD_S + CLOCK_PERIOD_S / 2)
                await ctx.tick()
                cycle += n
        result["count"] = {k: ctx.get(h.count[k]) for k in RECEIVERS}
        result["base"] = base
        result["literal"] = lit
        await ctx.delay(CLOCK_PERIOD_S / 4)

    def make_recorder(key):
        async def recorder(ctx):
            while True:
                await ctx.changed(h.count[key])
                records[key].append((ctx.get(h.count[key]), ctx.get(h.last[key])))
        return recorder

    # Recorders first, as in ``simulate``.
    for k in RECEIVERS:
        sim.add_testbench(make_recorder(k), background=True)
    sim.add_testbench(testbench)
    sim.run()
    base = result["base"]
    events = {}
    for k in RECEIVERS:
        count = result["count"][k]
        recs = records[k][:count]
        assert [n for n, _ in recs] == list(range(1, count + 1)), f"{k} recorder missed an event"
        events[k] = [_event_from_record(r, base) for _, r in recs]
    if literal:
        return events, result["literal"]
    return events
