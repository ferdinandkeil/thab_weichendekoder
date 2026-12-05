# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``DiagUart`` (issue #62).

Test cases: TC-UART-01 to TC-UART-10 (docs/test_cases.md, section UART).

``DiagUart`` is treated as a black box: the testbench drives only its
signature inputs ``coil_diag``, ``dcc_diag`` and ``mm_diag`` (``valid`` and
``payload``) and the reset of the ``sync`` domain, and observes only ``tx``.
Every expected value comes from the catalogue (area UART and its
conventions), from D-049 and from ``timing.py``, never from a simulation run.

Counting convention (catalogue, areas TICK and UART): cycle 1 is the first
cycle after the release of the initial reset; the value of ``tx`` "in cycle
n" is the value read before the n-th ``tick()``. An input "has ``valid`` = 1
in cycle n" if it is 1 when the n-th ``tick()`` happens. Cycles of the
initial reset are numbered 1 - INITIAL_RESET_CYCLES … 0. Cycles after a later
reset are counted on without restarting, so every run has one numbering.

Expected waveform of a line taken in cycle k (catalogue, conventions): the 9
characters of D-049 in ASCII, each as start bit 0, 8 data bits least
significant first, stop bit 1; bit j of the line (j = 0 … 89) is on ``tx`` in
cycles k + 1 + j · B to k + (j + 1) · B, B = ``UART_BIT_CYCLES``, L = 90 · B.
"Exactly one line" is checked as: ``tx`` equals this waveform in its cycles
and 1 in every other observed cycle.

TC-UART-10 uses a separate 8N1 receiver model that knows only ``UART_BAUD``
and ``F_CLK_HZ`` (not B and not the waveform helper above).

