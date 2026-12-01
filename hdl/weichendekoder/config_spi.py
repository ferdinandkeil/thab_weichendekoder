# SPDX-License-Identifier: Apache-2.0
"""``ConfigSpi``: Configuration word via SPI from the RP2350 (D-017).

Interface and behaviour: ``interfaces.CONFIG_SPI`` and ARCHITECTURE.md 5.2.

Skeleton from the interface pull request (issue #11). It has the final
signature but no behaviour yet: all outputs stay at their reset value.
Safe state: ``config`` holds the defaults.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class ConfigSpi(wiring.Component):
    """Configuration word via SPI from the RP2350 (D-017)."""

    def __init__(self):
        super().__init__(interfaces.CONFIG_SPI)

    def elaborate(self, platform):
        m = Module()
        return m
