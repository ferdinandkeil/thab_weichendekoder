# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``CoilSequencer`` (issue #40).

Test cases: TC-COIL-01 to TC-COIL-13 (docs/test_cases.md, section COIL).

``CoilSequencer`` is treated as a black box: the testbench drives only its
signature inputs ``local``, ``tick_1ms`` and ``pulse_len`` and the reset of the
``sync`` domain, and observes only ``coils``, ``active`` and ``diag``. Every
expected value is derived from the catalogue rules and from ``timing.py`` and
``interfaces.py``, never taken from a simulation run.

Counting convention (catalogue, area COIL): a command is "in cycle c" if
``local.valid`` = 1 in cycle c; an output "is 1 in cycle n" if it is 1 when
read before the n-th ``tick()``. Cycle 1 is the first cycle after the initial
reset; the cycles of the initial reset are numbered up to 0. Coil k =
2 · ``index`` + ``position``. "Regular ticks" are one ``tick_1ms`` every
P · K cycles; the tests place them in the cycles that are a multiple of
P · K. Rule for the pulse end (D-036, catalogue header): a coil switched on
by a command in cycle c is 1 from c + 1 up to and including the cycle of the
(T + 1)-th tick after c.

Every test also checks, in every cycle, S1 (at most one bit of ``coils``),
``active`` = 1 exactly when a bit of ``coils`` is 1 (TC-COIL-03/-13), S2 (no
coil on for more than ``MAX_PULSE_CYCLES`` consecutive cycles) and S3 (all
outputs 0 while reset is active, also right after it is asserted between two
clock edges).

