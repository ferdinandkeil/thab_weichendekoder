#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Estimate the size of every module with Yosys, without the PDK.

Synthesises each Amaranth component of ``hdl/weichendekoder`` and the top
module with ``yowasp-yosys`` (generic ``synth``, no cell library) and prints
the number of flip-flops and logic cells per module. This is a quick local
check for "use registers sparingly" (CLAUDE.md) and for comparing a branch
with ``main``. It is **not** an area in µm²: that comes only from the GDS run
in CI (issue #22).

Usage:
    python tools/area_estimate.py                    print a table
    python tools/area_estimate.py --json out.json    also save the figures
    python tools/area_estimate.py --compare main.json
                                                     add the change against
                                                     figures saved earlier
"""

import argparse
import importlib
import inspect
import json
import pkgutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "hdl"))

from amaranth.back import rtlil  # noqa: E402
from amaranth.hdl import Signal  # noqa: E402
from amaranth.lib import wiring  # noqa: E402

import weichendekoder  # noqa: E402

#: Yosys command; ``yowasp-yosys`` is the pinned WebAssembly build (requirements.txt).
YOSYS = "yowasp-yosys"


def find_components(package=weichendekoder):
    """Return {name: class} for every Component defined in the package."""
    found = {}
    for info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module(f"{package.__name__}.{info.name}")
        for name, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, wiring.Component)
                and obj is not wiring.Component
                and obj.__module__ == module.__name__
            ):
                found[name] = obj
    return dict(sorted(found.items()))


def to_rtlil(component):
    """Convert one component instance to RTLIL text.

    Only real signals become ports; the constant ``ready`` of
    ``always_ready`` streams cannot be a port of a stand-alone netlist.
    """
    ports = [
        value
        for _, _, value in component.signature.flatten(component)
        if isinstance(value, Signal)
    ]
    return rtlil.convert(component, name="top", ports=ports)


def is_flip_flop(cell_type: str) -> bool:
    """True for every Yosys gate-level flip-flop type ($_DFF_P_, $_SDFFE_PP0P_, ...)."""
    return "DFF" in cell_type


def is_latch(cell_type: str) -> bool:
    """True for gate-level latches, which the design must not contain (CLAUDE.md)."""
    return "DLATCH" in cell_type or cell_type.startswith("$_SR_")


def synthesise(rtlil_text: str) -> dict:
    """Run generic synthesis and return {"flip_flops", "cells", "latches"}."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "design.il"
        stat = Path(tmp) / "stat.json"
        src.write_text(rtlil_text)
        # YoWASP only sees the working directory, so run there with relative paths.
        script = f"read_rtlil {src.name}; synth -flatten -top top; tee -q -o {stat.name} stat -json"
        subprocess.run([YOSYS, "-q", "-p", script], cwd=tmp, check=True, capture_output=True)
        report = json.loads(stat.read_text())
    by_type = report["modules"]["\\top"]["num_cells_by_type"]
    return {
        "flip_flops": sum(n for t, n in by_type.items() if is_flip_flop(t)),
        "latches": sum(n for t, n in by_type.items() if is_latch(t)),
        "cells": sum(by_type.values()),
    }


def estimate(components=None) -> dict:
    """Return {module name: figures} for the given or all components."""
    components = components or find_components()
    return {name: synthesise(to_rtlil(cls())) for name, cls in components.items()}


def format_table(figures: dict, baseline: dict | None = None) -> str:
    """Plain-text table; with a baseline, add the change per module."""
    header = f"{'Module':<16} {'Flip-flops':>10} {'Cells':>8}"
    if baseline is not None:
        header += f" {'ΔFF':>6} {'ΔCells':>7}"
    lines = [header, "-" * len(header)]
    for name, f in figures.items():
        line = f"{name:<16} {f['flip_flops']:>10} {f['cells']:>8}"
        if baseline is not None:
            base = baseline.get(name, {"flip_flops": 0, "cells": 0})
            line += f" {f['flip_flops'] - base['flip_flops']:>+6} {f['cells'] - base['cells']:>+7}"
        if f["latches"]:
            line += f"  LATCHES: {f['latches']}"
        lines.append(line)
    lines.append(
        "Generic Yosys synthesis without the PDK: counts only, not µm². "
        "Area in µm² comes from the CI GDS run."
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path, help="save the figures to this file")
    parser.add_argument("--compare", type=Path, help="figures saved earlier, e.g. on main")
    args = parser.parse_args()

    figures = estimate()
    baseline = json.loads(args.compare.read_text()) if args.compare else None
    print(format_table(figures, baseline))
    if args.json:
        args.json.write_text(json.dumps(figures, indent=2) + "\n")
    if any(f["latches"] for f in figures.values()):
        print("error: latches found; the design must not contain latches (CLAUDE.md)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
