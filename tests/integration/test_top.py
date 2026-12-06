# SPDX-License-Identifier: Apache-2.0
"""Integration tests of ``Top`` at its pins (issue #47).

Test cases: TC-TOP-01 to TC-TOP-15 (docs/test_cases.md, section TOP).

Stimulus and expected results are in ``top_cases.py``; this module runs them
on the exported Verilog in Icarus (``top_bench.py``). Every case runs with
``mm`` = False and with ``mm`` = True (conventions, Configurations), and every
case with DCC packets with the track signal as generated and inverted
(conventions, Track input). The pin checks P1–P4 run in every cycle of every
case (``Pins.check``).

Every case also runs with ``uart`` = True, in all four combinations with
``mm`` (conventions, Configurations; D-043, D-046); then the pin check P5 runs
as well (``top_uart.check_p5``). TC-TOP-15 runs only with ``uart`` = True,
its case (g) (MM lines) also only with ``mm`` = True.

TC-TOP-14 (MM commands, ``top_mm.py``) runs only with ``mm`` = True, with
``uart`` False and True, like the other cases marked "only if MM".
"""

import pytest

import top_cases as C
import top_mm as M
import top_uart as U
from top_bench import simulate

MM = pytest.mark.parametrize("mm", [False, True], ids=["mm_false", "mm_true"])
TRACK = pytest.mark.parametrize("inverted", [False, True], ids=["track_as_generated", "track_inverted"])
UART = pytest.mark.parametrize("uart", [False, True], ids=["uart_false", "uart_true"])


def run_case(case, mm, uart=False):
    """Simulate every run of a case, check P1–P4 (and P5 with ``uart``) and
    then the case."""
    runs, check = case
    pins = [simulate(run, mm=mm, uart=uart) for run in runs]
    for p in pins:
        p.check()
        if uart:
            U.check_p5(p)
    check(*pins)


