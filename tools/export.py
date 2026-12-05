#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Export the Amaranth design to Verilog for Tiny Tapeout.

This is the only way the Verilog in ``src/`` is produced (CLAUDE.md).

Usage:
    python tools/export.py           write src/project.v
    python tools/export.py --check   exit with status 1 if src/project.v
                                     differs from a fresh export
"""

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "hdl"))

from amaranth.back import verilog  # noqa: E402

from weichendekoder.top import TOP_NAME, Top  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import export_config  # noqa: E402

OUTPUT = REPO / "src" / "project.v"

HEADER = """\
// SPDX-License-Identifier: Apache-2.0
// GENERATED FILE - DO NOT EDIT.
// Produced by tools/export.py from the Amaranth sources in hdl/.
"""


def export() -> str:
    """Return the Verilog text of the top module."""
    top = Top(mm=export_config.MM, uart=export_config.UART)
    return HEADER + verilog.convert(top, name=TOP_NAME, emit_src=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare src/project.v with a fresh export instead of writing it",
    )
    args = parser.parse_args()

    text = export()
    if args.check:
        current = OUTPUT.read_text() if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT.relative_to(REPO)} is out of date; run tools/export.py")
            return 1
        print(f"{OUTPUT.relative_to(REPO)} is up to date")
        return 0

    OUTPUT.write_text(text)
    print(f"wrote {OUTPUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
