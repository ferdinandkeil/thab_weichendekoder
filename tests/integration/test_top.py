# SPDX-License-Identifier: Apache-2.0
"""Integration tests of ``Top`` at its pins (issue #47).

Test cases: TC-TOP-01 to TC-TOP-13 (docs/test_cases.md, section TOP).

Stimulus and expected results are in ``top_cases.py``; this module runs them
on the exported Verilog in Icarus (``top_bench.py``). Every case runs with
``mm`` = False and with ``mm`` = True (conventions, Configurations), and every
case with DCC packets with the track signal as generated and inverted
(conventions, Track input). The pin checks P1–P4 run in every cycle of every
case (``Pins.check``).
"""

import pytest

import top_cases as C
from top_bench import simulate

MM = pytest.mark.parametrize("mm", [False, True], ids=["mm_false", "mm_true"])
TRACK = pytest.mark.parametrize("inverted", [False, True], ids=["track_as_generated", "track_inverted"])


def run_case(case, mm):
    """Simulate every run of a case, check P1–P4 and then the case."""
    runs, check = case
    pins = [simulate(run, mm=mm) for run in runs]
    for p in pins:
        p.check()
    check(*pins)


@MM
def test_tc_top_01_pin_directions_and_fixed_outputs(mm):
    """TC-TOP-01: P4 and ``uio_out[4]`` = 1 in every cycle, also during reset."""
    run_case(C.tc_top_01(), mm)


@MM
@TRACK
def test_tc_top_02a_power_up_with_input_during_reset(mm, inverted):
    """TC-TOP-02 (a): input during 10 ms of reset at power-up has no effect."""
    run_case(C.tc_top_02a(inverted), mm)


@MM
@TRACK
def test_tc_top_02b_reset_during_a_pulse(mm, inverted):
    """TC-TOP-02 (b): reset for 10 cycles during a pulse of coil 1."""
    run_case(C.tc_top_02b(inverted), mm)


@MM
@TRACK
def test_tc_top_02c_reset_while_the_clock_stands(mm, inverted):
    """TC-TOP-02 (c): reset asserted while the clock stands."""
    run_case(C.tc_top_02c(inverted), mm)


@MM
def test_tc_top_03a_refresh_without_input(mm):
    """TC-TOP-03 (a): one latch per ``tick_1ms`` at a fixed distance."""
    run_case(C.tc_top_03a(), mm)


@MM
@TRACK
def test_tc_top_03b_refresh_during_a_pulse(mm, inverted):
    """TC-TOP-03 (b): refresh during a pulse of coil 9."""
    run_case(C.tc_top_03b(inverted), mm)


@MM
@TRACK
def test_tc_top_03c_refresh_during_dense_idle_packets(mm, inverted):
    """TC-TOP-03 (c): refresh during 20 ms of ``idle`` packets without gaps."""
    run_case(C.tc_top_03c(inverted), mm)


@MM
@TRACK
def test_tc_top_04_every_coil_at_its_output(mm, inverted):
    """TC-TOP-04: block 21, coils 0 … 15 in turn."""
    run_case(C.tc_top_04(inverted), mm)


@MM
@TRACK
@pytest.mark.parametrize("b", C.BLOCKS)
def test_tc_top_05_block_pins(mm, inverted, b):
    """TC-TOP-05: block b; turnouts outside the block change nothing."""
    run_case(C.tc_top_05(inverted, b), mm)


@MM
@TRACK
@pytest.mark.parametrize("dcc_offset", [0, 1])
def test_tc_top_06_dcc_offset(mm, inverted, dcc_offset):
    """TC-TOP-06: the packets of the catalogue with ``dcc_offset`` 0 and 1."""
    run_case(C.tc_top_06(inverted, dcc_offset), mm)


@MM
@TRACK
def test_tc_top_07a_default_pulse(mm, inverted):
    """TC-TOP-07 (a): 250 ms on coil 0 without SPI word."""
    run_case(C.tc_top_07a(inverted), mm)


@MM
@TRACK
def test_tc_top_07b_configured_pulse(mm, inverted):
    """TC-TOP-07 (b): 50 ms on coil 9 after ``cfg(5, 10, 4, 0)``."""
    run_case(C.tc_top_07b(inverted), mm)


@MM
@TRACK
def test_tc_top_08a_ms2_short_press(mm, inverted):
    """TC-TOP-08 (a): short press as the MS2 sends it."""
    run_case(C.tc_top_08a(inverted), mm)


@MM
@TRACK
def test_tc_top_08b_second_burst_while_on(mm, inverted):
    """TC-TOP-08 (b): a second burst while the coil is on is ignored."""
    run_case(C.tc_top_08b(inverted), mm)


@MM
@TRACK
def test_tc_top_09_off_commands_and_reset_packet(mm, inverted):
    """TC-TOP-09 (a)–(c): off commands and the reset packet."""
    run_case(C.tc_top_09(inverted), mm)


@MM
@TRACK
def test_tc_top_10_faulty_packets(mm, inverted):
    """TC-TOP-10 (a)–(e): faulty packets switch nothing and end no pulse."""
    run_case(C.tc_top_10(inverted), mm)


@MM
@TRACK
def test_tc_top_11a_debug_pins(mm, inverted):
    """TC-TOP-11 (a): strobes on the debug pins."""
    run_case(C.tc_top_11a(inverted), mm)


@MM
@TRACK
def test_tc_top_11b_debug_pins_with_mm_enable(mm, inverted):
    """TC-TOP-11 (b): ``mm_enable`` = 1."""
    run_case(C.tc_top_11b(inverted, mm), mm)


@MM
@TRACK
def test_tc_top_11c_debug_pins_with_glitch_cycles_15(mm, inverted):
    """TC-TOP-11 (c): every strobe 11 cycles later with ``glitch_cycles`` = 15."""
    run_case(C.tc_top_11c(inverted), mm)


@MM
@TRACK
def test_tc_top_12a_led_mode_0(mm, inverted):
    """TC-TOP-12 (a): LED mode 0."""
    run_case(C.tc_top_12a(inverted), mm)


@MM
@TRACK
def test_tc_top_12b_led_mode_1(mm, inverted):
    """TC-TOP-12 (b): LED mode 1 follows the coil."""
    run_case(C.tc_top_12b(inverted), mm)


@MM
@TRACK
def test_tc_top_12c_led_mode_2(mm, inverted):
    """TC-TOP-12 (c): LED mode 2."""
    run_case(C.tc_top_12c(inverted), mm)


@MM
@TRACK
def test_tc_top_12d_led_mode_3(mm, inverted):
    """TC-TOP-12 (d): LED mode 3."""
    run_case(C.tc_top_12d(inverted), mm)


@MM
@TRACK
def test_tc_top_13a_to_d_spi_words(mm, inverted):
    """TC-TOP-13 (a)–(d): SPI words in one run."""
    run_case(C.tc_top_13a_to_d(inverted), mm)


@MM
@TRACK
def test_tc_top_13e_defaults_after_reset(mm, inverted):
    """TC-TOP-13 (e): defaults after a reset."""
    run_case(C.tc_top_13e(inverted), mm)


@MM
@TRACK
def test_tc_top_13f_slow_sck(mm, inverted):
    """TC-TOP-13 (f): SCK at 10 kHz."""
    run_case(C.tc_top_13f(inverted), mm)
