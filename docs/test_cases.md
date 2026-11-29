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

## Test cases

### PH – Placeholder top module

These cases apply only while the placeholder top module from issue #1 is in
place. They are retired together with it.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-PH-01 | S3 (all coils off); placeholder definition | Any value on `ui_in` and `uio_in`, `ena` 0 or 1, `rst_n` 0 or 1 | `uo_out` = 0 and `uio_out` = 0 at all times | Issue #1 (placeholder drives all outputs to 0); ARCHITECTURE.md 6.1 S3 | `tests/unit/test_top_placeholder.py` (unit); `test/test.py` (cocotb RTL and gate level) |
| TC-PH-02 | Pinout 5.3 (`uio` default direction); placeholder definition | Same as TC-PH-01 | `uio_oe` = 0 at all times, i.e. all `uio` pins are inputs | Issue #1 (all `uio` configured as inputs) | `tests/unit/test_top_placeholder.py` (unit); `test/test.py` (cocotb RTL and gate level) |

### EXP – Verilog export

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-EXP-01 | `src/` is generated only by `tools/export.py` | Run the export on the current `hdl/` sources | Result is identical to the committed `src/project.v` | ARCHITECTURE.md 9.2 (CI checks that `src/` matches the export); CLAUDE.md, HDL rules | `tests/unit/test_export.py` (unit) |
| TC-EXP-02 | Tiny Tapeout user module interface | Exported Verilog | Contains module `tt_um_ferdinandkeil_weichendekoder` with ports `ui_in[7:0]`, `uio_in[7:0]`, `ena`, `clk`, `rst_n` (inputs) and `uo_out[7:0]`, `uio_out[7:0]`, `uio_oe[7:0]` (outputs) | `info.yaml` (`top_module`); Tiny Tapeout template `src/project.v` port list | `tests/unit/test_export.py` (unit) |
