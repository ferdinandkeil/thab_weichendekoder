# SPDX-License-Identifier: Apache-2.0
"""Tests for the time constants in ``timing.py``.

Test cases: TC-TIME-01 to TC-TIME-10 (docs/test_cases.md).

Expected values are written out literally from the sources named in each
test (standards via docs/protocols.md, decisions in docs/decisions.md).
"""

import pytest
from amaranth.lib import data

from weichendekoder import interfaces as I
from weichendekoder import timing as T


def _field_max(layout, name):
    """Largest value a field of a layout can hold."""
    return (1 << data.Layout.cast(layout)[name].width) - 1


def test_tc_time_01_clock_and_ticks():
    """TC-TIME-01: 2 MHz (D-011); 2 cycles per µs; 1000 µs per ms."""
    assert T.F_CLK_HZ == 2_000_000
    assert T.TICK_1US_CYCLES == 2
    assert T.TICK_1MS_TICKS_1US == 1000


def test_tc_time_02_dcc():
    """TC-TIME-02: RCN-210 5, S-9.1 Table 2.1, RCN-211 2, S-9.2."""
    assert (T.DCC_ONE_HALF_MIN_US, T.DCC_ONE_HALF_MAX_US) == (52, 64)
    assert T.DCC_ONE_HALF_DIFF_MAX_US == 6
    assert (T.DCC_ZERO_HALF_MIN_US, T.DCC_ZERO_HALF_MAX_US) == (90, 10_000)
    assert (T.DCC_ONE_HALF_MIN_CYCLES, T.DCC_ONE_HALF_MAX_CYCLES) == (104, 128)
    assert T.DCC_ONE_HALF_DIFF_MAX_CYCLES == 12
    assert T.DCC_ZERO_HALF_MIN_CYCLES == 180
    assert T.DCC_SYNC_BITS_MIN == 10


def test_tc_time_03_mm_nominal():
    """TC-TIME-03: Scorzoni Definitions (docs/protocols.md 3.1)."""
    assert T.MM_SOLENOID_PULSE_US == 104
    assert T.MM_LOCO_PULSE_US == 208
    assert T.MM_SHORT_HIGH_EIGHTHS == 1
    assert T.MM_LONG_HIGH_EIGHTHS == 7


def test_tc_time_04_coil_times():
    """TC-TIME-04: D-016, D-017, S2."""
    assert T.CONFIG_TIME_STEP_MS == 10
    assert T.PULSE_MS_DEFAULT == 250
    assert (T.PULSE_MS_MIN, T.PULSE_MS_MAX) == (50, 1000)
    assert T.MAX_PULSE_MS == 1200
    assert T.MAX_PULSE_MS > T.PULSE_MS_MAX
    assert 1000 // 10 <= _field_max(I.Config, "pulse_len")
    # The hard limit must not be configurable: no field of Config refers to it.
    assert not any("max" in name for name, _ in data.Layout.cast(I.Config))


def test_tc_time_05_repeat_window():
    """TC-TIME-05: D-017, D-018."""
    assert T.REPEAT_WINDOW_MS_DEFAULT == 100
    assert (T.REPEAT_WINDOW_MS_MIN, T.REPEAT_WINDOW_MS_MAX) == (10, 630)
    assert 630 // 10 <= _field_max(I.Config, "repeat_window")


def test_tc_time_06_glitch_filter():
    """TC-TIME-06: D-017; the filter never swallows a short MM pulse (13 µs)."""
    assert T.GLITCH_US_DEFAULT == 2
    assert T.GLITCH_CYCLES_DEFAULT == 4
    assert T.GLITCH_CYCLES_MAX == 15
    assert T.GLITCH_CYCLES_MAX <= _field_max(I.Config, "glitch_cycles")
    short_mm_high_cycles = 26  # 13 µs at 2 MHz (docs/protocols.md 3.1)
    assert T.GLITCH_CYCLES_MAX < short_mm_high_cycles


def test_tc_time_07_uart():
    """TC-TIME-07: 19200 baud, 104 cycles per bit, error below 1 %."""
    assert T.UART_BAUD == 19_200
    assert T.UART_BIT_CYCLES == 104
    real_baud = 2_000_000 / 104
    assert abs(real_baud - 19_200) / 19_200 < 0.01


def test_tc_time_08_spi():
    """TC-TIME-08: SCK at most 250 kHz, at least 4 clock cycles per phase (D-017)."""
    assert T.SPI_SCK_MAX_HZ == 250_000
    assert 2_000_000 // T.SPI_SCK_MAX_HZ // 2 >= 4


def test_tc_time_09_led():
    """TC-TIME-09: D-020."""
    assert T.LED_BLINK_MS == 200


def test_tc_time_10_exact_conversion():
    """TC-TIME-10: a time that is not a whole number of cycles is an error."""
    with pytest.raises(ValueError):
        T._exact(1, 3, "test value")
    assert T.us_to_cycles(13) == 26
