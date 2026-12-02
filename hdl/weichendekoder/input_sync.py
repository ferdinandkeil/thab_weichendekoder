# SPDX-License-Identifier: Apache-2.0
"""``InputSync``: Synchroniser and glitch filter for the track input.

Interface and behaviour: ``interfaces.INPUT_SYNC`` and ARCHITECTURE.md 5.2.

Behaviour, with N = ``glitch_cycles``:

* ``raw`` passes two synchroniser flip-flops and is then inverted, so the
  synchronised level is 1 while the optocoupler conducts.
* A new synchronised level reaches ``track`` only if it lasts at least N
  consecutive clock cycles; a shorter pulse never appears on ``track``. If the
  level returns before N cycles, the count starts again with the next change.
* ``track`` follows ``raw`` exactly 2 + N clock cycles later, for rising and
  falling edges alike, so every pulse that passes keeps its length. With
  N = 0 there is no filter and ``track`` is the synchronised level.
* N is read in every clock cycle; a change takes effect immediately.

Safe state after reset: ``track`` = 0 (optocoupler not conducting).
"""

from amaranth import Module, Signal
from amaranth.lib import wiring

from . import interfaces, timing


class InputSync(wiring.Component):
    """Synchroniser and glitch filter for the track input."""

    def __init__(self):
        super().__init__(interfaces.INPUT_SYNC)

    def elaborate(self, platform):
        # The counter ``stable`` is sized from GLITCH_CYCLES_MAX but must
        # reach every value the port can carry minus one; otherwise it would
        # wrap for a large ``glitch_cycles`` and ``track`` would never change.
        # Raised explicitly instead of ``assert``, which ``python -O`` removes.
        port_max = (1 << len(self.glitch_cycles)) - 1
        if timing.GLITCH_CYCLES_MAX < port_max:
            raise ValueError(
                f"timing.GLITCH_CYCLES_MAX = {timing.GLITCH_CYCLES_MAX} is below the "
                f"largest value of the {len(self.glitch_cycles)}-bit port "
                f"glitch_cycles ({port_max})"
            )

        m = Module()

        # Two-flip-flop synchroniser. The pin goes straight into the first
        # stage, without logic in between.
        # ASSUMPTION: both stages are 1 after reset, the pin level of an
        # optocoupler that does not conduct. The release of reset therefore
        # never looks like an edge on the track, not even with N = 0 (same
        # rule as for cs_n in ConfigSpi, D-025).
        raw_meta = Signal(init=1)
        raw_sync = Signal(init=1)
        m.d.sync += [
            raw_meta.eq(self.raw),
            raw_sync.eq(raw_meta),
        ]

        # Synchronised level: 1 while the optocoupler conducts.
        level = Signal()
        m.d.comb += level.eq(~raw_sync)

        # Glitch filter.
        # ``held`` is the filtered level. ``stable`` counts the earlier clock
        # cycles in which ``level`` has differed from ``held`` without
        # interruption; the current cycle is the (stable + 1)-th. The new
        # level is taken over at the end of its N-th cycle, so ``held``
        # follows ``level`` N cycles later. ``stable`` stops below N, so it
        # needs values up to GLITCH_CYCLES_MAX - 1 only.
        held = Signal()
        stable = Signal(range(timing.GLITCH_CYCLES_MAX))

        # ASSUMPTION: a level passes if it lasts at least N cycles (">= N",
        # not "> N"); ``track`` then follows ``raw`` 2 + N cycles later.
        # N = 0 and N = 1 both let every sampled level through and differ only
        # in this delay.
        # ASSUMPTION: N is compared in every cycle without being stored; ">="
        # keeps a count running correctly if N is lowered during it. A change
        # of N can only affect the one edge that is being counted.
        with m.If(level == held):
            m.d.sync += stable.eq(0)
        with m.Elif(stable + 1 >= self.glitch_cycles):
            m.d.sync += [
                held.eq(level),
                stable.eq(0),
            ]
        with m.Else():
            m.d.sync += stable.eq(stable + 1)

        # N = 0: no filter, ``track`` is the synchronised level itself
        # (``held`` then trails it by one cycle, so a later change of N to
        # a non-zero value continues without a jump).
        with m.If(self.glitch_cycles == 0):
            m.d.comb += self.track.eq(level)
        with m.Else():
            m.d.comb += self.track.eq(held)

        return m
