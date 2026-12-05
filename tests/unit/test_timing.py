# SPDX-License-Identifier: Apache-2.0
"""Tests for the time constants in ``timing.py``.

Test cases: TC-TIME-01 to TC-TIME-10 (docs/test_cases.md).

Expected values are written out literally from the sources named in each
test (standards via docs/protocols.md, decisions in docs/decisions.md).
"""

from pathlib import Path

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
    """TC-TIME-02: RCN-210 5, S-9.1 Table 2.1, RCN-211 2, S-9.2; D-039."""
    assert (T.DCC_ONE_HALF_MIN_US, T.DCC_ONE_HALF_MAX_US) == (52, 64)
    # D-039: no limit for the difference of the two halves of a "1".
    assert not hasattr(T, "DCC_ONE_HALF_DIFF_MAX_US")
    assert not hasattr(T, "DCC_ONE_HALF_DIFF_MAX_CYCLES")
    assert (T.DCC_ZERO_HALF_MIN_US, T.DCC_ZERO_HALF_MAX_US) == (90, 10_000)
    assert (T.DCC_ONE_HALF_MIN_CYCLES, T.DCC_ONE_HALF_MAX_CYCLES) == (104, 128)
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
    assert T.MAX_PULSE_CYCLES == 2_400_000  # 1200 ms at 2 MHz, counted in cycles (D-024)
    assert 1000 // 10 <= _field_max(I.Config, "pulse_len")
    # The hard limit must not be configurable: Config has exactly these four
    # fields (TC-IF-01), none of them for the hard limit.
    fields = [name for name, _ in data.Layout.cast(I.Config)]
    assert fields == ["pulse_len", "repeat_window", "glitch_cycles", "led_mode"]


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
    """TC-TIME-07: 19200 baud, 104 cycles per bit, error below 1 % (D-022, D-025)."""
    assert T.UART_BAUD == 19_200
    assert T.UART_BIT_CYCLES == 104
    real_baud = 2_000_000 / 104
    assert abs(real_baud - 19_200) / 19_200 < 0.01
    assert T.UART_BAUD_ERROR_MAX == 0.01
    # The import check rejects a bit length that is more than 1 % off:
    # 100 cycles at 2 MHz give 20 000 baud, 4.2 % above 19 200.
    with pytest.raises(ValueError):
        T._check_baud(2_000_000, 19_200, 100, 0.01)


def test_tc_time_08_spi():
    """TC-TIME-08: SCK at most 250 kHz, at least 4 clock cycles per phase (D-017)."""
    assert T.SPI_SCK_MAX_HZ == 250_000
    assert 2_000_000 // T.SPI_SCK_MAX_HZ // 2 >= 4


def test_tc_time_09_led():
    """TC-TIME-09: D-020."""
    assert T.LED_BLINK_MS == 200


def test_tc_time_10_exact_conversion():
    """TC-TIME-10: importing timing.py with 1.5 MHz fails (1 µs = 1.5 cycles)."""
    source = Path(T.__file__).read_text()
    assert source.count("F_CLK_HZ = 2_000_000") == 1
    patched = source.replace("F_CLK_HZ = 2_000_000", "F_CLK_HZ = 1_500_000")
    with pytest.raises(ValueError):
        exec(compile(patched, "timing_1_5MHz", "exec"), {"__name__": "timing_1_5MHz"})
    assert T.us_to_cycles(13) == 26


def test_tc_time_11_shift_register():
    """TC-TIME-11: 1 cycle per sr_clk phase, at most 34 cycles per transfer, refresh 1 ms (D-023)."""
    assert T.SR_CLK_PHASE_CYCLES == 1
    assert T.SR_TRANSFER_CYCLES_MAX == 34
    assert T.SR_REFRESH_MS == 1
    watchdog_timeout_ms = 5  # board requirement, D-023
    assert T.SR_REFRESH_MS + 34 / 2_000 < watchdog_timeout_ms


