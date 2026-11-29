# SPDX-License-Identifier: MIT
"""Top-level module ``tt_um_ferdinandkeil_weichendekoder`` (placeholder).

This is a placeholder for the first GDS run (issue #1). It drives every
output to 0 and configures all bidirectional pins (``uio``) as inputs. It
contains no logic and no state, so all coils are off at all times.

It is replaced by the real top module (pin assignment and connections only,
ARCHITECTURE.md section 4.4) once ``interfaces.py`` is frozen. The port
signature below is the fixed Tiny Tapeout user-module interface; it moves to
``interfaces.py`` together with that change.
"""

from amaranth import Module
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out

#: Verilog module name required by Tiny Tapeout (``tt_um_`` + GitHub user + project).
TOP_NAME = "tt_um_ferdinandkeil_weichendekoder"


class Top(wiring.Component):
    """Placeholder top module with the Tiny Tapeout port list."""

    ui_in: In(8)  # dedicated inputs
    uo_out: Out(8)  # dedicated outputs
    uio_in: In(8)  # bidirectional pins: input path
    uio_out: Out(8)  # bidirectional pins: output path
    uio_oe: Out(8)  # bidirectional pins: output enable (1 = output)
    ena: In(1)  # high while the design is selected
    clk: In(1)  # clock
    rst_n: In(1)  # reset, active low

    def elaborate(self, platform):
        m = Module()
        m.d.comb += [
            self.uo_out.eq(0),
            self.uio_out.eq(0),
            self.uio_oe.eq(0),  # all uio pins are inputs
        ]
        return m
