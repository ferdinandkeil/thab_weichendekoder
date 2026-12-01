# SPDX-License-Identifier: Apache-2.0
"""``ProtocolMux``: Merges both receivers and discards repetitions (D-018).

Interface and behaviour: ``interfaces.PROTOCOL_MUX`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: No command.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class ProtocolMux(wiring.Component):
    """Merges both receivers and discards repetitions (D-018)."""

    def __init__(self):
        super().__init__(interfaces.PROTOCOL_MUX)

    def elaborate(self, platform):
        m = Module()
        return m