def test_tc_time_12_mm_windows():
    """TC-TIME-12: MM acceptance windows (D-045; protocols.md 3.4, 4)."""
    assert (T.MM_PERIOD_MIN_US, T.MM_PERIOD_MAX_US) == (94, 114)
    assert (T.MM_SHORT_PART_MIN_US, T.MM_SHORT_PART_MAX_US) == (8, 39)
    assert (T.MM_LONG_PART_MIN_US, T.MM_LONG_PART_MAX_US) == (55, 106)
    assert T.MM_PAUSE_MIN_US == 300
    assert T.MM_COPY_GAP_MAX_US == 2000
    assert (T.MM_PERIOD_MIN_CYCLES, T.MM_PERIOD_MAX_CYCLES) == (188, 228)
    assert (T.MM_SHORT_PART_MIN_CYCLES, T.MM_SHORT_PART_MAX_CYCLES) == (16, 78)
    assert (T.MM_LONG_PART_MIN_CYCLES, T.MM_LONG_PART_MAX_CYCLES) == (110, 212)
    assert T.MM_PAUSE_MIN_CYCLES == 600
    # The copy gap is measured with tick_1us only (ARCHITECTURE.md 4.2).
    assert not hasattr(T, "MM_COPY_GAP_MAX_CYCLES")
    # Derivation of the long-part window.
    assert T.MM_LONG_PART_MIN_US == T.MM_PERIOD_MIN_US - T.MM_SHORT_PART_MAX_US
    assert T.MM_LONG_PART_MAX_US == T.MM_PERIOD_MAX_US - T.MM_SHORT_PART_MIN_US
    # Consistency: a pause is longer than any period and any away part.
    assert T.MM_PAUSE_MIN_US > T.MM_PERIOD_MAX_US
    # Secondary nominal values (protocols.md 3.1) are inside.
    nominal = T.MM_SOLENOID_PULSE_US
    assert T.MM_PERIOD_MIN_US <= nominal <= T.MM_PERIOD_MAX_US
    assert (T.MM_SHORT_PART_MIN_US <= nominal * T.MM_SHORT_HIGH_EIGHTHS / 8
            <= T.MM_SHORT_PART_MAX_US)
    assert (T.MM_LONG_PART_MIN_US <= nominal * T.MM_LONG_HIGH_EIGHTHS / 8
            <= T.MM_LONG_PART_MAX_US)
    # Measured MS2 values (protocols.md 3.4) are inside, with at least 4 µs
    # margin to every limit.
    margin = 4
    assert T.MM_PERIOD_MIN_US + margin <= 103.44 and 103.94 + margin <= T.MM_PERIOD_MAX_US
    assert T.MM_SHORT_PART_MIN_US + margin <= 12.78
    assert 13.15 + margin <= T.MM_SHORT_PART_MAX_US
    assert T.MM_LONG_PART_MIN_US + margin <= 90.52
    assert 90.94 + margin <= T.MM_LONG_PART_MAX_US
    assert T.MM_PAUSE_MIN_US + margin <= 849.5
    assert 1598.8 + margin <= T.MM_COPY_GAP_MAX_US
    # The next command (3093.5 µs or more, m9_mm_t0001_t0002.csv) is outside
    # the copy gap.
    assert T.MM_COPY_GAP_MAX_US + margin <= 3093.5
    # Other signals on the track (protocols.md 2.1, 3.4, 4) are outside, with
    # at least 4 µs margin.
    assert 204.19 >= T.MM_PERIOD_MAX_US + margin       # MM locomotive period
    assert 48.6 >= T.MM_SHORT_PART_MAX_US + margin     # shortest mfx interval
    assert T.DCC_ONE_HALF_MIN_US >= T.MM_SHORT_PART_MAX_US + margin  # DCC
    assert 3.85 + margin <= T.MM_SHORT_PART_MIN_US     # 3.8 µs pulses
