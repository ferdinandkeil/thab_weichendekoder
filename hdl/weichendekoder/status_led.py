# SPDX-License-Identifier: Apache-2.0
"""``StatusLed``: Status LED with four modes (D-020).

Interface and behaviour: ``interfaces.STATUS_LED`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: LED off. The skeleton does not yet pass commands on.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class StatusLed(wiring.Component):
    """Status LED with four modes (D-020)."""

    def __init__(self):
        super().__init__(interfaces.STATUS_LED)

    def elaborate(self, platform):
        m = Module()
        return m
