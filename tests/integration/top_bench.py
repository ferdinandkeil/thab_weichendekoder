# SPDX-License-Identifier: Apache-2.0
"""Icarus Verilog bench for the test cases of areas TOP and SAFE (issue #47).

``Top`` runs as Verilog exported from it (with ``amaranth.back.verilog``, as
``tools/export.py`` does) in Icarus Verilog: the Amaranth simulator manages
about 10 000 cycles per second for the whole design, Icarus about ten times as
many, and the cases of areas TOP and SAFE need up to several million cycles
each (area SAFE, Long runs). Stimulus and checks: ``top_pins.py``.
"""

import subprocess
import tempfile
from pathlib import Path

from amaranth.back import verilog

from top_pins import Pins
from weichendekoder.top import TOP_NAME, Top

BENCH_V = r"""
`timescale 1ns/1ns
module bench;
  reg clk = 0;
  reg rst_n = 0;
  reg ena = 1;
  reg [7:0] ui_in = 8'h01;
  reg [7:0] uio_in = 8'h80;
  wire [7:0] uo_out, uio_out, uio_oe;
  NAME dut (
    .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out),
    .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));
  integer fin, fout, r, cycle, length, ev, ev_ui, ev_uio, ev_rst, ev_clk;
  reg run_clk;
  reg [23:0] prev;
  reg [8*1024-1:0] stim_path, log_path;
  initial begin
    if (!$value$plusargs("stim=%s", stim_path)) $fatal(1, "no +stim");
    if (!$value$plusargs("log=%s", log_path)) $fatal(1, "no +log");
    fin = $fopen(stim_path, "r");
    fout = $fopen(log_path, "w");
    r = $fscanf(fin, "%d\n", length);
    r = $fscanf(fin, "%d %h %h %d %d\n", ev, ev_ui, ev_uio, ev_rst, ev_clk);
    run_clk = 1;
    prev = 24'bx;
    for (cycle = 1; cycle <= length; cycle = cycle + 1) begin
      #125;
      while (r == 5 && ev == cycle) begin
        ui_in = ev_ui; uio_in = ev_uio; rst_n = ev_rst; run_clk = ev_clk;
        r = $fscanf(fin, "%d %h %h %d %d\n", ev, ev_ui, ev_uio, ev_rst, ev_clk);
      end
      #125 clk = 0;
      #125;
      if ({uo_out, uio_out, uio_oe} !== prev) begin
        $fwrite(fout, "%0d %h %h %h\n", cycle, uo_out, uio_out, uio_oe);
        prev = {uo_out, uio_out, uio_oe};
      end
      #125 if (run_clk) clk = 1;
    end
    $fclose(fout);
    $finish;
  end
endmodule
""".replace("NAME", TOP_NAME)

_BUILDS = {}


def _build(mm, uart=False):
    """Export ``Top(mm=mm, uart=uart)`` and compile it with the bench, once per
    process and configuration."""
    if (mm, uart) not in _BUILDS:
        d = Path(tempfile.mkdtemp(prefix=f"top_bench_mm{int(mm)}_uart{int(uart)}_"))
        (d / "top.v").write_text(verilog.convert(Top(mm=mm, uart=uart), name=TOP_NAME, emit_src=False))
        (d / "bench.v").write_text(BENCH_V)
        subprocess.run(
            ["iverilog", "-g2012", "-o", str(d / "sim.vvp"), str(d / "top.v"), str(d / "bench.v")],
            check=True,
            capture_output=True,
        )
        _BUILDS[(mm, uart)] = d
    return _BUILDS[(mm, uart)]


def simulate(run, length=None, *, mm=False, uart=False):
    """Simulate ``run`` up to cycle ``length`` (default ``run.now``) and return
    the :class:`Pins`, already checked against P1–P4 (see ``Pins.check``).
    ``mm`` and ``uart`` are the parameters of ``Top`` (area TOP,
    Configurations)."""
    length = run.now if length is None else length
    d = _build(mm, uart)
    with tempfile.TemporaryDirectory(dir=d) as t:
        stim, log = Path(t) / "stim.txt", Path(t) / "log.txt"
        stim.write_text(run.lines(length))
        subprocess.run(
            ["vvp", "-n", str(d / "sim.vvp"), f"+stim={stim}", f"+log={log}"],
            check=True,
            capture_output=True,
        )
        changes = []
        for line in log.read_text().splitlines():
            cycle, uo, uio, oe = line.split()
            assert "x" not in (uo + uio + oe).lower(), f"undefined output in cycle {cycle}: {line}"
            changes.append((int(cycle), int(uo, 16), int(uio, 16), int(oe, 16)))
    return Pins(changes, run, length)