Driver: the outputs are sampled at every rising clock edge with the values
just before the edge, which is the value read before the n-th ``tick()``.
``test_tc_uart_sampling_matches_convention`` checks this against a literal
loop "set inputs, read, ``tick()``".
"""

import pytest
from amaranth.hdl import ClockDomain, Elaboratable, Module, Shape
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing as T
from weichendekoder.diag_uart import DiagUart
from weichendekoder.interfaces import DiagEvent, DiagKind, Protocol

# --------------------------------------------------------------------------
# Constants, all from timing.py and interfaces.py
# --------------------------------------------------------------------------

#: Clock cycles per bit (catalogue: B).
B = T.UART_BIT_CYCLES
#: Bits of one line: 9 characters of 10 bits (D-049).
LINE_BITS = 9 * 10
#: Clock cycles of one line (catalogue: L).
L = LINE_BITS * B

CLK_PERIOD = 1 / T.F_CLK_HZ
#: Reset before cycle 1 in every run; 10 cycles as in TC-UART-01.
INITIAL_RESET_CYCLES = 10

DCC = Protocol.DCC.value
MM = Protocol.MM.value
PACKET_OK = DiagKind.PACKET_OK.value
CHECKSUM_ERR = DiagKind.CHECKSUM_ERR.value
COIL_TIMEOUT = DiagKind.COIL_TIMEOUT.value

_EV = data.Layout.cast(DiagEvent)

#: The three inputs, in the order of their priority (D-021), with the source
#: letter of D-049.
SOURCES = ("C", "D", "M")
_PORTS = {"C": "coil_diag", "D": "dcc_diag", "M": "mm_diag"}

def pack_event(kind, proto, data_):
    """Raw value of a ``DiagEvent``; ``kind`` as a raw 4-bit value."""
    fields = dict(kind=kind, proto=proto, data=data_)
    value = 0
    for name, v in fields.items():
        width = Shape.cast(_EV[name].shape).width
        assert 0 <= v < 2 ** width, (name, v)
        value |= v << _EV[name].offset
    return value


# --------------------------------------------------------------------------
# Expected waveform (catalogue conventions, D-049)
# --------------------------------------------------------------------------

def line_text(source, kind, data_):
    """The 9 characters of D-049: source, kind as one hex digit, space, data
    as four upper-case hex digits, most significant first, CR, LF."""
    assert source in SOURCES
    return f"{source}{kind:X} {data_:04X}\r\n"


def line_bits(text):
    """The 90 bits of a line on ``tx``: per character start bit 0, 8 data bits
    from the least significant up, stop bit 1."""
    assert len(text) == 9, text
    bits = []
    for ch in text:
        code = ord(ch)
        assert code < 0x80
        bits.append(0)
        bits.extend((code >> i) & 1 for i in range(8))
        bits.append(1)
    assert len(bits) == LINE_BITS
    return bits


def expected_tx(first, last, lines):
    """Expected ``tx`` for cycles ``first`` … ``last`` as a dict.

    ``lines``: list of (k, text), the cycle in which each line is taken and
    its 9 characters. Bit j is on ``tx`` in cycles k + 1 + j · B to
    k + (j + 1) · B; ``tx`` is 1 in every other cycle. Value per cycle:
    (tx, description) for readable failure messages.
    """
    exp = {n: (1, "idle") for n in range(first, last + 1)}
    for k, text in lines:
        for j, bit in enumerate(line_bits(text)):
            char, pos = divmod(j, 10)
            what = ("start bit" if pos == 0 else "stop bit" if pos == 9 else f"data bit {pos - 1}")
            for n in range(k + 1 + j * B, k + (j + 1) * B + 1):
                assert n in exp and exp[n][1] == "idle", f"overlapping lines in cycle {n}"
                exp[n] = (bit, f"line {text!r} taken in {k}, char {char} {text[char]!r}, {what}")
    return exp


def check_tx(res, exp, tc, skip=()):
    """Compare recorded ``tx`` with ``expected_tx``; report the first mismatch.

    ``skip``: cycles in which the catalogue leaves ``tx`` open."""
    for n in sorted(exp):
        if n in skip:
            continue
        want, what = exp[n]
        got = res.tx[n]
        assert got == want, f"{tc}: tx = {got} in cycle {n}, expected {want} ({what})"


# --------------------------------------------------------------------------
# 8N1 receiver model for TC-UART-10: knows only UART_BAUD and F_CLK_HZ
# --------------------------------------------------------------------------

def uart_receive(samples, baud=None, f_clk=None):
    """Decode ``samples`` (``tx`` per clock cycle, index 0 = first cycle) as 8N1.

    A character starts at a falling edge (1 → 0) while idle. Bit i of the
    frame (0 = start, 1 … 8 = data from the least significant up, 9 = stop)
    is sampled in the middle of its bit time, measured from that edge:
    edge + (i + 0.5) · F_CLK_HZ / UART_BAUD, rounded down to a whole cycle.
    The start bit must still be 0 there and the stop bit must be 1, otherwise
    it is a framing error. After the middle of the stop bit the receiver is
    idle and waits for the next falling edge.

    Returns (text, errors): the decoded characters and a list of
    (cycle index, message).
    """
    baud = T.UART_BAUD if baud is None else baud
    f_clk = T.F_CLK_HZ if f_clk is None else f_clk
    period = f_clk / baud
    text, errors = [], []
    n = 1
    end = len(samples)
    while n < end:
        if not (samples[n - 1] == 1 and samples[n] == 0):
            n += 1
            continue
        edge = n
        frame = []
        for i in range(10):
            t = edge + int((i + 0.5) * period)
            if t >= end:
                errors.append((edge, "frame cut off at the end of the samples"))
                return "".join(text), errors
            frame.append(samples[t])
        if frame[0] != 0:
            errors.append((edge, "start bit not 0 in its middle"))
        if frame[9] != 1:
            errors.append((edge, "framing error: stop bit 0"))
        text.append(chr(sum(b << i for i, b in enumerate(frame[1:9]))))
        n = edge + int(9.5 * period) + 1
    return "".join(text), errors


def gen_8n1(text, baud, f_clk, idle_before=50, gaps=None, idle_after=50, stop_bits=None):
    """Test-only waveform generator for the receiver model, independent of B.

    Each character starts after the given gap (in seconds · f_clk, i.e. a
    real number of cycles) and every bit boundary is at
    start + j · f_clk / baud, so the bit length is the exact real one.
    ``stop_bits``: optional list of stop bit values per character.
    """
    period = f_clk / baud
    gaps = gaps or [0.0] * len(text)
    stop_bits = stop_bits or [1] * len(text)
    events = []  # (start time in cycles, bits)
    t = float(idle_before)
    for ch, gap, stop in zip(text, gaps, stop_bits):
        t += gap
        code = ord(ch)
        bits = [0] + [(code >> i) & 1 for i in range(8)] + [stop]
        events.append((t, bits))
        t += 10 * period
    total = int(t + idle_after)
    out = bytearray([1]) * total
    for start, bits in events:
        for n in range(int(start), int(start + 10 * period) + 1):
            if n < start:
                continue
            j = int((n - start) / period)
            if j < 10:
                out[n] = bits[j]
    return out


# --------------------------------------------------------------------------
# Harness and driver
# --------------------------------------------------------------------------

class _Harness(Elaboratable):
    """DiagUart with an explicit ``sync`` domain whose reset the test drives,
    asynchronously asserted (D-008)."""

    def __init__(self):
        self.cd_sync = ClockDomain("sync", async_reset=True)
        self.dut = DiagUart()

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = self.cd_sync
        m.submodules.dut = self.dut
        return m


class Stim:
    """Inputs of cycles 1 - INITIAL_RESET_CYCLES … ``length``.

    ``events``: dict cycle -> dict source letter -> raw ``DiagEvent``; the
    input of that source has ``valid`` = 1 in that cycle only. ``rst``: set
    of cycles ≥ 1 with reset active (the initial reset is always there).
    """

    def __init__(self, length):
        self.length = length
        self.events = {}
        self.rst = set()

    def offer(self, n, source, kind, proto, data_):
        self.events.setdefault(n, {})[source] = pack_event(kind, proto, data_)
        return self

    def inputs(self, n):
        rst = 1 if n <= 0 or n in self.rst else 0
        ev = self.events.get(n, {})
        return (rst,) + tuple(ev.get(s) for s in SOURCES)


class Result:
    """``tx`` per cycle, ``tx[n]`` for n = 1 - INITIAL_RESET_CYCLES … length."""

    def __init__(self):
        self.tx = {}


_START = (0, None, None, None)


def _apply(ctx, harness, inp, applied):
    """Set the inputs of one cycle; only changed values are written."""
    dut = harness.dut
    if inp[0] != applied[0]:
        ctx.set(harness.cd_sync.rst, inp[0])
    for i, source in enumerate(SOURCES, start=1):
        port = getattr(dut, _PORTS[source])
        if (inp[i] is None) != (applied[i] is None):
            ctx.set(port.valid, int(inp[i] is not None))
        if inp[i] is not None and inp[i] != applied[i]:
            ctx.set(port.payload.as_value(), inp[i])


def simulate(stim, literal=False):
    harness = _Harness()
    sim = Simulator(harness)
    sim.add_clock(CLK_PERIOD, domain="sync")
    res = Result()
    first = 1 - INITIAL_RESET_CYCLES

    async def testbench(ctx):
        applied = _START
        if literal:
            # Literally after the convention: set inputs, read, tick().
            for n in range(first, stim.length + 1):
                inp = stim.inputs(n)
                _apply(ctx, harness, inp, applied)
                applied = inp
                res.tx[n] = ctx.get(harness.dut.tx)
                await ctx.tick()
            return
        n = first
        inp = stim.inputs(n)
        _apply(ctx, harness, inp, applied)
        applied = inp
        # Rising clock edges only, with the values just before the edge (the
        # value read before the n-th tick()). ``ctx.tick()`` is not used because
        # it also wakes on the reset edge that this testbench drives itself.
        async for _clk, tx in ctx.posedge(harness.cd_sync.clk).sample(harness.dut.tx):
            res.tx[n] = tx
            if n == stim.length:
                break
            n += 1
            inp = stim.inputs(n)
            if inp != applied:
                _apply(ctx, harness, inp, applied)
                applied = inp

    sim.add_testbench(testbench)
    sim.run()
    return res


def _first():
    return 1 - INITIAL_RESET_CYCLES


# --------------------------------------------------------------------------
# Checks of the test helpers themselves (no DiagUart involved)
# --------------------------------------------------------------------------

def test_helper_constants():
    """Catalogue and D-049: B = 104 at 19 200 baud and 2 MHz, L = 9 360 cycles."""
    assert T.UART_BAUD == 19_200 and T.F_CLK_HZ == 2_000_000
    assert B == 104
    assert L == 9_360


def test_helper_line_text_matches_d049_examples():
    """D-049 examples and the ASCII codes of the catalogue conventions."""
    assert line_text("D", 0, 0x18A3) == "D0 18A3\r\n"
    assert line_text("D", 0, 0x2000) == "D0 2000\r\n"
    assert line_text("M", 0, 0x0004) == "M0 0004\r\n"
    assert line_text("D", 1, 0x0000) == "D1 0000\r\n"
    assert line_text("C", 4, 0x000F) == "C4 000F\r\n"
    assert line_text("D", 15, 0xABCD) == "DF ABCD\r\n"
    codes = {"C": 0x43, "D": 0x44, "M": 0x4D, " ": 0x20, "\r": 0x0D, "\n": 0x0A,
             "0": 0x30, "9": 0x39, "A": 0x41, "F": 0x46}
    for ch, code in codes.items():
        assert ord(ch) == code


def test_helper_waveform_matches_tc_uart_02():
    """The waveform helper against the literal statements of TC-UART-02."""
    exp = expected_tx(1, 2 * L, [(1, "D0 18A3\r\n")])
    assert exp[1][0] == 1                                   # tx = 1 in cycle 1
    assert all(exp[n][0] == 0 for n in range(2, B + 2))     # start bit: cycles 2 … B + 1
    assert all(exp[n][0] == 0 for n in range(B + 2, 2 * B + 2))  # bit 0 of 0x44
    # The other data bits of 'D' = 0x44 = 0b0100_0100, from bit 1 up.
    for i, bit in enumerate([0, 1, 0, 0, 0, 1, 0], start=1):
        assert all(exp[n][0] == bit for n in range(1 + (1 + i) * B + 1, 1 + (2 + i) * B + 1))
    # Stop bit of 'D' in cycles 1 + 9 B + 1 … 1 + 10 B, start bit of '0' after it.
    assert all(exp[n][0] == 1 for n in range(9 * B + 2, 10 * B + 2))
    assert exp[10 * B + 2][0] == 0
    # The stop bit of LF ends in cycle 1 + L; tx = 1 from L + 2 on.
    assert "stop bit" in exp[1 + L][1] and "'\\n'" in exp[1 + L][1]
    assert exp[1 + L][0] == 1
    assert exp[2 + L][1] == "idle"
    assert all(exp[n][0] == 1 for n in range(L + 2, 2 * L + 1))
    # Exactly 90 · B cycles belong to the line.
    assert sum(1 for v in exp.values() if v[1] != "idle") == L


def test_helper_tc_uart_08_values():
    """TC-UART-08: the data of the cycles 1, L + 2, 2 L + 3, 3 L + 4 at B = 104."""
    takes = [1 + i * (L + 1) for i in range(4)]
    assert takes == [1, L + 2, 2 * L + 3, 3 * L + 4]
    assert [f"{n % 0x10000:04X}" for n in takes] == ["0001", "2492", "4923", "6DB4"]


TC10_TEXT = "C4 000F\r\nD1 0000\r\nM0 0004\r\n"


@pytest.mark.parametrize("deviation", [-0.02, 0.0, 0.02])
def test_helper_receiver_decodes_independent_waveform(deviation):
    """Receiver model against a waveform of the test-only generator, with the
    exact real bit length and with a transmitter 2 % too slow or too fast,
    with and without gaps between characters."""
    baud = T.UART_BAUD * (1 + deviation)
    for gaps in (None, [0.0] + [37.3] * 8 + [0.0] + [1000.0] * 17):
        wave = gen_8n1(TC10_TEXT, baud, T.F_CLK_HZ, gaps=gaps)
        text, errors = uart_receive(wave)
        assert errors == []
        assert text == TC10_TEXT


def test_helper_receiver_reports_framing_error():
    """Receiver model: a stop bit 0 is a framing error."""
    stops = [1] * len(TC10_TEXT)
    stops[3] = 0
    # A character with stop bit 0 followed by a gap, so the next start is an edge.
    wave = gen_8n1(TC10_TEXT, T.UART_BAUD, T.F_CLK_HZ, stop_bits=stops,
                   gaps=[300.0] * len(TC10_TEXT))
    _text, errors = uart_receive(wave)
    assert any("framing" in msg for _n, msg in errors)


def test_helper_receiver_decodes_expected_waveform():
    """Cross-check: the B-based waveform helper and the receiver model agree on
    two lines taken back to back (k and k + L + 1)."""
    exp = expected_tx(1, 3 * L, [(1, "C4 000F\r\n"), (L + 2, "D1 0000\r\n")])
    wave = bytearray(exp[n][0] for n in range(1, 3 * L + 1))
    text, errors = uart_receive(wave)
    assert errors == []
    assert text == "C4 000F\r\nD1 0000\r\n"


def test_tc_uart_sampling_matches_convention():
    """TC-UART-01 to -10 (test method): the sampled ``tx`` equals the value read
    literally before each ``tick()``, for a short run with events on all
    inputs, during a line and a reset in the middle of a line."""
    stim = Stim(3 * B + 40)
    stim.offer(1, "D", PACKET_OK, DCC, 0x18A3)
    stim.offer(5, "C", COIL_TIMEOUT, DCC, 0x0001)
    stim.offer(5, "M", 2, MM, 0x0003)
    stim.rst = set(range(2 * B, 2 * B + 4))
    stim.offer(2 * B + 10, "M", 2, MM, 0x0003)
    fast, literal = simulate(stim), simulate(stim, literal=True)
    assert fast.tx == literal.tx


# --------------------------------------------------------------------------
# TC-UART-01: safe state and idle level
# --------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["a", "b"])
def test_tc_uart_01_idle_after_reset(case):
    """TC-UART-01 (a), (b): reset held for 10 cycles, then 3 L cycles without
    ``valid``; in (b) all three inputs are valid (kind 0, data 0xFFFF) during
    the 10 reset cycles. ``tx`` = 1 in every cycle, no line."""
    tc = f"TC-UART-01 ({case})"
    assert INITIAL_RESET_CYCLES == 10
    stim = Stim(3 * L)
    if case == "b":
        for n in range(_first(), 1):
            for source in SOURCES:
                stim.offer(n, source, 0, DCC, 0xFFFF)
    res = simulate(stim)
    check_tx(res, expected_tx(_first(), 3 * L, []), tc)


# --------------------------------------------------------------------------
# TC-UART-02: waveform of one line, bit by bit
# --------------------------------------------------------------------------

def test_tc_uart_02_waveform_of_one_line():
    """TC-UART-02: event on ``dcc_diag`` in cycle 1 (PACKET_OK, DCC, 0x18A3);
    exactly one line ``D0 18A3`` CR LF taken in cycle 1, observed for 2 L."""
    tc = "TC-UART-02"
    stim = Stim(2 * L).offer(1, "D", PACKET_OK, DCC, 0x18A3)
    res = simulate(stim)
    # The literal statements of the catalogue first, then every cycle.
    assert res.tx[1] == 1, f"{tc}: tx = 0 in cycle 1"
    for n in range(2, B + 2):
        assert res.tx[n] == 0, f"{tc}: start bit of 'D': tx = 1 in cycle {n}"
    for n in range(B + 2, 2 * B + 2):
        assert res.tx[n] == 0, f"{tc}: bit 0 of 0x44: tx = 1 in cycle {n}"
    assert res.tx[1 + L] == 1, f"{tc}: stop bit of LF: tx = 0 in cycle {1 + L}"
    for n in range(L + 2, 2 * L + 1):
        assert res.tx[n] == 1, f"{tc}: tx = 0 in cycle {n} after the line"
    check_tx(res, expected_tx(_first(), 2 * L, [(1, "D0 18A3\r\n")]), tc)


# --------------------------------------------------------------------------
# TC-UART-03, -04: kind and data as hex digits
# --------------------------------------------------------------------------

#: Spacing of events "offered when the module is idle" in TC-UART-03, -04:
#: some idle cycles after the first idle cycle k + L + 1 (D-049), so these
#: cases test only the format; the exact moment is TC-UART-07 (d).
IDLE_GAP = 7


def _series(source, proto, kinds_data):
    """One event per line, each offered IDLE_GAP cycles after the module is idle
    again; returns the list of (k, payload) and the recorded result."""
    takes = []
    k = 1
    for kind, d in kinds_data:
        takes.append((k, kind, d))
        k += L + 1 + IDLE_GAP
    stim = Stim(k + B)
    for k, kind, d in takes:
        stim.offer(k, source, kind, proto, d)
    return takes, simulate(stim)


def test_tc_uart_03_kind_all_16_values():
    """TC-UART-03: 16 events on ``dcc_diag``, kind 0 … 15 (raw), DCC, data 0;
    16 lines D0 0000 … DF 0000 in this order."""
    tc = "TC-UART-03"
    expected = [f"D{digit} 0000\r\n" for digit in "0123456789ABCDEF"]
    takes, res = _series("D", DCC, [(kind, 0) for kind in range(16)])
    lines = [(k, text) for (k, _kind, _d), text in zip(takes, expected)]
    check_tx(res, expected_tx(_first(), max(res.tx), lines), tc)


def test_tc_uart_04_data_four_hex_digits():
    """TC-UART-04: events on ``mm_diag``, kind 0, MM, eight data values; lines
    with the data as four upper-case hex digits, most significant first."""
    tc = "TC-UART-04"
    values = [0x0000, 0xFFFF, 0x0123, 0x4567, 0x89AB, 0xCDEF, 0x8001, 0x2000]
    expected = ["M0 0000", "M0 FFFF", "M0 0123", "M0 4567",
                "M0 89AB", "M0 CDEF", "M0 8001", "M0 2000"]
    takes, res = _series("M", MM, [(0, v) for v in values])
    lines = [(k, text + "\r\n") for (k, _kind, _d), text in zip(takes, expected)]
    check_tx(res, expected_tx(_first(), max(res.tx), lines), tc)


# --------------------------------------------------------------------------
# TC-UART-05: source letter, independent of proto
# --------------------------------------------------------------------------

TC05_EVENTS = {
    "C": (COIL_TIMEOUT, 0x000F, "C4 000F"),
    "D": (CHECKSUM_ERR, 0x0000, "D1 0000"),
    "M": (PACKET_OK, 0x0004, "M0 0004"),
}


@pytest.mark.parametrize("proto", [DCC, MM], ids=["DCC", "MM"])
@pytest.mark.parametrize("source", SOURCES)
def test_tc_uart_05_source_letter(source, proto):
    """TC-UART-05: one event on one input alone, with ``proto`` = DCC and MM;
    the line shows the source letter and is the same for both values."""
    tc = f"TC-UART-05 ({source}, proto {proto})"
    kind, d, text = TC05_EVENTS[source]
    k = 3
    stim = Stim(k + 2 * L).offer(k, source, kind, proto, d)
    res = simulate(stim)
    check_tx(res, expected_tx(_first(), k + 2 * L, [(k, text + "\r\n")]), tc)


# --------------------------------------------------------------------------
# TC-UART-06: priority in the cycle an event is taken
# --------------------------------------------------------------------------

TC06_EVENTS = {"C": (4, 0x0001), "D": (1, 0x0002), "M": (2, 0x0003)}
TC06_LINES = {"C": "C4 0001", "D": "D1 0002", "M": "M2 0003"}
TC06_COMBINATIONS = ["C", "D", "M", "CD", "CM", "DM", "CDM"]


@pytest.mark.parametrize("combination", TC06_COMBINATIONS)
def test_tc_uart_06_priority(combination):
    """TC-UART-06: the inputs in ``combination`` are valid in one cycle k with
    the module idle; exactly one line, from coil before DCC before MM; the
    other events never appear later (observed 3 L after k)."""
    tc = f"TC-UART-06 ({combination})"
    k = 3
    stim = Stim(k + 3 * L)
    for source in combination:
        kind, d = TC06_EVENTS[source]
        stim.offer(k, source, kind, DCC if source != "M" else MM, d)
    winner = "C" if "C" in combination else "D" if "D" in combination else "M"
    res = simulate(stim)
    check_tx(res, expected_tx(_first(), k + 3 * L, [(k, TC06_LINES[winner] + "\r\n")]), tc)


# --------------------------------------------------------------------------
# TC-UART-07: events during a line are discarded; next event right after it
# --------------------------------------------------------------------------

#: Payloads of the further events in (a)-(c), all different from the first.
TC07_OTHER = {"C": (4, 0x00AA), "D": (2, 0x0BBB), "M": (3, 0x0CCC)}


@pytest.mark.parametrize("case", ["a", "b", "c", "d", "e"])
def test_tc_uart_07_events_during_a_line(case):
    """TC-UART-07 (a)-(e): first event on ``dcc_diag`` (kind 0, data 0x0001)
    taken in k; further events at k + 1, k + 45 B, k + L (discarded) and at
    k + L + 1 (taken, first idle cycle); observed 3 L after k."""
    tc = f"TC-UART-07 ({case})"
    k = 3
    stim = Stim(k + 3 * L).offer(k, "D", 0, DCC, 0x0001)

    def all_three(n):
        for source in SOURCES:
            kind, d = TC07_OTHER[source]
            stim.offer(n, source, kind, MM if source == "M" else DCC, d)

    if case == "a":
        all_three(k + 1)
    elif case == "b":
        kind, d = TC07_OTHER["C"]
        stim.offer(k + 45 * B, "C", kind, DCC, d)
    elif case in ("c", "e"):
        all_three(k + L)
    if case in ("d", "e"):
        stim.offer(k + L + 1, "M", 3, MM, 0x0002)
    lines = [(k, "D0 0001\r\n")]
    if case in ("d", "e"):
        lines.append((k + L + 1, "M3 0002\r\n"))
    res = simulate(stim)
    # Literal statements of the catalogue.
    assert res.tx[k + L + 1] == 1, f"{tc}: tx = 0 in cycle k + L + 1"
    if case in ("d", "e"):
        for n in range(k + L + 2, k + L + 2 + B):
            assert res.tx[n] == 0, f"{tc}: start bit of the second line: tx = 1 in cycle {n}"
    check_tx(res, expected_tx(_first(), k + 3 * L, lines), tc)


# --------------------------------------------------------------------------
# TC-UART-08: continuous stream of events
# --------------------------------------------------------------------------

def test_tc_uart_08_continuous_stream():
    """TC-UART-08: ``mm_diag`` valid in every cycle 1 … 4 L, kind 0, data = the
    number of the cycle modulo 0x10000; lines back to back, taken in cycles
    1, L + 2, 2 L + 3 and 3 L + 4, each with the data of its own cycle."""
    tc = "TC-UART-08"
    length = 5 * L
    stim = Stim(length)
    for n in range(1, 4 * L + 1):
        stim.offer(n, "M", 0, MM, n % 0x10000)
    takes = [1, L + 2, 2 * L + 3, 3 * L + 4]
    lines = [(k, line_text("M", 0, k % 0x10000)) for k in takes]
    if B == 104:
        # The literal values of the catalogue at B = 104.
        assert [text for _k, text in lines] == [
            "M0 0001\r\n", "M0 2492\r\n", "M0 4923\r\n", "M0 6DB4\r\n"]
    res = simulate(stim)
    # One idle cycle after the stop bit of each LF, then the next start bit.
    for k in takes[1:]:
        assert res.tx[k] == 1, f"{tc}: no idle cycle before the line taken in {k}"
        assert res.tx[k + 1] == 0, f"{tc}: no start bit in cycle {k + 1}"
    check_tx(res, expected_tx(_first(), length, lines), tc)


# --------------------------------------------------------------------------
# TC-UART-09: reset during a line
# --------------------------------------------------------------------------

def test_tc_uart_09_reset_during_a_line():
    """TC-UART-09: line ``D0 FFFF`` taken in k; reset asserted in k + 30 B + 1
    (start bit of the fourth character) and held for 10 cycles; no ``valid``
    for 2 L cycles; then one event ``D1 0000``. ``tx`` = 1 from the cycle after
    the reset is asserted until the new event; the cut line is not resumed;
    the new event gives exactly one complete line."""
    tc = "TC-UART-09"
    k = 1
    r = k + 30 * B + 1
    release = r + 10               # first cycle after the reset
    k2 = release + 2 * L
    length = k2 + 2 * L
    stim = Stim(length).offer(k, "D", 0, DCC, 0xFFFF)
    stim.rst = set(range(r, r + 10))
    stim.offer(k2, "D", 1, DCC, 0x0000)
    res = simulate(stim)

    # Up to the reset: the first 30 bits of the line D0 FFFF.
    exp_first = expected_tx(_first(), r - 1, [])
    full = expected_tx(_first(), k + L, [(k, "D0 FFFF\r\n")])
    for n in range(k + 1, r):
        exp_first[n] = full[n]
    assert full[r][0] == 0 and "char 3" in full[r][1] and "start bit" in full[r][1]
    check_tx(res, exp_first, tc + " before the reset")
    # Cycle r (reset asserted) is open; from r + 1 on tx = 1 up to and including
    # k2, then exactly one line D1 0000.
    check_tx(res, expected_tx(r + 1, length, [(k2, "D1 0000\r\n")]), tc + " after the reset")


# --------------------------------------------------------------------------
# TC-UART-10: a standard 8N1 receiver reads the lines
# --------------------------------------------------------------------------

@pytest.mark.parametrize("gap", [0, B // 2 + 7], ids=["back_to_back", "gap"])
def test_tc_uart_10_standard_receiver(gap):
    """TC-UART-10: the events of TC-UART-05 (proto DCC) in the order coil, DCC,
    MM, each when the module is idle (right in the first idle cycle, or some
    cycles later); ``tx`` decoded by the 8N1 receiver model gives exactly
    the three lines and no framing error."""
    tc = f"TC-UART-10 ({'back to back' if gap == 0 else f'gap {gap}'})"
    k = 3
    length = k + 3 * (L + 1 + gap) + L
    stim = Stim(length)
    for source in SOURCES:
        kind, d, _text = TC05_EVENTS[source]
        stim.offer(k, source, kind, DCC, d)
        k += L + 1 + gap
    res = simulate(stim)
    samples = bytearray(res.tx[n] for n in range(_first(), length + 1))
    text, errors = uart_receive(samples)
    assert errors == [], f"{tc}: {errors}"
    assert text == TC10_TEXT, f"{tc}: decoded {text!r}"
