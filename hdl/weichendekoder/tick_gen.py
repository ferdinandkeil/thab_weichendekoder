# SPDX-License-Identifier: Apache-2.0
"""``TickGen``: Time base: ``tick_1us`` and ``tick_1ms`` strobes from ``F_CLK_HZ``.

Interface and behaviour: ``interfaces.TICK_GEN`` and ARCHITECTURE.md 4.2, 5.2.

Behaviour, with P = ``TICK_1US_CYCLES`` and K = ``TICK_1MS_TICKS_1US``
(cycle 1 is the first clock cycle after the release of reset; D-031):

* ``tick_1us`` is 1 for one clock cycle in every cycle that is a multiple
  of P, so the first one comes one full period after reset.
* ``tick_1ms`` is 1 together with every K-th ``tick_1us``, so the first one
  comes one full millisecond after reset and every ``tick_1ms`` coincides
  with a ``tick_1us``.

Both strobes are decoded from the counter states without an extra register.
They are consumed only by synchronous logic in the same clock domain, so
glitches between clock edges do not matter.

Safe state after reset: both counters 0, both strobes 0 until the first
full period has passed.
"""

from amaranth import Module, Signal
from amaranth.lib import wiring

from . import interfaces, timing


class TickGen(wiring.Component):
    """Time base: ``tick_1us`` and ``tick_1ms`` strobes from ``F_CLK_HZ``."""

    def __init__(self):
        super().__init__(interfaces.TICK_GEN)

    def elaborate(self, platform):
        # A strobe must be 1 for one cycle and 0 in between. With fewer than
        # two cycles per microsecond, tick_1us would be 1 all the time.
        # Raised explicitly instead of ``assert``, which ``python -O`` removes.
        if timing.TICK_1US_CYCLES < 2:
            raise ValueError(
                f"timing.TICK_1US_CYCLES = {timing.TICK_1US_CYCLES}: a one-cycle "
                "strobe needs at least 2 clock cycles per microsecond"
            )
        if timing.TICK_1MS_TICKS_1US < 2:
            raise ValueError(
                f"timing.TICK_1MS_TICKS_1US = {timing.TICK_1MS_TICKS_1US} must be at least 2"
            )

        m = Module()

        # Clock cycles within the current microsecond: 0 … P - 1.
        cycle = Signal(range(timing.TICK_1US_CYCLES))
        # tick_1us strobes within the current millisecond: 0 … K - 1.
        micro = Signal(range(timing.TICK_1MS_TICKS_1US))

        last_cycle = cycle == timing.TICK_1US_CYCLES - 1
        last_micro = micro == timing.TICK_1MS_TICKS_1US - 1

        # Cycle 1 after reset has cycle = 0; the strobe comes in the cycle
        # with cycle = P - 1, i.e. cycle P, P·2, … (D-031).
        m.d.comb += [
            self.tick_1us.eq(last_cycle),
            self.tick_1ms.eq(last_cycle & last_micro),
        ]

        with m.If(last_cycle):
            m.d.sync += cycle.eq(0)
            with m.If(last_micro):
                m.d.sync += micro.eq(0)
            with m.Else():
                m.d.sync += micro.eq(micro + 1)
        with m.Else():
            m.d.sync += cycle.eq(cycle + 1)

        return m
