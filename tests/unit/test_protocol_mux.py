# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``ProtocolMux`` (issue #35).

Test cases: TC-MUX-01 to TC-MUX-14 (docs/test_cases.md, section MUX).

Expected values come from the catalogue, which takes them from ARCHITECTURE.md
4.3 and 5.2, ``interfaces.PROTOCOL_MUX``, D-018, D-025, D-033 and D-034 (A1-A3
of section MUX and the system rule on reset, which replaces A4). They are never
taken from the implementation. Every test case below writes its expected
result by hand, as the catalogue states it. Where the catalogue states a rule
instead of a list of results (TC-MUX-06 (a) and TC-MUX-14), the helper
``rule`` spells the rules of section MUX out. ``test_rule_agrees_with_catalogue``
checks the helper against every hand-written case.

How the tests drive the module (conventions of section MUX):

- The ``sync`` domain has an asynchronous reset (D-008), asserted between two
  edges and released right after an edge. TC-MUX-12 also uses a synchronous
  reset. During a reset ``cmd`` is checked only in cycles without an element
  on the inputs; a reset cycle with one has the expected value ``ANY``,
  because no sender emits an element during reset (D-034, system rule).
- A script is a list of cycles. For each cycle the test sets ``dcc_cmd``,
  ``mm_cmd``, ``tick_1ms`` and ``repeat_window`` and then reads ``cmd`` just
  before the edge that ends the cycle.
- "n strobes" between two elements are n cycles with ``tick_1ms`` = 1, each
  after a cycle without strobe, so two strobes are never in consecutive cycles.

