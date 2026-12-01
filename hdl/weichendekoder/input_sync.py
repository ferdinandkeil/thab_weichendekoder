# SPDX-License-Identifier: Apache-2.0
"""``InputSync``: Synchroniser and glitch filter for the track input.

Interface and behaviour: ``interfaces.INPUT_SYNC`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: ``track`` = 0.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class InputSync(wiring.Component):
    """Synchroniser and glitch filter for the track input."""

    def __init__(self):
        super().__init__(interfaces.INPUT_SYNC)

    def elaborate(self, platform):
        m = Module()
        return m