The module is placed in a wrapper that defines the ``sync`` domain explicitly
with an asynchronously asserted reset (D-008), so the testbench can drive the
reset of ``sync``.
"""

import random
from collections import namedtuple

import pytest
from amaranth.hdl import Cat, ClockDomain, Elaboratable, Module, Shape, Signal
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing as T
from weichendekoder.coil_sequencer import CoilSequencer
from weichendekoder.interfaces import (
    COIL_COUNT,
    COIL_SEQUENCER,
    CONFIG_DEFAULT,
    DiagEvent,
    DiagKind,
    LocalCommand,
)

# --------------------------------------------------------------------------
# Constants, all from timing.py and interfaces.py
# --------------------------------------------------------------------------

P = T.TICK_1US_CYCLES
K = T.TICK_1MS_TICKS_1US
#: Clock cycles per millisecond, the period of regular ticks (area TICK).
MS = P * K
#: Hard limit in clock cycles (D-024).
MAX = T.MAX_PULSE_CYCLES
STEP = T.CONFIG_TIME_STEP_MS
#: ``pulse_len`` after reset and its valid range, in units of STEP (D-016, D-017).
PL_DEFAULT = CONFIG_DEFAULT["pulse_len"]
PL_MIN = T.PULSE_MS_MIN // STEP
PL_MAX = T.PULSE_MS_MAX // STEP
#: Largest value the ``pulse_len`` port can carry.
PL_ALL_ONES = 2 ** Shape.cast(COIL_SEQUENCER.members["pulse_len"].shape).width - 1
#: T0 of the catalogue: pulse duration in ms for every invalid ``pulse_len`` (D-025).
T0 = T.PULSE_MS_DEFAULT
#: Pulse duration in ms for the default ``pulse_len`` (25 · 10 = 250 ms).
T_DEF = PL_DEFAULT * STEP

TIMEOUT = DiagKind.COIL_TIMEOUT.value

#: Tests that take more than about a minute in the simulator (runs over
#: MAX_PULSE_CYCLES, pulses of about 1000 ms, TC-COIL-13). Deselect with
#: ``-m "not slow"``; the marker does not change what a test checks.
SLOW = pytest.mark.slow

CLK_PERIOD = 1 / T.F_CLK_HZ
#: Cycles of reset before cycle 1 in every test.
INITIAL_RESET_CYCLES = 10

_LOCAL = data.Layout.cast(LocalCommand)
_DIAG = data.Layout.cast(DiagEvent)


def pulse_ms(pulse_len):
    """T of the catalogue: pulse_len · STEP if valid (D-016, D-017), else T0 (D-025)."""
    return pulse_len * STEP if PL_MIN <= pulse_len <= PL_MAX else T0


def bit(k):
    """Value of ``coils`` with only coil k on."""
    return 1 << k


def first_tick_after(c):
    """First cycle after c with a regular tick (ticks in the multiples of MS)."""
    return (c // MS + 1) * MS


def regular_end(c, pulse_len=PL_DEFAULT):
    """Last cycle with the coil on for a command in cycle c with regular ticks.

    The cycle of the (T + 1)-th tick after c (D-036): the first tick after c
    plus T further ticks.
    """
    return first_tick_after(c) + pulse_ms(pulse_len) * MS


def regular_ticks(n):
    return n > 0 and n % MS == 0


def no_ticks(_n):
    return False


# --------------------------------------------------------------------------
# Commands and inputs
# --------------------------------------------------------------------------

Cmd = namedtuple("Cmd", "index position activate all_off")


def on(k):
    """Activate command for coil k."""
    return Cmd(k // 2, k % 2, 1, 0)


def off(index, position):
    """Off command (``activate`` = 0, ``all_off`` = 0)."""
    return Cmd(index, position, 0, 0)


ALL_OFF = Cmd(0, 0, 0, 1)


def pack(cmd):
    """Raw value of a ``LocalCommand`` with the fields of ``cmd``."""
    value = 0
    for name in Cmd._fields:
        field = _LOCAL[name]
        assert 0 <= getattr(cmd, name) < 2 ** field.width
        value |= getattr(cmd, name) << field.offset
    return value


def unpack(value):
    return Cmd(*((value >> _LOCAL[name].offset) & (2 ** _LOCAL[name].width - 1)
                 for name in Cmd._fields))


def decode_diag(value):
    """(kind, proto, data) of a raw ``DiagEvent``."""
    return tuple((value >> _DIAG[name].offset) & (2 ** Shape.cast(_DIAG[name].shape).width - 1)
                 for name in ("kind", "proto", "data"))


#: Inputs of one cycle. ``cmd`` None: no element. ``pulse_len`` None: keep the
#: previous value. ``noise``: raw payload while ``valid`` = 0 (None: keep).
Inp = namedtuple("Inp", "cmd tick pulse_len rst noise", defaults=(None, 0, None, False, None))
#: Shared inputs of a cycle without any event (lets the driver skip unchanged cycles).
_IDLE = Inp()
_IDLE_TICK = Inp(tick=1)


def stimulus(cmds=None, ticks=no_ticks, pulse_len=None, rst=()):
    """Inputs from a dict cycle -> Cmd, a tick function, a dict cycle -> pulse_len
    (valid from that cycle on) and a set of reset cycles."""
    cmds = cmds or {}
    pulse_len = pulse_len or {}
    rst = set(rst)

    events = set(cmds) | set(pulse_len) | rst

    def inputs(n):
        if n not in events:
            return _IDLE_TICK if ticks(n) else _IDLE
        return Inp(cmds.get(n), int(ticks(n)), pulse_len.get(n), n in rst)

    return inputs


# --------------------------------------------------------------------------
# Harness and driver
# --------------------------------------------------------------------------

class _Harness(Elaboratable):
    """CoilSequencer with an explicit ``sync`` domain whose reset the test drives.

    ``obs`` concatenates the reset and the output ports of the signature
    (``coils``, ``active``, ``diag.valid``, ``diag.payload``) combinationally,
    so the testbench samples one signal per cycle instead of five (speed only;
    no internal signal of the module is used).
    """

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = CoilSequencer()
        self.obs = Signal(1 + COIL_COUNT + 1 + 1 + _DIAG.size)

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = self.dut
        dut = self.dut
        m.d.comb += self.obs.eq(Cat(self.cd_sync.rst, dut.coils, dut.active, dut.diag.valid,
                                    dut.diag.payload.as_value()))
        return m


_COILS_MASK = 2 ** COIL_COUNT - 1
_SH_COILS = 1
_SH_ACTIVE = _SH_COILS + COIL_COUNT
_SH_DVALID = _SH_ACTIVE + 1
_SH_DPAY = _SH_DVALID + 1


def _run(scenario):
    """Simulate ``scenario(driver)`` and return its result."""
    harness = _Harness()
    sim = Simulator(harness)
    sim.add_clock(CLK_PERIOD, domain="sync")
    result = {}

    async def testbench(ctx):
        result["value"] = await scenario(_Driver(ctx, harness))

    sim.add_testbench(testbench)
    sim.run()
    return result["value"]


class _Driver:
    """Applies inputs cycle by cycle and records the outputs.

    ``changes``: list of (cycle, coils) whenever ``coils`` takes a new value.
    ``diag``: list of (cycle, kind, proto, data) for every cycle with
    ``diag.valid`` = 1. ``check``: optional callback called in every cycle
    with (cycle, inputs of the cycle, coils, diag.valid, diag.payload).
    """

    def __init__(self, ctx, harness):
        self.ctx = ctx
        self.h = harness
        self.dut = harness.dut
        self.n = 1 - INITIAL_RESET_CYCLES
        self.changes = []
        self.diag = []
        self.check = None
        self.tag = ""
        self._last = None
        self._run_len = 0
        # Applied input values (the simulator starts with all inputs 0).
        self._valid = 0
        self._payload = 0
        self._tick = 0
        self._pulse_len = 0
        self._rst = 0
        self.eff = None  # effective inputs of the current cycle
        self._last_inp = None
        self._last_out = None

    # -- inputs ------------------------------------------------------------

    def _set(self, n, inp):
        if inp is self._last_inp:
            return  # same inputs object as in the previous cycle: nothing to change
        self._last_inp = inp
        ctx, dut = self.ctx, self.dut
        rst = int(inp.rst)
        if rst != self._rst:
            ctx.set(self.h.cd_sync.rst, rst)
            self._rst = rst
            if rst:
                # S3 / TC-COIL-02 (b): asynchronous reset, before the next edge.
                assert ctx.get(dut.coils) == 0 and ctx.get(dut.active) == 0, (
                    f"{self.tag}TC-COIL-02/S3: coils = {ctx.get(dut.coils):#06x}, "
                    f"active = {ctx.get(dut.active)} right after reset asserted in cycle {n}")
        valid = int(inp.cmd is not None)
        if valid != self._valid:
            ctx.set(dut.local.valid, valid)
            self._valid = valid
        payload = pack(inp.cmd) if valid else inp.noise
        if payload is not None and payload != self._payload:
            ctx.set(dut.local.payload.as_value(), payload)
            self._payload = payload
        if inp.tick != self._tick:
            ctx.set(dut.tick_1ms, inp.tick)
            self._tick = inp.tick
        if inp.pulse_len is not None and inp.pulse_len != self._pulse_len:
            ctx.set(dut.pulse_len, inp.pulse_len)
            self._pulse_len = inp.pulse_len
        self.eff = Inp(inp.cmd, inp.tick, self._pulse_len, bool(rst), None)

    # -- outputs -----------------------------------------------------------

    def _observe(self, n, obs):
        if obs == self._last_out and not obs & 1 and not (obs >> _SH_DVALID) & 1:
            coils = (obs >> _SH_COILS) & _COILS_MASK
            # Fast path: outputs as in the previous cycle, already checked there.
            if coils:
                self._run_len += 1
                assert self._run_len <= MAX, (
                    f"{self.tag}S2: coil on for more than MAX_PULSE_CYCLES in cycle {n}")
            if self.check is not None:
                self.check(n, self.eff, coils, 0, 0)
            return
        self._last_out = obs
        rst = obs & 1
        coils = (obs >> _SH_COILS) & _COILS_MASK
        active = (obs >> _SH_ACTIVE) & 1
        dvalid = (obs >> _SH_DVALID) & 1
        dpay = obs >> _SH_DPAY
        tag = self.tag
        if rst:
            assert coils == 0 and active == 0 and dvalid == 0, (
                f"{tag}TC-COIL-02/S3: in reset cycle {n} coils = {coils:#06x}, "
                f"active = {active}, diag.valid = {dvalid}")
        assert coils & (coils - 1) == 0, f"{tag}S1: coils = {coils:016b} in cycle {n}"
        assert active == (coils != 0), (
            f"{tag}TC-COIL-03/-13: active = {active} with coils = {coils:#06x} in cycle {n}")
        if coils != self._last:
            self.changes.append((n, coils))
            self._last = coils
            self._run_len = 1 if coils else 0
        elif coils:
            self._run_len += 1
        assert self._run_len <= MAX, f"{tag}S2: coil on for more than MAX_PULSE_CYCLES in cycle {n}"
        if dvalid:
            self.diag.append((n,) + decode_diag(dpay))
        if self.check is not None:
            self.check(n, self.eff, coils, dvalid, dpay)

    # -- running -----------------------------------------------------------

    async def run(self, last, inputs):
        """Run cycles self.n .. last with ``inputs(n)`` for cycle n."""
        n = self.n
        if last < n:
            return
        cd = self.h.cd_sync
        self._set(n, inputs(n))
        # Rising clock edges only, with the values just before the edge (the value
        # "read before the n-th tick()"). ``ctx.tick()`` is not used because it
        # also wakes on the reset edge that this testbench drives itself.
        async for _clk, obs in self.ctx.posedge(cd.clk).sample(self.h.obs):
            self._observe(n, obs)
            if n == last:
                break
            n += 1
            self._set(n, inputs(n))
        self.n = last + 1

    async def begin(self, pulse_len=PL_DEFAULT, reset_inputs=None):
        """Initial reset (cycles up to 0); the next cycle is cycle 1."""

        def inputs(n):
            inp = reset_inputs(n) if reset_inputs else Inp()
            return inp._replace(rst=True, pulse_len=inp.pulse_len if reset_inputs else pulse_len)

        await self.run(0, inputs)
        # Release; cycle 1 gets the inputs of the following ``run``.

    # -- evaluation --------------------------------------------------------

    def segments(self, first, last):
        """Maximal runs (start, end, coils) of constant ``coils`` in cycles first..last."""
        before = [v for n, v in self.changes if n <= first]
        assert before, "no observation before the requested range"
        result = [[first, last, before[-1]]]
        for n, v in self.changes:
            if first < n <= last:
                result[-1][1] = n - 1
                result.append([n, last, v])
        return [tuple(s) for s in result]

    def diag_in(self, first, last):
        return [d for d in self.diag if first <= d[0] <= last]


def test_tc_coil_sampling_matches_convention():
    """TC-COIL-01 to -13 (test method): the driver's sampled values equal the values
    read literally before each ``tick()``, cycle by cycle.

    Guards the counting convention of the catalogue. A short sequence with
    commands of every kind, ticks and a reset is run twice: once with the
    driver, once with a literal loop "set inputs, read outputs, tick()".
    """
    cmds = {3: on(5), 9: on(5), 20: off(0, 0), 25: on(4), 31: on(11), 40: ALL_OFF, 52: on(7), 70: on(1)}
    ticks = {4, 5, 12, 30, 33, 60, 75}.__contains__
    inputs = stimulus(cmds, ticks, {1: PL_MIN, 50: 0}, rst=range(61, 64))
    last = 90

    async def driven(d):
        await d.begin()
        trace = {}
        prev_check = d.check

        def record(n, _inp, _coils, _dvalid, _dpay):
            trace[n] = d._last_out

        d.check = record
        await d.run(last, inputs)
        d.check = prev_check
        return trace

    async def literal(d):
        await d.begin()
        ctx, h = d.ctx, d.h
        trace = {}
        for n in range(1, last + 1):
            d._set(n, inputs(n))
            trace[n] = ctx.get(h.obs)
            await ctx.tick()
        return trace

    assert _run(driven) == _run(literal)


# --------------------------------------------------------------------------
# TC-COIL-01 and TC-COIL-12: hard limit, then the coil is usable again
# --------------------------------------------------------------------------

@pytest.fixture(scope="module", params=[0, COIL_COUNT - 1], ids=["coil0", "coil15"])
def hard_limit_run(request):
    """TC-COIL-01 for coil 0 and coil 15, followed by TC-COIL-12 in the same run."""
    k = request.param
    c = 5
    c2 = c + MAX + MS  # TC-COIL-12 command, 1 ms after the end of TC-COIL-01
    last = regular_end(c2) + MS

    async def scenario(d):
        await d.begin()
        await d.run(c2 - 1, stimulus({c: on(k)}, no_ticks))
        await d.run(last, stimulus({c2: on(k)}, lambda n: n > c2 and regular_ticks(n)))
        return d

    return k, c, c2, last, _run(scenario)


@SLOW
def test_tc_coil_01_hard_limit(hard_limit_run):
    """TC-COIL-01: tick_1ms held at 0; coil on in c+1..c+MAX_PULSE_CYCLES, one COIL_TIMEOUT."""
    k, c, c2, _last, d = hard_limit_run
    assert d.segments(1, c2 - 1) == [(1, c, 0), (c + 1, c + MAX, bit(k)), (c + MAX + 1, c2 - 1, 0)]
    # kind = COIL_TIMEOUT, proto = 0, data[3:0] = k and data[15:4] = 0, i.e. data = k.
    assert d.diag_in(1, c2 - 1) == [(c + MAX, TIMEOUT, 0, k)]


@SLOW
def test_tc_coil_12_usable_after_timeout(hard_limit_run):
    """TC-COIL-12: after TC-COIL-01, the same coil gives a normal full pulse, no further timeout."""
    k, _c, c2, last, d = hard_limit_run
    end = regular_end(c2)
    assert end == first_tick_after(c2) + T_DEF * MS  # 251st tick
    assert d.segments(c2, last) == [(c2, c2, 0), (c2 + 1, end, bit(k)), (end + 1, last, 0)]
    assert d.diag_in(c2, last) == []


# --------------------------------------------------------------------------
# TC-COIL-02: all coils off after reset
# --------------------------------------------------------------------------

def test_tc_coil_02a_reset_after_power_on():
    """TC-COIL-02 (a): reset for 10 cycles at power-on with commands and tick_1ms on the inputs.

    During the reset every cycle carries a command (activate for changing
    coils, off, all_off) and tick_1ms = 1, and pulse_len changes. The driver
    checks coils = 0, active = 0 and diag.valid = 0 in every reset cycle and
    right after the reset is asserted at time 0. After the release (no more
    commands, regular ticks) everything stays 0.
    """
    reset_cmds = [on(3), on(12), off(1, 1), ALL_OFF, on(0), on(15), on(7), Cmd(5, 0, 1, 1), on(9), on(3)]
    assert len(reset_cmds) == INITIAL_RESET_CYCLES
    last = 3 * MS

    def reset_inputs(n):
        i = n - (1 - INITIAL_RESET_CYCLES)
        return Inp(cmd=reset_cmds[i], tick=1, pulse_len=[PL_MIN, PL_MAX, PL_DEFAULT, 0][i % 4])

    async def scenario(d):
        await d.begin(reset_inputs=reset_inputs)
        await d.run(last, stimulus({}, regular_ticks, {1: PL_DEFAULT}))
        return d

    d = _run(scenario)
    assert d.segments(1 - INITIAL_RESET_CYCLES, last) == [(1 - INITIAL_RESET_CYCLES, last, 0)]
    assert d.diag == []


def test_tc_coil_02b_reset_during_pulse():
    """TC-COIL-02 (b): reset asserted during a pulse between two clock edges, 10 cycles.

    coils and active are 0 right after the assertion (checked by the driver
    before the next edge); after the release the earlier pulse does not come
    back (observed until well past its regular end).
    """
    k = 5
    c = MS - 1
    r = c + 100 * MS + MS // 2  # in the middle between two ticks
    last = regular_end(c) + 5 * MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(k)}, regular_ticks, rst=range(r, r + 10)))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, r - 1, bit(k)), (r, last, 0)]


# --------------------------------------------------------------------------
# TC-COIL-03: correct coil, only one coil
# --------------------------------------------------------------------------

def test_tc_coil_03_each_coil():
    """TC-COIL-03: for each of the 16 coils, exactly coil 2·index + position is on.

    One activate command per coil (index 0–7, position 0 and 1), regular
    ticks, waiting until the pulse has ended. pulse_len = PL_MIN (shortest
    valid pulse) keeps the run short; the catalogue does not fix it. The pulse
    ends at the (T + 1)-th tick (catalogue header). The driver checks
    ``active`` and S1 in every cycle.
    """
    cmds, expected = {}, []
    c = MS - 1
    for index in range(8):
        for position in range(2):
            k = 2 * index + position
            cmds[c] = Cmd(index, position, 1, 0)
            expected.append((c, k, regular_end(c, PL_MIN)))
            c = regular_end(c, PL_MIN) + MS // 2
    last = c

    async def scenario(d):
        await d.begin(pulse_len=PL_MIN)
        await d.run(last, stimulus(cmds, regular_ticks))
        return d

    d = _run(scenario)
    segs = [(1, expected[0][0], 0)]
    for i, (c, k, end) in enumerate(expected):
        nxt = expected[i + 1][0] if i + 1 < len(expected) else last
        segs += [(c + 1, end, bit(k)), (end + 1, nxt, 0)]
    assert d.segments(1, last) == segs
    assert d.diag == []


# --------------------------------------------------------------------------
# TC-COIL-04: pulse duration with the default
# --------------------------------------------------------------------------

#: Command cycle c and the catalogue's expected on-time in cycles.
TC04 = {
    "a_first_tick_c+1": (MS - 1, 1 + T_DEF * MS),           # 500 001
    "b_tick_in_c": (MS, (T_DEF + 1) * MS),                  # 502 000
    "c_first_tick_c+1000": (MS // 2, MS // 2 + T_DEF * MS),  # 501 000
}


@pytest.mark.parametrize("c, on_cycles", TC04.values(), ids=TC04.keys())
def test_tc_coil_04_default_duration(c, on_cycles):
    """TC-COIL-04: pulse_len = 25, regular ticks; on up to and including the 251st tick."""
    last = c + on_cycles + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(6)}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, c + on_cycles, bit(6)), (c + on_cycles + 1, last, 0)]
    assert T_DEF * MS < on_cycles <= (T_DEF + 1) * MS  # more than 250 ms, at most 251 ms
    assert d.diag == []


# --------------------------------------------------------------------------
# TC-COIL-05: pulse_len range; invalid values act like the default
# --------------------------------------------------------------------------

TC05_VALUES = {
    "valid_min": PL_MIN, "valid_max": PL_MAX, "valid_min+1": PL_MIN + 1, "valid_max-1": PL_MAX - 1,
    "invalid_0": 0, "invalid_min-1": PL_MIN - 1, "invalid_max+1": PL_MAX + 1, "invalid_all_ones": PL_ALL_ONES,
}


#: Values whose pulse of about 1000 ms takes more than about a minute to simulate.
TC05_SLOW = {"valid_max", "valid_max-1"}


@pytest.mark.parametrize("pulse_len", [
    pytest.param(v, id=k, marks=SLOW if k in TC05_SLOW else ()) for k, v in TC05_VALUES.items()])
def test_tc_coil_05_pulse_len_range(pulse_len):
    """TC-COIL-05: valid values end at the (T + 1)-th tick, invalid ones at the 251st tick."""
    expected_ms = pulse_len * STEP if PL_MIN <= pulse_len <= PL_MAX else T.PULSE_MS_DEFAULT
    c = MS - 1  # first tick in c + 1
    end = c + 1 + expected_ms * MS
    last = end + MS

    async def scenario(d):
        await d.begin(pulse_len=pulse_len)
        await d.run(last, stimulus({c: on(2)}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, end, bit(2)), (end + 1, last, 0)]
    assert d.diag == []


# --------------------------------------------------------------------------
# TC-COIL-06: pulse_len is taken over at the start of the pulse
# --------------------------------------------------------------------------

@SLOW
def test_tc_coil_06ab_pulse_len_taken_at_start():
    """TC-COIL-06 (a), (b): a change during a pulse has no effect; the next pulse uses it.

    (a) Pulse with pulse_len = 25; 10 ms later 5, 5 ms after that 100: the
    pulse ends at the 251st tick. (b) After its end a new activate command
    with pulse_len = 100 ends at its 1001st tick.
    """
    c = MS - 1
    end_a = c + 1 + T_DEF * MS
    cb = end_a + 5 * MS - 1
    end_b = first_tick_after(cb) + PL_MAX * STEP * MS
    last = end_b + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(5), cb: on(5)}, regular_ticks,
                                   {c + 10 * MS: PL_MIN, c + 15 * MS: PL_MAX, cb: PL_MAX}))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [
        (1, c, 0), (c + 1, end_a, bit(5)), (end_a + 1, cb, 0), (cb + 1, end_b, bit(5)), (end_b + 1, last, 0)]
    assert d.diag == []


@SLOW
def test_tc_coil_06c_new_coil_takes_current_pulse_len():
    """TC-COIL-06 (c): as (a), 20 ms after the start an activate command for another coil
    with pulse_len = 100; the new coil gets 1000 ms counted from its command."""
    c = MS - 1
    c2 = c + 20 * MS
    end = first_tick_after(c2) + PL_MAX * STEP * MS  # its 1001st tick
    last = end + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(5), c2: on(10)}, regular_ticks,
                                   {c + 10 * MS: PL_MIN, c + 15 * MS: PL_MAX}))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, c2, bit(5)), (c2 + 1, end, bit(10)), (end + 1, last, 0)]
    assert d.diag == []


#: pulse_len changes around the command cycle c (offset from c -> value).
TC06_BOUNDARY = {
    "first_present_in_c": {0: PL_MIN},
    "changed_in_c+1": {0: PL_MIN, 1: PL_DEFAULT},
}


@pytest.mark.parametrize("changes", TC06_BOUNDARY.values(), ids=TC06_BOUNDARY.keys())
def test_tc_coil_06_boundary_command_cycle(changes):
    """TC-COIL-06, exact boundary (COIL header: pulse_len is the value present in the
    command cycle c; later changes do not affect a running pulse; review of PR #44, N3).

    pulse_len = 25 before c. A value 5 that first appears in c takes effect; a
    change back to 25 in c + 1 has none. In both cases the pulse ends at the
    51st tick (T = 50 ms), not the 251st.
    """
    c = MS - 1
    end = regular_end(c, PL_MIN)
    assert end == first_tick_after(c) + PL_MIN * STEP * MS
    last = end + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(5)}, regular_ticks, {c + k: v for k, v in changes.items()}))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, end, bit(5)), (end + 1, last, 0)]
    assert d.diag == []


# --------------------------------------------------------------------------
# TC-COIL-07: repeated activate command for the running coil is ignored
# --------------------------------------------------------------------------

def test_tc_coil_07ac_repetition_ignored():
    """TC-COIL-07 (a), (c): repetitions after 1, 100 and 249 ms change nothing; the pulse
    ends at the 251st tick from c. Afterwards one more command gives a new full pulse."""
    k = 5
    c = MS - 1
    end = regular_end(c)
    c3 = end + 3 * MS + 17
    end3 = regular_end(c3)
    last = end3 + MS
    cmds = {c: on(k), c + 1 * MS: on(k), c + 100 * MS: on(k), c + 249 * MS: on(k), c3: on(k)}

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus(cmds, regular_ticks))
        return d

    d = _run(scenario)
    assert end == c + 1 + T_DEF * MS
    assert d.segments(1, last) == [
        (1, c, 0), (c + 1, end, bit(k)), (end + 1, c3, 0), (c3 + 1, end3, bit(k)), (end3 + 1, last, 0)]
    assert d.diag == []


@SLOW
def test_tc_coil_07b_repetition_does_not_restart_hard_limit():
    """TC-COIL-07 (b): tick_1ms held at 0, repetitions after 1 000 000 and
    MAX_PULSE_CYCLES - 1 cycles: on exactly in c+1..c+MAX_PULSE_CYCLES, one COIL_TIMEOUT."""
    k = 5
    c = 5
    repeat_1 = 1_000_000  # catalogue input
    assert 0 < repeat_1 < MAX - 1
    last = c + MAX + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(k), c + repeat_1: on(k), c + MAX - 1: on(k)}, no_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, c + MAX, bit(k)), (c + MAX + 1, last, 0)]
    assert d.diag == [(c + MAX, TIMEOUT, 0, k)]


# --------------------------------------------------------------------------
# TC-COIL-08: off command ends the running pulse, whatever turnout
# --------------------------------------------------------------------------

TC08 = {"a_same_coil": off(2, 1), "b_same_turnout": off(2, 0), "c_other_turnout": off(7, 0)}


@pytest.mark.parametrize("cmd", TC08.values(), ids=TC08.keys())
def test_tc_coil_08abc_off_command(cmd):
    """TC-COIL-08 (a)–(c): during a pulse of coil 5, an off command in cycle co: all 0 from co + 1."""
    c = MS - 1
    co = c + 10 * MS + 123
    last = co + 3 * MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(5), co: cmd}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, co, bit(5)), (co + 1, last, 0)]
    assert d.diag == []


def test_tc_coil_08d_off_command_while_idle():
    """TC-COIL-08 (d): off commands while no coil is on change nothing; a later
    activate command gives a normal full pulse."""
    c = 3 * MS - 1
    end = regular_end(c)
    last = end + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({100: off(2, 1), 200: off(7, 0), c: on(5)}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, end, bit(5)), (end + 1, last, 0)]
    assert d.diag == []


# --------------------------------------------------------------------------
# TC-COIL-09: all_off ends the running pulse
# --------------------------------------------------------------------------

TC09_DURING = {
    "a_all_off": ALL_OFF,
    "c_activate_same_coil": Cmd(2, 1, 1, 1),
    "c_activate_coil14": Cmd(7, 0, 1, 1),
    "c_activate_coil0": Cmd(0, 0, 1, 1),
    "c_off_fields_set": Cmd(4, 1, 0, 1),
}


@pytest.mark.parametrize("cmd", TC09_DURING.values(), ids=TC09_DURING.keys())
def test_tc_coil_09ac_all_off_during_pulse(cmd):
    """TC-COIL-09 (a), (c): all_off = 1 during a pulse of coil 5 (other fields 0, or any
    values incl. activate = 1): coils = 0 from co + 1 and nothing switches on."""
    c = MS - 1
    co = c + 10 * MS + 123
    last = co + 3 * MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c: on(5), co: cmd}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c, 0), (c + 1, co, bit(5)), (co + 1, last, 0)]
    assert d.diag == []


TC09_IDLE = {"b_all_off": ALL_OFF, "c_activate_coil5": Cmd(2, 1, 1, 1), "c_activate_coil15": Cmd(7, 1, 1, 1)}


@pytest.mark.parametrize("cmd", TC09_IDLE.values(), ids=TC09_IDLE.keys())
def test_tc_coil_09bc_all_off_while_idle(cmd):
    """TC-COIL-09 (b), (c): all_off = 1 while no coil is on changes nothing; with
    activate = 1 it never switches on (catalogue (c): "never on"; D-036)."""
    last = 3 * MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({100: cmd}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, last, 0)]
    assert d.diag == []


# --------------------------------------------------------------------------
# TC-COIL-10: activate command for another coil replaces the pulse
# --------------------------------------------------------------------------

@pytest.mark.parametrize("new", [4, 14], ids=["a_coil4", "b_coil14"])
def test_tc_coil_10ab_replace(new):
    """TC-COIL-10 (a), (b): coil 5 off and the new coil on in the same cycle c + 1;
    the new coil gets a full pulse counted from c (ends at its 251st tick)."""
    c0 = MS - 1
    c = c0 + 20 * MS + 77
    end = regular_end(c)
    last = end + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c0: on(5), c: on(new)}, regular_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, c, bit(5)), (c + 1, end, bit(new)), (end + 1, last, 0)]
    assert d.diag == []


@SLOW
def test_tc_coil_10c_replace_restarts_hard_limit():
    """TC-COIL-10 (c): as (b) with tick_1ms held at 0: coil 14 on exactly in
    c+1..c+MAX_PULSE_CYCLES, one COIL_TIMEOUT for coil 14."""
    c0 = 5
    c = c0 + 12_345
    last = c + MAX + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c0: on(5), c: on(14)}, no_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, c, bit(5)), (c + 1, c + MAX, bit(14)),
                                   (c + MAX + 1, last, 0)]
    assert d.diag == [(c + MAX, TIMEOUT, 0, 14)]


# --------------------------------------------------------------------------
# TC-COIL-11: command in the cycle in which the pulse ends
# --------------------------------------------------------------------------

def _tc11_regular(cmd_at_end):
    c0 = MS - 1
    e = regular_end(c0)  # cycle of the 251st tick
    assert e == c0 + 1 + T_DEF * MS
    last = regular_end(e) + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c0: on(5), e: cmd_at_end}, regular_ticks))
        return d

    return c0, e, last, _run(scenario)


def test_tc_coil_11a_same_coil_at_end():
    """TC-COIL-11 (a): activate for coil 5 in the cycle of its 251st tick is ignored."""
    c0, e, last, d = _tc11_regular(on(5))
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, e, bit(5)), (e + 1, last, 0)]
    assert d.diag == []


def test_tc_coil_11b_other_coil_at_end():
    """TC-COIL-11 (b): activate for coil 9 in that cycle: coil 9 on from the next cycle, full pulse."""
    c0, e, last, d = _tc11_regular(on(9))
    end9 = regular_end(e)
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, e, bit(5)), (e + 1, end9, bit(9)), (end9 + 1, last, 0)]
    assert d.diag == []


def test_tc_coil_11c_off_at_end():
    """TC-COIL-11 (c): off command in that cycle: coil 5 is 0 from the next cycle."""
    c0, e, last, d = _tc11_regular(off(2, 1))
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, e, bit(5)), (e + 1, last, 0)]
    assert d.diag == []


@SLOW
def test_tc_coil_11d_same_coil_at_hard_limit():
    """TC-COIL-11 (d): tick_1ms held at 0, activate for coil 5 in cycle c + MAX_PULSE_CYCLES:
    ignored, coil 5 is 0 from the next cycle, one COIL_TIMEOUT for coil 5."""
    c0 = 5
    last = c0 + MAX + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c0: on(5), c0 + MAX: on(5)}, no_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, c0 + MAX, bit(5)), (c0 + MAX + 1, last, 0)]
    assert d.diag == [(c0 + MAX, TIMEOUT, 0, 5)]


@SLOW
def test_tc_coil_11e_other_coil_at_hard_limit():
    """TC-COIL-11 (e): tick_1ms held at 0, activate for coil 9 in cycle c + MAX_PULSE_CYCLES:
    coil 9 on from the next cycle with a new count; one COIL_TIMEOUT for coil 5.

    The new count is checked to its end: by TC-COIL-01 coil 9 is on for
    MAX_PULSE_CYCLES cycles from its own command and then reports its own
    COIL_TIMEOUT.
    """
    c0 = 5
    c = c0 + MAX
    last = c + MAX + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c0: on(5), c: on(9)}, no_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, c, bit(5)), (c + 1, c + MAX, bit(9)),
                                   (c + MAX + 1, last, 0)]
    assert d.diag == [(c, TIMEOUT, 0, 5), (c + MAX, TIMEOUT, 0, 9)]


TC11FG = {"f_off_command": off(2, 1), "g_all_off": ALL_OFF}


@SLOW
@pytest.mark.parametrize("cmd", TC11FG.values(), ids=TC11FG.keys())
def test_tc_coil_11fg_off_at_hard_limit(cmd):
    """TC-COIL-11 (f), (g): tick_1ms held at 0, an off command for coil 5 (f) or a
    command with all_off = 1 (g) in cycle c + MAX_PULSE_CYCLES: coil 5 is 0 from the
    next cycle, no coil is switched on; one COIL_TIMEOUT for coil 5 (D-036: reported
    whenever the hard limit is reached)."""
    c0 = 5
    c = c0 + MAX
    last = c + MS

    async def scenario(d):
        await d.begin()
        await d.run(last, stimulus({c0: on(5), c: cmd}, no_ticks))
        return d

    d = _run(scenario)
    assert d.segments(1, last) == [(1, c0, 0), (c0 + 1, c, bit(5)), (c + 1, last, 0)]
    assert d.diag == [(c, TIMEOUT, 0, 5)]


# --------------------------------------------------------------------------
# TC-COIL-13: S1, S2 over long random sequences, with a reference model
# --------------------------------------------------------------------------

class RefModel:
    """Reference model of ``CoilSequencer``, written only from the catalogue rules.

    State at the start of a cycle: whether a coil is on, which one, the cycle
    c of the command that switched it on, the ticks counted after c and its
    pulse duration T. Rules:

    * Outputs depend only on the state (D-036 via the catalogue header: every
      change takes effect one cycle after its cause). ``diag`` carries
      COIL_TIMEOUT with data = coil and proto = 0 in cycle c + MAX
      (TC-COIL-01).
    * Pulse end: the coil is on up to and including the cycle of the
      (T + 1)-th tick after c (header); hard limit: up to and including cycle
      c + MAX (TC-COIL-01). Ticks in cycle c are not counted (header,
      TC-COIL-04 (b)).
    * T from the ``pulse_len`` of the command cycle (TC-COIL-06, "taken over
      at the start of the pulse"); invalid values give T0 (TC-COIL-05).
    * Commands, decided by the state at the start of the cycle (TC-COIL-11):
      ``all_off`` = 1 switches off, whatever the other fields (TC-COIL-09);
      ``activate`` = 0 switches off, whatever the turnout (TC-COIL-08);
      ``activate`` = 1 for the running coil is ignored, so a pulse ending in
      that cycle still ends (TC-COIL-07, -11 (a), (d)); for another coil, or
      while no coil is on, it starts a new pulse with a new count (TC-COIL-10,
      -11 (b), (e), -12).
    * ``payload`` without ``valid`` is no command (ARCHITECTURE.md 4.3).
    * Reset: all off (TC-COIL-02).
    """

    def __init__(self):
        self.stats = dict(normal_end=0, timeout=0, off=0, replace=0, ignored=0, started=0, reset_on=0)
        self.reset()

    def reset(self):
        if getattr(self, "on", False):
            self.stats["reset_on"] += 1
        self.on = False
        self.coil = 0
        self.start = None
        self.ticks = 0
        self.t_ms = None

    def outputs(self, n):
        """(coils, diag) in cycle n; diag is (kind, proto, data) or None."""
        if not self.on:
            return 0, None
        diag = (TIMEOUT, 0, self.coil) if n - self.start == MAX else None
        return bit(self.coil), diag

    def step(self, n, cmd, tick, pulse_len):
        """Advance from cycle n to cycle n + 1 with the inputs of cycle n."""
        ending = None
        if self.on:
            if n - self.start == MAX:
                ending = "timeout"
            if tick:
                self.ticks += 1
                if self.ticks == pulse_ms_ticks(self.t_ms):
                    ending = ending or "normal_end"
        if cmd is not None:
            if cmd.all_off or not cmd.activate:
                if self.on:
                    self.stats["off"] += 1
                    if ending == "timeout":
                        self.stats["timeout"] += 1
                self.on = False
                return
            k = 2 * cmd.index + cmd.position
            if not (self.on and k == self.coil):
                if self.on:
                    self.stats["replace"] += 1
                    if ending == "timeout":
                        self.stats["timeout"] += 1
                self.stats["started"] += 1
                self.on, self.coil, self.start, self.ticks = True, k, n, 0
                self.t_ms = pulse_ms(pulse_len)
                return
            self.stats["ignored"] += 1
        if ending:
            self.stats[ending] += 1
            self.on = False


def pulse_ms_ticks(t_ms):
    """Number of the tick after c in whose cycle the pulse ends: T + 1 (header, D-036)."""
    return t_ms + 1


def test_tc_coil_13_reference_model_matches_catalogue_examples():
    """TC-COIL-13 (test method): the reference model reproduces the explicit numbers
    of TC-COIL-04 (a)–(c) and of TC-COIL-01, so it encodes the catalogue rules."""

    def on_cycles(c, ticks):
        model = RefModel()
        n = c
        model.step(n, on(6), ticks(n), PL_DEFAULT)
        count = 0
        while True:
            n += 1
            coils, _ = model.outputs(n)
            if not coils:
                return count
            count += 1
            model.step(n, None, ticks(n), PL_DEFAULT)

    for c, expected in TC04.values():
        assert on_cycles(c, regular_ticks) == expected
    assert on_cycles(5, no_ticks) == MAX


def _model_check(model, label):
    """Driver callback: compare coils and diag with the model, then step it."""

    def check(n, inp, coils, dvalid, dpay):
        if inp.rst:
            model.reset()
            return
        exp_coils, exp_diag = model.outputs(n)
        assert coils == exp_coils, (
            f"TC-COIL-13 {label()} cycle {n}: coils = {coils:#06x}, model {exp_coils:#06x} "
            f"(model: on={model.on} coil={model.coil} start={model.start} "
            f"ticks={model.ticks} T={model.t_ms}; inputs of the cycle {inp})")
        if exp_diag is None:
            assert not dvalid, f"TC-COIL-13 {label()} cycle {n}: unexpected diag {decode_diag(dpay)}"
        else:
            assert dvalid and decode_diag(dpay) == exp_diag, (
                f"TC-COIL-13 {label()} cycle {n}: diag valid={dvalid} {decode_diag(dpay)}, "
                f"model {exp_diag}")
        model.step(n, inp.cmd, inp.tick, inp.pulse_len)

    return check


#: Base seed of the random sequences; run r uses SEED * 1000 + r.
SEED = 40
TC13A_RUNS = 100
TC13A_CYCLES = 20_000


def _random_cmd(rng):
    """Half activate commands, half any of the 64 field combinations."""
    if rng.random() < 0.5:
        return on(rng.randrange(COIL_COUNT))
    return unpack(rng.randrange(2 ** _LOCAL.size))


@SLOW
def test_tc_coil_13a_random_short_runs():
    """TC-COIL-13 (a): 100 random runs of 20 000 cycles with random resets.

    Per run: random density of commands (gaps from 0 cycles), of tick_1ms and
    of pulse_len changes (0–127), random payload while valid = 0, and random
    resets of 1–12 cycles. Every run starts with a reset. The driver checks
    S1, S2, S3 and ``active`` in every cycle; ``coils`` and ``diag`` are
    compared with the reference model in every cycle, the model being reset
    with the module.
    """
    model = RefModel()
    state = {"run": 0, "seed": None, "base": 0}

    def label():
        return f"seed={state['seed']} run={state['run']} (run cycle {state['cycle']})"

    async def scenario(d):
        await d.begin()
        d.check = _model_check(model, label)
        for run in range(TC13A_RUNS):
            seed = SEED * 1000 + run
            rng = random.Random(seed)
            state.update(run=run, seed=seed, base=d.n)
            d.tag = f"TC-COIL-13a seed={seed} run={run}: "
            p_cmd = rng.choice([0.3, 0.03, 0.003, 0.0005])
            p_tick = rng.choice([0.5, 0.2, 0.05])
            p_pl = rng.choice([0.0005, 0.005])
            p_rst = rng.choice([0, 1 / 8000, 1 / 2000])
            rst_left = [rng.randint(1, 12)]  # every run starts with a reset
            first_pl = rng.randrange(PL_ALL_ONES + 1)

            def inputs(n, rng=rng, p_cmd=p_cmd, p_tick=p_tick, p_pl=p_pl, p_rst=p_rst,
                       rst_left=rst_left, first_pl=first_pl):
                state["cycle"] = n - state["base"]
                if rst_left[0] > 0:
                    rst_left[0] -= 1
                    rst = True
                elif rng.random() < p_rst:
                    rst_left[0] = rng.randint(1, 12) - 1
                    rst = True
                else:
                    rst = False
                cmd = _random_cmd(rng) if rng.random() < p_cmd else None
                noise = rng.randrange(2 ** _LOCAL.size) if cmd is None and rng.random() < 0.05 else None
                tick = int(rng.random() < p_tick)
                if n == state["base"]:
                    pl = first_pl
                else:
                    pl = rng.randrange(PL_ALL_ONES + 1) if rng.random() < p_pl else None
                return Inp(cmd, tick, pl, rst, noise)

            await d.run(d.n + TC13A_CYCLES - 1, inputs)
        return d

    _run(scenario)
    stats = model.stats
    # The stimulus must exercise the rules (coverage of the test, not of the module).
    for key in ("normal_end", "off", "replace", "ignored", "reset_on"):
        assert stats[key] >= 20, f"TC-COIL-13a seed={SEED}: stimulus too weak, {stats}"


TC13B_RUNS = 3
TC13B_CYCLES = 3_000_000


def _tc13b_stimulus(rng):
    """Commands at long intervals; ticks regular, random or missing for longer than MAX.

    Each run has a stretch without ticks of MAX_PULSE_CYCLES plus up to
    100 000 cycles, starting after 50 000 to 400 000 cycles. An activate
    command is placed shortly after its start, and inside the stretch only
    repetitions of that command, so the hard limit is reached in every run.
    """
    gap_start = rng.randint(50_000, 400_000)
    gap_end = gap_start + MAX + rng.randint(1, 100_000)
    ticks = set()
    # Before the gap: regular ticks with a random phase; after it: random ticks.
    phase = rng.randrange(MS)
    ticks.update(range(phase or MS, gap_start, MS))
    n = gap_end
    while n <= TC13B_CYCLES:
        n += rng.choice([1, rng.randint(2, 300), rng.randint(300, 3 * MS)])
        ticks.add(n)

    cmds, pls = {}, {1: rng.randrange(PL_ALL_ONES + 1)}
    n = 1
    while n <= TC13B_CYCLES:
        r = rng.random()
        if r < 0.2:
            n += rng.randint(1, 20)
        elif r < 0.85:
            n += rng.randint(5_000, 150_000)
        else:
            n += rng.randint(MAX // 2, MAX + 200_000)
        if gap_start <= n <= gap_start + MAX + 1_000:
            continue
        cmds[n] = _random_cmd(rng)
        if rng.random() < 0.3:
            pls[n - rng.randint(0, 3)] = rng.randrange(PL_ALL_ONES + 1)
    k = rng.randrange(COIL_COUNT)
    c = gap_start + rng.randint(1, 1_000)
    cmds[c] = on(k)
    for _ in range(rng.randint(0, 3)):
        cmds[c + rng.randint(1, MAX)] = on(k)  # repetitions, up to the limit cycle itself
    return cmds, ticks, pls


@SLOW
@pytest.mark.parametrize("run", range(TC13B_RUNS))
def test_tc_coil_13b_random_long_runs(run):
    """TC-COIL-13 (b): 3 000 000 cycles with commands at long intervals and tick_1ms
    missing for longer than MAX_PULSE_CYCLES; compared with the reference model."""
    seed = SEED * 1000 + 500 + run
    rng = random.Random(seed)
    cmds, ticks, pls = _tc13b_stimulus(rng)
    model = RefModel()

    async def scenario(d):
        await d.begin()
        d.tag = f"TC-COIL-13b seed={seed}: "
        d.check = _model_check(model, lambda: f"seed={seed}")
        await d.run(TC13B_CYCLES, stimulus(cmds, ticks.__contains__, pls))
        return d

    _run(scenario)
    assert model.stats["timeout"] >= 1, f"TC-COIL-13b seed={seed}: stimulus reached no hard limit"
    assert model.stats["normal_end"] + model.stats["off"] + model.stats["replace"] >= 1, (
        f"TC-COIL-13b seed={seed}: stimulus too weak, {model.stats}")
