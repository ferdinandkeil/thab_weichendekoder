# SPDX-License-Identifier: Apache-2.0
"""``CoilSequencer``: Coil control: one coil at a time, pulse length, hard limit (S1, S2, S3).

Interface and behaviour: ``interfaces.COIL_SEQUENCER`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: All coils off, ``active`` = 0, no diagnostic event.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class CoilSequencer(wiring.Component):
    """Coil control: one coil at a time, pulse length, hard limit (S1, S2, S3)."""

    def __init__(self):
        super().__init__(interfaces.COIL_SEQUENCER)

    def elaborate(self, platform):
        m = Module()
        return m
