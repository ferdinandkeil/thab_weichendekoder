# SPDX-License-Identifier: Apache-2.0
"""``DebugMux``: Selects the receiver whose debug signals are shown (D-019).

Interface and behaviour: ``interfaces.DEBUG_MUX`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: All debug outputs 0.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class DebugMux(wiring.Component):
    """Selects the receiver whose debug signals are shown (D-019)."""

    def __init__(self):
        super().__init__(interfaces.DEBUG_MUX)

    def elaborate(self, platform):
        m = Module()
        return m
