# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``ConfigSpi`` (issue #57).

Test cases: TC-CFG-01 to TC-CFG-09 (docs/test_cases.md, section CFG).

``ConfigSpi`` is treated as a black box: the testbench drives only the pins
``sck``, ``mosi`` and ``cs_n`` of its signature and the reset of the ``sync``
domain, and observes only ``config``. Every expected value comes from the
conventions of area CFG (D-017, D-025, D-044) and from ``timing.py`` and
``interfaces.py``, never from a simulation run.

Counting convention as in area TICK: "in cycle n" is the value read before
the n-th ``tick()``; cycle 1 is the first cycle after the initial reset.

The SPI master (``Spi``) drives the pins cycle by cycle as the CFG header
requires: mode 0, SCK idles low; ``mosi`` changes only in a cycle in which
``sck`` falls or while ``cs_n`` = 1; every SCK phase lasts at least 4 cycles;
at least 4 cycles between the fall of ``cs_n`` and the first rise of ``sck``,
between the last fall of ``sck`` and the rise of ``cs_n``, and between two
words.

``check_update_rule`` evaluates every run from the pins alone: a word is
everything between a fall and the next rise of ``cs_n``, its bits are the
``mosi`` values at the rising edges of ``sck`` (MSB first), r is the first
cycle with ``cs_n`` = 1 after it; an accepted word changes ``config`` exactly
once, in one cycle within r + 1 … r + 4, and ``config`` keeps its value in
all other cycles; in reset cycles ``config`` = ``CONFIG_DEFAULT``, and a reset
discards a partial word (D-044). On top of this, every test states the values
it expects explicitly.
"""

import random

import pytest
from amaranth.hdl import ClockDomain, Elaboratable, Module, Shape
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing as T
from weichendekoder.config_spi import ConfigSpi
from weichendekoder.interfaces import (
    CONFIG_DEFAULT,
    CONFIG_MAGIC,
    CONFIG_WORD_BITS,
    Config,
    ConfigWord,
)

# --------------------------------------------------------------------------
# Constants, all from timing.py and interfaces.py
# --------------------------------------------------------------------------

STEP = T.CONFIG_TIME_STEP_MS
FIELDS = ("pulse_len", "repeat_window", "glitch_cycles", "led_mode")


def _exact(ms):
    assert ms % STEP == 0
    return ms // STEP


#: Valid ranges in units of STEP (D-017; CFG header).
PULSE_RANGE = range(_exact(T.PULSE_MS_MIN), _exact(T.PULSE_MS_MAX) + 1)
REPEAT_RANGE = range(_exact(T.REPEAT_WINDOW_MS_MIN), _exact(T.REPEAT_WINDOW_MS_MAX) + 1)

#: ``CONFIG_DEFAULT`` with plain integers.
DEFAULT = {name: (v.value if hasattr(v, "value") else v) for name, v in CONFIG_DEFAULT.items()}

_CONFIG = data.Layout.cast(Config)
_WORD = data.Layout.cast(ConfigWord)
assert _WORD.size == CONFIG_WORD_BITS


def _width(layout, name):
    return Shape.cast(layout[name].shape).width


MAGIC_VALUES = range(2 ** _width(_WORD, "magic"))

#: Smallest SCK phase in clock cycles: SCK runs at most at ``SPI_SCK_MAX_HZ``,
#: and a period has two phases (D-025: four cycles at F_CLK / 8). The CFG
#: header uses the same number for the gaps around the CS edges.
assert T.F_CLK_HZ % (2 * T.SPI_SCK_MAX_HZ) == 0
MIN_PHASE = T.F_CLK_HZ // (2 * T.SPI_SCK_MAX_HZ)
CLK_PERIOD = 1 / T.F_CLK_HZ
INITIAL_RESET_CYCLES = 5
#: Idle cycles after the last word of a run, more than the update window.
TAIL = 20

SLOW = pytest.mark.slow


def pack_config(cfg):
    """Raw value of a ``Config`` with the fields of the dict ``cfg``."""
    value = 0
    for name in FIELDS:
        assert 0 <= cfg[name] < 2 ** _width(_CONFIG, name), (name, cfg[name])
        value |= cfg[name] << _CONFIG[name].offset
    return value


def unpack_config(value):
    return {name: (value >> _CONFIG[name].offset) & (2 ** _width(_CONFIG, name) - 1)
            for name in FIELDS}


RAW_DEFAULT = pack_config(DEFAULT)


def cfg(pulse_len, repeat_window, glitch_cycles, led_mode):
    return dict(pulse_len=pulse_len, repeat_window=repeat_window,
                glitch_cycles=glitch_cycles, led_mode=led_mode)


def word_bits(fields, magic=CONFIG_MAGIC, reserved=0):
    """The 24 bits of a configuration word, MSB (bit 23) first."""
    values = dict(fields, magic=magic, reserved=reserved)
    value = 0
    for name, v in values.items():
        assert 0 <= v < 2 ** _width(_WORD, name), (name, v)
        value |= v << _WORD[name].offset
    return [(value >> i) & 1 for i in reversed(range(CONFIG_WORD_BITS))]


def expected_value(bits):
    """(accepted, config dict) of a word by D-017 and the CFG header."""
    if len(bits) != CONFIG_WORD_BITS:
        return False, None
    value = 0
    for b in bits:
        value = value << 1 | b
    f = {name: (value >> _WORD[name].offset) & (2 ** _width(_WORD, name) - 1)
         for name in ("magic", "reserved") + FIELDS}
    if f["magic"] != CONFIG_MAGIC or f["reserved"] != 0:
        return False, None
    out = {name: f[name] for name in FIELDS}
    if out["pulse_len"] not in PULSE_RANGE:
        out["pulse_len"] = DEFAULT["pulse_len"]
    if out["repeat_window"] not in REPEAT_RANGE:
        out["repeat_window"] = DEFAULT["repeat_window"]
    return True, out


# --------------------------------------------------------------------------
# SPI master
# --------------------------------------------------------------------------

def _fixed(n):
    return lambda: n


class Spi:
    """Pin values per cycle: ``cycles[n - 1]`` = (sck, mosi, cs_n, rst) of cycle n.

    ``phase`` returns the length of the next SCK phase (and of the gaps around
    the CS edges); every value must be at least ``MIN_PHASE``.
    """

    def __init__(self, phase=_fixed(MIN_PHASE), cs_n=1, initial_idle=MIN_PHASE):
        self.phase = phase
        self.cycles = []
        self.initial = (0, 0, cs_n, 1)  # pins during the initial reset
        self.words = []  # (r, bits) for every complete word sent with ``word``
        if initial_idle:
            self.idle(initial_idle)

    @property
    def n(self):
        """Number of the next cycle to be appended."""
        return len(self.cycles) + 1

    def _len(self):
        k = self.phase()
        assert k >= MIN_PHASE
        return k

    def _last(self):
        return self.cycles[-1] if self.cycles else self.initial

    def append(self, sck, mosi, cs_n, rst=0, k=1):
        self.cycles += [(sck, mosi, cs_n, rst)] * k

    def idle(self, k, mosi=None):
        """k cycles with ``cs_n`` = 1 and ``sck`` = 0."""
        assert self._last()[0] == 0 or self._last()[2] == 1
        m = self._last()[1] if mosi is None else mosi
        self.append(0, m, 1, k=k)

    def reset(self, k):
        """k reset cycles; the pins keep their values."""
        sck, mosi, cs_n, _ = self._last()
        self.append(sck, mosi, cs_n, rst=1, k=k)

    def select(self, first_bit=None):
        """Fall of ``cs_n``; ``mosi`` = first bit is set in the last cycle with
        ``cs_n`` = 1 before. Then ``sck`` stays low for a phase."""
        sck, mosi, cs_n, _ = self._last()
        assert cs_n == 1 and sck == 0
        if first_bit is not None:
            self.cycles[-1] = (0, first_bit, 1, self.cycles[-1][3])
            mosi = first_bit
        self.append(0, mosi, 0, k=self._len())

    def send(self, bits, next_bit=None):
        """One SCK period per bit; ``mosi`` changes to the following bit (or to
        ``next_bit`` after the last one) in the cycle in which ``sck`` falls."""
        for i, b in enumerate(bits):
            assert self._last()[1] == b, "mosi must be set before the rising edge"
            self.append(1, b, 0, k=self._len())
            nb = bits[i + 1] if i + 1 < len(bits) else (b if next_bit is None else next_bit)
            self.append(0, nb, 0, k=self._len())

    def deselect(self, gap=None):
        """Rise of ``cs_n`` after a low phase of ``sck``; returns r."""
        r = self.n
        self.idle(self._len() if gap is None else gap)
        return r

    def word(self, bits, gap=None):
        """A complete word; returns r."""
        self.select(bits[0] if bits else None)
        self.send(bits)
        r = self.deselect(gap)
        self.words.append((r, list(bits)))
        return r

    def sck_noise(self, edges, rng):
        """``sck`` toggles for ``edges`` edges while ``cs_n`` = 1, random ``mosi``."""
        sck = 0
        for _ in range(edges):
            sck ^= 1
            self.append(sck, rng.randrange(2), 1, k=self._len())
        if sck:
            self.append(0, rng.randrange(2), 1, k=self._len())


# --------------------------------------------------------------------------
# Harness and driver
# --------------------------------------------------------------------------

class _Harness(Elaboratable):
    """ConfigSpi with an explicit ``sync`` domain whose reset the test drives (D-008)."""

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = ConfigSpi()

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = self.dut
        return m


def _set(ctx, h, pins, applied):
    sck, mosi, cs_n, rst = pins
    if rst != applied[3]:
        ctx.set(h.cd_sync.rst, rst)
    if sck != applied[0]:
        ctx.set(h.dut.sck, sck)
    if mosi != applied[1]:
        ctx.set(h.dut.mosi, mosi)
    if cs_n != applied[2]:
        ctx.set(h.dut.cs_n, cs_n)


def _simulate(spi, literal=False):
    """Return ``obs`` with ``obs[n]`` = raw ``config`` in cycle n (n = 1 … len)."""
    h = _Harness()
    sim = Simulator(h)
    sim.add_clock(CLK_PERIOD, domain="sync")
    inputs = [spi.initial] * INITIAL_RESET_CYCLES + spi.cycles
    first = 1 - INITIAL_RESET_CYCLES
    last = len(spi.cycles)
    obs = [None] * (last + 1)
    initial_reset = []

    async def testbench(ctx):
        applied = (0, 0, 0, 0)  # the simulator starts with all inputs 0
        if literal:
            for n in range(first, last + 1):
                pins = inputs[n - first]
                _set(ctx, h, pins, applied)
                applied = pins
                value = ctx.get(h.dut.config.as_value())
                if n >= 1:
                    obs[n] = value
                else:
                    initial_reset.append(value)
                await ctx.tick()
            return
        n = first
        _set(ctx, h, inputs[0], applied)
        applied = inputs[0]
        # Rising clock edges only, values just before the edge (= value read
        # before the n-th tick()); ``ctx.tick()`` would also wake on the reset
        # edge that this testbench drives itself.
        async for _clk, value in ctx.posedge(h.cd_sync.clk).sample(h.dut.config.as_value()):
            if n >= 1:
                obs[n] = value
            else:
                initial_reset.append(value)
            if n == last:
                break
            n += 1
            pins = inputs[n - first]
            if pins != applied:
                _set(ctx, h, pins, applied)
                applied = pins

    sim.add_testbench(testbench)
    sim.run()
    assert all(v == RAW_DEFAULT for v in initial_reset), "config not default in initial reset"
    return obs


def check_update_rule(spi, obs, tc):
    """Check ``obs`` against the CFG conventions; return [(r, bits, accepted, cfg)]."""
    results = []
    expect = RAW_DEFAULT
    pending = None  # (r, new raw value, changed yet)
    in_word = False
    bits = []
    prev_sck, prev_cs = spi.initial[0], 1  # cs_n synchroniser is 1 after reset (D-025)
    for n, (sck, mosi, cs_n, rst) in enumerate(spi.cycles, start=1):
        got = obs[n]
        if rst:
            assert got == RAW_DEFAULT, (
                f"{tc}: config = {unpack_config(got)} in reset cycle {n}, expected the default")
            expect, pending, in_word, bits = RAW_DEFAULT, None, False, []
            prev_sck, prev_cs = sck, 1
            continue
        if pending is not None:
            r, new, changed = pending
            if got == new:
                changed = True
            else:
                assert got == expect and not changed, (
                    f"{tc}: config = {unpack_config(got)} in cycle {n}; update window "
                    f"r + 1 … r + 4 with r = {r}: only {unpack_config(expect)} then "
                    f"{unpack_config(new)} allowed")
            pending = (r, new, changed)
            if n == r + 4:
                assert changed, (f"{tc}: config not updated to {unpack_config(new)} "
                                 f"by cycle r + 4 = {n}")
                expect, pending = new, None
        else:
            assert got == expect, (
                f"{tc}: config = {unpack_config(got)} in cycle {n}, expected {unpack_config(expect)}")
        # Words on the pins.
        if cs_n == 0 and prev_cs == 1:
            in_word, bits = True, []
        elif in_word and cs_n == 0 and sck == 1 and prev_sck == 0:
            bits.append(mosi)
        if cs_n == 1 and prev_cs == 0 and in_word:
            in_word = False
            accepted, value = expected_value(bits)
            results.append((n, bits, accepted, value))
            if accepted:
                pending = (n, pack_config(value), False)
        prev_sck, prev_cs = sck, cs_n
    assert pending is None, f"{tc}: run ends inside an update window"
    return results


def run(spi, tc):
    """Simulate, check the update rule; return (obs, results)."""
    spi.idle(TAIL)
    obs = _simulate(spi)
    return obs, check_update_rule(spi, obs, tc)


def final(obs):
    return unpack_config(obs[-1])


# --------------------------------------------------------------------------
# Test method
# --------------------------------------------------------------------------

def test_tc_cfg_sampling_matches_convention():
    """TC-CFG-01 to -09 (test method): the sampled values equal the values read
    literally before each ``tick()``, and the SPI master's words are the words
    the pin-level check finds."""
    spi = Spi()
    a = cfg(6, 2, 14, 3)
    spi.word(word_bits(a))
    spi.word(word_bits(a)[:12])
    spi.reset(5)
    spi.idle(10)
    spi.word(word_bits(cfg(99, 62, 1, 2)))
    spi.idle(TAIL)
    assert _simulate(spi) == _simulate(spi, literal=True)
    results = check_update_rule(spi, _simulate(spi), "TC-CFG method")
    assert [(r, b) for r, b, _, _ in results] == spi.words


# --------------------------------------------------------------------------
# TC-CFG-01
# --------------------------------------------------------------------------

def _all_default(obs, a, b, tc):
    for n in range(a, b + 1):
        assert obs[n] == RAW_DEFAULT, f"{tc}: config = {unpack_config(obs[n])} in cycle {n}"


def test_tc_cfg_01a_default_after_reset():
    """TC-CFG-01 (a): reset 5 cycles, then 50 cycles cs_n = 1, sck = 0: default throughout."""
    spi = Spi(initial_idle=0)
    spi.reset(5)
    spi.idle(50)
    obs, results = run(spi, "TC-CFG-01a")
    assert results == []
    _all_default(obs, 1, len(spi.cycles), "TC-CFG-01a")


def test_tc_cfg_01b_reset_restores_default():
    """TC-CFG-01 (b): a non-default word accepted, then reset: default from the
    first reset cycle on."""
    tc = "TC-CFG-01b"
    spi = Spi()
    a = cfg(6, 2, 14, 3)
    spi.word(word_bits(a))
    spi.idle(10)
    r0 = spi.n
    spi.reset(5)
    spi.idle(30)
    obs, results = run(spi, tc)
    assert [acc for _, _, acc, _ in results] == [True]
    assert unpack_config(obs[r0 - 1]) == a, f"{tc}: precondition, word not taken"
    _all_default(obs, r0, len(spi.cycles), tc)


def test_tc_cfg_01c_release_is_no_cs_edge():
    """TC-CFG-01 (c): cs_n = 0 during reset and after release, then cs_n = 1
    without any SCK edge: default throughout."""
    tc = "TC-CFG-01c"
    spi = Spi(cs_n=0, initial_idle=0)
    spi.append(0, 0, 0, rst=1, k=5)
    spi.append(0, 0, 0, k=20)
    spi.idle(30)
    obs, results = run(spi, tc)
    assert all(not acc for _, _, acc, _ in results)
    _all_default(obs, 1, len(spi.cycles), tc)


def test_tc_cfg_01d_sck_during_reset():
    """TC-CFG-01 (d): cs_n = 1 during reset and release with sck toggling: default."""
    tc = "TC-CFG-01d"
    spi = Spi(initial_idle=0)
    for k in range(12):
        spi.append(k & 1, (k >> 1) & 1, 1, rst=int(k < 6), k=MIN_PHASE)
    spi.idle(30)
    obs, results = run(spi, tc)
    assert results == []
    _all_default(obs, 1, len(spi.cycles), tc)


# --------------------------------------------------------------------------
# TC-CFG-02, TC-CFG-03
# --------------------------------------------------------------------------

PL_VALUES = (5, 6, 25, 99, 100)
RW_VALUES = (1, 2, 10, 62, 63)
GC_VALUES = (0, 1, 4, 14, 15)
LM_VALUES = (0, 1, 2, 3)


def test_tc_cfg_02_valid_words():
    """TC-CFG-02: words with field values at their limits and in between: config = the word."""
    tc = "TC-CFG-02"
    words = [cfg(PL_VALUES[i], RW_VALUES[(i + 1) % 5], GC_VALUES[(i + 3) % 5], LM_VALUES[i % 4])
             for i in range(5)]
    # Every value occurs; no two fields of a word have the same value (bit pattern).
    assert {w["pulse_len"] for w in words} == set(PL_VALUES)
    assert {w["repeat_window"] for w in words} == set(RW_VALUES)
    assert {w["glitch_cycles"] for w in words} == set(GC_VALUES)
    assert {w["led_mode"] for w in words} == set(LM_VALUES)
    assert all(len(set(w.values())) == 4 for w in words)
    assert all(w["pulse_len"] in PULSE_RANGE and w["repeat_window"] in REPEAT_RANGE for w in words)
    spi = Spi()
    rs = [spi.word(word_bits(w)) for w in words]
    obs, results = run(spi, tc)
    assert [(r, acc, v) for r, _, acc, v in results] == [(r, True, w) for r, w in zip(rs, words)]
    for r, w in zip(rs, words):
        assert unpack_config(obs[r + 4]) == w, f"{tc}: config at r + 4 = {r + 4}"
    assert final(obs) == words[-1]


def _others(i):
    """Non-default valid values for the fields other than the invalid ones."""
    return dict(pulse_len=(6, 99, 5, 100)[i % 4], repeat_window=(1, 2, 62, 63, 20)[i % 5],
                glitch_cycles=(0, 1, 14, 15, 7)[i % 5], led_mode=(1, 2, 3)[i % 3])


@pytest.mark.parametrize("case", "abc")
def test_tc_cfg_03_invalid_field_default(case):
    """TC-CFG-03: an invalid field is replaced by its default, the others are taken."""
    tc = f"TC-CFG-03{case}"
    invalid_pl = list(range(0, PULSE_RANGE.start)) + list(
        range(PULSE_RANGE.stop, 2 ** _width(_WORD, "pulse_len")))
    invalid_rw = [v for v in range(2 ** _width(_WORD, "repeat_window")) if v not in REPEAT_RANGE]
    assert invalid_pl == list(range(0, 5)) + list(range(101, 128))
    assert invalid_rw == [0]
    words = []
    if case == "a":
        for i, pl in enumerate(invalid_pl):
            w = dict(_others(i), pulse_len=pl)
            words.append((w, dict(w, pulse_len=DEFAULT["pulse_len"])))
    elif case == "b":
        for i in range(4):
            w = dict(_others(i), repeat_window=0)
            words.append((w, dict(w, repeat_window=DEFAULT["repeat_window"])))
    else:
        for i, pl in enumerate(invalid_pl):
            w = dict(_others(i), pulse_len=pl, repeat_window=0)
            words.append((w, dict(w, pulse_len=DEFAULT["pulse_len"],
                                  repeat_window=DEFAULT["repeat_window"])))
    spi = Spi()
    rs = [spi.word(word_bits(w)) for w, _ in words]
    obs, results = run(spi, tc)
    assert [(r, acc, v) for r, _, acc, v in results] == [
        (r, True, want) for r, (_, want) in zip(rs, words)]
    for r, (w, want) in zip(rs, words):
        assert unpack_config(obs[r + 4]) == want, f"{tc}: word {w}, config at r + 4 = {r + 4}"


# --------------------------------------------------------------------------
# TC-CFG-04
# --------------------------------------------------------------------------

A = cfg(6, 2, 14, 3)
B = cfg(99, 62, 1, 2)
C = cfg(100, 63, 0, 1)


#: TC-CFG-04 (d): the discarded words before the 23-bit word. Each ends with
#: the first bit of W = B: (i) a word of 1 bit, (ii) a 24-bit word with
#: ``reserved`` = 1, (iii) a word of 25 bits.
_D_KINDS = ("1bit", "reserved", "25bits")


def _d_discarded(kind, w_bits):
    if kind == "1bit":
        return [w_bits[0]]
    if kind == "reserved":
        return word_bits(C, reserved=1)
    return word_bits(C) + [w_bits[0]]


@pytest.mark.parametrize("case", ["a", "b", "c"] + [f"d_{k}" for k in _D_KINDS] + ["e"])
def test_tc_cfg_04_word_discarded(case):
    """TC-CFG-04: after an accepted word, words that are discarded as a whole leave
    config unchanged: (a) wrong bit counts, (b) wrong magic codes, (c) reserved = 1,
    (d) a discarded word ending with the first bit of a valid word W, directly
    followed by a 23-bit word with the last 23 bits of W, (e) a 56-bit word whose
    last 24 bits form a valid word."""
    tc = f"TC-CFG-04{case}"
    if case == "a":
        long = word_bits(B) + word_bits(C)
        bad = [long[:k] for k in (0, 1, 23, 25, 47, 48)]
    elif case == "b":
        bad = [word_bits(B, magic=m) for m in MAGIC_VALUES if m != CONFIG_MAGIC]
        assert len(bad) == 15
    elif case == "c":
        bad = [word_bits(B, reserved=1), word_bits(C, reserved=1)]
    elif case.startswith("d"):
        w = word_bits(B)  # W: valid, not the default, not A
        first = _d_discarded(case[2:], w)
        assert first[-1] == w[0] and not expected_value(first)[0]
        bad = [first, w[1:]]
        # The last 24 bits shifted in over both transfers form W.
        assert (first + bad[1])[-CONFIG_WORD_BITS:] == w
    else:
        w = word_bits(B)
        bad = [word_bits(C) + word_bits(C)[:8] + w]
        assert len(bad[0]) == 24 + 32 and bad[0][-CONFIG_WORD_BITS:] == w
    assert expected_value(word_bits(B)) == (True, B) and B not in (A, DEFAULT)
    spi = Spi()
    r_a = spi.word(word_bits(A))
    for bits in bad:
        spi.word(bits)  # directly one after the other, MIN_PHASE cycles apart
    obs, results = run(spi, tc)
    assert [acc for _, _, acc, _ in results] == [True] + [False] * len(bad)
    assert [b for _, b, _, _ in results[1:]] == bad
    for n in range(r_a + 4, len(spi.cycles) + 1):
        assert unpack_config(obs[n]) == A, f"{tc}: config = {unpack_config(obs[n])} in cycle {n}"


# --------------------------------------------------------------------------
# TC-CFG-05
# --------------------------------------------------------------------------

def test_tc_cfg_05_update_timing():
    """TC-CFG-05: SCK phases of 4 cycles; config unchanged up to and including r,
    one change in r + 1 … r + 4, unchanged afterwards up to r + 20."""
    tc = "TC-CFG-05"
    spi = Spi()
    words = [A, B, C, dict(DEFAULT), A]
    marks = []
    for w in words:
        fall = spi.n
        r = spi.word(word_bits(w), gap=21)
        marks.append((fall, r, w))
    obs, _ = run(spi, tc)
    old = DEFAULT
    for fall, r, w in marks:
        for n in range(fall, r + 1):
            assert unpack_config(obs[n]) == old, f"{tc}: changed before r = {r}, cycle {n}"
        window = [unpack_config(obs[n]) for n in range(r, r + 5)]
        changes = sum(1 for x, y in zip(window, window[1:]) if x != y)
        assert changes == 1, f"{tc}: {changes} changes in r … r + 4 (r = {r}): {window}"
        for n in range(r + 4, r + 21):
            assert unpack_config(obs[n]) == w, f"{tc}: config in cycle {n} (r = {r})"
        old = w


# --------------------------------------------------------------------------
# TC-CFG-06
# --------------------------------------------------------------------------

def test_tc_cfg_06_sck_while_cs_inactive():
    """TC-CFG-06: 30 SCK edges with random mosi while cs_n = 1, then a valid word: accepted."""
    tc = "TC-CFG-06"
    rng = random.Random(6)
    spi = Spi()
    spi.sck_noise(30, rng)
    spi.idle(MIN_PHASE)
    r = spi.word(word_bits(B))
    obs, results = run(spi, tc)
    assert [(rr, acc, v) for rr, _, acc, v in results] == [(r, True, B)]
    assert final(obs) == B


# --------------------------------------------------------------------------
# TC-CFG-07
# --------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["a_4", "b_1000", "c_random"])
def test_tc_cfg_07_phase_lengths(case):
    """TC-CFG-07: words with SCK phases of (a) exactly 4, (b) 1 000, (c) random
    4–40 cycles: update rule in each case."""
    tc = f"TC-CFG-07{case[0]}"
    rng = random.Random(7)
    phase = {"a_4": _fixed(MIN_PHASE), "b_1000": _fixed(1000),
             "c_random": lambda: rng.randint(MIN_PHASE, 40)}[case]
    words = [A, B] if case == "b_1000" else [A, B, C, cfg(5, 63, 15, 0), cfg(100, 1, 0, 3)]
    spi = Spi(phase=phase)
    rs = [spi.word(word_bits(w)) for w in words]
    obs, results = run(spi, tc)
    assert [(r, acc, v) for r, _, acc, v in results] == [(r, True, w) for r, w in zip(rs, words)]
    assert final(obs) == words[-1]


# --------------------------------------------------------------------------
# TC-CFG-08
# --------------------------------------------------------------------------

def test_tc_cfg_08_consecutive_words():
    """TC-CFG-08: two accepted words 4 cycles apart, then an accepted and a discarded word."""
    tc = "TC-CFG-08"
    spi = Spi()
    r1 = spi.word(word_bits(A), gap=MIN_PHASE)
    r2 = spi.word(word_bits(B), gap=MIN_PHASE)
    r3 = spi.word(word_bits(C), gap=MIN_PHASE)
    r4 = spi.word(word_bits(A, magic=CONFIG_MAGIC ^ 1), gap=MIN_PHASE)
    assert r2 - r1 > MIN_PHASE  # r2 is after a whole word
    obs, results = run(spi, tc)
    assert [(r, acc, v) for r, _, acc, v in results] == [
        (r1, True, A), (r2, True, B), (r3, True, C), (r4, False, None)]
    assert unpack_config(obs[r2 - 1]) == A and unpack_config(obs[r2]) == A
    assert unpack_config(obs[r3]) == B
    for n in range(r3 + 4, len(spi.cycles) + 1):
        assert unpack_config(obs[n]) == C, f"{tc}: config in cycle {n}"


# --------------------------------------------------------------------------
# TC-CFG-09
# --------------------------------------------------------------------------

def test_tc_cfg_09_reset_during_word():
    """TC-CFG-09: reset after 12 bits of a word, then the remaining 12 bits and the
    rise of cs_n: default from the reset on (a 12-bit word is discarded)."""
    tc = "TC-CFG-09"
    spi = Spi()
    spi.word(word_bits(A))  # accepted first, so that the reset is visible
    bits = word_bits(B)
    spi.select(bits[0])
    spi.send(bits[:12], next_bit=bits[12])
    r0 = spi.n
    spi.reset(5)
    spi.append(0, bits[12], 0, k=MIN_PHASE)  # sck low after release
    spi.send(bits[12:])
    spi.deselect()
    obs, results = run(spi, tc)
    assert unpack_config(obs[r0 - 1]) == A, f"{tc}: precondition, first word not taken"
    assert [(acc, len(b)) for _, b, acc, _ in results] == [(True, 24), (False, 12)]
    _all_default(obs, r0, len(spi.cycles), tc)
