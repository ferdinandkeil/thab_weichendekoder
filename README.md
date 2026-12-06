![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/pytest/badge.svg)

# Weichendekoder – turnout decoder on Tiny Tapeout

A digital turnout (accessory) decoder for Märklin model railways, built as an
ASIC on [Tiny Tapeout](https://tinytapeout.com) GF 26e (GlobalFoundries
gf180mcu, 2 × 2 tiles). It is controlled by a Märklin Mobile Station 2 (MS2)
and switches the solenoid coils of 8 turnouts.

- **Two protocols:** DCC basic accessory packets (RCN-213) and
  Märklin-Motorola (MM) accessory packets, read from the track signal through an
  optocoupler; MM reception is switched on with the `MM_ENABLE` input.
- **8 turnouts per address block,** 64 blocks selected by DIP switches, with the
  numbering of the MS2.
- **Safe coil driving:** at most one coil on at any time, a configurable pulse
  (default 250 ms) and a hard limit of 1200 ms that cannot be switched off;
  faulty or incomplete packets never switch a coil.
- **Outputs:** 16 coils through two 74HCT595 shift registers, the first two
  turnouts also directly on four pins; a status LED.
- **Commissioning aids:** a diagnostic UART (one text line per received command,
  error or hard-limit event, 19200 baud), debug strobes for a logic analyser, and an optional SPI
  configuration word for pulse length, repetition window, glitch filter and LED
  mode.
- [**Datasheet:** pins, configuration, UART format, external hardware](docs/info.md)

The design is written in [Amaranth](https://amaranth-lang.org) and exported to
Verilog for the Tiny Tapeout flow.

## Hardening result

From the GitHub Actions `gds` run of the submitted configuration (MM and UART
included, D-051; the design is unchanged since PR #90): 2 × 2 tiles at
**37.3 % utilisation**, 385 flip-flops, setup slack +284 ns and hold slack
+0.15 ns at the 2 MHz clock, no DRC, LVS or antenna errors, Tiny Tapeout
precheck passed, gate-level test passed. The flow reports 366 max-slew
warnings, all in the slow corners (125 °C, 3.0 V), and 23 max-fanout warnings;
with 284 ns of setup slack they have no timing effect (D-051).

## How it is tested

There is no FPGA prototype: the chip runs on hardware for the first time when
it comes back from the fab. Tests are therefore the only evidence, and they are
built so that they do not just repeat what the design does.

- **Catalogue first.** Every test case is written down in plain language in
  [docs/test_cases.md](docs/test_cases.md) before its test, with the input, the
  expected result and its source: the standards (RCN-210/211/213, NMRA S-9.x),
  [docs/protocols.md](docs/protocols.md), a capture, or a project decision in
  [docs/decisions.md](docs/decisions.md) or ARCHITECTURE.md. Expected values
  never come from simulation output.
- **Independent signal generator.** The DCC and MM test signals come from a
  generator in `tools/siggen/` that was written separately from the receivers,
  in its own sessions, and has its own test cases against the DCC standards and,
  for MM (which has no standard), against documented secondary sources.
- **Real MS2 captures.** Track signals of the MS2 were recorded with an
  oscilloscope and are replayed through the design, among them 3 minutes of
  operation with running locomotives and switched turnouts
  ([tests/captures/](tests/captures/README.md)); the expected commands come from
  an independent decode of the recordings.
- **Safety at the pins.** The safety requirements (one coil at most, hard pulse
  limit, all off after reset, no switching on faulty input, nothing new on a
  lost signal) are checked on the complete design at its pins (without the
  diagnostic UART, which only observes; D-051), including long
  runs with disturbed signals.
- **Gate level.** The cocotb tests in `test/` run on the RTL and on the netlist
  produced by the hardening flow, with DCC, MM and the UART.
- **Tests that can fail.** In the reviews of many pull requests, deliberately
  broken copies of the design (mutations) were used to show that the tests
  really catch the fault.
- **Independent review.** Every pull request is reviewed by a separate AI
  session that knows only the documents and the change, and approved by a
  person; before submission the frozen state is reviewed again as a whole
  (issue #98).

In numbers: about 230 test cases in the catalogue, 2106 pytest tests (1587 fast,
519 long ones such as capture replays and safety runs) and 10 cocotb tests,
all run by the CI on every pull request.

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
| `src/config.json` | `CLOCK_PERIOD` set to 500 ns (2 MHz) |
| `test/Makefile`, `test/README.md`, `test/requirements.txt`, `test/tb.gtkw` | unchanged |
| `test/tb.v` | Module name |
| `test/test.py` | Example check replaced by test case TC-TOP-16 |

`src/project.v` from the template was replaced entirely by the Verilog
generated from this project's Amaranth sources.
