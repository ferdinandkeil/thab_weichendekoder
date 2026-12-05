# SPDX-License-Identifier: Apache-2.0
"""TC-TOP-17: the pin check P5 detects faults (issue #89).

P5 (docs/test_cases.md, area TOP, conventions "UART lines at ``uio_out[4]``"
and "P5") is run here on ``uio_out[4]`` waveforms written in this test,
without simulating the design: a correct line and lines cut by a reset, a
clock stop or the end of the run must pass; a one-cycle low pulse after the
last line, a character without CR LF that is not cut and a pin stuck at 0
must fail (finding "minor 1" of the review of PR #88).

The waveforms follow D-049: 8N1, every bit ``UART_BIT_CYCLES`` long, the 9
characters of a line without a gap. Only ``top_uart.check_p5`` and
``top_pins.Pins``/``Run`` are used, no internal signal of the design.
"""

import pytest

import top_uart as U
from top_pins import UART_TX, UIO_OE, Pins, Run

B = U.B
#: The line of TC-TOP-15 (a) (D-049).
LINE = "D0 1805\r\n"
#: Start of the first line, well after the reset of ``Run`` (cycles 1–10).
START = 1000


def char_bits(code):
    """The 10 levels of an 8N1 character: start bit 0, 8 data bits LSB first,
    stop bit 1."""
    return [0] + [(code >> i) & 1 for i in range(8)] + [1]


def levels(*pieces):
    """{cycle: level} at every change of ``uio_out[4]`` from 1 (idle), for
    ``pieces`` of (start cycle, text), each text sent from its start cycle
    without a gap, or (start cycle, number of cycles) of a low pulse."""
    zeros = []
    for start, what in pieces:
        if isinstance(what, int):
            zeros.append((start, start + what - 1))
            continue
        cycle = start
        for ch in what:
            for level in char_bits(ord(ch)):
                if level == 0:
                    zeros.append((cycle, cycle + B - 1))
                cycle += B
    out = {1: 1}
    for a, b in sorted(zeros):  # a zero right after another overwrites its end
        out[a] = 0
        out[b + 1] = 1
    return out


def pins_of(tx_changes, length, run=None):
    """``Pins`` with ``uio_out[4]`` as given, every other output 0 and
    ``uio_oe`` as P4 expects."""
    run = run or Run()
    changes, level = [], None
    for cycle in sorted(tx_changes):
        if tx_changes[cycle] != level:
            level = tx_changes[cycle]
            changes.append((cycle, 0, level << UART_TX, UIO_OE))
    return Pins(changes, run, length)


def texts(pins):
    """The complete lines P5 has read, so that a pass is not empty."""
    return [text for _chars, text in U.decoded_lines(pins)[0]]


def line_end(start, text=LINE):
    """First cycle after the stop bit of the last character of ``text``."""
    return start + len(text) * U.CHAR_BITS * B


# --- Must pass ---------------------------------------------------------------------


def test_tc_top_17a_p5_passes_a_correct_line():
    """TC-TOP-17 (a): one line of D-049, then idle level up to the end."""
    pins = pins_of(levels((START, LINE)), line_end(START) + 3 * U.LINE_CYCLES)
    U.check_p5(pins)
    assert texts(pins) == [LINE]


def test_tc_top_17b_p5_passes_a_line_cut_by_the_end_of_the_run():
    """TC-TOP-17 (b): the second line ends with the run in the start bit of its
    fourth character (P5: a line still being sent when the run ends is not
    checked)."""
    second = line_end(START) + 5000
    cut = second + 3 * U.CHAR_BITS * B
    pins = pins_of(levels((START, LINE), (second, LINE)), cut + 10)
    U.check_p5(pins)
    assert texts(pins) == [LINE]


def test_tc_top_17c_p5_passes_a_line_cut_by_a_reset():
    """TC-TOP-17 (c): reset in the start bit of the fourth character of the
    second line (as TC-TOP-15 (f)); ``uio_out[4]`` = 1 from the reset on; after
    the release one complete line."""
    second = line_end(START) + 5000
    cut = second + 3 * U.CHAR_BITS * B
    third = cut + 20_000
    run = Run()
    run.reset(10, at=cut)
    tx = levels((START, LINE), (second, LINE[:3]), (third, LINE))
    pins = pins_of(tx, line_end(third) + 5000, run)
    U.check_p5(pins)
    assert texts(pins) == [LINE, LINE]


def test_tc_top_17d_p5_passes_a_line_cut_by_a_clock_stop():
    """TC-TOP-17 (d): the clock stops in the start bit of the fourth character
    of the second line, so ``uio_out[4]`` stays 0; reset while the clock stands
    (as TC-TOP-02 (c)), then the clock restarts and the reset is released."""
    second = line_end(START) + 5000
    cut = second + 3 * U.CHAR_BITS * B
    run = Run()
    run.stop_clock(cut, 2000)
    run.reset(2000, at=cut + 1000)
    tx = levels((START, LINE), (second, LINE[:3]), (cut, 1000))
    pins = pins_of(tx, cut + 10_000, run)
    U.check_p5(pins)
    assert texts(pins) == [LINE]


# --- Must fail ---------------------------------------------------------------------


def test_tc_top_17e_p5_fails_a_one_cycle_low_pulse_after_the_last_line():
    """TC-TOP-17 (e): a low pulse of one cycle 20 000 cycles after the only
    line (mutant M6 of the review of PR #88: a glitch when a coil turns off),
    then idle up to the end of the run."""
    glitch = line_end(START) + 20_000
    pins = pins_of(levels((START, LINE), (glitch, 1)), glitch + 3 * U.LINE_CYCLES)
    with pytest.raises(AssertionError, match="P5"):
        U.check_p5(pins)


def test_tc_top_17f_p5_fails_a_character_without_cr_lf_that_is_not_cut():
    """TC-TOP-17 (f): a correct character ``D`` (no framing error) after the
    only line, never followed by CR LF, with idle level for more than a line
    time up to the end of the run."""
    stray = line_end(START) + 20_000
    pins = pins_of(levels((START, LINE), (stray, "D")), stray + 3 * U.LINE_CYCLES)
    with pytest.raises(AssertionError, match="P5"):
        U.check_p5(pins)


def test_tc_top_17g_p5_fails_a_pin_stuck_at_0_after_the_last_line():
    """TC-TOP-17 (g): ``uio_out[4]`` goes to 0 20 000 cycles after the only line
    and stays 0 up to the end of the run. Besides the framing error of the
    character that starts there, P5 reports the level 0 after the middle of its
    stop bit, outside any character."""
    stuck = line_end(START) + 20_000
    length = stuck + 3 * U.LINE_CYCLES
    pins = pins_of(levels((START, LINE), (stuck, length - stuck + 1)), length)
    with pytest.raises(AssertionError, match="outside a character"):
        U.check_p5(pins)
