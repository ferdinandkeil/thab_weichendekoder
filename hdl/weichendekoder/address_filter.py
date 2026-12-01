# SPDX-License-Identifier: Apache-2.0
"""``AddressFilter``: Forwards commands for this decoder's block as local commands.

Interface and behaviour: ``interfaces.ADDRESS_FILTER`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: No command.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class AddressFilter(wiring.Component):
    """Forwards commands for this decoder's block as local commands."""

    def __init__(self):
        super().__init__(interfaces.ADDRESS_FILTER)

    def elaborate(self, platform):
        m = Module()
        return m
