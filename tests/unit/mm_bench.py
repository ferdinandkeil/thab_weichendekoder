# SPDX-License-Identifier: Apache-2.0
"""Test helpers for ``MmReceiver`` (issue #60): signal builder, bench, checker.

Everything here follows the conventions of the catalogue area MM in
``docs/test_cases.md`` (D-045). ``MmReceiver`` is a black box: the bench
drives only its signature ports (``track``, ``tick_1us``, ``mm_enable``) and
reads only ``cmd``, ``debug`` and ``diag``.

Cycle numbering: cycle 1 is the first clock cycle of the simulation; cycle
*c* ends with clock edge *c*. An input "in cycle *c*" is the value the module
sees at edge *c*; an output "in cycle *c*" is the value a synchronous consumer
sees at edge *c*. ``track`` changes only between edges (MM conventions,
"Time").

Expected values never come from the simulation: they are computed here from
the catalogue rules (decoding, pair rule, windows) and the numbers in
``timing.py`` and ``interfaces.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from amaranth import Cat, ClockDomain, Module, Signal
from amaranth.sim import Simulator

from siggen import mm as siggen_mm
from weichendekoder import interfaces as I
from weichendekoder import timing as T
from weichendekoder.input_sync import InputSync
from weichendekoder.mm_receiver import MmReceiver

# --------------------------------------------------------------------------
# Numbers of the MM conventions (docs/test_cases.md, area MM)
# --------------------------------------------------------------------------

#: One clock cycle in ns (D-011: 0.5 µs).
CYCLE_NS = 1_000_000_000 // T.F_CLK_HZ

#: Windows from timing.py (TC-TIME-12), in cycles.
PERIOD_MIN = T.MM_PERIOD_MIN_CYCLES  # 188
PERIOD_MAX = T.MM_PERIOD_MAX_CYCLES  # 228
SHORT_MIN = T.MM_SHORT_PART_MIN_CYCLES  # 16
SHORT_MAX = T.MM_SHORT_PART_MAX_CYCLES  # 78
LONG18_MIN = T.MM_LONG_PART_MIN_CYCLES  # 110
LONG18_MAX = T.MM_LONG_PART_MAX_CYCLES  # 212
PAUSE = T.MM_PAUSE_MIN_CYCLES  # 600
#: The copy gap in cycles; it is measured with tick_1us (resolution 1 µs).
COPY_GAP = T.us_to_cycles(T.MM_COPY_GAP_MAX_US)  # 4000
#: A copy up to 1 µs beyond the copy gap may be accepted or rejected.
COPY_GAP_UNSURE = T.us_to_cycles(1)

#: Latest output: at most 4 cycles after the cycle in which an event is
#: certain ("Expected outputs": packet_ok in s18 + PAUSE ... s18 + PAUSE + 4).
LATENCY = 4

#: Measured MS2 signal values of docs/protocols.md 3.4 rounded to cycles
#: ("Signals"): period 103.5 µs, short away part 13 µs, long away part 90.5 µs,
#: t1 850 µs and t2 1598 µs from s18 to the s1 of the next packet.
NOM_PERIOD = 207
NOM_SHORT_AWAY = 26
NOM_LONG_AWAY = 181
T1 = 1700
T2 = 3196
#: Every signal starts after at least 2000 cycles at rest ("Signals").
LEAD = 2000
#: Distance from the s18 of the last packet of a command to the s1 of the
#: next, unrelated command (MS2: 3093.5 µs or more, D-045). Twice the copy gap,
#: so the commands never interact through the pair rule.
NEXT_COMMAND = 2 * COPY_GAP
#: Rest after the last packet of a signal, long enough for every window.
TAIL = 2 * PAUSE + 100

SHORT, LONG = siggen_mm.SHORT, siggen_mm.LONG
OPEN = siggen_mm.OPEN

#: Repository paths.
ROOT = Path(__file__).resolve().parents[2]
CAPTURES = ROOT / "tests" / "captures"


# --------------------------------------------------------------------------
# Coding and decoding (catalogue "Decoding", D-045 item 3)
# --------------------------------------------------------------------------


def positions(v: int, pos5: int = 0, pos6: int = 0, pos7: int = 0, pos8: int = 0,
              pos9: int = 1) -> tuple[int, ...]:
    """Nine positions: the trits of address value *v* (position 1 the least
    significant digit, open = 2), then the binary positions 5–9."""
    return (*siggen_mm.address_trits(v), pos5, pos6, pos7, pos8, pos9)


def coil_positions(v: int, coil: int, pos9: int = 1) -> tuple[int, ...]:
    """Positions for coil (pos6, pos7, pos8) = bits 0, 1, 2 of ``coil``."""
    return positions(v, 0, coil & 1, (coil >> 1) & 1, (coil >> 2) & 1, pos9)


def pulse_types(pos) -> list[int]:
    """The 18 pulse types of nine positions (generator coding, TC-GEN-22)."""
    return siggen_mm.positions_pulses(pos)


def address_value(pos) -> int:
    return sum(t * 3 ** i for i, t in enumerate(pos[:4]))


@dataclass(frozen=True)
class Command:
    turnout: int
    position: int
    activate: int

    @property
    def diag_data(self) -> int:
        """``diag.data`` of the command ("Expected outputs"; all_off = 0)."""
        return self.turnout + 2048 * self.position + 4096 * self.activate


def expected_command(pos) -> Command | None:
    """The command of a valid packet per the catalogue decoding rule, or
    None for a valid packet without effect (*v* = 80, position 5 = 1)."""
    v = address_value(pos)
    if v == 80 or pos[4] == 1:
        return None
    a = 80 if v == 0 else v
    p6, p7, p8, p9 = pos[5:9]
    turnout = 4 * (a - 1) + (p7 + 2 * p8 if p9 == 1 else 0)
    return Command(turnout=turnout, position=p6, activate=p9)


# --------------------------------------------------------------------------
# Signal builder (catalogue "Rest level and pulses", "Signals")
# --------------------------------------------------------------------------


@dataclass
class Packet:
    """Pulses placed on the track: ``starts[k-1]`` is *s*ₖ."""

    starts: list[int]
    aways: list[int]
    types: list[int] | None = None
    pos: tuple[int, ...] | None = None

    @property
    def s1(self) -> int:
        return self.starts[0]

    @property
    def s18(self) -> int:
        assert len(self.starts) == 18, "s18 of a packet without 18 pulses"
        return self.starts[17]

    def s(self, k: int) -> int:
        return self.starts[k - 1]


def nominal_pulse(kind: int) -> tuple[int, int]:
    """(away part, period) of a nominal pulse ("Signals")."""
    away = NOM_LONG_AWAY if kind == LONG else NOM_SHORT_AWAY
    return away, NOM_PERIOD


class MmTrack:
    """Builds a track signal in cycles, relative to the rest level.

    Level 0 is rest and 1 is away from rest; :meth:`runs` gives the levels
    as they are on ``track`` (``invert`` swaps them). Pulses are placed at
    absolute cycles; everything not inside an away part is at rest.
    """

    def __init__(self, lead: int = LEAD):
        self.cursor = 1 + lead  # first cycle where a new away part may start
        self._aways: list[tuple[int, int]] = []
        self.packets: list[Packet] = []

    def _away(self, start: int, length: int) -> None:
        assert length > 0
        assert start >= self.cursor, f"away part at {start} overlaps (free from {self.cursor})"
        self._aways.append((start, length))
        self.cursor = start + length + 1  # at least one cycle back at rest

    def pulses(self, specs, start: int | None = None, types=None, pos=None) -> Packet:
        """Place pulses; ``specs`` is a list of (away part, period), the
        period of the last pulse may be None. Returns the pulses as a
        :class:`Packet`."""
        t = self.cursor if start is None else start
        starts, aways = [], []
        for away, period in specs:
            self._away(t, away)
            starts.append(t)
            aways.append(away)
            if period is not None:
                assert period > away, "period must leave a back part"
                t += period
        p = Packet(starts, aways, types, pos)
        self.packets.append(p)
        return p

    def packet(self, pos=None, *, types=None, start=None, overrides=None, count=18) -> Packet:
        """A packet of nominal pulses for ``pos`` (or explicit pulse
        ``types``), with ``overrides[k] = (away, period)`` for pulse k. Only
        the first ``count`` pulses are placed (a cut packet)."""
        if types is None:
            types = pulse_types(pos)
        specs = [list(nominal_pulse(kind)) for kind in types]
        for k, (away, period) in (overrides or {}).items():
            specs[k - 1] = [away, period]
        specs = specs[:count]
        specs[-1][1] = None  # the last pulse runs into the rest that follows
        return self.pulses([tuple(s) for s in specs], start, list(types), pos)

    def command(self, pos, start=None, packets: int = 8, first_overrides=None,
                first_types=None) -> list[Packet]:
        """A command: ``packets`` copies of ``pos`` with t1 and t2 ("Signals").
        ``first_overrides`` and ``first_types`` change the pulses of the first
        packet; the next packet starts as if the first were unchanged."""
        out = []
        s1 = start
        for i in range(packets):
            if i == 0:
                p = self.packet(pos, start=s1, overrides=first_overrides, types=first_types)
                s18 = p.s1 + 17 * NOM_PERIOD if first_overrides else p.s18
            else:
                p = self.packet(pos, start=s1)
                s18 = p.s18
            out.append(p)
            s1 = s18 + (T1 if i % 2 == 0 else T2)
        return out

    def after(self, packet: Packet, gap: int) -> int:
        """Cycle ``gap`` cycles after the start of the last pulse of ``packet``."""
        return packet.starts[-1] + gap

    def level_runs(self, runs, start: int | None = None) -> None:
        """Place an arbitrary signal given as runs of (relative level, cycles);
        level 1 is away from rest. The runs start at ``start``."""
        t = self.cursor if start is None else start
        assert t >= self.cursor
        for level, n in runs:
            if level:
                self._away(t, n)
            t += n
        self.cursor = max(self.cursor, t)

    def hold(self, until: int) -> None:
        """Keep the signal at rest at least until cycle ``until``."""
        self.cursor = max(self.cursor, until)

    @property
    def end(self) -> int:
        """Last cycle of the signal including the tail."""
        last = max((s + n for s, n in self._aways), default=1)
        return max(last, self.cursor) + TAIL

    def runs(self, invert: bool = False, end: int | None = None) -> list[tuple[int, int]]:
        """Levels of ``track`` from cycle 1 to ``end`` as runs (level, cycles)."""
        end = self.end if end is None else end
        rest, away = (1, 0) if invert else (0, 1)
        out: list[list[int]] = []

        def put(level, n):
            if n <= 0:
                return
            if out and out[-1][0] == level:
                out[-1][1] += n
            else:
                out.append([level, n])

        t = 1
        for s, n in sorted(self._aways):
            assert s >= t
            put(rest, s - t)
            put(away, n)
            t = s + n
        put(rest, end + 1 - t)
        return [(lv, n) for lv, n in out]


def invert_runs(runs):
    return [(1 - lv, n) for lv, n in runs]


def concat_runs(*parts):
    out: list[list[int]] = []
    for part in parts:
        for lv, n in part:
            if out and out[-1][0] == lv:
                out[-1][1] += n
            else:
                out.append([lv, n])
    return [(lv, n) for lv, n in out]


def runs_length(runs) -> int:
    return sum(n for _, n in runs)


# --------------------------------------------------------------------------
# Captures (tests/captures/README.md)
# --------------------------------------------------------------------------


def read_edge_list(path: Path):
    """Return (rows, end_ns) of an edge list; rows are (time_ns, level) with
    level 0, 1 or "Z"; the last row of the file gives the end."""
    rows = []
    for line in path.read_text().splitlines():
        if not line or line.startswith("#") or line.startswith("time_ns"):
            continue
        t, lv = line.split(",")
        rows.append((int(t), lv if lv == "Z" else int(lv)))
    end = rows[-1][0]
    return rows[:-1], end


def capture_cycle_runs(rows, end_ns, begin_ns=0, stop_ns=None, phase_ns=CYCLE_NS // 2):
    """Sample an edge list at the clock edges ``begin_ns + phase_ns + k * 0.5 µs``
    and return runs of (level, cycles). ``Z`` is not mapped here: it raises
    ``ValueError`` (README: every replay must handle the three levels)."""
    stop_ns = end_ns if stop_ns is None else stop_ns
    out: list[list] = []
    t0 = begin_ns + phase_ns
    bounds = [(t, lv) for t, lv in rows]
    for i, (t, lv) in enumerate(bounds):
        t_next = bounds[i + 1][0] if i + 1 < len(bounds) else end_ns
        lo, hi = max(t, t0), min(t_next, stop_ns)
        if hi <= lo:
            continue
        # sample points t0 + k*CYCLE_NS in [lo, hi)
        k_lo = -(-(lo - t0) // CYCLE_NS)
        k_hi = -(-(hi - t0) // CYCLE_NS)
        n = k_hi - k_lo
        if n <= 0:
            continue
        if lv == "Z":
            raise ValueError(f"level Z at {t} ns: mapping of Z to the input not decided")
        if out and out[-1][0] == lv:
            out[-1][1] += n
        else:
            out.append([lv, n])
    return [(lv, n) for lv, n in out]


# --------------------------------------------------------------------------
# Bench and monitor
# --------------------------------------------------------------------------


@dataclass
class Obs:
    """Outputs recorded per cycle (cycle numbers as in the module docstring)."""

    bits: list[int] = field(default_factory=list)
    oks: list[int] = field(default_factory=list)
    errors: list[int] = field(default_factory=list)
    cmds: list[tuple] = field(default_factory=list)  # (cycle, proto, turnout, position, activate, all_off)
    diags: list[tuple] = field(default_factory=list)  # (cycle, kind, proto, data)
    inputs: list[tuple] = field(default_factory=list)  # (cycle, track, tick_1us, mm_enable), if recorded

    def any_output(self) -> list[int]:
        return sorted(set(self.bits + self.oks + self.errors
                          + [c[0] for c in self.cmds] + [d[0] for d in self.diags]))


class Bench:
    """``MmReceiver`` in a ``sync`` domain with asynchronous reset (D-008),
    optionally behind ``InputSync`` (integration level).

    ``tick_1us`` is high in the cycles *c* with *c* mod ``TICK_1US_CYCLES`` =
    ``tick_phase`` (``TickGen``: cycles P, 2P, … after reset, D-031). The
    stimulus is applied per cycle: ``track`` (or ``raw`` behind
    ``InputSync``) as runs, ``mm_enable`` and reset as lists of
    (cycle, value) changes.
    """

    def __init__(self, *, with_sync: bool = False, glitch_cycles: int = T.GLITCH_CYCLES_DEFAULT,
                 tick_phase: int = 0):
        m = Module()
        m.domains.sync = self.domain = ClockDomain("sync", async_reset=True)
        self.dut = dut = MmReceiver()
        m.submodules.dut = dut
        self.stim = Signal()
        if with_sync:
            sync = InputSync()
            m.submodules.input_sync = sync
            m.d.comb += [sync.raw.eq(self.stim), sync.glitch_cycles.eq(glitch_cycles)]
            m.d.comb += dut.track.eq(sync.track)
        else:
            m.d.comb += dut.track.eq(self.stim)
        p = T.TICK_1US_CYCLES
        self.enable = Signal(init=1)
        tcnt = Signal(range(p), init=1 % p, reset_less=True)
        m.d.sync += tcnt.eq(0 if p == 1 else (tcnt + 1) % p)
        m.d.comb += [dut.tick_1us.eq(tcnt == tick_phase % p), dut.mm_enable.eq(self.enable)]
        # Snapshot of the outputs at every edge, with the number of the cycle.
        cyc = Signal(32, init=1, reset_less=True)
        self.s_cyc = Signal(32, reset_less=True)
        self.s_debug = Signal(I.ReceiverDebug, reset_less=True)
        self.s_cmd_valid = Signal(reset_less=True)
        self.s_cmd = Signal(I.AccessoryCommand, reset_less=True)
        self.s_diag_valid = Signal(reset_less=True)
        self.s_diag = Signal(I.DiagEvent, reset_less=True)
        # Toggles at every edge after a cycle with any output, so that a
        # strobe held for several cycles changes the snapshot every cycle.
        self.s_flip = Signal(reset_less=True)
        active = dut.debug.as_value().any() | dut.cmd.valid | dut.diag.valid
        # Inputs as the module sees them at each edge (bench self-check).
        self.s_inputs = Signal(3, reset_less=True)
        m.d.sync += [
            self.s_inputs.eq(Cat(dut.track, dut.tick_1us, dut.mm_enable)),
            self.s_flip.eq(self.s_flip ^ active),
            cyc.eq(cyc + 1),
            self.s_cyc.eq(cyc),
            self.s_debug.eq(dut.debug),
            self.s_cmd_valid.eq(dut.cmd.valid),
            self.s_cmd.eq(dut.cmd.payload),
            self.s_diag_valid.eq(dut.diag.valid),
            self.s_diag.eq(dut.diag.payload),
        ]
        self.sim = Simulator(m)
        self.sim.add_clock(CYCLE_NS * 1e-9, phase=CYCLE_NS * 1e-9 / 2, domain="sync")

    def run(self, runs, *, enable=(), reset=(), end: int | None = None,
            record_inputs: bool = False) -> Obs:
        """Apply ``runs`` of the stimulus level from cycle 1 and record the
        outputs up to cycle ``end`` (default: end of the runs)."""
        total = runs_length(runs)
        end = total if end is None else end
        changes: dict[int, list] = {}
        c = 1
        for lv, n in runs:
            changes.setdefault(c, []).append((self.stim, lv))
            c += n
        for cyc, v in enable:
            changes.setdefault(cyc, []).append((self.enable, v))
        for cyc, v in reset:
            changes.setdefault(cyc, []).append((self.domain.rst, v))
        obs = Obs()
        watched = (self.s_flip, self.s_debug, self.s_cmd_valid, self.s_cmd, self.s_diag_valid, self.s_diag)

        async def monitor(ctx):
            async for _flip, dbg, cv, cp, dv, dp, cyc in ctx.changed(*watched).sample(self.s_cyc):
                if dbg.bit:
                    obs.bits.append(cyc)
                if dbg.packet_ok:
                    obs.oks.append(cyc)
                if dbg.error:
                    obs.errors.append(cyc)
                if cv:
                    obs.cmds.append((cyc, I.Protocol(cp.proto), int(cp.turnout), int(cp.position),
                                     int(cp.activate), int(cp.all_off)))
                if dv:
                    obs.diags.append((cyc, I.DiagKind(dp.kind), I.Protocol(dp.proto), int(dp.data)))

        period = CYCLE_NS * 1e-9

        async def driver(ctx):
            # The clock's edge k is at (k - 1/2) periods, so the time
            # (c - 1) periods lies between edges c - 1 and c: inputs set
            # there are seen at edge c. Waiting by time, not by ticks, keeps
            # working while the domain is held in reset.
            cur = 1
            for cyc in sorted(changes):
                if cyc > end:
                    break
                if cyc > cur:
                    await ctx.delay((cyc - cur) * period)
                    cur = cyc
                for sig, v in changes[cyc]:
                    ctx.set(sig, v)
            await ctx.delay((end + 1 - cur) * period)

        async def input_monitor(ctx):
            async for value, cyc in ctx.changed(self.s_inputs).sample(self.s_cyc):
                obs.inputs.append((cyc, value & 1, (value >> 1) & 1, (value >> 2) & 1))

        self.sim.add_process(monitor)
        if record_inputs:
            self.sim.add_process(input_monitor)
        self.sim.add_testbench(driver)
        self.sim.run()
        return obs


def simulate(runs, *, with_sync=False, glitch_cycles=T.GLITCH_CYCLES_DEFAULT, tick_phase=0,
             enable=(), reset=(), end=None, record_inputs=False) -> Obs:
    bench = Bench(with_sync=with_sync, glitch_cycles=glitch_cycles, tick_phase=tick_phase)
    return bench.run(runs, enable=enable, reset=reset, end=end, record_inputs=record_inputs)


# --------------------------------------------------------------------------
# Expected outputs (catalogue "Pairs" and "Expected outputs")
# --------------------------------------------------------------------------


def shift_packets(packets, offset: int) -> list[Packet]:
    """The same packets ``offset`` cycles later (for signals joined from parts)."""
    return [Packet([s + offset for s in p.starts], p.aways, p.types, p.pos) for p in packets]


@dataclass
class Expect:
    """Expected outputs of a signal, with the window of every event.

    * ``spans``: (first, last cycle, number of ``bit`` strobes, label); the
      spans do not overlap and no ``bit`` strobe lies outside them.
    * ``oks``: (first, last, label) windows of exactly one ``packet_ok``.
    * ``errors``: (kind, first, last, label): exactly one ``error`` strobe
      and, in the same cycle, one ``diag`` event of that kind, proto MM,
      data 0.
    * ``cmds``: (first, last, Command, label): exactly one ``cmd`` element
      and one ``diag`` event ``PACKET_OK`` in the window.
    * ``quiet``: (first, last, label): no output at all.
    Nothing else may appear.
    """

    spans: list = field(default_factory=list)
    oks: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    cmds: list = field(default_factory=list)
    quiet: list = field(default_factory=list)

    def valid(self, p: Packet, label: str) -> None:
        """A valid packet: 9 ``bit`` strobes and one ``packet_ok`` in
        s18 + PAUSE … s18 + PAUSE + 4."""
        lo = p.s18 + PAUSE
        self.spans.append((p.s1, lo + LATENCY, 9, label))
        self.oks.append((lo, lo + LATENCY, label))

    def command(self, p: Packet, cmd: Command, label: str) -> None:
        """A command in the window of the ``packet_ok`` of ``p``."""
        lo = p.s18 + PAUSE
        self.cmds.append((lo, lo + LATENCY, cmd, label))

    def checksum(self, p: Packet, label: str) -> None:
        """``CHECKSUM_ERR`` of a valid packet; it is certain together with
        the validity of the packet, so it shares the ``packet_ok`` window."""
        lo = p.s18 + PAUSE
        self.errors.append((I.DiagKind.CHECKSUM_ERR, lo, lo + LATENCY, label))

    def error(self, p: Packet, kind, certain: int, bits: int, label: str,
              timeout: bool = False) -> None:
        """An error in a started packet, at most 4 cycles after the cycle in
        which it is certain. For a fault found by a missing change
        (``timeout``) the catalogue counts the cycle after the last allowed
        one (s_k + PERIOD_MAX + 1); the cycle before it is accepted too,
        because the level of the last allowed cycle already shows the fault."""
        lo = certain - 1 if timeout else certain
        self.spans.append((p.s1, certain + LATENCY, bits, label))
        self.errors.append((kind, lo, certain + LATENCY, label))

    def silent(self, first: int, last: int, label: str) -> None:
        self.quiet.append((first, last, label))


def apply_pair_rule(exp: Expect, packets, label: str = "") -> int:
    """Expectations for a sequence of valid packets ("Pairs", D-045 item 4).

    Every packet gives ``packet_ok`` and 9 ``bit``. A packet within the copy
    gap of an unused preceding valid packet gives one command if equal to
    it (the pair is used up) and ``CHECKSUM_ERR`` if not (it becomes the
    unused one). Returns the number of pairs that gave a command element.
    Gaps within 1 µs beyond the copy gap are not allowed here.
    """
    prev = None
    commands = 0
    for i, p in enumerate(packets):
        name = f"{label}packet {i + 1}"
        exp.valid(p, name)
        if prev is not None:
            gap = p.s1 - prev.s18
            assert not COPY_GAP < gap <= COPY_GAP + COPY_GAP_UNSURE, "gap in the unsure zone"
        if prev is not None and p.s1 - prev.s18 <= COPY_GAP:
            if p.types == prev.types:
                cmd = expected_command(p.pos)
                if cmd is not None:
                    exp.command(p, cmd, name)
                    commands += 1
                prev = None
            else:
                exp.checksum(p, name)
                prev = p
        else:
            prev = p
    return commands


def _in(c, lo, hi):
    return lo <= c <= hi


def check(obs: Obs, exp: Expect) -> None:
    """Compare the recorded outputs with ``exp``; fail with all differences."""
    problems: list[str] = []
    mm = I.Protocol.MM

    # packet_ok
    for lo, hi, label in exp.oks:
        hits = [c for c in obs.oks if _in(c, lo, hi)]
        if len(hits) != 1:
            problems.append(f"{label}: {len(hits)} packet_ok in {lo}..{hi} (expected 1)")
    stray = [c for c in obs.oks if not any(_in(c, lo, hi) for lo, hi, _ in exp.oks)]
    if stray:
        problems.append(f"unexpected packet_ok in cycles {stray[:10]}")

    # error strobes with their diag events
    diag_used: set[int] = set()
    for kind, lo, hi, label in exp.errors:
        hits = [c for c in obs.errors if _in(c, lo, hi)]
        if len(hits) != 1:
            problems.append(f"{label}: {len(hits)} error strobes in {lo}..{hi} (expected 1, {kind.name})")
            continue
        c = hits[0]
        ds = [i for i, d in enumerate(obs.diags) if d[0] == c and d[1] != I.DiagKind.PACKET_OK]
        if len(ds) != 1 or obs.diags[ds[0]][1:] != (kind, mm, 0):
            problems.append(f"{label}: error at {c}: diag events {[obs.diags[i] for i in ds]}, "
                            f"expected one ({kind.name}, MM, 0)")
        diag_used.update(ds)
    stray = [c for c in obs.errors if not any(_in(c, lo, hi) for _, lo, hi, _ in exp.errors)]
    if stray:
        problems.append(f"unexpected error strobes in cycles {stray[:10]}")

    # commands with their diag events
    for lo, hi, cmd, label in exp.cmds:
        hits = [x for x in obs.cmds if _in(x[0], lo, hi)]
        want = (mm, cmd.turnout, cmd.position, cmd.activate, 0)
        if len(hits) != 1 or hits[0][1:] != want:
            problems.append(f"{label}: cmd elements {hits} in {lo}..{hi}, expected one {want}")
        ds = [i for i, d in enumerate(obs.diags)
              if _in(d[0], lo, hi) and d[1] == I.DiagKind.PACKET_OK]
        if len(ds) != 1 or obs.diags[ds[0]][2:] != (mm, cmd.diag_data):
            problems.append(f"{label}: PACKET_OK events {[obs.diags[i] for i in ds]} in {lo}..{hi}, "
                            f"expected one with data {cmd.diag_data}")
        diag_used.update(ds)
    stray = [x for x in obs.cmds if not any(_in(x[0], lo, hi) for lo, hi, _, _ in exp.cmds)]
    if stray:
        problems.append(f"unexpected cmd elements {stray[:10]}")
    stray = [d for i, d in enumerate(obs.diags) if i not in diag_used]
    if stray:
        problems.append(f"unexpected diag events {stray[:10]}")

    # bit strobes
    for lo, hi, n, label in exp.spans:
        got = sum(1 for c in obs.bits if _in(c, lo, hi))
        if got != n:
            problems.append(f"{label}: {got} bit strobes in {lo}..{hi} (expected {n})")
    stray = [c for c in obs.bits if not any(_in(c, lo, hi) for lo, hi, _, _ in exp.spans)]
    if stray:
        problems.append(f"bit strobes outside every packet in cycles {stray[:10]}")

    # quiet windows
    out = obs.any_output()
    for lo, hi, label in exp.quiet:
        hits = [c for c in out if _in(c, lo, hi)]
        if hits:
            problems.append(f"{label}: output in cycles {hits[:10]} (expected none in {lo}..{hi})")

    assert not problems, "\n".join(problems)


# --------------------------------------------------------------------------
# Reference model for TC-MM-14, written from the catalogue conventions
# --------------------------------------------------------------------------
#
# The model reads the levels of ``track`` per cycle and finds every packet
# start (a pulse after a run of at least PAUSE cycles), decodes the packet
# with the windows of the conventions and applies the pair rule. Where the
# conventions leave the outcome open, both outcomes are followed:
#
# * a copy within 1 µs beyond the copy gap ("Time");
# * a packet whose rest run began before the error of the previous, started
#   packet and that has fewer than PAUSE + LATENCY + 1 cycles after that
#   error ("after an error ... a packet starts only after a new rest
#   period": the catalogue does not say whether a run that began before the
#   error counts).
#
# Commands that appear on every path are required, those on some path are
# allowed.


@dataclass(frozen=True)
class ModelPacket:
    s1: int
    s18: int
    types: tuple
    unsure_start: bool


def _types_positions(types) -> tuple | None:
    """Positions of 18 pulse types, or None for an invalid combination."""
    out = []
    for i in range(9):
        pair = (types[2 * i], types[2 * i + 1])
        if pair == (SHORT, SHORT):
            out.append(0)
        elif pair == (LONG, LONG):
            out.append(1)
        elif pair == (LONG, SHORT) and i < 4:
            out.append(OPEN)
        else:
            return None
    return tuple(out)


def _decode(R, j, rest):
    """Decode a packet whose pulse 1 is run ``j``. Returns
    ("valid", next run index, s18, types) or ("fail", next run index,
    cycle in which the failure is certain, None). The next run index is
    the run in which the receiver looks for a new rest."""
    types = []
    s18 = None
    for k in range(1, 19):
        if j + 1 >= len(R):
            return "fail", len(R), R[-1][0] + R[-1][2], None  # signal ends
        s, lv, a = R[j]
        assert lv != rest
        if k < 18:
            if a < SHORT_MIN or SHORT_MAX < a < LONG18_MIN:
                return "fail", j + 1, s + a, None
            if a > LONG18_MAX:
                return "fail", j, s + LONG18_MAX + 1, None
            kind = SHORT if a <= SHORT_MAX else LONG
            types.append(kind)
            if kind == SHORT and k % 2 == 0 and _pair_invalid(types, k):
                return "fail", j + 1, s + a, None  # known when the track returns
            b = R[j + 1][2]
            p = a + b
            if kind == SHORT:
                lo, hi = PERIOD_MIN, PERIOD_MAX
            else:
                lo, hi = max(PERIOD_MIN, a + SHORT_MIN), min(PERIOD_MAX, a + SHORT_MAX)
            if p > hi:
                return "fail", j + 1, s + hi + 1, None
            if p < lo:
                return "fail", j + 2, s + p, None
            if k % 2 == 0 and _pair_invalid(types, k):
                return "fail", j + 2, s + p, None  # a long pulse is known at the next start
            j += 2
        else:
            s18 = s
            if SHORT_MIN <= a <= SHORT_MAX:
                kind = SHORT
            elif LONG18_MIN <= a <= LONG18_MAX:
                kind = LONG
            elif a > LONG18_MAX:
                return "fail", j, s + LONG18_MAX + 1, None
            else:
                return "fail", j + 1, s + a, None
            types.append(kind)
            if _pair_invalid(types, 18):
                return "fail", j + 1, s + a, None
            if j + 2 < len(R) and a + R[j + 1][2] < PAUSE:
                return "fail", j + 2, R[j + 2][0], None
            if j + 2 >= len(R) and R[j + 1][0] + R[j + 1][2] <= s + PAUSE + LATENCY:
                return "fail", len(R), s + PAUSE, None  # signal ends too early
            return "valid", j + 1, s18, tuple(types)
    raise AssertionError


def _pair_invalid(types, k) -> bool:
    pair = (types[k - 2], types[k - 1])
    if pair == (SHORT, LONG):
        return True
    return k // 2 > 4 and pair == (LONG, SHORT)


def model_packets(runs) -> list[ModelPacket]:
    """Every valid packet of ``runs`` (levels of ``track`` from cycle 1)."""
    R = []
    t = 1
    for lv, n in runs:
        R.append((t, lv, n))
        t += n
    out = []
    fail_at = None
    i = 0
    while i < len(R) - 1:
        st, lv, n = R[i]
        if n < PAUSE:
            i += 1
            continue
        s1 = R[i + 1][0]
        unsure = fail_at is not None and s1 - max(st, fail_at) < PAUSE + LATENCY + 1
        status, nxt, at, types = _decode(R, i + 1, lv)
        if status == "valid":
            out.append(ModelPacket(s1, at, types, unsure))
            fail_at = None
        elif i + 2 < len(R) and at > R[i + 2][0] + R[i + 2][2]:
            # failure after s2: the packet had started (pulse 1 valid), an error
            fail_at = at
        i = max(nxt, i + 1)
    return out


def model_commands(runs):
    """(required, allowed): sets of (s18 of the second packet, Command) of
    the pairs that give a command element on every path / on some path."""
    packets = model_packets(runs)
    # state: index of the unused preceding valid packet, or None
    states = {None: (frozenset(), frozenset())}

    def add(new, state, req, poss):
        if state in new:
            r0, p0 = new[state]
            new[state] = (r0 & req, p0 | poss)
        else:
            new[state] = (req, poss)

    for idx, p in enumerate(packets):
        new: dict = {}
        for state, (req, poss) in states.items():
            options = [True, False] if p.unsure_start else [True]
            for counted in options:
                if not counted:
                    add(new, state, req, poss)
                    continue
                outcomes = []
                if state is None:
                    outcomes.append(("alone", None))
                else:
                    gap = p.s1 - packets[state].s18
                    within = [gap <= COPY_GAP] if not (
                        COPY_GAP < gap <= COPY_GAP + COPY_GAP_UNSURE) else [True, False]
                    for w in within:
                        outcomes.append(("compare" if w else "alone", state))
                for what, st in outcomes:
                    if what == "alone":
                        add(new, idx, req, poss)
                    elif packets[st].types == p.types:
                        cmd = expected_command(_types_positions(p.types))
                        key = frozenset() if cmd is None else frozenset({(p.s18, cmd)})
                        add(new, None, req | key, poss | key)
                    else:
                        add(new, idx, req, poss)
        states = new
    required = frozenset.intersection(*(r for r, _ in states.values()))
    allowed = frozenset.union(*(p for _, p in states.values()))
    return required, allowed


def check_commands_against_model(obs: Obs, runs) -> tuple[int, int]:
    """TC-MM-14: every ``cmd`` element corresponds to a pair of the model
    (window s18 + PAUSE … + 4 of its second packet, same command) and every
    required pair gives one. Returns (required, observed) counts."""
    required, allowed = model_commands(runs)
    problems = []
    used = set()
    for c in obs.cmds:
        cyc, proto, turnout, position, activate, all_off = c
        match = [(s18, cmd) for s18, cmd in allowed
                 if s18 + PAUSE <= cyc <= s18 + PAUSE + LATENCY
                 and (proto, turnout, position, activate, all_off)
                 == (I.Protocol.MM, cmd.turnout, cmd.position, cmd.activate, 0)]
        if len(match) != 1 or match[0] in used:
            problems.append(f"cmd element {c} does not belong to a pair of the model")
        else:
            used.add(match[0])
    missing = sorted(required - used, key=lambda x: x[0])
    if missing:
        problems.append(f"{len(missing)} required commands missing, first {missing[:5]}")
    assert not problems, "\n".join(problems)
    return len(required), len(obs.cmds)


# --------------------------------------------------------------------------
# Solenoid commands in a capture (TC-MM-13), independent of the DUT
# --------------------------------------------------------------------------


@dataclass
class CaptureCommand:
    """The packets of one MS2 command in a capture (times in ns)."""

    pos: tuple
    first_ns: int  # s1 of the first packet
    last_ns: int  # s18 of the last packet
    packets: int
    cut: bool  # cut by the start or the end of the record


def capture_commands(rows, end_ns) -> list[CaptureCommand]:
    """Solenoid packets of an edge list, grouped into commands.

    The capture levels are B positive = 1; at rest B is negative and every
    pulse starts with its high part (``docs/protocols.md`` 3.4). A packet is
    18 pulses after at least ``MM_PAUSE_MIN_US`` at level 0, every period
    (rising edge to rising edge) inside the period window and every high part
    a short (shorter-part window) or long (long-part window) part. Packets
    with equal positions less than 10 ms apart belong to one command; a
    command is cut if its first packet is less than 10 ms after the record
    start or its last packet less than 10 ms before the end.
    """
    us = 1000
    rises, falls = [], []
    prev = None
    for t, lv in rows:
        if lv == "Z":
            raise ValueError("Z in a capture used for TC-MM-13")
        if prev == 0 and lv == 1:
            rises.append(t)
        if prev == 1 and lv == 0:
            falls.append(t)
        prev = lv
    import bisect

    def high(t_rise):
        i = bisect.bisect_right(falls, t_rise)
        return falls[i] - t_rise if i < len(falls) else None

    packets = []
    i = 0
    while i < len(rises):
        r = rises[i]
        j = bisect.bisect_left(falls, r) - 1
        low_before = r - falls[j] if j >= 0 else r
        if low_before < T.MM_PAUSE_MIN_US * us or i + 17 >= len(rises):
            i += 1
            continue
        pulses = rises[i:i + 18]
        ok = all(T.MM_PERIOD_MIN_US * us <= b - a <= T.MM_PERIOD_MAX_US * us
                 for a, b in zip(pulses, pulses[1:]))
        types = []
        for t in pulses:
            h = high(t)
            if h is not None and T.MM_SHORT_PART_MIN_US * us <= h <= T.MM_SHORT_PART_MAX_US * us:
                types.append(SHORT)
            elif h is not None and T.MM_LONG_PART_MIN_US * us <= h <= T.MM_LONG_PART_MAX_US * us:
                types.append(LONG)
            else:
                ok = False
        pos = _types_positions(types) if ok else None
        if pos is None:
            i += 1
            continue
        packets.append((pulses[0], pulses[17], pos))
        i += 18
    commands: list[CaptureCommand] = []
    for s1, s18, pos in packets:
        c = commands[-1] if commands else None
        if c is not None and c.pos == pos and s1 - c.last_ns < 10_000 * us:
            c.last_ns, c.packets = s18, c.packets + 1
        else:
            commands.append(CaptureCommand(pos, s1, s18, 1, False))
    for c in commands:
        c.cut = c.first_ns < 10_000 * us or end_ns - c.last_ns < 10_000 * us
    return commands
