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
| Requirement | Function from ARCHITECTURE.md section 2, or S1–S5 (S6 was dropped, D-019) |
| Input | Stimulus in plain language |
| Expected result | Observable behaviour at the module or chip pins |
| Source | Standard and section, capture file, or ARCHITECTURE.md section |
| Test | Test file and test level (unit, integration, cocotb RTL, gate level) |

## Areas

| Area | Content |
|---|---|
| PH | Placeholder top module (issue #1, removed when the real top module replaces it) |
| EXP | Verilog export |
| IF | Interfaces in `interfaces.py` (contract tests) |
| TIME | Time constants in `timing.py` |
| CFG | `ConfigSpi` |
| LED | `StatusLed` |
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
| SAFE | Safety requirements S1–S5 over long random sequences |
| CAP | Replay of MS2 captures |
| DOC | Generated documentation (diagrams) |
| AREA | Local size estimate `tools/area_estimate.py` |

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

### IF – Interfaces (contract tests)

Expected values come from ARCHITECTURE.md 5.1–5.3 and the decisions named in
the Source column. The tests spell them out literally and compare them with
`interfaces.py` and with the signature of every module class; they never read
the expected values from `interfaces.py` itself.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-IF-01 | Data types (ARCHITECTURE.md 5.1) | Layouts `AccessoryCommand`, `LocalCommand`, `DiagEvent`, `ReceiverDebug`, `Config` | Field names, order (from bit 0 up), widths and bit offsets as in the tables of ARCHITECTURE.md 5.1; total widths 15, 6, 21, 3 and 19 bits; `AccessoryCommand.proto` and `DiagEvent.proto` have type `Protocol`, `DiagEvent.kind` type `DiagKind`, `Config.led_mode` type `LedMode` | ARCHITECTURE.md 5.1; D-012 (`all_off`); D-019 (`ReceiverDebug`); D-017 (`Config`) | `tests/unit/test_contracts.py` (unit) |
| TC-IF-02 | SPI configuration word | Layout `ConfigWord`, constants `CONFIG_MAGIC`, `CONFIG_WORD_BITS` | 24 bits; bit 0 reserved, bits 2–1 LED mode, 6–3 glitch filter, 12–7 repeat window, 19–13 pulse length, 23–20 magic; magic = `1101` | D-017 | `tests/unit/test_contracts.py` (unit) |
| TC-IF-03 | Configuration defaults after reset | Initial value of `ConfigSpi.config` | pulse length 25 (250 ms), repeat window 10 (100 ms), glitch filter 4 cycles (2 µs), LED mode 0 | D-016, D-017, D-018, D-020 | `tests/unit/test_contracts.py` (unit) |
| TC-IF-04 | Enumerations | `Protocol`, `LedMode`, `DiagKind` | `Protocol`: DCC = 0, MM = 1 (1 bit). `LedMode`: COMMAND = 0, COIL = 1, PACKET = 2, ERROR = 3 (2 bits). `DiagKind`: PACKET_OK = 0, CHECKSUM_ERR = 1, FRAMING_ERR = 2, TIMING_ERR = 3, COIL_TIMEOUT = 4 (4 bits) | ARCHITECTURE.md 5.1; D-020 | `tests/unit/test_contracts.py` (unit) |
| TC-IF-05 | Senders are never blocked (ARCHITECTURE.md 4.3) | Every stream type in `interfaces.py` | Every stream is `always_ready`: its `ready` is the constant 1 | ARCHITECTURE.md 4.3 | `tests/unit/test_contracts.py` (unit) |
| TC-IF-06 | Every module implements exactly its signature (ARCHITECTURE.md 7.1, contract tests) | Every module class `TickGen`, `InputSync`, `DccReceiver`, `MmReceiver`, `ProtocolMux`, `StatusLed`, `AddressFilter`, `CoilSequencer`, `ShiftOut`, `DebugMux`, `DiagUart`, `ConfigSpi`, `Top` | The ports of an instance have exactly the names, directions, widths or types and reset values listed in ARCHITECTURE.md 5.2 (`Top`: 5.3 and the Tiny Tapeout port list); no port is missing or extra | ARCHITECTURE.md 5.2, 5.3; D-023 (`ShiftOut.tick_1ms`, `ShiftOut.direct`) | `tests/unit/test_contracts.py` (unit) |
| TC-IF-07 | Every module can be built | Elaborate every module class and convert it to RTLIL, as the Verilog export does | No error | ARCHITECTURE.md 4.4 | `tests/unit/test_contracts.py` (unit) |

### TIME – Time constants

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-TIME-01 | Clock and time base | `F_CLK_HZ`, `TICK_1US_CYCLES`, `TICK_1MS_TICKS_1US` | 2 000 000 Hz; 2 clock cycles per `tick_1us`; 1000 `tick_1us` per `tick_1ms` | D-011; ARCHITECTURE.md 4.2 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-02 | DCC acceptance ranges | DCC constants | "1" half 52–64 µs (104–128 cycles), difference ≤ 6 µs (12 cycles); "0" half 90–10 000 µs (90 µs = 180 cycles); at least 10 sync bits | RCN-210 5; S-9.1 Table 2.1; RCN-211 2 item 1; S-9.2 (`docs/protocols.md` 2.1, 2.2); D-022 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-03 | MM nominal values | MM constants | Pulse 104 µs (solenoid), 208 µs (locomotive); short pulse high for 1/8, long pulse for 7/8 | [Scorzoni Definitions] (`docs/protocols.md` 3.1) | `tests/unit/test_timing.py` (unit) |
| TC-TIME-04 | Coil times (S2) | Coil constants and width of `Config.pulse_len` | Default 250 ms, range 50–1000 ms, step 10 ms; `MAX_PULSE_MS` = 1200 ms and greater than the largest settable pulse; `MAX_PULSE_CYCLES` = 2 400 000; the largest settable pulse fits into `Config.pulse_len`; `Config` has exactly the four fields of TC-IF-01, none of them for the hard limit | D-016, D-017, D-024; ARCHITECTURE.md 6.1 S2 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-05 | Repetition window | Repeat constants and width of `Config.repeat_window` | Default 100 ms, range 10–630 ms, step 10 ms; 630 ms fits into the field | D-017, D-018 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-06 | Glitch filter cannot swallow a valid pulse | Glitch constants and MM nominal values | Default 4 cycles (2 µs); maximum 15 cycles (7.5 µs) fits into `Config.glitch_cycles` and is shorter than the high time of a short MM solenoid pulse (13 µs = 26 cycles) | D-017; `docs/protocols.md` 3.1 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-07 | Diagnostic UART | `UART_BAUD`, `UART_BIT_CYCLES` | 19 200 baud, 104 cycles per bit; deviation of the real baud rate below 1 %; the import check rejects a bit length whose deviation exceeds 1 % | ARCHITECTURE.md 5.2 (`DiagUart`); D-022; D-025 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-08 | SPI clock limit | `SPI_SCK_MAX_HZ` | 250 kHz, i.e. at least 4 clock cycles per SCK phase | D-017; D-025 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-09 | Status LED | `LED_BLINK_MS` | 200 ms | D-020 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-10 | Derived values are exact | Import `timing.py` with `F_CLK_HZ` = 1.5 MHz, where 1 µs is not a whole number of clock cycles | The import fails with an error instead of rounding | ARCHITECTURE.md 4.2 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-11 | Shift register timing (S1, S2, S3) | `SR_CLK_PHASE_CYCLES`, `SR_TRANSFER_CYCLES_MAX`, `SR_REFRESH_MS` | 1 cycle per `sr_clk` phase (1 MHz shift clock); one transfer takes at most 34 cycles (17 µs): 16 bits × 2 phases + latch + snapshot; refresh every 1 ms, shorter than the 5 ms watchdog timeout | D-023 | `tests/unit/test_timing.py` (unit) |

### DCC – `DccReceiver`

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DCC-01 | S4: a signal in another format is never taken as DCC | MM solenoid and locomotive packets from the signal generator, alone and between DCC packets | No command and no `packet_ok` from `DccReceiver`; DCC packets before and after are received | `docs/protocols.md` 3.1 (every MM pulse has a 13 µs or 26 µs phase, outside every DCC window, 2.1); D-025 | open: test follows with `DccReceiver` |

### COIL – `CoilSequencer`

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-COIL-01 | S2: hard limit independent of `TickGen` | Activate command for one coil, `tick_1ms` held at 0 (so the normal pulse never ends), no further commands | The coil is on for exactly `MAX_PULSE_CYCLES` = 2 400 000 clock cycles, then off; one `COIL_TIMEOUT` event with the coil number | D-024, D-026 | open: test follows with `CoilSequencer` |

### LED – `StatusLed`

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-LED-01 | `StatusLed` is in the command path and must not change commands (S1, S4) | In each of the four LED modes, a sequence of commands on `cmd_in` with all field values, including `all_off`, and gaps of 0 and more cycles | `cmd_out` carries the identical payload with `valid` in the same clock cycle, for every element | ARCHITECTURE.md 5.2; D-025 | open: test follows with `StatusLed` |

### AREA – Local size estimate

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-AREA-01 | The estimate counts flip-flops, cells and latches correctly | (a) A test module that only stores a 5-bit input in a 5-bit register every clock cycle, alone and as submodule of a module without own logic. (b) A netlist with exactly one latch. (c) Yosys cell type names (Yosys calls its basic gates `$_…_`): flip-flops `$_DFF_P_` (plain), `$_DFF_PN0_` (asynchronous reset, as D-008 produces), `$_SDFFE_PP0P_` (synchronous reset and enable), `$_FF_`; latches `$_DLATCH_P_`, `$_DLATCHSR_PPP_`, `$_SR_PP_`; gate `$_AND_`; bookkeeping cell `$scopeinfo` | (a) 5 flip-flops and 5 cells in both cases (bookkeeping cells are not counted), no latches. (b) 1 latch; the tool ends with an error. (c) each type is classified as named; `$scopeinfo` is not a cell | Issue #22; definition of the test modules; review of PR #23 (m1–m3) | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-02 | The estimate covers the whole design | Run the estimate on all modules of `hdl/weichendekoder` | One entry each for the 12 modules of ARCHITECTURE.md 5.2 and for `Top`; no latches | Issue #22; ARCHITECTURE.md 5.2 | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-03 | Comparison with saved figures | Figures of two modules, compared with a baseline in which one module had 3 flip-flops and 10 cells fewer and the other module is missing | The table shows +3 and +10 for the first module and the full figures as change for the missing one; compared with an empty current set, the baseline module is listed as removed with −5 flip-flops and −20 cells | Issue #22; review of PR #23 (n2) | `tests/unit/test_area_estimate.py` (unit) |

### DOC – Generated documentation

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DOC-03 | The diagram tool uses the pinned renderer version | Ask the renderer found by `tools/render_diagrams.py` for its version | It equals the version of `wavedrom-cli` in `package.json`; otherwise the tool stops with an error | Issue #7; D-009; review of PR #16 (m1) | `tests/unit/test_diagrams.py` (unit) |
| TC-DOC-01 | Diagrams in `docs/` are generated only from their sources | Render every `docs/diagrams/*.json5` with the pinned `wavedrom-cli` | Every result is byte-identical to the committed `.svg`; there is no `.svg` without a `.json5` source | Issue #7; D-009 | `tests/unit/test_diagrams.py` (unit) |
| TC-DOC-02 | The diagram check detects deviations | In a copy of a rendered diagram directory: (a) change an SVG, (b) delete an SVG, (c) add an SVG without source, (d) add a source that cannot be rendered | The check reports (a) "out of date", (b) "missing", (c) "no source", (d) "render failed" and fails; on the unchanged copy it passes | Issue #7; D-009 | `tests/unit/test_diagrams.py` (unit) |
