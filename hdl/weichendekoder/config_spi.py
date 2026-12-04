# SPDX-License-Identifier: Apache-2.0
"""``ConfigSpi``: Configuration word via SPI from the RP2350 (D-017).

Interface and behaviour: ``interfaces.CONFIG_SPI``, ARCHITECTURE.md 5.2,
D-017, D-025 and D-044 in ``docs/decisions.md``. Test cases: area CFG in
``docs/test_cases.md``.

Behaviour:

* ``sck``, ``mosi`` and ``cs_n`` each pass two synchroniser flip-flops in the
  ``sync`` domain. They are reset with the domain: those of ``sck`` and
  ``mosi`` to 0, the one of ``cs_n`` to 1 (inactive), so the release of reset
  is never taken as a CS edge (D-025).
* While ``cs_n`` is low, every rising edge of ``sck`` shifts in one bit of
  ``mosi``, MSB first (SPI mode 0). The bit counter stops one above
  ``CONFIG_WORD_BITS``, so longer words are recognised as wrong.
  While ``cs_n`` is high the counter is cleared.
* At the rising edge of ``cs_n`` the word is accepted if it has exactly
  ``CONFIG_WORD_BITS`` bits, the magic code ``CONFIG_MAGIC`` and
  ``reserved`` = 0; otherwise it is discarded as a whole. Of an accepted word
  every field outside its valid range is replaced by its default
  (``CONFIG_DEFAULT``); the other fields are taken over (D-017).
* ``config`` is a register and changes only for an accepted word, once, at
  most 4 cycles after ``cs_n`` is high at the pin (D-044).

Safe state after reset: ``config`` holds the defaults; a partial word is
discarded.
"""

from amaranth import Module, Mux, Signal
from amaranth.lib import data, wiring
from amaranth.lib.cdc import FFSynchronizer

from . import interfaces, timing

_PULSE_LEN_MIN = timing.PULSE_MS_MIN // timing.CONFIG_TIME_STEP_MS
_PULSE_LEN_MAX = timing.PULSE_MS_MAX // timing.CONFIG_TIME_STEP_MS
_REPEAT_WINDOW_MIN = timing.REPEAT_WINDOW_MS_MIN // timing.CONFIG_TIME_STEP_MS
_REPEAT_WINDOW_MAX = timing.REPEAT_WINDOW_MS_MAX // timing.CONFIG_TIME_STEP_MS


class ConfigSpi(wiring.Component):
    """Configuration word via SPI from the RP2350 (D-017)."""

    def __init__(self):
        super().__init__(interfaces.CONFIG_SPI)

    def elaborate(self, platform):
        m = Module()

        sck = Signal()
        mosi = Signal()
        cs_n = Signal(init=1)
        m.submodules.sync_sck = FFSynchronizer(self.sck, sck, reset_less=False)
        m.submodules.sync_mosi = FFSynchronizer(self.mosi, mosi, reset_less=False)
        m.submodules.sync_cs_n = FFSynchronizer(self.cs_n, cs_n, init=1, reset_less=False)

        sck_prev = Signal()
        cs_n_prev = Signal(init=1)
        m.d.sync += [sck_prev.eq(sck), cs_n_prev.eq(cs_n)]
        sck_rise = sck & ~sck_prev
        cs_rise = cs_n & ~cs_n_prev

        shift = Signal(interfaces.CONFIG_WORD_BITS)
        bits = Signal(range(interfaces.CONFIG_WORD_BITS + 2))
        with m.If(cs_n):
            m.d.sync += bits.eq(0)
        with m.Elif(sck_rise):
            m.d.sync += shift.eq((shift << 1) | mosi)
            with m.If(bits <= interfaces.CONFIG_WORD_BITS):
                m.d.sync += bits.eq(bits + 1)

        word = data.View(interfaces.ConfigWord, shift)
        default = interfaces.CONFIG_DEFAULT
        accepted = ((bits == interfaces.CONFIG_WORD_BITS)
                    & (word.magic == interfaces.CONFIG_MAGIC)
                    & (word.reserved == 0))
        pulse_ok = (word.pulse_len >= _PULSE_LEN_MIN) & (word.pulse_len <= _PULSE_LEN_MAX)
        window_ok = ((word.repeat_window >= _REPEAT_WINDOW_MIN)
                     & (word.repeat_window <= _REPEAT_WINDOW_MAX))

        with m.If(cs_rise & accepted):
            m.d.sync += [
                self.config.pulse_len.eq(
                    Mux(pulse_ok, word.pulse_len, default["pulse_len"])),
                self.config.repeat_window.eq(
                    Mux(window_ok, word.repeat_window, default["repeat_window"])),
                self.config.glitch_cycles.eq(word.glitch_cycles),
                self.config.led_mode.eq(word.led_mode),
            ]
        return m
