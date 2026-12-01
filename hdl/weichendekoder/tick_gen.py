# SPDX-License-Identifier: Apache-2.0
"""``TickGen``: Time base: ``tick_1us`` and ``tick_1ms`` strobes from ``F_CLK_HZ``.

Interface and behaviour: ``interfaces.TICK_GEN`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: All ticks 0.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class TickGen(wiring.Component):
    """Time base: ``tick_1us`` and ``tick_1ms`` strobes from ``F_CLK_HZ``."""

    def __init__(self):
        super().__init__(interfaces.TICK_GEN)

    def elaborate(self, platform):
        m = Module()
        return m
