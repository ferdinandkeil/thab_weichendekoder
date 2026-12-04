# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``StatusLed`` (issue #57).

Test cases: TC-LED-01 to TC-LED-10 (docs/test_cases.md, section LED).

``StatusLed`` is treated as a black box: the testbench drives only its
signature inputs ``cmd_in``, ``coil_active``, ``debug``, ``tick_1ms`` and
``led_mode`` and the reset of the ``sync`` domain, and observes only ``led``
and ``cmd_out``. Every expected value comes from the conventions of area LED
(light rule, D-044) and from ``timing.py`` and ``interfaces.py``, never from a
simulation run.

Counting convention (catalogue, area LED): "in cycle n" is the value read
before the n-th ``tick()``; cycle 1 is the first cycle after the initial
reset. N = ``LED_BLINK_MS`` + 1. For an event in cycle c, t_k is the cycle of
the k-th ``tick_1ms`` strictly after c; ``led`` = 1 in c + 1 … t_N and 0 from
t_N + 1 on if no further event follows. ``led`` is a register: its value in
cycle n + 1 is decided by ``led_mode`` in cycle n, also in the first cycle
after a switch from or to ``COIL``; in mode ``COIL``, ``led`` in cycle n + 1
equals ``coil_active`` in cycle n. With ``tick_1ms`` every millisecond the LED
is on for at least ``LED_BLINK_MS`` and at most ``LED_BLINK_MS`` + 1 ms (an
event in a cycle that has a tick itself gives exactly ``LED_BLINK_MS`` + 1 ms).
Every case runs at least once with ticks every 2 000 cycles, except
TC-LED-04 (e) (catalogue, area LED).

Every run also checks the pass-through of TC-LED-01 in every cycle outside
reset: ``cmd_out.valid`` = ``cmd_in.valid`` and, for every element, the same
payload in the same cycle.

