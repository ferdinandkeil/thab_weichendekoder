# SPDX-License-Identifier: Apache-2.0
"""``DccReceiver``: DCC receiver for basic accessory packets and reset packets.

Interface and behaviour: ``interfaces.DCC_RECEIVER`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: No command, no debug strobe, no diagnostic event.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class DccReceiver(wiring.Component):
    """DCC receiver for basic accessory packets and reset packets."""

    def __init__(self):
        super().__init__(interfaces.DCC_RECEIVER)

    def elaborate(self, platform):
        m = Module()
        return m
