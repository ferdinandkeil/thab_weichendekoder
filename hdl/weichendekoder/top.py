# SPDX-License-Identifier: Apache-2.0
"""Top-level module ``tt_um_ferdinandkeil_weichendekoder`` (placeholder).

This is a placeholder for the first GDS run (issue #1). It drives all coil
and shift register outputs to 0 and configures all bidirectional pins
(``uio``) as inputs, so all coils are off at all times. The only function is
the status LED ``uo_out[3]``, which follows the track input ``ui_in[0]``
through two flip-flops; reset clears them (D-007). This keeps one input
connected, which the hardening flow requires, and exercises ``clk`` and
``rst_n``.

It is replaced by the real top module (pin assignment and connections only,
ARCHITECTURE.md section 4.4). The port signature is the fixed Tiny Tapeout
user-module interface ``interfaces.TOP``.
"""

from amaranth import ClockDomain, Module, Signal
from amaranth.lib import wiring

from . import interfaces

#: Verilog module name required by Tiny Tapeout (``tt_um_`` + GitHub user + project).
TOP_NAME = "tt_um_ferdinandkeil_weichendekoder"


class Top(wiring.Component):
    """Placeholder top module with the Tiny Tapeout port list."""

    def __init__(self):
        super().__init__(interfaces.TOP)

    def elaborate(self, platform):
        m = Module()

        # Single clock domain "sync" from the Tiny Tapeout pins; synchronous
        # reset while rst_n is low.
        m.domains.sync = cd_sync = ClockDomain("sync")
        m.d.comb += [
            cd_sync.clk.eq(self.clk),
            cd_sync.rst.eq(~self.rst_n),
        ]

        # Status LED: track input through two flip-flops (both 0 after reset).
        led_stage1 = Signal()
        led_stage2 = Signal()
        m.d.sync += [
            led_stage1.eq(self.ui_in[0]),
            led_stage2.eq(led_stage1),
        ]

        m.d.comb += [
            self.uo_out.eq(led_stage2 << 3),  # only uo_out[3]; coils and shift register 0
            self.uio_out.eq(0),
            self.uio_oe.eq(0),  # all uio pins are inputs
        ]
        return m