Driver: the outputs are sampled at every rising clock edge with the values
just before the edge, which is the value read before the n-th ``tick()``.
``test_tc_led_sampling_matches_convention`` checks this against a literal
loop "set inputs, read, ``tick()``".
"""

import bisect
import random

import pytest
from amaranth.hdl import Cat, ClockDomain, Elaboratable, Module, Shape, Signal
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing as T
from weichendekoder.interfaces import AccessoryCommand, LedMode, ReceiverDebug
from weichendekoder.status_led import StatusLed

# --------------------------------------------------------------------------
# Constants, all from timing.py and interfaces.py
# --------------------------------------------------------------------------

#: Ticks of one light time (catalogue, area LED).
N = T.LED_BLINK_MS + 1
#: Clock cycles per millisecond: ``tick_1ms`` every MS cycles is the regular case.
MS = T.TICK_1US_CYCLES * T.TICK_1MS_TICKS_1US

COMMAND = LedMode.COMMAND.value
COIL = LedMode.COIL.value
PACKET = LedMode.PACKET.value
ERROR = LedMode.ERROR.value
MODES = (COMMAND, COIL, PACKET, ERROR)

_CMD = data.Layout.cast(AccessoryCommand)
CMD_BITS = _CMD.size
_DBG = data.Layout.cast(ReceiverDebug)
DBG_BIT = 1 << _DBG["bit"].offset
DBG_OK = 1 << _DBG["packet_ok"].offset
DBG_ERR = 1 << _DBG["error"].offset
DBG_ALL = DBG_BIT | DBG_OK | DBG_ERR

CLK_PERIOD = 1 / T.F_CLK_HZ
INITIAL_RESET_CYCLES = 5

#: Runs with ticks every 2 000 cycles over whole light times (400 000 cycles and
#: more, up to about a minute each). Deselect with ``-m "not slow"``.
SLOW = pytest.mark.slow


def _width(layout, name):
    return Shape.cast(layout[name].shape).width


def pack_cmd(proto=0, turnout=0, position=0, activate=0, all_off=0):
    """Raw value of an ``AccessoryCommand``."""
    fields = dict(proto=proto, turnout=turnout, position=position, activate=activate,
                  all_off=all_off)
    value = 0
    for name, v in fields.items():
        assert 0 <= v < 2 ** _width(_CMD, name), (name, v)
        value |= v << _CMD[name].offset
    return value


#: The three elements of TC-LED-03.
CMD_T0 = pack_cmd(turnout=0, position=1, activate=1)
CMD_T2047 = pack_cmd(turnout=2 ** _width(_CMD, "turnout") - 1, position=0, activate=1)
CMD_ALL_OFF = pack_cmd(all_off=1)


# --------------------------------------------------------------------------
# Tick schedules
# --------------------------------------------------------------------------

class Ticks:
    """Cycles with ``tick_1ms`` = 1: periodic (every ``period`` cycles from
    ``first`` on) or an explicit list."""

    def __init__(self, period=None, first=None, cycles=None):
        if cycles is not None:
            self.list = sorted(set(cycles))
            self.set = set(self.list)
            self.period = None
        else:
            self.period = period
            self.first = period if first is None else first

    def at(self, n):
        if self.period is None:
            return n in self.set
        return n >= self.first and (n - self.first) % self.period == 0

    def kth_after(self, c, k):
        """t_k: the cycle of the k-th tick strictly after cycle c."""
        if self.period is None:
            i = bisect.bisect_right(self.list, c) + k - 1
            assert i < len(self.list), "tick schedule too short"
            return self.list[i]
        if c < self.first:
            first = self.first
        else:
            first = self.first + ((c - self.first) // self.period + 1) * self.period
        return first + (k - 1) * self.period

    def between(self, a, b):
        """All tick cycles in a … b."""
        if self.period is None:
            return self.list[bisect.bisect_left(self.list, a):bisect.bisect_right(self.list, b)]
        n = self.first if a <= self.first else self.kth_after(a - 1, 1)
        return list(range(n, b + 1, self.period))


# --------------------------------------------------------------------------
# Stimulus
# --------------------------------------------------------------------------

class Stim:
    """Inputs of cycles 1 … ``length``.

    ``mode`` and ``coil``: dict cycle -> value, held from that cycle on (before
    the first entry: ``COMMAND`` and 0). ``cmd``: dict cycle -> raw payload of
    an element on ``cmd_in`` in that cycle. ``dbg``: dict cycle -> debug bits
    in that cycle. ``rst``: cycles with reset.
    """

    def __init__(self, length, ticks, mode=COMMAND):
        self.length = length
        self.ticks = ticks
        self.mode = {1: mode}
        self.coil = {}
        self.cmd = {}
        self.dbg = {}
        self.rst = set()

    def cycles(self):
        """(n, mode, coil, cmd or None, dbg, tick, rst) for every cycle."""
        mode, coil = COMMAND, 0
        for n in range(1, self.length + 1):
            mode = self.mode.get(n, mode)
            coil = self.coil.get(n, coil)
            yield (n, mode, coil, self.cmd.get(n), self.dbg.get(n, 0),
                   int(self.ticks.at(n)), int(n in self.rst))

    def changes(self):
        """(n, inputs) for every cycle whose inputs differ from the cycle before."""
        cand = {1} | set(self.mode) | set(self.coil)
        for k in list(self.cmd) + list(self.dbg) + list(self.rst):
            cand.update((k, k + 1))
        for t in self.ticks.between(1, self.length):
            cand.update((t, t + 1))
        mode, coil = COMMAND, 0
        last = None
        out = []
        for n in sorted(c for c in cand if 1 <= c <= self.length):
            mode = self.mode.get(n, mode)
            coil = self.coil.get(n, coil)
            inp = (mode, coil, self.cmd.get(n), self.dbg.get(n, 0),
                   int(self.ticks.at(n)), int(n in self.rst))
            if inp != last:
                out.append((n, inp))
                last = inp
        return out


# --------------------------------------------------------------------------
# Harness and driver
# --------------------------------------------------------------------------

class _Harness(Elaboratable):
    """StatusLed with an explicit ``sync`` domain whose reset the test drives
    (D-008). ``obs`` concatenates the output ports of the signature
    combinationally, so one signal is sampled per cycle (speed only; no
    internal signal of the module is used)."""

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = StatusLed()
        self.obs = Signal(2 + CMD_BITS)

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = dut = self.dut
        m.d.comb += self.obs.eq(Cat(dut.led, dut.cmd_out.valid, dut.cmd_out.payload.as_value()))
        return m


class Result:
    """Outputs per cycle: ``led[n]``, ``valid[n]``, ``payload(n)`` for n = 1 … length."""

    def __init__(self, length):
        self.length = length
        self.led = bytearray(length + 2)
        self.valid = bytearray(length + 2)
        self.payloads = {}

    def record(self, n, obs):
        self.led[n] = obs & 1
        self.valid[n] = (obs >> 1) & 1
        if self.valid[n]:
            self.payloads[n] = obs >> 2

    def payload(self, n):
        return self.payloads[n]


def _apply(ctx, harness, inp, applied):
    """Set the inputs of one cycle; only changed values are written."""
    dut = harness.dut
    mode, coil, cmd, dbg, tick, rst = inp
    if rst != applied[5]:
        ctx.set(harness.cd_sync.rst, rst)
    if mode != applied[0]:
        ctx.set(dut.led_mode, LedMode(mode))
    if coil != applied[1]:
        ctx.set(dut.coil_active, coil)
    if (cmd is None) != (applied[2] is None):
        ctx.set(dut.cmd_in.valid, int(cmd is not None))
    if cmd is not None and cmd != applied[2]:
        ctx.set(dut.cmd_in.payload.as_value(), cmd)
    if dbg != applied[3]:
        ctx.set(dut.debug.as_value(), dbg)
    if tick != applied[4]:
        ctx.set(dut.tick_1ms, tick)


#: Inputs of a reset cycle before cycle 1, and the state of the simulator at start.
_RESET_INPUTS = (COMMAND, 0, None, 0, 0, 1)
_START = (COMMAND, 0, None, 0, 0, 0)


def _inputs(stim):
    """Inputs per cycle, from the initial reset (cycles up to 0) to ``length``."""
    for _ in range(INITIAL_RESET_CYCLES):
        yield _RESET_INPUTS
    for _n, mode, coil, cmd, dbg, tick, rst in stim.cycles():
        yield (mode, coil, cmd, dbg, tick, rst)


def _simulate(stim, literal=False):
    harness = _Harness()
    sim = Simulator(harness)
    sim.add_clock(CLK_PERIOD, domain="sync")
    res = Result(stim.length)
    first = 1 - INITIAL_RESET_CYCLES

    async def testbench(ctx):
        inputs = _inputs(stim)
        applied = _START
        if literal:
            # Literally after the convention: set inputs, read, tick().
            for n in range(first, stim.length + 1):
                inp = next(inputs)
                _apply(ctx, harness, inp, applied)
                applied = inp
                if n >= 1:
                    res.record(n, ctx.get(harness.obs))
                await ctx.tick()
            return
        n = first
        inp = next(inputs)
        _apply(ctx, harness, inp, applied)
        applied = inp
        # Rising clock edges only, with the values just before the edge (the
        # value read before the n-th tick()). ``ctx.tick()`` is not used because
        # it also wakes on the reset edge that this testbench drives itself.
        async for _clk, obs in ctx.posedge(harness.cd_sync.clk).sample(harness.obs):
            if n >= 1:
                res.record(n, obs)
            if n == stim.length:
                break
            n += 1
            inp = next(inputs)
            if inp != applied:
                _apply(ctx, harness, inp, applied)
                applied = inp

    sim.add_testbench(testbench)
    sim.run()
    return res


def simulate(stim, tc):
    """Run ``stim`` and return a ``Result``; checks the pass-through (TC-LED-01)
    in every cycle outside reset."""
    res = _simulate(stim)
    for n in range(1, stim.length + 1):
        if n in stim.rst:
            continue
        cmd = stim.cmd.get(n)
        if cmd is None:
            assert res.valid[n] == 0, f"{tc}/TC-LED-01: cmd_out.valid = 1 without element, cycle {n}"
        else:
            assert res.valid[n] == 1, f"{tc}/TC-LED-01: element in cycle {n} not on cmd_out"
            got = res.payload(n)
            assert got == cmd, (f"{tc}/TC-LED-01: cycle {n}: cmd_out.payload = {got:#06x}, "
                                f"cmd_in.payload = {cmd:#06x}")
    return res


def test_tc_led_sampling_matches_convention():
    """TC-LED-01 to -10 (test method): the sampled outputs equal the values read
    literally before each ``tick()``, cycle by cycle, for a short run with
    events in every mode, ticks, mode changes and a reset."""
    stim = _random_stim(7, length=1500)
    stim.rst = set(range(700, 704))
    stim.cmd[30] = CMD_T0
    stim.cmd[703] = CMD_T0  # element in the last reset cycle
    fast, literal = _simulate(stim), _simulate(stim, literal=True)
    assert fast.led == literal.led
    assert fast.valid == literal.valid
    assert fast.payloads == literal.payloads


def expect(res, a, b, value, tc, why=""):
    """``led`` = value in every cycle a … b."""
    for n in range(a, b + 1):
        assert res.led[n] == value, (
            f"{tc}: led = {res.led[n]} in cycle {n}, expected {value} in {a} … {b} {why}")


# --------------------------------------------------------------------------
# TC-LED-01
# --------------------------------------------------------------------------

def _elements(rng):
    """Payloads with every value of every field, all_off, and walking bit patterns."""
    out = []
    for t in range(2 ** _width(_CMD, "turnout")):
        out.append(pack_cmd(rng.randrange(2), t, rng.randrange(2), rng.randrange(2), 0))
    for proto in range(2):
        for position in range(2):
            for activate in range(2):
                out.append(pack_cmd(proto, rng.randrange(2048), position, activate, 0))
        out.append(pack_cmd(proto=proto, all_off=1))
    mask = 2 ** CMD_BITS - 1
    for i in range(CMD_BITS):
        out += [1 << i, mask ^ (1 << i)]
    out += [0, mask]
    rng.shuffle(out)
    return out


@pytest.mark.parametrize("mode", MODES, ids=[m.name for m in LedMode])
def test_tc_led_01_passthrough(mode):
    """TC-LED-01: in every mode, every element appears unchanged on cmd_out in the same cycle."""
    rng = random.Random(100 + mode)
    elements = _elements(rng)
    n = 5
    cmd = {}
    for e in elements:
        cmd[n] = e
        n += 1 + rng.choice((0, 0, 0, 1, 2, 4))
    stim = Stim(n + 5, Ticks(cycles=[c for c in range(1, n + 5) if rng.random() < 0.3]), mode)
    stim.cmd = cmd
    stim.dbg = {c: rng.randrange(DBG_ALL + 1) for c in range(1, n) if rng.random() < 0.3}
    stim.coil = {c: rng.randrange(2) for c in range(1, n) if rng.random() < 0.05}
    simulate(stim, "TC-LED-01")  # checks the pass-through in every cycle
    assert len(cmd) == len(elements)


# --------------------------------------------------------------------------
# TC-LED-02
# --------------------------------------------------------------------------

@pytest.mark.parametrize("mode", MODES, ids=[m.name for m in LedMode])
def test_tc_led_02a_reset_with_active_inputs(mode):
    """TC-LED-02 (a): reset for 5 cycles with all inputs active: led = 0 in every
    reset cycle and in the first cycle after release."""
    tc = "TC-LED-02a"
    r0, r1 = 11, 15  # reset cycles
    stim = Stim(20, Ticks(period=2), mode)
    stim.coil = {1: 1}
    stim.cmd = {n: CMD_T0 for n in range(1, 21)}
    stim.dbg = {n: DBG_ALL for n in range(1, 21)}
    stim.rst = set(range(r0, r1 + 1))
    res = simulate(stim, tc)
    # Precondition: the LED was on before the reset (all modes light it with these inputs).
    assert res.led[r0 - 1] == 1, f"{tc}: precondition, led = 0 before the reset"
    expect(res, r0, r1 + 1, 0, tc, "(reset cycles and first cycle after release)")


@pytest.mark.parametrize("p", [3, pytest.param(MS, marks=SLOW)], ids=["ticks3", "ticks2000"])
def test_tc_led_02b_reset_during_light_time(p):
    """TC-LED-02 (b): reset while a light time runs: led = 0 from the first reset
    cycle on and stays 0 after release until the next event."""
    tc = "TC-LED-02b"
    ticks = Ticks(period=p)
    c = 10
    t_n = ticks.kth_after(c, N)
    r0 = c + (t_n - c) // 2
    rst = range(r0, r0 + 3)
    e = t_n + 10  # next event, after the end of the interrupted light time
    stim = Stim(e + 5, ticks)
    stim.cmd = {c: CMD_T0, e: CMD_T0}
    stim.rst = set(rst)
    res = simulate(stim, tc)
    expect(res, c + 1, r0 - 1, 1, tc, "(light time before the reset)")
    expect(res, r0, e, 0, tc, "(from the reset until the next event)")
    expect(res, e + 1, e + 1, 1, tc, "(next event)")


# --------------------------------------------------------------------------
# TC-LED-03
# --------------------------------------------------------------------------

KINDS = {"turnout0": CMD_T0, "turnout2047": CMD_T2047, "all_off": CMD_ALL_OFF}


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("p", [1, 2, 7, pytest.param(MS, marks=SLOW)],
                         ids=["ticks1", "ticks2", "ticks7", "ticks2000"])
def test_tc_led_03_command_light_time(p, kind):
    """TC-LED-03: mode COMMAND, single elements at every phase 0 … 6 of the tick
    pattern: led = 0 before c + 1, = 1 in c + 1 … t_N, = 0 from t_N + 1."""
    tc = f"TC-LED-03 ({kind}, ticks every {p})"
    ticks = Ticks(period=p)
    events = []
    prev_end = 0
    for phase in range(min(p, 7)):
        c = prev_end + 3
        c += (phase - c) % p  # c mod p = phase: phase 0 is a tick cycle
        t_n = ticks.kth_after(c, N)
        events.append((c, t_n))
        prev_end = t_n
    stim = Stim(prev_end + 5, ticks)
    stim.cmd = {c: KINDS[kind] for c, _ in events}
    res = simulate(stim, tc)
    prev_end = 0
    for c, t_n in events:
        expect(res, prev_end + 1, c, 0, tc, f"(before event in cycle {c})")
        expect(res, c + 1, t_n, 1, tc, f"(light time of event in cycle {c})")
        if p == MS:
            on = t_n - c
            assert T.LED_BLINK_MS * MS <= on <= (T.LED_BLINK_MS + 1) * MS, (
                f"{tc}: on for {on} cycles after event in cycle {c}")
        prev_end = t_n
    expect(res, prev_end + 1, stim.length, 0, tc, "(after the last light time)")


# --------------------------------------------------------------------------
# TC-LED-04
# --------------------------------------------------------------------------

@pytest.mark.parametrize("case", "abcd")
@pytest.mark.parametrize("p", [3, pytest.param(MS, marks=SLOW)], ids=["ticks3", "ticks2000"])
def test_tc_led_04_retrigger(p, case):
    """TC-LED-04 (a)–(d): a second element restarts the light time."""
    tc = f"TC-LED-04{case} (ticks every {p})"
    ticks = Ticks(period=p)
    c = 10
    t_c = ticks.kth_after(c, N)
    d = {"a": c + 1, "b": c + (t_c - c) // 2, "c": t_c, "d": t_c + 1}[case]
    t_d = ticks.kth_after(d, N)
    stim = Stim(t_d + 5, ticks)
    stim.cmd = {c: CMD_T0, d: CMD_T2047}
    res = simulate(stim, tc)
    expect(res, 1, c, 0, tc, "(before the first element)")
    if case == "d":
        expect(res, c + 1, t_c, 1, tc, "(light time of the first element)")
        expect(res, t_c + 1, t_c + 1, 0, tc, "(LED just off)")
        expect(res, d + 1, t_d, 1, tc, "(light time of the second element)")
    else:
        expect(res, c + 1, t_d, 1, tc, "(no gap up to t_N of the second element)")
    expect(res, t_d + 1, stim.length, 0, tc, "(after t_N of the second element)")


def test_tc_led_04e_retrigger_series():
    """TC-LED-04 (e): elements every 3 cycles for 3 · N ticks: led = 1 without a
    gap until t_N after the last element.

    Ticks every 5 cycles, the exception in the LED conventions: at 2 000 cycles
    this case would need about 1.2 million cycles; retriggering at 2 000 cycles
    is covered by (a)–(d)."""
    tc = "TC-LED-04e"
    ticks = Ticks(period=5)
    c0 = 10
    last_tick = ticks.kth_after(c0, 3 * N)
    elements = list(range(c0, last_tick + 1, 3))
    t_n = ticks.kth_after(elements[-1], N)
    stim = Stim(t_n + 5, ticks)
    stim.cmd = {e: CMD_T0 for e in elements}
    res = simulate(stim, tc)
    expect(res, 1, c0, 0, tc)
    expect(res, c0 + 1, t_n, 1, tc, "(series of elements)")
    expect(res, t_n + 1, stim.length, 0, tc, "(after t_N of the last element)")


# --------------------------------------------------------------------------
# TC-LED-05
# --------------------------------------------------------------------------

@pytest.mark.parametrize("p", [4, pytest.param(MS, marks=SLOW)], ids=["ticks4", "ticks2000"])
def test_tc_led_05_tick_in_event_cycle(p):
    """TC-LED-05: the tick in the event cycle is not t_1."""
    tc = f"TC-LED-05 (ticks every {p})"
    ticks = Ticks(period=p)  # ticks in the multiples of p
    c1 = 10 * p  # a tick cycle: t_1 = c1 + p, t_N = c1 + N · p
    t1 = c1 + N * p
    c2 = t1 + 3 * p + 1  # one cycle after a tick: t_1 = c2 + p - 1
    t2 = c2 + (p - 1) + (N - 1) * p
    assert ticks.at(c1) and not ticks.at(c2)
    stim = Stim(t2 + 5, ticks)
    stim.cmd = {c1: CMD_T0, c2: CMD_T0}
    res = simulate(stim, tc)
    expect(res, 1, c1, 0, tc)
    expect(res, c1 + 1, t1, 1, tc, "(element in a tick cycle)")
    expect(res, t1 + 1, c2, 0, tc, "(off exactly at t_N + 1)")
    expect(res, c2 + 1, t2, 1, tc, "(element in a cycle without tick)")
    expect(res, t2 + 1, stim.length, 0, tc, "(off exactly at t_N + 1)")


# --------------------------------------------------------------------------
# TC-LED-06, TC-LED-07: modes PACKET and ERROR
# --------------------------------------------------------------------------

def _single_strobes(tc, mode, strobe, p):
    ticks = Ticks(period=p)
    events = []
    prev_end = 0
    for phase in range(min(p, 3)):
        c = prev_end + 3
        c += (phase - c) % p
        t_n = ticks.kth_after(c, N)
        events.append((c, t_n))
        prev_end = t_n
    stim = Stim(prev_end + 5, ticks, mode)
    stim.dbg = {c: strobe for c, _ in events}
    res = simulate(stim, tc)
    prev_end = 0
    for c, t_n in events:
        expect(res, prev_end + 1, c, 0, tc, f"(before event in cycle {c})")
        expect(res, c + 1, t_n, 1, tc, f"(light time of event in cycle {c})")
        prev_end = t_n
    expect(res, prev_end + 1, stim.length, 0, tc)


def _no_events(tc, mode, other_strobes, p, seed):
    rng = random.Random(seed)
    length = max(3000, 3 * p)
    stim = Stim(length, Ticks(period=p), mode)
    stim.cmd = {n: rng.randrange(2 ** CMD_BITS) for n in range(1, length) if rng.random() < 0.3}
    stim.dbg = {n: rng.choice(other_strobes) for n in range(1, length) if rng.random() < 0.5}
    stim.coil = {n: rng.randrange(2) for n in range(1, length) if rng.random() < 0.01}
    res = simulate(stim, tc)
    expect(res, 1, length, 0, tc, "(no events in this mode)")


@pytest.mark.parametrize("p", [7, pytest.param(MS, marks=SLOW)], ids=["ticks7", "ticks2000"])
def test_tc_led_06a_packet_ok(p):
    """TC-LED-06 (a): mode PACKET, single packet_ok strobes follow the light rule."""
    _single_strobes(f"TC-LED-06a (ticks every {p})", PACKET, DBG_OK, p)


@pytest.mark.parametrize("p", [7, MS], ids=["ticks7", "ticks2000"])
def test_tc_led_06b_packet_ignores_others(p):
    """TC-LED-06 (b): mode PACKET, only cmd_in elements, bit and error strobes: led = 0."""
    _no_events(f"TC-LED-06b (ticks every {p})", PACKET,
               (DBG_BIT, DBG_ERR, DBG_BIT | DBG_ERR), p, 6)


@pytest.mark.parametrize("p", [7, pytest.param(MS, marks=SLOW)], ids=["ticks7", "ticks2000"])
def test_tc_led_07a_error(p):
    """TC-LED-07 (a): mode ERROR, single error strobes follow the light rule."""
    _single_strobes(f"TC-LED-07a (ticks every {p})", ERROR, DBG_ERR, p)


@pytest.mark.parametrize("p", [7, MS], ids=["ticks7", "ticks2000"])
def test_tc_led_07b_error_ignores_others(p):
    """TC-LED-07 (b): mode ERROR, only cmd_in elements, bit and packet_ok strobes: led = 0."""
    _no_events(f"TC-LED-07b (ticks every {p})", ERROR,
               (DBG_BIT, DBG_OK, DBG_BIT | DBG_OK), p, 7)


# --------------------------------------------------------------------------
# TC-LED-08
# --------------------------------------------------------------------------

@pytest.mark.parametrize("p", [3, MS], ids=["ticks3", "ticks2000"])
def test_tc_led_08a_command_ignores_debug(p):
    """TC-LED-08 (a): mode COMMAND, only debug strobes (all three): led = 0."""
    rng = random.Random(8)
    length = max(3000, 3 * p)
    stim = Stim(length, Ticks(period=p), COMMAND)
    stim.dbg = {n: rng.randrange(1, DBG_ALL + 1) for n in range(1, length) if rng.random() < 0.5}
    assert any(v == DBG_ALL for v in stim.dbg.values())
    res = simulate(stim, "TC-LED-08a")
    expect(res, 1, length, 0, "TC-LED-08a", "(debug strobes are no events in COMMAND)")


@pytest.mark.parametrize("p", [3, MS], ids=["ticks3", "ticks2000"])
def test_tc_led_08b_coil_mode(p):
    """TC-LED-08 (b): mode COIL, random coil_active with random elements and strobes:
    led in cycle n + 1 = coil_active in cycle n."""
    tc = "TC-LED-08b"
    rng = random.Random(80)
    length = max(2000, 2 * p)
    stim = Stim(length + 1, Ticks(period=p), COIL)
    coil = [rng.randrange(2) if rng.random() < 0.3 else None for _ in range(length + 2)]
    value = 0
    levels = [0] * (length + 2)
    for n in range(1, length + 1):
        if coil[n] is not None:
            value = coil[n]
            stim.coil[n] = value
        levels[n] = value
    stim.cmd = {n: rng.randrange(2 ** CMD_BITS) for n in range(1, length) if rng.random() < 0.3}
    stim.dbg = {n: rng.randrange(DBG_ALL + 1) for n in range(1, length) if rng.random() < 0.3}
    res = simulate(stim, tc)
    for n in range(1, length + 1):
        assert res.led[n + 1] == levels[n], (
            f"{tc}: led = {res.led[n + 1]} in cycle {n + 1}, coil_active = {levels[n]} in cycle {n}")


# --------------------------------------------------------------------------
# TC-LED-09
# --------------------------------------------------------------------------

@pytest.mark.parametrize("case", "abcd")
@pytest.mark.parametrize("p", [3, pytest.param(MS, marks=SLOW)], ids=["ticks3", "ticks2000"])
def test_tc_led_09_mode_change(p, case):
    """TC-LED-09 (a)–(d): a change of mode does not stop a started light time.

    led in cycle n + 1 is decided by led_mode in cycle n (LED conventions), so
    after a switch in cycle s the new mode shows from s + 1 on.
    """
    tc = f"TC-LED-09{case} (ticks every {p})"
    ticks = Ticks(period=p)
    c = 10
    t_n = ticks.kth_after(c, N)
    length = t_n + 20 + 3 * p
    stim = Stim(length, ticks, COMMAND)
    if case == "a":
        s = c + (t_n - c) // 2
        stim.cmd = {c: CMD_T0}
        stim.cmd.update({n: CMD_T2047 for n in range(s, length, 5)})
        stim.mode[s] = PACKET
        res = simulate(stim, tc)
        expect(res, 1, c, 0, tc)
        expect(res, c + 1, t_n, 1, tc, "(light time continues in PACKET)")
        expect(res, t_n + 1, length, 0, tc, "(elements in PACKET are no events)")
    elif case in "bc":
        s1 = c + (t_n - c) // 3
        s2 = c + 2 * (t_n - c) // 3 if case == "b" else t_n + 5
        stim.cmd = {c: CMD_T0}
        stim.mode[s1] = COIL
        stim.mode[s2] = COMMAND
        stim.coil = {1: 0}
        res = simulate(stim, tc)
        expect(res, 1, c, 0, tc)
        expect(res, c + 1, s1, 1, tc, "(light time before the switch to COIL)")
        expect(res, s1 + 1, s2, 0, tc, "(COIL shows coil_active = 0)")
        if case == "b":
            expect(res, s2 + 1, t_n, 1, tc, "(back in COMMAND before t_N)")
            expect(res, t_n + 1, length, 0, tc, "(after t_N)")
        else:
            expect(res, s2 + 1, length, 0, tc, "(back in COMMAND after t_N)")
    else:
        stim.dbg = {c: DBG_OK}
        stim.mode[c + 3] = PACKET
        res = simulate(stim, tc)
        expect(res, 1, length, 0, tc, "(packet_ok in COMMAND is no event)")


# --------------------------------------------------------------------------
# TC-LED-10
# --------------------------------------------------------------------------

def reference(stim):
    """Expected ``led`` per cycle, written only from the conventions of area LED.

    State: ``remaining``, the number of ticks the light time still runs. An
    event sets it to N (a tick in the event cycle is not counted); every other
    tick counts it down. ``led`` in cycle n + 1 is ``coil_active`` in cycle n
    if ``led_mode`` in cycle n is COIL, else 1 while ``remaining`` > 0. Reset:
    ``led`` = 0 in the reset cycles and the cycle after, no light time.
    """
    led = bytearray(stim.length + 2)  # led[1] = 0 after the initial reset
    remaining = 0
    for n, mode, coil, cmd, dbg, tick, rst in stim.cycles():
        if rst:
            led[n] = 0
            remaining = 0
            led[n + 1] = 0
            continue
        event = ((mode == COMMAND and cmd is not None)
                 or (mode == PACKET and dbg & DBG_OK)
                 or (mode == ERROR and dbg & DBG_ERR))
        if event:
            remaining = N
        elif tick and remaining:
            remaining -= 1
        led[n + 1] = coil if mode == COIL else int(remaining > 0)
    return led


def _random_stim(seed, length=20_000):
    rng = random.Random(seed)
    # Tick spacing: random gaps of 1–12 cycles, except every 2 000 cycles in a part.
    part = (length // 3, 2 * length // 3)
    ticks = []
    n = rng.randrange(1, 5)
    while n <= length:
        ticks.append(n)
        n += MS if part[0] <= n < part[1] else rng.randrange(1, 13)
    stim = Stim(length, Ticks(cycles=ticks), COMMAND)
    # Activity changes in segments, so that light times also run out.
    n = 1
    mode = COMMAND
    while n <= length:
        seg = rng.randrange(200, 3000)
        p_event = rng.choice((0.0, 0.0005, 0.005, 0.05, 0.3))
        for k in range(n, min(n + seg, length + 1)):
            if rng.random() < p_event:
                stim.cmd[k] = rng.randrange(2 ** CMD_BITS)
            if rng.random() < p_event:
                stim.dbg[k] = rng.randrange(1, DBG_ALL + 1)
            if rng.random() < 0.01:
                stim.coil[k] = rng.randrange(2)
            if rng.random() < 1 / 1500:
                mode = rng.choice([m for m in MODES if m != mode])
                stim.mode[k] = mode
        n += seg
    return stim


@pytest.mark.parametrize("seed", range(4))
def test_tc_led_10_random_against_reference(seed):
    """TC-LED-10: 20 000 random cycles; led equals the reference model in every cycle."""
    tc = f"TC-LED-10 (seed {seed})"
    stim = _random_stim(1000 + seed)
    want = reference(stim)
    # The run must exercise the rule: mode changes, several modes, light times that end.
    assert len(stim.mode) >= 4, "too few mode changes"
    assert len(set(stim.mode.values())) >= 3
    offs = sum(1 for n in range(2, stim.length + 1) if want[n - 1] and not want[n])
    assert offs >= 3, "too few ends of a light time"
    res = simulate(stim, tc)
    for n in range(1, stim.length + 1):
        assert res.led[n] == want[n], f"{tc}: led = {res.led[n]} in cycle {n}, model {want[n]}"
