![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/pytest/badge.svg)

# Weichendekoder – turnout decoder on Tiny Tapeout

A digital turnout (accessory) decoder for Märklin model railways, built as an
ASIC on [Tiny Tapeout](https://tinytapeout.com) GF 26e (GlobalFoundries
gf180mcu). It is controlled by a Märklin Mobile Station 2 and receives DCC and,
optionally, Märklin-Motorola accessory commands.

The design is written in [Amaranth](https://amaranth-lang.org) and exported to
Verilog for the Tiny Tapeout flow.

## Documents

- [ARCHITECTURE.md](ARCHITECTURE.md) – governing project description (German)
- [CLAUDE.md](CLAUDE.md) – collaboration rules (German)
- [docs/protocols.md](docs/protocols.md) – protocol knowledge and sources
- [docs/test_cases.md](docs/test_cases.md) – test case catalogue
- [docs/decisions.md](docs/decisions.md) – decision log
- [tests/captures/README.md](tests/captures/README.md) – MS2 captures
- [docs/info.md](docs/info.md) – Tiny Tapeout datasheet page

## Repository layout

| Path | Content |
|---|---|
| `hdl/weichendekoder/` | Amaranth sources |
| `tools/export.py` | Verilog export; the only way `src/` is produced |
| `tools/render_diagrams.py` | Renders the WaveDrom diagrams in `docs/diagrams/` |
| `tools/area_estimate.py` | Local size estimate per module (flip-flops and cells) |
| `tools/capture_to_edges.py` | Converts an oscilloscope capture (Rigol `.bin`) into an edge list for `tests/captures/` |
| `tools/siggen/` | Test signal generator for DCC and MM (pure Python, independent of `hdl/`) |
| `src/` | Generated Verilog and Tiny Tapeout hardening configuration |
| `tests/` | pytest tests (unit, integration, captures) |
| `test/` | cocotb tests from the template (RTL and gate level) |
| `.devcontainer/` | Development container with pinned tool versions |

## Development

All development and testing happens in the devcontainer (`.devcontainer/`).

```sh
pytest -n auto              # all project tests, on all cores (pytest-xdist)
pytest -n auto -m "not slow"  # without the long tests (capture replays)
pytest tests/unit/test_<module>.py  # tests of one module
python tools/export.py      # regenerate src/project.v
python tools/export.py --check
python tools/render_diagrams.py         # render docs/diagrams/*.json5 to SVG
python tools/render_diagrams.py --check
python tools/area_estimate.py           # flip-flops and cells per module
python tools/capture_to_edges.py capture.bin tests/captures/<name>.csv
make -C test                # cocotb RTL test of the template testbench
```

`tools/area_estimate.py` synthesises every module with Yosys (`yowasp-yosys`,
a WebAssembly build pinned in `requirements.txt`) without the gf180mcu cell
library. It reports flip-flop and cell counts (cells include the flip-flops), not
µm², and fails if it finds a latch. To compare a branch with `main`, save the figures on `main` with
`--json main.json` and run the branch with `--compare main.json`. The area in
µm² comes only from the GDS run in CI.

## Authors

Santiago Cabrera Schmitt, Moritz Schüßler, Ferdinand Keil

## License

This project is licensed under the Apache License 2.0, see [LICENSE](LICENSE)
and [NOTICE](NOTICE).

It is based on the Tiny Tapeout GF Verilog template,
<https://github.com/TinyTapeout/ttgf-verilog-template>, commit `e0d770f`,
which is also licensed under the Apache License 2.0. The files below were taken
over from the template and keep their original notices. As required by
Apache-2.0 §4(b), changes made in this project are listed here and, where the
file format allows comments, in a note at the top of the file.

| File | Changes in this project |
|---|---|
| `.devcontainer/Dockerfile` | Pinned tool versions (D-002), installs `requirements.txt`, Node.js and `wavedrom-cli` (D-009) |
| `.devcontainer/copy_tt_support_tools.sh` | No `git pull` (keeps pinned version) |
| `.devcontainer/devcontainer.json` | unchanged |
| `.github/workflows/docs.yaml` | `pdk: gf180mcuD` (template falls back to sky130A) |
| `.github/workflows/fpga.yaml` | unchanged |
| `.github/workflows/gds.yaml` | unchanged |
| `.github/workflows/test.yaml` | Icarus Verilog 13.0, Python 3.12, installs `requirements.txt` (D-002) |
| `.gitignore` | Project entries appended, change note |
| `.vscode/extensions.json`, `.vscode/settings.json` | unchanged |
| `docs/info.md` | Project description |
| `info.yaml` | Project data and pinout filled in |
| `src/config.json` | unchanged |
| `test/Makefile`, `test/README.md`, `test/requirements.txt`, `test/tb.gtkw` | unchanged |
| `test/tb.v` | Module name |
| `test/test.py` | Example check replaced by test cases TC-PH-01..03 |

`src/project.v` from the template was replaced entirely by the Verilog
generated from this project's Amaranth sources.
