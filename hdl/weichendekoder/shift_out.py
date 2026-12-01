# SPDX-License-Identifier: Apache-2.0
"""``ShiftOut``: Drives the two chained 74HCT595.

Interface and behaviour: ``interfaces.SHIFT_OUT`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: All outputs 0.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class ShiftOut(wiring.Component):
    """Drives the two chained 74HCT595."""

    def __init__(self):
        super().__init__(interfaces.SHIFT_OUT)

    def elaborate(self, platform):
        m = Module()
        return m