Only the ports of ``ProtocolMux`` are used, no internal signal.
"""

import random
from dataclasses import dataclass

import pytest
from amaranth import ClockDomain, Module
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing
from weichendekoder.interfaces import AccessoryCommand, Protocol
from weichendekoder.protocol_mux import ProtocolMux

#: One clock cycle in ns (0.5 µs, TC-TIME-01).
CYCLE_NS = 500

#: Window in ms per step of ``repeat_window`` and for the value 0 (section MUX,
#: A3; D-025). Taken from the catalogue, not from ``timing.py``;
#: ``test_window_constants`` checks that both agree.
STEP_MS = 10
DEFAULT_MS = 100

DCC = Protocol.DCC.value
MM = Protocol.MM.value

#: Commands of the conventions, as (``turnout``, ``position``, ``activate``,
#: ``all_off``).
X = (0, 0, 1, 0)
Z = (1, 1, 1, 0)
Y = (0, 0, 0, 0)

#: Expected value of a cycle in which ``cmd`` is not checked: a reset cycle with
#: an element on an input, which no sender emits (D-034, system rule).
ANY = "not checked"

#: ``AccessoryCommand`` fields in the order used in the catalogue.
FIELDS = ("proto", "turnout", "position", "activate", "all_off")
LAYOUT = data.Layout.cast(AccessoryCommand)


def pack(payload):
    """The bits of a payload (``proto``, ``turnout``, ``position``, ``activate``, ``all_off``)."""
    return sum(value << LAYOUT[name].offset for name, value in zip(FIELDS, payload))


def unpack(bits):
    """The payload tuple of the bits of an ``AccessoryCommand``."""
    return tuple((bits >> LAYOUT[name].offset) & ((1 << LAYOUT[name].width) - 1) for name in FIELDS)


def window_ms(w):
    """W_ms for the value W at ``repeat_window`` (A3)."""
    return DEFAULT_MS if w == 0 else STEP_MS * w


def other(proto):
    return MM if proto == DCC else DCC


# --- Scripts -------------------------------------------------------------------


@dataclass
class Cycle:
    """The inputs of one cycle. ``dcc`` and ``mm`` hold the payload of an
    element (``valid`` = 1) or None (``valid`` = 0, payload ``*_idle``)."""

    dcc: tuple = None
    mm: tuple = None
    tick: int = 0
    w: int = 10
    rst: int = 0
    dcc_idle: int = 0
    mm_idle: int = 0


class Script:
    """Cycles to apply and the expected ``cmd`` per cycle (None: ``cmd.valid`` = 0)."""

    def __init__(self, on="dcc", w=10):
        self.on = on
        self.w = w
        self.cycles = []
        self.expected = []

    def _append(self, cycle, expected=None):
        if cycle.tick and self.cycles and self.cycles[-1].tick:
            # Strobes are never in consecutive cycles (conventions).
            self._append(Cycle(w=self.w))
        self.cycles.append(cycle)
        self.expected.append(expected)

    def idle(self, n=1, tick=0):
        for _ in range(n):
            self._append(Cycle(w=self.w, tick=tick))

    def strobes(self, n):
        """n strobes: n times a cycle without and a cycle with ``tick_1ms``."""
        for _ in range(n):
            self.idle()
            self.idle(tick=1)

    def send(self, cmd, passed, *, on=None, mm=None, tick=0, w=None):
        """An element ``cmd`` on input ``on``; ``mm``: a second element on
        ``mm_cmd`` in the same cycle. ``passed``: the expected result for the
        element on ``on``.

        ``cmd`` has four fields (``proto`` from the input) or all five.
        """
        on = on or self.on
        payload = full(cmd, DCC if on == "dcc" else MM)
        cycle = Cycle(w=self.w if w is None else w, tick=tick)
        setattr(cycle, on, payload)
        if mm is not None:
            assert on == "dcc"
            cycle.mm = full(mm, MM)
        self._append(cycle, payload if passed else None)

    def reset(self, n, dcc=None, mm=None):
        """Reset held for n edges; ``dcc``, ``mm``: an element on that input in
        every cycle of the reset. ``cmd`` is expected to carry nothing in a
        reset cycle without an element and is not checked in one with an
        element (D-034, system rule)."""
        for _ in range(n):
            self._append(
                Cycle(
                    w=self.w,
                    rst=1,
                    dcc=None if dcc is None else full(dcc, DCC),
                    mm=None if mm is None else full(mm, MM),
                ),
                None if dcc is None and mm is None else ANY,
            )


def full(cmd, proto):
    return tuple(cmd) if len(cmd) == 5 else (proto, *cmd)


# --- Rules of the catalogue ------------------------------------------------------


def rule(cycles, reasons=None):
    """``cmd`` per cycle by the rules of section MUX (None: ``cmd.valid`` = 0).

    Received is the element on ``dcc_cmd``, otherwise the one on ``mm_cmd``.
    It is a repetition if its four fields equal those of the last received
    element and at most W_ms strobes lie strictly between the two (A2), with W
    from the cycle of the new element (A3). A repetition gives nothing, every
    other received element is passed on unchanged in its own cycle (A1).
    Every received element becomes the last one. During reset nothing is
    remembered, because the registers are held at their reset values (D-034).
    A reset cycle without an element on the inputs gives nothing; in one with
    an element ``cmd`` is not checked (``ANY``): no sender emits an element
    during reset, so ``ProtocolMux`` has no reset gating (D-034, system rule,
    which replaces A4).

    ``reasons``, if given, receives per cycle one of "reset", "none", "new"
    (fields differ or nothing remembered), "expired" (identical, window over)
    and "repetition".
    """
    if reasons is None:
        reasons = []
    last = None
    n = 0
    out = []
    for cycle in cycles:
        if cycle.rst:
            last, n = None, 0
            out.append(None if cycle.dcc is None and cycle.mm is None else ANY)
            reasons.append("reset")
            continue
        received = cycle.dcc if cycle.dcc is not None else cycle.mm
        if received is None:
            n += cycle.tick
            out.append(None)
            reasons.append("none")
            continue
        identical = last == received[1:]
        repetition = identical and n <= window_ms(cycle.w)
        out.append(None if repetition else received)
        reasons.append("repetition" if repetition else "expired" if identical else "new")
        last, n = received[1:], 0
    return out


# --- Test bench ------------------------------------------------------------------


class Bench:
    """``ProtocolMux`` in a ``sync`` domain with asynchronous reset (D-008), or
    with a synchronous one for the extra check of TC-MUX-12."""

    def __init__(self, async_reset=True):
        self.dut = ProtocolMux()
        top = Module()
        top.domains.sync = self.domain = ClockDomain("sync", async_reset=async_reset)
        top.submodules.dut = self.dut
        self.sim = Simulator(top)
        self.sim.add_clock(CYCLE_NS * 1e-9, domain="sync")
        dut = self.dut
        self.inputs = (
            dut.dcc_cmd.valid,
            dut.dcc_cmd.payload.as_value(),
            dut.mm_cmd.valid,
            dut.mm_cmd.payload.as_value(),
            dut.tick_1ms,
            dut.repeat_window,
        )
        self.out_valid = dut.cmd.valid
        self.out_bits = dut.cmd.payload.as_value()

    def apply(self, ctx, cycle, applied):
        """Set the inputs of ``cycle``; only those that change."""
        values = (
            0 if cycle.dcc is None else 1,
            cycle.dcc_idle if cycle.dcc is None else pack(cycle.dcc),
            0 if cycle.mm is None else 1,
            cycle.mm_idle if cycle.mm is None else pack(cycle.mm),
            cycle.tick,
            cycle.w,
        )
        for k, (signal, value) in enumerate(zip(self.inputs, values)):
            if applied is None or applied[k] != value:
                ctx.set(signal, value)
        return values

    async def run(self, ctx, cycles):
        """Apply ``cycles``; return ``cmd`` read in each of them (None: ``valid`` = 0).

        Cycles without reset run in a sampling loop (fast). Reset cycles are
        stepped one by one, because the asynchronous reset must not change
        inside that loop: it is asserted before the inputs of the first reset
        cycle are read and released right after the edge of the last one.
        """
        out = []
        applied = None
        i = 0
        while i < len(cycles):
            if cycles[i].rst:
                applied = self.apply(ctx, cycles[i], applied)
                ctx.set(self.domain.rst, 1)
                valid = ctx.get(self.out_valid)
                out.append(unpack(ctx.get(self.out_bits)) if valid else None)
                await ctx.tick()
                i += 1
                if i == len(cycles) or not cycles[i].rst:
                    ctx.set(self.domain.rst, 0)
                continue
            end = i
            while end < len(cycles) and not cycles[end].rst:
                end += 1
            applied = self.apply(ctx, cycles[i], applied)
            k = i
            async for _clk, _rst, valid, bits in ctx.tick().sample(self.out_valid, self.out_bits):
                out.append(unpack(bits) if valid else None)
                k += 1
                if k == end:
                    break
                applied = self.apply(ctx, cycles[k], applied)
            i = end
        return out


def simulate(cycles, async_reset=True):
    """Run ``cycles`` from a fresh start; return ``cmd`` per cycle."""
    for a, b in zip(cycles, cycles[1:]):
        assert not (a.tick and b.tick), "strobes in consecutive cycles"
    bench = Bench(async_reset)
    result = []

    async def testbench(ctx):
        result.append(await bench.run(ctx, cycles))

    bench.sim.add_testbench(testbench)
    bench.sim.run()
    return result[0]


def check(got, expected, what, strict=False):
    """Compare ``cmd`` per cycle; report the first differences with their cycles.

    ``ANY`` in ``expected`` matches every value, unless ``strict`` (used to
    compare two lists of expected values).
    """
    assert len(got) == len(expected)
    wrong = [
        (c, e, g)
        for c, (e, g) in enumerate(zip(expected, got))
        if e != g and (strict or e is not ANY)
    ]
    assert not wrong, f"{what}: {len(wrong)} cycles differ, first (cycle, expected, got): {wrong[:5]}"


# --- Scripts of the test cases ---------------------------------------------------

#: Times of TC-MUX-01 and TC-MUX-11 in ms (docs/protocols.md 5, measured).
DCC_BURSTS_MS = (0, 778, 1739)
DCC_OFF_MS = 2236
MM_BURSTS_MS = (0, 751, 1699)
MM_OFF_MS = 2360
#: Distance of the copies of one command (conventions: about 7 ms).
COPY_MS = 7
#: MM (TC-MUX-11): the 8 packets of an MS2 command give 4 commands (D-045
#: item 4), for activate and off alike, one per double packet: 2 · 17 pulse
#: periods + t1 + t2 = 2 · 17 · 103.68 + 850 + 1598 µs ≈ 5.97 ms apart
#: (docs/protocols.md 3.4, measured).
MM_COPY_MS = 6


def timeline(events, on, w):
    """One strobe per millisecond (conventions). ``events``: (t in ms, cmd,
    passed). An element at t lies after the strobe of ms floor(t) and before
    that of ms floor(t) + 1; at most one element per ms."""
    by_ms = {}
    for t, cmd, passed in events:
        assert int(t) not in by_ms
        by_ms[int(t)] = (cmd, passed)
    s = Script(on=on, w=w)
    for ms in range(max(by_ms) + 1):
        if ms > 0:
            s.idle(tick=1)
        if ms in by_ms:
            cmd, passed = by_ms[ms]
            s.send(cmd, passed)
        else:
            s.idle()
    return s


def long_press(bursts_ms, off_ms, on, w, copy_ms=COPY_MS, off_copies=2):
    """Activate bursts of 4 copies of X, then ``off_copies`` copies of Y,
    ``copy_ms`` apart; only the first copy of each burst is passed on
    (TC-MUX-01, TC-MUX-11)."""
    events = []
    for start in bursts_ms:
        events += [(start + k * copy_ms, X, k == 0) for k in range(4)]
    events += [(off_ms + k * copy_ms, Y, k == 0) for k in range(off_copies)]
    return timeline(events, on, w)


def script_mux_01(on):
    return long_press(DCC_BURSTS_MS, DCC_OFF_MS, on, w=10)


def script_mux_02(on, seed=35_02):
    rng = random.Random(seed)
    first = [(DCC, 0, 0, 1, 0), (MM, 2047, 1, 1, 0), (DCC, 1365, 0, 0, 1), (MM, 682, 1, 0, 0)]
    payloads = list(first)
    while len(payloads) < len(first) + 200:
        payload = unpack(rng.getrandbits(15))
        if payload[1:] != payloads[-1][1:]:
            payloads.append(payload)
    s = Script(on=on)
    for k, payload in enumerate(payloads):
        if k:
            for _ in range(rng.randrange(4)):
                s._append(Cycle(w=s.w, dcc_idle=rng.getrandbits(15), mm_idle=rng.getrandbits(15)))
        s.send(payload, True)
    return s


def variants(base):
    """The 14 commands that differ from ``base`` in exactly one bit."""
    turnout, position, activate, all_off = base
    out = [(turnout ^ (1 << bit), position, activate, all_off) for bit in range(11)]
    out += [(turnout, 1 - position, activate, all_off)]
    out += [(turnout, position, 1 - activate, all_off)]
    out += [(turnout, position, activate, 1 - all_off)]
    return out


def script_mux_03(on):
    s = Script(on=on)
    proto = DCC if on == "dcc" else MM
    first = True
    for base in ((1365, 0, 1, 0), (682, 1, 0, 1)):
        if not first:
            s.strobes(5)
        first = False
        s.send(base, True)
        for variant in variants(base):
            s.strobes(5)
            s.send(variant, True)
            s.strobes(5)
            s.send(base, True)
        s.strobes(5)
        s.send(base, False)
        s.strobes(5)
        s.send((other(proto), *base), False)
    return s


def script_mux_04(on):
    s = Script(on=on)
    for w in range(64):
        s.w = w
        s.send(Z, True)
        s.strobes(1)
        s.send(X, True)
        s.strobes(window_ms(w))
        s.send(X, False)
        s.strobes(window_ms(w) + 1)
        s.send(X, True)
        s.strobes(1)
    return s


def script_mux_05(on):
    s = Script(on=on, w=1)
    for between, passed in ((10, False), (11, True)):
        for tick_first, tick_second in ((1, 0), (0, 1), (1, 1)):
            s.send(Z, True)
            s.strobes(1)
            s.send(X, True, tick=tick_first)
            s.strobes(between)
            s.send(X, passed, tick=tick_second)
            s.strobes(1)
    return s


#: TC-MUX-06 (a): a strobe every 3 cycles, d = 1 ... 40 and the 3 phases.
PERIOD_A = 3
GAPS_A = range(1, 41)


def script_mux_06a(on):
    """Absolute placement: strobes at every cycle k with k mod 3 = 0; for each
    (d, phase) a part Z, X, X with the first X in a cycle c0 such that the
    strobes lie at c0 + phase + 3j. Returns the cycles and the parts as
    (d, phase, cycle of the second X); the expected results are those of
    ``rule``."""
    proto = DCC if on == "dcc" else MM
    placements = {}
    parts = []
    pos = 0
    for d in GAPS_A:
        for phase in range(PERIOD_A):
            c0 = pos + 2
            while (c0 + phase) % PERIOD_A:
                c0 += 1
            placements[c0 - 2] = Z
            placements[c0] = X
            placements[c0 + d] = X
            parts.append((d, phase, c0 + d))
            pos = c0 + d + 1
    cycles = [Cycle(w=1, tick=int(k % PERIOD_A == 0)) for k in range(pos + 1)]
    for k, cmd in placements.items():
        setattr(cycles[k], on, (proto, *cmd))
    return cycles, parts


def script_mux_06b():
    """Strobes every 2000 cycles (D-031), one in the cycle after the first X;
    d = 20 001 and d = 22 001, on ``dcc_cmd``."""
    period = timing.TICK_1US_CYCLES * timing.TICK_1MS_TICKS_1US
    assert period == 2000
    s = Script(on="dcc", w=1)
    for d, passed in ((20_001, False), (22_001, True)):
        s.send(Z, True)
        s.send(X, True)
        start = len(s.cycles)  # the cycle after the first X
        for k in range(1, d):
            s.idle(tick=int((k - 1) % period == 0))
        s.send(X, passed, tick=int((d - 1) % period == 0))
        assert sum(c.tick for c in s.cycles[start:-1]) == (10 if d == 20_001 else 11)
        s.idle()
    return s


def script_mux_07(on):
    s = Script(on=on, w=1)
    for between in (9, 10):  # (a), (b)
        s.send(Z, True)
        s.strobes(1)
        s.send(X, True)
        for _ in range(50):
            s.strobes(between)
            s.send(X, False)
        s.strobes(11)
        s.send(X, True)
        s.strobes(1)
    for cmd in (Z, X, Z, X, Z):  # (c)
        s.send(cmd, True)
        s.strobes(5)
    for cmd, passed in ((X, True), (Z, True), (Z, False), (X, True)):  # (d)
        s.send(cmd, passed)
        s.strobes(5)
    return s


def script_mux_08():
    a, b = X, Z
    s = Script(w=1)

    def part_start():
        s.send(Y, True, on="dcc")
        s.strobes(5)

    part_start()  # (a)
    s.send(a, True, on="dcc", mm=b)
    s.strobes(5)
    s.send(b, True, on="mm")
    s.strobes(5)
    s.send(a, True, on="dcc")
    s.strobes(5)
    part_start()  # (b)
    s.send(a, True, on="dcc", mm=b)
    s.strobes(5)
    s.send(a, False, on="dcc")
    s.strobes(5)
    s.send(a, False, on="mm")
    s.strobes(5)
    part_start()  # (c)
    s.send(a, True, on="dcc", mm=(MM, *a))
    s.strobes(5)
    part_start()  # (d)
    s.send(a, True, on="dcc")
    s.strobes(8)
    s.send(a, False, on="dcc", mm=b)
    s.strobes(8)
    s.send(a, False, on="mm")
    s.strobes(5)
    s.send(b, True, on="mm")
    s.strobes(5)
    part_start()  # (e)
    s.send(a, True, on="dcc")
    s.strobes(11)
    s.send(a, True, on="dcc", mm=b)
    s.strobes(1)
    return s


def script_mux_09(on):
    s = Script(on=on)

    def part(w_start, changes, n, passed, w_first=None, w_second=None):
        """Z, X, then X n strobes later. ``changes``: {strobe number: new W},
        the new W applies from the cycle before that strobe on."""
        s.w = w_start
        s.send(Z, True)
        s.strobes(1)
        s.send(X, True, w=w_first)
        for k in range(1, n + 1):
            if k in changes:
                s.w = changes[k]
            s.strobes(1)
        s.send(X, passed, w=w_second)
        s.strobes(1)

    part(10, {50: 4}, 50, True)  # (a)
    part(1, {20: 10}, 20, False)  # (b)
    part(1, {630: 63}, 630, False)  # (c)
    part(1, {630: 63}, 631, True)  # (d)
    part(1, {}, 50, False, w_second=10)  # (e)
    part(10, {}, 50, True, w_second=1)  # (f)
    part(1, {}, 50, True, w_first=10)  # (g)
    return s


#: TC-MUX-10: gaps beyond the largest window.
LONG_GAPS = (631, 955, 1024, 1339, 2363, 4411)


def script_mux_10(on):
    s = Script(on=on, w=63)
    s.send(Z, True)
    s.strobes(1)
    s.send(X, True)
    for n in LONG_GAPS:
        s.strobes(n)
        s.send(X, True)
    return s


def scripts_mux_11():
    return {
        "a": long_press(DCC_BURSTS_MS, DCC_OFF_MS, "dcc", w=1),
        "b": long_press(DCC_BURSTS_MS, DCC_OFF_MS, "dcc", w=63),
        "c": long_press(MM_BURSTS_MS, MM_OFF_MS, "mm", w=10, copy_ms=MM_COPY_MS, off_copies=4),
        "d": long_press(MM_BURSTS_MS, MM_OFF_MS, "mm", w=63, copy_ms=MM_COPY_MS, off_copies=4),
    }


def scripts_mux_12():
    parts = {}
    for name, kwargs in (("a-dcc", {"dcc": X}), ("a-mm", {"mm": X}), ("a-both", {"dcc": X, "mm": Z})):
        s = Script(on="mm" if "dcc" not in kwargs else "dcc")
        s.reset(5, **kwargs)
        mm = kwargs.get("mm") if "dcc" in kwargs else None
        s.send(X, True, mm=mm)
        s.send(X, False, mm=mm)
        parts[name] = s
    s = Script()
    s.send(X, True)
    s.strobes(3)
    s.reset(1)
    s.send(X, True)
    parts["b"] = s
    s = Script()
    s.reset(3)
    s.send(Y, True)
    s.send(Y, False)
    s.strobes(101)
    s.send(Y, True)
    parts["c"] = s
    return parts


def script_mux_13(on):
    s = Script(on=on)
    s.send(Z, True)  # (a)
    s.send(X, True)
    for _ in range(3):
        s.send(X, False)
    for k in range(20):  # (b)
        s.send(Z if k % 2 == 0 else X, True)
    for on_, cmd, passed in (  # (c)
        ("dcc", Z, True),
        ("mm", Z, False),
        ("mm", X, True),
        ("dcc", X, False),
        ("dcc", Z, True),
    ):
        s.send(cmd, passed, on=on_)
    return s


def script_mux_14(seed=35_14, length=60_000):
    rng = random.Random(seed)
    commands = (X, X, Z, Y)
    cycles = []
    w = 10
    reset_left = 0
    p_element = 0.1
    for _ in range(length):
        if not reset_left and rng.random() < 0.002:
            reset_left = rng.randint(1, 3)
        if rng.random() < 0.002:
            w = rng.choice((0, 1, 1, 1, 2, 3, 63, rng.randrange(64)))
        if rng.random() < 0.003:
            p_element = rng.choice((0.1, 0.03, 0.01, 0.003))
        cycle = Cycle(w=w, rst=int(reset_left > 0))
        reset_left = max(0, reset_left - 1)
        if rng.random() < p_element:
            cycle.dcc = (rng.randrange(2), *rng.choice(commands))
        if rng.random() < p_element:
            cycle.mm = (rng.randrange(2), *rng.choice(commands))
        previous_tick = cycles[-1].tick if cycles else 0
        cycle.tick = 0 if previous_tick else int(rng.random() < 0.3)
        cycles.append(cycle)
    return cycles


BOTH = pytest.mark.parametrize("on", ["dcc", "mm"])


def hand_scripts():
    """Every script whose expected results are written by hand."""
    out = {}
    for on in ("dcc", "mm"):
        out[f"01-{on}"] = script_mux_01(on)
        out[f"02-{on}"] = script_mux_02(on)
        out[f"03-{on}"] = script_mux_03(on)
        out[f"04-{on}"] = script_mux_04(on)
        out[f"05-{on}"] = script_mux_05(on)
        out[f"07-{on}"] = script_mux_07(on)
        out[f"09-{on}"] = script_mux_09(on)
        out[f"10-{on}"] = script_mux_10(on)
        out[f"13-{on}"] = script_mux_13(on)
    out["06b"] = script_mux_06b()
    out["08"] = script_mux_08()
    for name, s in scripts_mux_11().items():
        out[f"11{name}"] = s
    for name, s in scripts_mux_12().items():
        out[f"12{name}"] = s
    return out


# --- Checks of the helpers -------------------------------------------------------


def test_window_constants():
    """The catalogue values of A3 agree with ``timing.py`` and the default of ``Config``."""
    assert timing.CONFIG_TIME_STEP_MS == STEP_MS
    assert timing.REPEAT_WINDOW_MS_DEFAULT == DEFAULT_MS
    assert timing.REPEAT_WINDOW_MS_MAX == 63 * STEP_MS
    assert [window_ms(w) for w in (0, 1, 10, 63)] == [100, 10, 100, 630]


def test_pack_round_trip():
    """``pack`` and ``unpack`` follow the layout of ``AccessoryCommand`` (15 bits)."""
    assert LAYOUT.size == 15
    rng = random.Random(1)
    for _ in range(1000):
        bits = rng.getrandbits(15)
        assert pack(unpack(bits)) == bits
    assert unpack(pack((MM, 2047, 1, 0, 1))) == (MM, 2047, 1, 0, 1)


def test_rule_agrees_with_catalogue():
    """The rule helper gives every hand-written expected result of the catalogue,
    including the reset cycles that are not checked."""
    for name, s in hand_scripts().items():
        check(rule(s.cycles), s.expected, f"rule vs. TC-MUX-{name}", strict=True)


def test_rule_bounds_tc_mux_06a():
    """TC-MUX-06 (a) as stated in the catalogue: discarded for every d <= 31,
    passed on for every d >= 34, mixed for d = 32 and 33; Z and the first X are
    always passed on."""
    for on in ("dcc", "mm"):
        cycles, parts = script_mux_06a(on)
        expected = rule(cycles)
        passed = {}
        for d, _phase, second in parts:
            passed.setdefault(d, set()).add(expected[second] is not None)
        for d in GAPS_A:
            if d <= 31:
                assert passed[d] == {False}, d
            elif d >= 34:
                assert passed[d] == {True}, d
            else:
                assert passed[d] == {False, True}, d
        received = [k for k, c in enumerate(cycles) if c.dcc or c.mm]
        second_copies = {second for _d, _p, second in parts}
        assert all(expected[k] is not None for k in received if k not in second_copies)


def test_rule_named_cases():
    """Examples worked out by hand from D-034 (A2 and the system rule on reset)."""
    x = (DCC, *X)
    # A2: a strobe in the cycle of either element does not count (TC-MUX-05).
    between = [Cycle(w=1, tick=k % 2) for k in range(21)]
    cycles = [Cycle(w=1, dcc=x, tick=1), *between, Cycle(w=1, dcc=x, tick=1)]
    assert sum(c.tick for c in between) == 10
    assert rule(cycles)[0] == x and rule(cycles)[-1] is None
    # One more strobe between: passed on.
    cycles = [Cycle(w=1, dcc=x, tick=1), *between, Cycle(w=1, tick=1), Cycle(w=1), Cycle(w=1, dcc=x)]
    assert rule(cycles)[-1] == x
    # D-034: an element during reset is not remembered, and ``cmd`` is not
    # checked in its cycle (system rule, TC-MUX-12 (a)).
    cycles = [Cycle(rst=1, dcc=x), Cycle(dcc=x), Cycle(dcc=x)]
    assert rule(cycles) == [ANY, x, None]
    # A reset cycle without an element gives nothing (TC-MUX-12 (b), (c)).
    assert rule([Cycle(rst=1), Cycle(dcc=x)]) == [None, x]
    # DCC before MM; the MM element is not received (TC-MUX-08 (a)).
    cycles = [Cycle(dcc=x, mm=(MM, *Z)), Cycle(mm=(MM, *Z))]
    assert rule(cycles) == [x, (MM, *Z)]


# --- The test cases -------------------------------------------------------------


@BOTH
def test_tc_mux_01_long_press(on):
    """TC-MUX-01: bursts at 0, 778 and 1739 ms, deactivate at 2236 ms, W = 10:
    exactly the first copy of each burst is passed on."""
    s = script_mux_01(on)
    assert sum(e is not None for e in s.expected) == 4
    check(simulate(s.cycles), s.expected, f"TC-MUX-01 on {on}")


@BOTH
def test_tc_mux_02_pass_unchanged(on):
    """TC-MUX-02: every element passes with all 15 bits, nothing else appears."""
    s = script_mux_02(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-02 on {on}")


@BOTH
def test_tc_mux_03_compared_fields(on):
    """TC-MUX-03: each of the 14 bits makes a new command; ``proto`` does not."""
    s = script_mux_03(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-03 on {on}")


@BOTH
def test_tc_mux_04_window_every_value(on):
    """TC-MUX-04: discarded after W_ms strobes, passed on after W_ms + 1, W = 0 ... 63."""
    s = script_mux_04(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-04 on {on}")


@BOTH
def test_tc_mux_05_strobe_in_element_cycle(on):
    """TC-MUX-05: a strobe in the cycle of either copy does not count."""
    s = script_mux_05(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-05 on {on}")


@BOTH
def test_tc_mux_06a_periodic_strobe(on):
    """TC-MUX-06 (a): strobe every 3 cycles, d = 1 ... 40, every phase (rule A2)."""
    cycles, _parts = script_mux_06a(on)
    check(simulate(cycles), rule(cycles), f"TC-MUX-06 (a) on {on}")


def test_tc_mux_06b_tickgen_period():
    """TC-MUX-06 (b): strobe every 2000 cycles; 20 001 cycles discarded, 22 001 passed on."""
    s = script_mux_06b()
    check(simulate(s.cycles), s.expected, "TC-MUX-06 (b)")


@BOTH
def test_tc_mux_07_retrigger(on):
    """TC-MUX-07: every copy restarts the window; only the last command counts."""
    s = script_mux_07(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-07 on {on}")


def test_tc_mux_08_simultaneous():
    """TC-MUX-08: DCC before MM; the MM element of that cycle has no effect."""
    s = script_mux_08()
    check(simulate(s.cycles), s.expected, "TC-MUX-08")


@BOTH
def test_tc_mux_09_window_change(on):
    """TC-MUX-09: the value of ``repeat_window`` in the cycle of the new element decides."""
    s = script_mux_09(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-09 on {on}")


@BOTH
def test_tc_mux_10_long_gaps(on):
    """TC-MUX-10: identical commands after gaps up to 4411 strobes are passed on."""
    s = script_mux_10(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-10 on {on}")


@pytest.mark.parametrize("part", ["a", "b", "c", "d"])
def test_tc_mux_11_long_press_windows(part):
    """TC-MUX-11: long press with W = 1 and 63 (DCC) and W = 10 and 63 (MM)."""
    s = scripts_mux_11()[part]
    assert sum(e is not None for e in s.expected) == 4
    check(simulate(s.cycles), s.expected, f"TC-MUX-11 ({part})")


@pytest.mark.parametrize("async_reset", [True, False], ids=["async", "sync"])
@pytest.mark.parametrize("part", ["a-dcc", "a-mm", "a-both", "b", "c"])
def test_tc_mux_12_reset(part, async_reset):
    """TC-MUX-12: nothing remembered from before or during a reset; nothing passed
    on in a reset cycle without an element (D-034, system rule)."""
    s = scripts_mux_12()[part]
    check(simulate(s.cycles, async_reset), s.expected, f"TC-MUX-12 ({part})")


@BOTH
def test_tc_mux_13_consecutive_cycles(on):
    """TC-MUX-13: elements in consecutive cycles."""
    s = script_mux_13(on)
    check(simulate(s.cycles), s.expected, f"TC-MUX-13 on {on}")


def test_tc_mux_14_random():
    """TC-MUX-14: 60 000 random cycles against the rules of section MUX."""
    cycles = script_mux_14()
    reasons = []
    expected = rule(cycles, reasons)
    # The sequence covers what the rules distinguish.
    assert reasons.count("new") > 1000
    assert reasons.count("repetition") > 1000
    assert reasons.count("expired") > 20
    assert sum(1 for c in cycles if c.dcc and c.mm and not c.rst) > 100
    assert sum(1 for c in cycles if c.rst and (c.dcc or c.mm)) > 5
    assert sum(1 for c in cycles if c.rst and not (c.dcc or c.mm)) > 5
    assert len({c.w for c in cycles}) > 5
    check(simulate(cycles), expected, "TC-MUX-14")