@UART
@MM
def test_tc_top_01_pin_directions_and_fixed_outputs(mm, uart):
    """TC-TOP-01: P4 and ``uio_out[4]`` = 1 in every cycle, also during reset."""
    run_case(C.tc_top_01(), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_02a_power_up_with_input_during_reset(mm, inverted, uart):
    """TC-TOP-02 (a): input during 10 ms of reset at power-up has no effect."""
    run_case(C.tc_top_02a(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_02b_reset_during_a_pulse(mm, inverted, uart):
    """TC-TOP-02 (b): reset for 10 cycles during a pulse of coil 1."""
    run_case(C.tc_top_02b(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_02c_reset_while_the_clock_stands(mm, inverted, uart):
    """TC-TOP-02 (c): reset asserted while the clock stands."""
    run_case(C.tc_top_02c(inverted), mm, uart)


@UART
@MM
def test_tc_top_03a_refresh_without_input(mm, uart):
    """TC-TOP-03 (a): one latch per ``tick_1ms`` at a fixed distance."""
    run_case(C.tc_top_03a(), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_03b_refresh_during_a_pulse(mm, inverted, uart):
    """TC-TOP-03 (b): refresh during a pulse of coil 9."""
    run_case(C.tc_top_03b(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_03c_refresh_during_dense_idle_packets(mm, inverted, uart):
    """TC-TOP-03 (c): refresh during 20 ms of ``idle`` packets without gaps."""
    run_case(C.tc_top_03c(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_04_every_coil_at_its_output(mm, inverted, uart):
    """TC-TOP-04: block 21, coils 0 … 15 in turn."""
    run_case(C.tc_top_04(inverted), mm, uart)


@UART
@MM
@TRACK
@pytest.mark.parametrize("b", C.BLOCKS)
def test_tc_top_05_block_pins(mm, inverted, b, uart):
    """TC-TOP-05: block b; turnouts outside the block change nothing."""
    run_case(C.tc_top_05(inverted, b), mm, uart)


@UART
@MM
@TRACK
@pytest.mark.parametrize("dcc_offset", [0, 1])
def test_tc_top_06_dcc_offset(mm, inverted, dcc_offset, uart):
    """TC-TOP-06: the packets of the catalogue with ``dcc_offset`` 0 and 1."""
    run_case(C.tc_top_06(inverted, dcc_offset), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_07a_default_pulse(mm, inverted, uart):
    """TC-TOP-07 (a): 250 ms on coil 0 without SPI word."""
    run_case(C.tc_top_07a(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_07b_configured_pulse(mm, inverted, uart):
    """TC-TOP-07 (b): 50 ms on coil 9 after ``cfg(5, 10, 4, 0)``."""
    run_case(C.tc_top_07b(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_08a_ms2_short_press(mm, inverted, uart):
    """TC-TOP-08 (a): short press as the MS2 sends it."""
    run_case(C.tc_top_08a(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_08b_second_burst_while_on(mm, inverted, uart):
    """TC-TOP-08 (b): a second burst while the coil is on is ignored."""
    run_case(C.tc_top_08b(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_09_off_commands_and_reset_packet(mm, inverted, uart):
    """TC-TOP-09 (a)–(c): off commands and the reset packet."""
    run_case(C.tc_top_09(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_10_faulty_packets(mm, inverted, uart):
    """TC-TOP-10 (a)–(e): faulty packets switch nothing and end no pulse."""
    run_case(C.tc_top_10(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_11a_debug_pins(mm, inverted, uart):
    """TC-TOP-11 (a): strobes on the debug pins."""
    run_case(C.tc_top_11a(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_11b_debug_pins_with_mm_enable(mm, inverted, uart):
    """TC-TOP-11 (b): ``mm_enable`` = 1."""
    run_case(C.tc_top_11b(inverted, mm), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_11c_debug_pins_with_glitch_cycles_15(mm, inverted, uart):
    """TC-TOP-11 (c): every strobe 11 cycles later with ``glitch_cycles`` = 15."""
    run_case(C.tc_top_11c(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_12a_led_mode_0(mm, inverted, uart):
    """TC-TOP-12 (a): LED mode 0."""
    run_case(C.tc_top_12a(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_12b_led_mode_1(mm, inverted, uart):
    """TC-TOP-12 (b): LED mode 1 follows the coil."""
    run_case(C.tc_top_12b(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_12c_led_mode_2(mm, inverted, uart):
    """TC-TOP-12 (c): LED mode 2."""
    run_case(C.tc_top_12c(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_12d_led_mode_3(mm, inverted, uart):
    """TC-TOP-12 (d): LED mode 3."""
    run_case(C.tc_top_12d(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_13a_to_d_spi_words(mm, inverted, uart):
    """TC-TOP-13 (a)–(d): SPI words in one run."""
    run_case(C.tc_top_13a_to_d(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_13e_defaults_after_reset(mm, inverted, uart):
    """TC-TOP-13 (e): defaults after a reset."""
    run_case(C.tc_top_13e(inverted), mm, uart)


@UART
@MM
@TRACK
def test_tc_top_13f_slow_sck(mm, inverted, uart):
    """TC-TOP-13 (f): SCK at 10 kHz."""
    run_case(C.tc_top_13f(inverted), mm, uart)


# --- TC-TOP-14: MM commands at the pins (only with mm = True) ------------------------------


@UART
@TRACK
@pytest.mark.parametrize("mm_enable", [0, 1], ids=["mm_enable_0", "mm_enable_1"])
def test_tc_top_14a_dcc_and_mm_commands(inverted, mm_enable, uart):
    """TC-TOP-14 (a): DCC and MM commands directly after each other, with
    ``mm_enable`` 1 and 0; debug pins show MM with ``mm_enable`` = 1."""
    run_case(M.tc_top_14a(inverted, mm_enable), True, uart)


@UART
@TRACK
def test_tc_top_14b_mm_pulse_and_late_off(inverted, uart):
    """TC-TOP-14 (b): ``mm_on(4, 1)`` gives one pulse of coil 9 of 50 ms."""
    run_case(M.tc_top_14b(inverted), True, uart)


@UART
@TRACK
def test_tc_top_14c_mm_addresses_78_to_80(inverted, uart):
    """TC-TOP-14 (c): block 39, ``dcc_offset`` = 1, MM addresses 78, 79, 80."""
    run_case(M.tc_top_14c(inverted), True, uart)


# --- TC-TOP-15: UART lines at uio_out[4] (only with uart = True) -------------------------


@MM
@TRACK
def test_tc_top_15a_command_in_the_block(mm, inverted):
    """TC-TOP-15 (a): ``on(5, 1)`` gives ``D0 1805``; no line at the pulse end."""
    run_case(U.tc_top_15a(inverted), mm, uart=True)


@MM
@TRACK
def test_tc_top_15b_outside_the_block_off_and_reset(mm, inverted):
    """TC-TOP-15 (b): ``D0 1AAB``, ``D0 0805``, ``D0 2000``."""
    run_case(U.tc_top_15b(inverted), mm, uart=True)


@MM
@TRACK
def test_tc_top_15c_faulty_packets(mm, inverted):
    """TC-TOP-15 (c): ``D1 0000`` and ``D3 0000``; no line for ``idle`` and 9 sync bits."""
    run_case(U.tc_top_15c(inverted), mm, uart=True)


@MM
@TRACK
def test_tc_top_15d_event_during_a_line_is_discarded(mm, inverted):
    """TC-TOP-15 (d): an error during the line of ``on(5, 1)`` gives no line."""
    run_case(U.tc_top_15d(inverted), mm, uart=True)


@MM
@TRACK
def test_tc_top_15e_idle_level_during_and_after_reset(mm, inverted):
    """TC-TOP-15 (e): ``uio_out[4]`` = 1 during 10 ms of reset and up to the first line."""
    run_case(U.tc_top_15e(inverted), mm, uart=True)


@MM
@TRACK
def test_tc_top_15f_reset_during_a_line(mm, inverted):
    """TC-TOP-15 (f): a reset cuts the line; it is not resumed."""
    run_case(U.tc_top_15f(inverted), mm, uart=True)


@TRACK
@pytest.mark.parametrize("mm_enable", [0, 1], ids=["mm_enable_0", "mm_enable_1"])
def test_tc_top_15g_mm_lines(inverted, mm_enable):
    """TC-TOP-15 (g), only with ``mm`` = True: ``mm_on(5, 1)`` and
    ``mm_off(5, 1)`` give four ``M0 1805`` and four ``M0 0804`` lines with
    ``mm_enable`` = 1, none with ``mm_enable`` = 0."""
    run_case(U.tc_top_15g(inverted, mm_enable), True, uart=True)
