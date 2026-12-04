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
        # MEASUREMENT ONLY (branch 54-gds-measure, never merged): pass the
        # command path through so that synthesis keeps the modules in front
        # of and behind StatusLed. The LED logic itself is missing.
        m.d.comb += [
            self.cmd_out.valid.eq(self.cmd_in.valid),
            self.cmd_out.payload.eq(self.cmd_in.payload),
        ]
        return m
