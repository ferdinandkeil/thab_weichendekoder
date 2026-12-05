# SPDX-License-Identifier: Apache-2.0
"""Configuration of ``Top`` that ``tools/export.py`` exports to ``src/``.

Plain Python without Amaranth, so that the cocotb tests in ``test/`` (RTL and
gate level) can read which configuration the Verilog under test was built
with. The values are decided at the cut-off for MM and the UART (D-043,
D-046) and change only together with ``src/project.v``.
"""

#: ``Top(mm=...)``: include ``MmReceiver`` (ARCHITECTURE.md 4.4, D-043).
MM = False

#: ``Top(uart=...)``: include ``DiagUart`` at ``uio[4]`` (ARCHITECTURE.md 4.4, D-046).
UART = False
