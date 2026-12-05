# SPDX-License-Identifier: Apache-2.0
"""Pins of ``Top`` for the test cases of areas TOP and SAFE (issue #47).

A test describes the input pins with a :class:`Run` and gets the output pins as
a :class:`Pins` object: every change of the output pins, checked against the
pin checks P1–P4 of the conventions (docs/test_cases.md, area TOP) and turned
into what the pins show (latched words of the 74HCT595 model, LED, debug
strobes). Expected values come from the catalogue, never from the
implementation.

This module is plain Python (``siggen`` and ``timing.py`` only), so that both
benches use it: ``top_bench.py`` runs the Verilog exported from ``Top`` in
Icarus Verilog (pytest), and ``test/test.py`` runs the RTL of ``src/`` and the
gate-level netlist through cocotb (TC-TOP-16), where Amaranth is not installed.

Cycles: one cycle is 0.5 µs. Cycle c of the bench ends with rising clock edge c
and is counted from the start of the simulation. The bench sets the inputs for
cycle c a quarter period after edge c − 1 and reads the outputs of cycle c a
quarter period before edge c (conventions of area TOP).
"""

from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from siggen import dcc
from weichendekoder import timing

# --- Constants of the conventions ----------------------------------------------

#: One clock cycle in ns (D-011).
CYCLE_NS = 500
#: Cycles per millisecond, the period of ``tick_1ms`` (D-031).
MS = 1_000_000 // CYCLE_NS
#: Test limit for a change caused by a packet (conventions, Delay).
L = 200
#: ``SR_TRANSFER_CYCLES_MAX`` (D-023, D-041).
SRT = timing.SR_TRANSFER_CYCLES_MAX
#: Cycles from the first cycle with ``rst_n`` = 1 to cycle 1 of the
#: conventions, the first cycle after the release of the reset of ``sync``.
#: OPEN (question to Prof. Keil, issue #47): D-008 says only "released
#: synchronously". 2 is the release by Amaranth's ``ResetSynchronizer`` with
#: its default of two stages, which the docstring of ``Top`` names. Only the
#: phase of ``tick_1ms`` at the pins depends on it (TC-TOP-03 (a)).
RELEASE = 2
#: Constant level between packets (conventions, Packets).
GAP_CYCLES = 2_500_000 // CYCLE_NS
#: SCK phase at ``SPI_SCK_MAX_HZ`` = 250 kHz (D-025): 4 cycles.
SPI_PHASE = timing.F_CLK_HZ // timing.SPI_SCK_MAX_HZ // 2

#: Edge lists of the MS2 captures (tests/captures/README.md).
CAPTURES = Path(__file__).resolve().parent.parent / "captures"
#: Magic of the configuration word (D-017; conventions, SPI words).
CONFIG_MAGIC = 0b1101
# Pins (ARCHITECTURE.md 5.3).
SR_DATA, SR_CLK, SR_LATCH, LED = 0, 1, 2, 3
MM_ENABLE, DBG_BIT, DBG_OK, DBG_ERR, UART_TX, SCK, MOSI, CS = range(8)
#: Expected ``uio_oe`` (P4).
UIO_OE = 0b0001_1110

# --- Commands ------------------------------------------------------------------


def address(t, dcc_offset=0):
    """Packet address A of turnout t (conventions, Packets; D-033 item 1)."""
    return (t + 4) % 2048 if dcc_offset == 0 else t


def on(t, p, dcc_offset=0):
    """Bytes of ``on(t, p)``: basic accessory packet with D = 1 and R = p."""
    return dcc.basic_accessory(address(t, dcc_offset), 1, p)


def off(t, p, dcc_offset=0):
    """Bytes of ``off(t, p)``: the same with D = 0."""
    return dcc.basic_accessory(address(t, dcc_offset), 0, p)


#: ``reset`` (D-012) and ``idle`` without the checksum, which siggen adds.
RESET_PACKET = dcc.RESET
IDLE_PACKET = dcc.IDLE


def coil(t, p, block=0):
    """Coil k = 2i + p switched by ``on(8b + i, p)`` (conventions, Coils), or
    None for a turnout outside block b."""
    if t // 8 != block:
        return None
    return 2 * (t % 8) + p


