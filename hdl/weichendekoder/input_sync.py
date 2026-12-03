# SPDX-License-Identifier: Apache-2.0
"""``InputSync``: Synchroniser and glitch filter for the track input.

Interface and behaviour: ``interfaces.INPUT_SYNC`` and ARCHITECTURE.md 5.2.
The exact counting rests on assumptions A1–A4, to be recorded as D-030 in
``docs/decisions.md``. Clock edges are counted from a change of ``raw``: edge 1
is the first rising edge after it. N(k) is the value of ``glitch_cycles`` at
edge k.

Behaviour:

* ``raw`` passes two synchroniser flip-flops and is then inverted, so the
  synchronised level is 1 while the optocoupler conducts.
* ``track`` after edge k depends only on ``raw`` and ``glitch_cycles`` at the
  edges up to k. A change of ``raw`` appears on ``track`` after the first edge
  k with k >= 2 + N(k), unless the input changes back before (A2, A3).
* With N constant (A1, A2): a new level reaches ``track`` only if it is present
  for at least N consecutive edges; a shorter pulse never appears on
  ``track``. If the level returns before N cycles, the count starts again with
  the next change. ``track`` follows ``raw`` exactly 2 + N cycles later, for
  rising and falling edges alike. A pulse that passes keeps its length in
  cycles if the stretches before and after it pass as well. With N = 0 there
  is no filter and ``track`` is the synchronised level; N = 1 does not filter
  either and only adds one cycle of delay.
* If N changes while a change of ``raw`` is being counted, that pulse can be
  shortened, lengthened or lost (A3). A change of N never produces an edge on
  ``track`` that the input did not have.

Safe state after reset: ``track`` = 0 (optocoupler not conducting, A4).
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
        # ASSUMPTION (D-030, A4): both stages are 1 after reset, the pin level
        # of an optocoupler that does not conduct. The release of reset
        # therefore never looks like an edge on the track, not even with
        # N = 0 (same rule as for cs_n in ConfigSpi, D-025).
        raw_meta = Signal(init=1)
        raw_sync = Signal(init=1)
        m.d.sync += [
            raw_meta.eq(self.raw),
            raw_sync.eq(raw_meta),
        ]

        # Synchronised level: 1 while the optocoupler conducts.
        level = Signal()
        m.d.comb += level.eq(~raw_sync)

        # ASSUMPTION (D-030, A3): N is read at every edge without being kept
        # for a running count. Whether N = 0 (no filter) is stored at every
        # edge in ``no_filter``, so that ``track`` after edge k depends only
        # on the inputs at the edges up to k and never directly on the
        # current port value. Its reset value does not matter for ``track``:
        # after reset ``level`` and ``held`` are both 0. 0 matches the default
        # N = 4.
        no_filter = Signal()
        m.d.sync += no_filter.eq(self.glitch_cycles == 0)

        # Glitch filter.
        # ``held`` is the filtered level. ``stable`` counts the earlier edges
        # at which ``level`` has differed from ``held`` without interruption;
        # the current edge is the (stable + 1)-th. The new level is taken over
        # at its N-th edge, so ``held`` follows ``level`` N cycles later.
        # ``stable`` stops below N, so it needs values up to
        # GLITCH_CYCLES_MAX - 1 only.
        held = Signal()
        stable = Signal(range(timing.GLITCH_CYCLES_MAX))

        # ASSUMPTION (D-030, A1, A2): a level passes if it is present at
        # least N edges (">= N", not "> N"); ``track`` then follows ``raw``
        # 2 + N cycles later. N = 0 and N = 1 both let every sampled level
        # through and differ only in this delay.
        # ASSUMPTION (D-030, A3): ">=" keeps a count running correctly if N is
        # lowered during it.
        with m.If(no_filter):
            # Unfiltered: ``held`` trails ``level`` by one cycle, so a later
            # change to N > 0 continues from the level ``track`` shows.
            m.d.sync += [
                held.eq(level),
                stable.eq(0),
            ]
        with m.Elif(level == held):
            m.d.sync += stable.eq(0)
        with m.Elif(stable + 1 >= self.glitch_cycles):
            m.d.sync += [
                held.eq(level),
                stable.eq(0),
            ]
        with m.Else():
            m.d.sync += stable.eq(stable + 1)

        with m.If(no_filter):
            m.d.comb += self.track.eq(level)
        with m.Else():
            m.d.comb += self.track.eq(held)

        return m
