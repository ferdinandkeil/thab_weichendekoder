# SPDX-License-Identifier: Apache-2.0
"""``MmReceiver``: MM receiver for solenoid packets (Soll).

Interface and behaviour: ``interfaces.MM_RECEIVER`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: No command, no debug strobe, no diagnostic event.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class MmReceiver(wiring.Component):
    """MM receiver for solenoid packets (Soll)."""

    def __init__(self):
        super().__init__(interfaces.MM_RECEIVER)

    def elaborate(self, platform):
        m = Module()
        return m