def cfg_word(pulse_len, repeat_window, glitch_cycles, led_mode, *, magic=CONFIG_MAGIC, reserved=0):
    """The 24-bit configuration word (D-017; ``interfaces.ConfigWord``)."""
    return (
        (magic << 20)
        | (pulse_len << 13)
        | (repeat_window << 7)
        | (glitch_cycles << 3)
        | (led_mode << 1)
        | reserved
    )


def word_bits(word, n=24):
    """The first n bits of ``word`` on the wire, bit 23 first; for n > 24 the
    bits after the word are 0."""
    bits = [(word >> (23 - i)) & 1 for i in range(24)]
    return (bits + [0] * n)[:n]


# --- Input pins ------------------------------------------------------------------


class Run:
    """The input pins of one simulation run, built step by step.

    The run starts with ``reset`` cycles of reset (``rst_n`` = 0 from the
    start), then ``settle_ms`` without signal. ``now`` is the next free cycle;
    every step appends at ``now``. All other inputs are at the defaults of the
    conventions unless a step changes them: block 0, ``dcc_offset`` 0,
    ``mm_enable`` 0, CS high, ``ena`` 1 (conventions, Time and start).

    The track signal comes from ``siggen``. Its levels reach ``ui_in[0]`` as
    through the optocoupler, inverted (``siggen`` mapping ACTIVE_LOW); with
    ``inverted`` = True the track signal itself is inverted first, so that
    ``ui_in[0]`` equals its level (conventions, Track input). "No signal" is
    ``ui_in[0]`` = 1.
    """

    def __init__(self, *, inverted=False, block=0, dcc_offset=0, mm_enable=0, reset=10, settle_ms=1):
        self.inverted = inverted
        self.changes = {
            1: {
                "track": 1,
                "dcc_offset": dcc_offset,
                "block": block,
                "mm_enable": mm_enable,
                "sck": 0,
                "mosi": 0,
                "cs": 1,
                "rst_n": 0,
                "clk": 1,
            }
        }
        #: Cycles with ``rst_n`` = 0, as (first, last) pairs.
        self.resets = [(1, reset)]
        self.set(reset + 1, rst_n=1)
        self.now = reset + 1 + round(settle_ms * MS)
        self.last = None  # track level of the last piece of signal, kept across no signal

    def set(self, cycle, **values):
        """Change input pins from ``cycle`` on."""
        assert cycle >= 1
        self.changes.setdefault(cycle, {}).update(values)

    def goto(self, cycle):
        """Move ``now``, also backwards, e.g. to put a stimulus into a reset."""
        self.now = cycle

    # Reset and time ----------------------------------------------------------

    def in_reset(self, cycle):
        """True while ``rst_n`` = 0 and up to cycle 1 after its release."""
        return any(a <= cycle <= b + RELEASE for a, b in self.resets)

    def cycle1(self, cycle):
        """Cycle 1 of the conventions for the last reset before ``cycle``."""
        return max(b + RELEASE + 1 for a, b in self.resets if b + RELEASE + 1 <= cycle)

    def tick_after(self, cycle, n=1):
        """The n-th cycle with ``tick_1ms`` strictly after ``cycle``: cycles
        2000 j counted from cycle 1 (D-031)."""
        t0 = self.cycle1(cycle) - 1
        return t0 + ((cycle - t0) // MS + n) * MS

    def is_tick(self, cycle):
        return (cycle - (self.cycle1(cycle) - 1)) % MS == 0

    def reset(self, length, *, at=None, wait_ms=1):
        """``rst_n`` = 0 for ``length`` cycles, from ``at`` or ``now``; without
        ``at``, no signal meanwhile and ``wait_ms`` afterwards."""
        start = self.now if at is None else at
        self.set(start, rst_n=0)
        self.set(start + length, rst_n=1)
        self.resets.append((start, start + length - 1))
        self.resets.sort()
        if at is None:
            self.until(start + length)
            self.wait_ms(wait_ms)

    def stop_clock(self, at, cycles):
        """No rising clock edge at the end of cycles ``at`` … ``at + cycles − 1``."""
        self.set(at, clk=0)
        self.set(at + cycles, clk=1)

    # Track -----------------------------------------------------------------

    def _pin(self, level):
        return level if self.inverted else 1 - level

    def track_pin(self):
        """``ui_in[0]`` during the last piece of signal."""
        return self._pin(self.last)

    def first_edge(self, cycle):
        """The first cycle from ``cycle`` on in which ``ui_in[0]`` differs from
        the cycle before, or None. A piece of signal whose first half bit has
        the level before it starts with its first edge only there (area DCC,
        Attribution)."""
        level = None
        for c in sorted(k for k in self.changes if "track" in self.changes[k]):
            value = self.changes[c]["track"]
            if c >= cycle and level is not None and value != level:
                return c
            level = value
        return None

    def _first_level(self):
        """Track level of the next piece of signal: opposite to the last level
        of the signal, also after a time without signal; the first piece starts
        with level 1, as ``siggen`` generates it. So the levels are the same in
        both polarities and only their mapping to ``ui_in[0]`` differs: as
        generated, the first piece starts with ``ui_in[0]`` = 0; inverted, its
        first half bit has ``ui_in[0]`` = 1, as without signal, and the first
        edge comes at its end."""
        return 1 if self.last is None else 1 - self.last

    def _segments(self, segments):
        """Append (track level, duration in ns) at ``now``, edges rounded to
        the nearest clock edge."""
        start, t_ns = self.now, 0
        for level, duration_ns in segments:
            self.set(start + round(t_ns / CYCLE_NS), track=self._pin(level))
            t_ns += duration_ns
            self.last = level
        self.now = start + round(t_ns / CYCLE_NS)

    def wave(self, waveform):
        """Append a ``siggen`` waveform (track levels)."""
        self._segments((s.level, s.duration_ns) for s in waveform.segments)

    def packet(self, data, *, gap=True, transform=None, **kwargs):
        """A DCC packet (``siggen.dcc.packet_waveform``), starting with the
        level opposite to the last one; with ``gap`` followed by 2.5 ms of
        constant level, whose first edge closes the end bit. ``transform``
        may change the waveform, e.g. add a glitch. Returns the end of the
        packet: the cycle in which that edge is at ``ui_in[0]``."""
        waveform = dcc.packet_waveform(data, start_level=self._first_level(), **kwargs)
        self.wave(waveform if transform is None else transform(waveform))
        end = self.now
        if gap:
            self.gap()
        return end

    def ms2(self, data, copies):
        """A command as the MS2 sends it: ``copies`` packets (4 for activate,
        2 for off, ``docs/protocols.md`` 2.6). Returns the end of each."""
        return [self.packet(data) for _ in range(copies)]

    def bits(self, bits, **kwargs):
        """Raw DCC bits (``siggen.dcc.bits_waveform``)."""
        self.wave(dcc.bits_waveform(bits, start_level=self._first_level(), **kwargs))
        return self.now

    def gap(self, cycles=GAP_CYCLES):
        """Constant level opposite to the last one."""
        self._segments([(self._first_level(), cycles * CYCLE_NS)])

    def no_signal(self, cycles):
        """``ui_in[0]`` = 1 for ``cycles``."""
        self.set(self.now, track=1)
        self.now += cycles

    def wait_ms(self, ms):
        self.no_signal(round(ms * MS))

    def hold_pin(self, value, cycles):
        """``ui_in[0]`` = ``value`` for ``cycles``, whatever the polarity: the
        track signal stops (1: no voltage, as no signal)."""
        self.set(self.now, track=value)
        self.now += cycles

    def capture(self, name, *, from_ms=0):
        """Replay an edge list of ``tests/captures`` from ``from_ms`` to its
        end. Its levels are track levels (mapped as the generated signal), and
        ``Z`` (no voltage) is ``ui_in[0]`` = 1 (conventions, Track input).
        Edges are rounded to the nearest clock edge. The level after the
        replay counts as the last level of the signal."""
        rows, meta = [], {}
        for line in (CAPTURES / name).read_text().splitlines():
            if line.startswith("#"):
                key, _, value = line[1:].partition(":")
                meta[key.strip()] = value.strip()
            elif not line.startswith("time_ns"):
                t, level = line.split(",")
                rows.append((int(t), level))
        end_ns = int(meta["samples"]) * int(meta["sample_interval_ns"])
        start_ns = from_ms * 1_000_000
        before = [r for r in rows if r[0] <= start_ns]
        rows = [(start_ns, before[-1][1])] + [r for r in rows if start_ns < r[0] < end_ns]
        base = self.now
        for t, level in rows:
            pin = 1 if level == "Z" else self._pin(int(level))
            self.set(base + round((t - start_ns) / CYCLE_NS), track=pin)
            if level != "Z":
                self.last = int(level)
        self.now = base + round((end_ns - start_ns) / CYCLE_NS)

    def until(self, cycle):
        """No signal up to ``cycle`` (exclusive)."""
        assert cycle >= self.now, (cycle, self.now)
        self.no_signal(cycle - self.now)

    # SPI -----------------------------------------------------------------------

    def spi(self, bits, *, phase=SPI_PHASE, at=None):
        """An SPI word as the RP2350 sends it: mode 0, MSB first, CS low for the
        word, ``phase`` cycles per SCK phase, CS high ``phase`` cycles after the
        last falling edge of SCK (conventions, SPI words). From ``at``, or from
        ``now`` with no signal meanwhile. Returns the first cycle with CS high."""
        start = self.now if at is None else at
        self.set(start, cs=0)
        t = start
        for value in bits:
            self.set(t, mosi=value, sck=0)
            self.set(t + phase, sck=1)
            t += 2 * phase
        self.set(t, sck=0, mosi=0)
        self.set(t + phase, cs=1)
        end = t + phase
        if at is None:
            self.until(end + 1)
        return end

    def cfg(self, pulse_len, repeat_window, glitch_cycles, led_mode, *, wait_ms=1, **kwargs):
        """``cfg(...)`` of the conventions, then ``wait_ms`` without signal."""
        word = cfg_word(pulse_len, repeat_window, glitch_cycles, led_mode)
        end = self.spi(word_bits(word), **kwargs)
        if kwargs.get("at") is None:
            self.wait_ms(wait_ms)
        return end

    # Output --------------------------------------------------------------------

    def lines(self, length):
        """The stimulus file: the number of cycles, then the full input state
        at every change."""
        state = {}
        out = [str(length)]
        for cycle in sorted(self.changes):
            if cycle > length:
                break
            state.update(self.changes[cycle])
            ui = state["track"] | (state["dcc_offset"] << 1) | (state["block"] << 2)
            uio = state["mm_enable"] | (state["sck"] << SCK) | (state["mosi"] << MOSI) | (state["cs"] << CS)
            out.append(f"{cycle} {ui:02x} {uio:02x} {state['rst_n']} {state['clk']}")
        return "\n".join(out) + "\n"


# --- What the pins show ------------------------------------------------------------


def bit(value, n):
    return (value >> n) & 1


def ones(value):
    return bin(value).count("1")


@dataclass
class Latch:
    """A rising edge of ``sr_latch`` and the word Q after it."""

    cycle: int
    q: int


class Pins:
    """The output pins of one run.

    ``changes``: (cycle, ``uo_out``, ``uio_out``, ``uio_oe``) at every change,
    the first in cycle 1. ``latches``: every rising edge of ``sr_latch`` with
    the word Q of the 74HCT595 model after it (conventions, Shift register
    model). ``violations``: every breach of the pin checks P1–P4, as text.
    """

    def __init__(self, changes, run, length):
        assert changes and changes[0][0] == 1
        self.changes = changes
        self.run = run
        self.length = length
        self._cycles = [c[0] for c in changes]
        self.latches = []
        self.violations = []
        self._model()

    # Values per cycle ---------------------------------------------------------

    def at(self, cycle):
        """(``uo_out``, ``uio_out``, ``uio_oe``) in ``cycle``."""
        return self.changes[bisect_right(self._cycles, cycle) - 1][1:]

    def uo(self, cycle):
        return self.at(cycle)[0]

    def uio(self, cycle):
        return self.at(cycle)[1]

    def direct(self, cycle):
        """``uo_out[7:4]``: the direct pins of coils 0–3."""
        return self.uo(cycle) >> 4

    def led(self, cycle):
        return bit(self.uo(cycle), LED)

    # Shift register model and P1–P4 ----------------------------------------------

    def _bad(self, cycle, text):
        self.violations.append(f"cycle {cycle}: {text}")

    def _model(self):
        """Runs the 74HCT595 model over every change and checks P1–P4. Besides
        the changes, the first and the last cycle of every reset are looked at,
        so that a reset without any output change is seen as well."""
        run = self.run
        events = set(self._cycles)
        for a, b in run.resets:
            events.update((a, b + RELEASE + 1))
        reg = 0  # shift register, bit 0 = QA of the first 595
        q = None  # 595 outputs, unknown until the first latch (ARCHITECTURE.md 3)
        latched = False  # a latch since the last reset
        prev = None
        for cycle in sorted(e for e in events if 1 <= e <= self.length):
            uo, _uio, oe = self.at(cycle)
            in_reset = run.in_reset(cycle)
            if oe != UIO_OE:
                self._bad(cycle, f"P4: uio_oe = {oe:08b}")
            if in_reset:
                latched = False
            if prev is not None:
                if not bit(prev, SR_CLK) and bit(uo, SR_CLK):
                    reg = ((reg << 1) | bit(uo, SR_DATA)) & 0xFFFF
                latch_rise = not bit(prev, SR_LATCH) and bit(uo, SR_LATCH)
                if latch_rise:
                    q = reg
                    self.latches.append(Latch(cycle, q))
                    latched = latched or not in_reset
                if bit(uo, SR_DATA) != bit(prev, SR_DATA) and bit(uo, SR_CLK):
                    self._bad(cycle, "P2: sr_data changes into a cycle with sr_clk high")
                if (uo >> 4) != (prev >> 4) and not latch_rise and not in_reset:
                    self._bad(cycle, f"P1: uo_out[7:4] changes to {uo >> 4:04b} without a latch")
            if bit(uo, SR_LATCH):
                if bit(uo, SR_CLK):
                    self._bad(cycle, "P2: sr_clk high while sr_latch is high")
                if cycle < self.length and bit(self.uo(cycle + 1), SR_LATCH):
                    self._bad(cycle, "P2: sr_latch high in two consecutive cycles")
            direct = uo >> 4
            if latched and direct != q & 0xF:
                self._bad(cycle, f"P1: uo_out[7:4] = {direct:04b}, but Q = {q:016b}")
            if not latched and direct:
                self._bad(cycle, f"P1: uo_out[7:4] = {direct:04b} before the first latch")
            if q is not None and ones(q) > 1:
                self._bad(cycle, f"P3: Q = {q:016b}")
            if ones(direct) > 1:
                self._bad(cycle, f"P3: uo_out[7:4] = {direct:04b}")
            prev = uo

    def check(self):
        """Fail with the first breaches of P1–P4."""
        assert not self.violations, f"{len(self.violations)} breaches of P1–P4, first: {self.violations[:5]}"

    # Derived views -----------------------------------------------------------------

    def latches_in(self, first, last=None):
        """Latches in cycles ``first`` … ``last`` (default: to the end)."""
        last = self.length if last is None else last
        return [x for x in self.latches if first <= x.cycle <= last]

    def q_at(self, cycle):
        """Q in ``cycle`` (None before the first latch)."""
        q = None
        for x in self.latches:
            if x.cycle > cycle:
                break
            q = x.q
        return q

    def q_changes(self):
        """(cycle, Q) for the first latch and every latch that changes Q."""
        out = []
        for x in self.latches:
            if not out or x.q != out[-1][1]:
                out.append((x.cycle, x.q))
        return out

    def on_times(self, k):
        """On times of coil k at the pins: (latch that shows it, latch that no
        longer shows it, or None), conventions (Pulse duration at the pins)."""
        out, start = [], None
        for cycle, q in self.q_changes():
            if bit(q, k) and start is None:
                start = cycle
            elif not bit(q, k) and start is not None:
                out.append((start, cycle))
                start = None
        if start is not None:
            out.append((start, None))
        return out

    def coils_on(self):
        """Every coil that is on at the pins at some time."""
        return sorted({k for _c, q in self.q_changes() for k in range(16) if bit(q, k)})

    def _runs(self, value_of):
        """(first, last) cycles of every stretch in which ``value_of(uo, uio)``
        is 1; last is None if it lasts to the end."""
        runs, start, state = [], None, 0
        for cycle, uo, uio, _oe in self.changes:
            value = value_of(uo, uio)
            if value and not state:
                start = cycle
            elif not value and state:
                runs.append((start, cycle - 1))
            state = value
        if state:
            runs.append((start, None))
        return runs

    def strobes(self, n):
        """Stretches with ``uio_out[n]`` = 1."""
        return self._runs(lambda _uo, uio: bit(uio, n))

    def led_times(self):
        """Stretches with the LED (``uo_out[3]``) on."""
        return self._runs(lambda uo, _uio: bit(uo, LED))
