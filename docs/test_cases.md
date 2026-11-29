# Test case catalogue

This catalogue describes every test case in plain language. It is the reference
for expected results: automated tests take their expected values from here, from
the standards or from the MS2 captures, never from simulation output
(ARCHITECTURE.md section 7).

Every automated test names the ID of the test case it implements. A test case
without a source is marked **open** and must be resolved before it counts.

## Format

Each test case has:

| Field | Meaning |
|---|---|
| ID | Unique identifier, `TC-<area>-<number>` |
| Requirement | Function from ARCHITECTURE.md section 2, or S1–S6 |
| Input | Stimulus in plain language |
| Expected result | Observable behaviour at the module or chip pins |
| Source | Standard and section, capture file, or ARCHITECTURE.md section |
| Test | Test file and test level (unit, integration, cocotb RTL, gate level) |

## Areas

| Area | Content |
|---|---|
| PH | Placeholder top module (issue #1, removed when the real top module replaces it) |
| EXP | Verilog export |
| TICK | `TickGen` |
| SYNC | `InputSync` |
| DCC | `DccReceiver` |
| MM | `MmReceiver` (only if included) |
| MUX | `ProtocolMux` |
| ADDR | `AddressFilter` |
| COIL | `CoilSequencer` |
| SR | `ShiftOut` |
| DBG | `DebugMux` |
| UART | `DiagUart` (only if included) |
| TOP | Integration of the complete design |
| SAFE | Safety requirements S1–S6 over long random sequences |
| CAP | Replay of MS2 captures |
| DOC | Generated documentation (diagrams) |

## Test cases

### PH – Placeholder top module

These cases apply only while the placeholder top module from issue #1 is in
place. They are retired together with it.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-PH-01 | S3 (all coils off); placeholder definition | Any value on `ui_in` and `uio_in`, `ena` 0 or 1, `rst_n` 0 or 1, clock running | Coil and shift register outputs `uo_out[2:0]` and `uo_out[7:4]` = 0 and `uio_out` = 0 at all times | Issue #1 (placeholder drives all outputs to 0 except the status LED, D-007); ARCHITECTURE.md 6.1 S3 | `tests/unit/test_top_placeholder.py` (unit); `test/test.py` (cocotb RTL and gate level) |
| TC-PH-02 | Pinout 5.3 (`uio` default direction); placeholder definition | Same as TC-PH-01 | `uio_oe` = 0 at all times, i.e. all `uio` pins are inputs | Issue #1 (all `uio` configured as inputs) | `tests/unit/test_top_placeholder.py` (unit); `test/test.py` (cocotb RTL and gate level) |
| TC-PH-03 | Placeholder definition (D-007); status LED as sign of life (ARCHITECTURE.md 6.2) | (a) `rst_n` = 0 with `ui_in[0]` = 1; (b) `rst_n` = 1, `ui_in[0]` changed shortly after a rising clock edge | (a) `uo_out[3]` = 0 from the first rising clock edge with `rst_n` = 0 until reset is released (synchronous reset, D-008); (b) `uo_out[3]` keeps its old value after the first rising edge and takes the new value of `ui_in[0]` after the second rising edge | D-007 (placeholder: `ui_in[0]` to `uo_out[3]` through two flip-flops, reset clears them) | `tests/unit/test_top_placeholder.py` (unit); `test/test.py` (cocotb RTL and gate level) |

### EXP – Verilog export

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-EXP-01 | `src/` is generated only by `tools/export.py` | Run the export on the current `hdl/` sources | Result is identical to the committed `src/project.v` | ARCHITECTURE.md 9.2 (CI checks that `src/` matches the export); CLAUDE.md, HDL rules | `tests/unit/test_export.py` (unit) |
| TC-EXP-02 | Tiny Tapeout user module interface | Exported Verilog | Contains module `tt_um_ferdinandkeil_weichendekoder` with ports `ui_in[7:0]`, `uio_in[7:0]`, `ena`, `clk`, `rst_n` (inputs) and `uo_out[7:0]`, `uio_out[7:0]`, `uio_oe[7:0]` (outputs) | `info.yaml` (`top_module`); Tiny Tapeout template `src/project.v` port list | `tests/unit/test_export.py` (unit) |

### DOC – Generated documentation

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DOC-03 | The diagram tool uses the pinned renderer version | Ask the renderer found by `tools/render_diagrams.py` for its version | It equals the version of `wavedrom-cli` in `package.json`; otherwise the tool stops with an error | Issue #7; D-009; review of PR #16 (m1) | `tests/unit/test_diagrams.py` (unit) |
| TC-DOC-01 | Diagrams in `docs/` are generated only from their sources | Render every `docs/diagrams/*.json5` with the pinned `wavedrom-cli` | Every result is byte-identical to the committed `.svg`; there is no `.svg` without a `.json5` source | Issue #7; D-009 | `tests/unit/test_diagrams.py` (unit) |
| TC-DOC-02 | The diagram check detects deviations | In a copy of a rendered diagram directory: (a) change an SVG, (b) delete an SVG, (c) add an SVG without source, (d) add a source that cannot be rendered | The check reports (a) "out of date", (b) "missing", (c) "no source", (d) "render failed" and fails; on the unchanged copy it passes | Issue #7; D-009 | `tests/unit/test_diagrams.py` (unit) |
