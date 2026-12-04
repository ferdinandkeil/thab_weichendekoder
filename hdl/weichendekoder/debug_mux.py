# SPDX-License-Identifier: Apache-2.0
"""``DebugMux``: Selects the receiver whose debug signals are shown (D-019).

Interface and behaviour: ``interfaces.DEBUG_MUX`` and ARCHITECTURE.md 5.2.
Test cases: area DBG in ``docs/test_cases.md``.

Behaviour: in every clock cycle ``debug`` = ``mm_debug`` if ``select_mm`` = 1,
otherwise ``dcc_debug``, in the same cycle. The module has no memory, so it
has no state to reset; with both inputs at 0 (as after reset of the
receivers) all debug outputs are 0.
"""

from amaranth import Mux, Module
from amaranth.lib import wiring

from . import interfaces


class DebugMux(wiring.Component):
    """Selects the receiver whose debug signals are shown (D-019)."""

    def __init__(self):
        super().__init__(interfaces.DEBUG_MUX)

    def elaborate(self, platform):
        m = Module()
        m.d.comb += self.debug.eq(Mux(self.select_mm, self.mm_debug, self.dcc_debug))
        return m
