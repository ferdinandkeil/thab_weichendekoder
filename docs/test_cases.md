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
| AF | `AddressFilter` |
| COIL | `CoilSequencer` |
| SR | `ShiftOut` |
| DBG | `DebugMux` |
| UART | `DiagUart` (only if included) |
| TOP | Integration of the complete design |
| SAFE | Safety requirements S1–S5 over long random sequences |
| CAP | Replay of MS2 captures |
| DOC | Generated documentation (diagrams) |
| AREA | Local size estimate `tools/area_estimate.py` |
| CONV | Capture converter `tools/capture_to_edges.py` |
| GEN | Test signal generator `tools/siggen/` (issue #19) |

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
| TC-TIME-02 | DCC acceptance ranges | DCC constants | "1" half 52–64 µs (104–128 cycles), no constant for a difference of the two halves (D-039); "0" half 90–10 000 µs (90 µs = 180 cycles); at least 10 sync bits | RCN-210 5; S-9.1 Table 2.1; RCN-211 2 item 1; S-9.2 (`docs/protocols.md` 2.1, 2.2); D-022; D-039 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-03 | MM nominal values | MM constants | Pulse 104 µs (solenoid), 208 µs (locomotive); short pulse high for 1/8, long pulse for 7/8 | [Scorzoni Definitions] (`docs/protocols.md` 3.1) | `tests/unit/test_timing.py` (unit) |
| TC-TIME-04 | Coil times (S2) | Coil constants and width of `Config.pulse_len` | Default 250 ms, range 50–1000 ms, step 10 ms; `MAX_PULSE_MS` = 1200 ms and greater than the largest settable pulse; `MAX_PULSE_CYCLES` = 2 400 000; the largest settable pulse fits into `Config.pulse_len`; `Config` has exactly the four fields of TC-IF-01, none of them for the hard limit | D-016, D-017, D-024; ARCHITECTURE.md 6.1 S2 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-05 | Repetition window | Repeat constants and width of `Config.repeat_window` | Default 100 ms, range 10–630 ms, step 10 ms; 630 ms fits into the field | D-017, D-018 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-06 | Glitch filter cannot swallow a valid pulse | Glitch constants and MM nominal values | Default 4 cycles (2 µs); maximum 15 cycles (7.5 µs) fits into `Config.glitch_cycles` and is shorter than the high time of a short MM solenoid pulse (13 µs = 26 cycles) | D-017; `docs/protocols.md` 3.1 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-07 | Diagnostic UART | `UART_BAUD`, `UART_BIT_CYCLES` | 19 200 baud, 104 cycles per bit; deviation of the real baud rate below 1 %; the import check rejects a bit length whose deviation exceeds 1 % | ARCHITECTURE.md 5.2 (`DiagUart`); D-022; D-025 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-08 | SPI clock limit | `SPI_SCK_MAX_HZ` | 250 kHz, i.e. at least 4 clock cycles per SCK phase | D-017; D-025 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-09 | Status LED | `LED_BLINK_MS` | 200 ms | D-020 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-10 | Derived values are exact | Import `timing.py` with `F_CLK_HZ` = 1.5 MHz, where 1 µs is not a whole number of clock cycles | The import fails with an error instead of rounding | ARCHITECTURE.md 4.2 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-11 | Shift register timing (S1, S2, S3) | `SR_CLK_PHASE_CYCLES`, `SR_TRANSFER_CYCLES_MAX`, `SR_REFRESH_MS` | 1 cycle per `sr_clk` phase (1 MHz shift clock); one transfer takes at most 34 cycles (17 µs): 16 bits × 2 phases + latch + snapshot; refresh every 1 ms, shorter than the 5 ms watchdog timeout | D-023 | `tests/unit/test_timing.py` (unit) |
| TC-TIME-12 | MM acceptance windows | MM window constants | Period 94–114 µs (188–228 cycles); shorter part 8–39 µs (16–78 cycles); away part of a long last pulse 55–106 µs (110–212 cycles), equal to the period window minus the shorter-part window; pause ≥ 300 µs (600 cycles), longer than any period; copy gap ≤ 2000 µs, with no constant in cycles (measured with `tick_1us`). The secondary nominal values (104 µs, 1/8 and 7/8) are inside. Every measured value of `docs/protocols.md` 3.4 (period 103.44–103.94 µs, short part 12.78–13.15 µs, long part 90.52–90.94 µs, next pulse 849.5 µs or more after the 18th, t2 up to 1598.8 µs) is inside with at least 4 µs margin; the next command (3093.5 µs, `m9_mm_t0001_t0002.csv`), the MM locomotive period (204.19 µs), the shortest mfx interval (48.6 µs) and the DCC "1" half minimum (52 µs) as shorter part, and the 3.8–3.85 µs pulses are outside with at least 4 µs margin | D-045; `docs/protocols.md` 2.1, 3.1, 3.4, 4 (measured) | `tests/unit/test_timing.py` (unit) |

### SYNC – `InputSync`

`InputSync` sits between the track input pin and the receivers. ARCHITECTURE.md
5.2 and `interfaces.INPUT_SYNC` define its behaviour: `track` is the inverted
`raw` (1 = optocoupler conducting), synchronised through two flip-flops; a
change is passed on only after it has been stable for `glitch_cycles` clock
cycles (0–15, default 4 = 2 µs, D-017). Its safe state after reset is `track` =
0 (issue #27; reset value of `track` in TC-IF-06). It carries S4 (D-027): it
must not add edges that are not on the track. The default of 4 cycles stays
(D-033 item 4); the test cases cover every setting.

ARCHITECTURE.md does not fix the exact counting. It is fixed in D-030
(A1 filter limit, A2 delay, A3 change of `glitch_cycles`, A4 reset); the Source
column names the part of D-030 a test case rests on. If a test case and D-030
disagree, D-030 applies and the test case and its test are changed; the
implementation is never the reference.

Conventions used in this section:

- N is the value at `glitch_cycles`. One clock cycle is 0.5 µs (`F_CLK` =
  2 MHz, TC-TIME-01).
- The **input level** is the inverted `raw` (1 = optocoupler conducting), the
  level that `track` follows.
- **Edges** are rising clock edges. In the tests `raw` and `glitch_cycles`
  change between two edges, never at the same moment as an edge. Edges are
  counted from a change of `raw`: edge 1 is the first edge after it.
- The tests look at `track` once per cycle, just before each edge, after `raw`
  and `glitch_cycles` have taken their values for that edge. This is the value
  the receivers see. "`track` after edge k" is this value just before edge
  k + 1, so a change of `track` caused directly by `raw` or `glitch_cycles`
  between two edges also counts. A **delay of d cycles** means that `track` has
  the old level after edge d − 1 and the new level after edge d.
- A **pulse of M cycles** on `raw` has the pulse level at exactly M consecutive
  edges.
- **Run rule** (D-030 A1, A2, constant N). Split the input levels at successive edges
  into runs of equal level. A run of at least N edges passes: `track` takes its
  level after the (2 + N)-th edge, counted from the first edge of the run. A
  shorter run does not pass. `track` keeps its level until a run of the other
  level passes. For N = 0 and N = 1 every run passes. A pulse that passes, with
  runs before and after it that pass as well, keeps its length in cycles.
- **Reset** is asserted asynchronously and released right after an edge
  (D-008); the tests build the `sync` domain this way. After the release, edges
  are counted from the release (edge 1 is the first edge after it), and for the
  run rule the input level before edge 1 counts as 0 (D-030 A4).
- **Signals given in time** (generator waveforms, pulses in µs). The module
  sees `raw` only at the edges, so the tests apply such a signal cycle by cycle:
  before each edge, `raw` is set to the level the signal has at the time of
  that edge. The edges are placed so that they never coincide with a level
  change of the signal. A pulse of duration t then contains ⌊t / 0.5 µs⌋ edges
  or one more, depending on its position relative to the clock, and exactly
  t / 0.5 µs edges if t is a whole number of cycles. So at N = 4 a pulse of
  2.0 µs or longer always passes and one of 1.5 µs or shorter never does; in
  between, the result depends on the position.
- **Pin level.** Generator waveforms are mapped to `raw` with "active low"
  (TC-GEN-16), so `track` shows the generator level. Whether the real
  optocoupler output is active low is capture M11, and the delay and asymmetry
  of the optocoupler (M4) act before `raw`. Neither changes these test cases,
  which are stated at `raw`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-SYNC-01 | Safe state during reset (ARCHITECTURE.md 4.1) | For N = 0, 1, 4 and 15: `raw` = 0 until `track` = 1, then `raw` = 1 for N + 1 edges, one edge before the change would reach `track` (for N ≥ 2 the filter has then counted N − 1 of N cycles); reset asserted between two edges and held for 20 edges, with `raw` = 0 for the first 10 and `raw` = 1 for the last 10 | `track` = 0 right after the reset is asserted, before the next edge, and after every edge while the reset is held | D-008 (asynchronous reset); issue #27 (safe state `track` = 0); TC-IF-06 (reset value 0) | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-02 | S4: no spurious edge when the reset is released | For each N = 0–15: `raw` = 0 until `track` = 1, then `raw` = 1 for N + 1 edges as in TC-SYNC-01; reset asserted with `raw` staying 1, held for 5 edges and released; `raw` stays 1 for 2 + N + 20 edges | `track` = 0 after every edge, during the reset and after the release; in particular no pulse for N = 0 | ARCHITECTURE.md 5.2 (`track` follows only `raw`; `raw` = 1 means `track` = 0); issue #27 (safe state); S4 (D-027). D-030 A4 says the same and is not needed | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-03 | Reception starts after reset with the optocoupler conducting | For each N = 0–15, reset held for 5 edges and released with `raw` = 0: (a) `raw` = 0 throughout, `track` = 1 before the reset; (b) `raw` = 1 until `track` = 0, then `raw` = 0 for N + 1 edges as in TC-SYNC-01 (a change being counted) and from then on | In (a) and (b): `track` = 0 during the reset and after the release up to and including edge 1 + N; `track` = 1 after edge 2 + N and every later edge. In (b) nothing counted before the reset shortens this | ARCHITECTURE.md 5.2; D-030 A2, A4 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-04 | Synchronisation and delay (ARCHITECTURE.md 5.2) | For each N = 0–15: `raw` = 1 until `track` = 0 is settled; one change to `raw` = 0, held for 2 + N + 10 edges; one change back to `raw` = 1, held for 2 + N + 10 edges | Both changes reach `track` with a delay of 2 + N cycles; afterwards `track` equals the input level. In no case does `track` change before edge 2 | ARCHITECTURE.md 5.2 (inversion; two flip-flops, hence not before edge 2); D-030 A2 (exactly 2 + N) | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-05 | Glitch filter limit (ARCHITECTURE.md 5.2) | For each N = 2–15 and both polarities (a pulse to `raw` = 0 while `raw` = 1, and to `raw` = 1 while `raw` = 0), with `track` settled: (a) a pulse of N cycles; (b) a pulse of N − 1 cycles; each followed by 2N + 10 edges without change. N = 4 is the default, 15 the largest setting | (a) Exactly one pulse on `track`, of exactly N cycles, after edge 2 + N counted from the start of the pulse on `raw`. (b) `track` does not change | ARCHITECTURE.md 5.2; D-017; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-06 | Glitch filter settings 0 and 1 (D-017: 0–15 valid) | N = 0 and N = 1, both polarities: (a) a pulse of 1 cycle; (b) `raw` changing at every edge for 20 edges. For comparison, (b) also with N = 2 | (a) One pulse on `track` of exactly 1 cycle, after edge 2 (N = 0) or edge 3 (N = 1). (b) N = 0 and 1: `track` changes after every edge, following the input level with a delay of 2 or 3 cycles. N = 2: `track` does not change | D-017; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-07 | An interrupted change starts again (ARCHITECTURE.md 5.2: "stable") | For each N = 2–15, both directions: (a) the new level for N − 1 cycles, the old level for 1 cycle, then the new level held. (b) For N = 4 and 15, bouncing before a real edge: runs of the new level of 1, 2, …, N − 1 cycles, separated alternately by 1 and 2 cycles of the old level, then the new level held | `track` changes exactly once, with a delay of 2 + N cycles counted from the last change of `raw` | ARCHITECTURE.md 5.2; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-08 | Glitch filter rule for any input | For each N = 0–15: after a release of reset with `raw` = 1, a random sequence of 1500 edges whose runs last 1 to 2N + 2 cycles (fixed seed) | After every edge `track` equals the run rule | ARCHITECTURE.md 5.2; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-09 | Glitch filter limit in µs (D-017: N cycles = N · 0.5 µs) | N = 4: single pulses of 0.1–3.0 µs; N = 15: single pulses of 6.0–8.5 µs; in steps of 0.1 µs, both polarities, each at 10 positions relative to the clock, starting 10, 60, 110, …, 460 ns after an edge | Let M be the number of edges during the pulse. If M ≥ N: one pulse on `track` of M cycles, after edge 2 + N counted from the start of the pulse; otherwise `track` does not change. Hence N = 4: 2.0 µs and longer pass at every position, 1.5 µs and shorter at none, each of 1.6–1.9 µs at some positions only. N = 15: 7.5 µs and longer at every position, 7.0 µs and shorter at none, each of 7.1–7.4 µs at some positions only | D-017; TC-TIME-01; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-10 | `glitch_cycles` changed while a change is being counted (D-017: the configuration can change at any time) | One change of `raw` (both directions), `track` settled before it; `glitch_cycles` changed once from N1 to N2 between edges j and j + 1, for all N1, N2 in {0, 1, 2, 3, 4, 5, 14, 15} and j = 0–18 (j = 0: in the same interval as the change of `raw`). Named cases, N1 → N2 after edge j: 15 → 4 after 10; 15 → 4 after 3; 4 → 15 after 3; 0 → 4 after 1; 0 → 4 after 2; 4 → 0 after 3 | `track` changes exactly once and then keeps its level. It changes after the first edge k (counted from the change of `raw`) for which k ≥ 2 + N(k), where N(k) is the value of `glitch_cycles` at edge k. Named cases: after edge 11 (lowered below the count: at once); 6 (lowered early: as with N = 4 throughout); 17 (raised: counts on to the new N); 6 (raised early: as with N = 4 throughout); 2 (passed before the change); 4 (lowered to 0: at once) | D-030 A3, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-11 | S4: a change of `glitch_cycles` alone never changes `track` | `raw` constant (0, and separately 1), `track` settled: (a) every change from N1 to N2 for N1, N2 = 0–15, each value held for 10 edges; (b) `glitch_cycles` alternating after every edge between 0 and 4, and between 0 and 15, for 40 edges each; (c) a random value after every edge for 500 edges | `track` = input level after every edge | ARCHITECTURE.md 5.2 (`track` follows only `raw`); D-017 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-12 | S4: no extra edge while `glitch_cycles` changes | After a reset with `raw` = 1: `raw` random with runs of 1 to 20 cycles; `glitch_cycles` set to a random value 0–15 after every 1 to 8 edges; 3000 edges with each of five seeds; then `raw` and `glitch_cycles` held for 20 edges | Pulses may be lost, shortened or lengthened (accepted, A3). Every change of `track` is paired with an earlier change of the input level to the same level: if `track` changes after edge k, that change of the input level happened before edge k − 1, so it has passed both flip-flops. Each change of the input level is paired at most once and the pairs keep their order, so `track` never shows an edge that the input did not have. At the end `track` = input level | ARCHITECTURE.md 5.2 (two flip-flops; `track` follows only `raw`); S4 (D-027). The pairing holds however D-030 A3 is read; D-030 A3 only explains why lost, shortened or lengthened pulses are accepted. The input level 0 before edge 1 is the real one (`raw` = 1 during the reset) | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-13 | Function 1: DCC half bits pass unchanged, interference pulses are removed (ARCHITECTURE.md 7.2) | (a) Reference packet V1 (TC-GEN-17) with 50 µs of level 0 before and 58 µs of level 1 after it, at N = 0, 4 and 15, with the clock edges at 0.25 µs + k · 0.5 µs of the waveform's time; at N = 4 also at 0.1 µs + k · 0.5 µs and 0.4 µs + k · 0.5 µs. (b) N = 4, clock edges at 0.25 µs + k · 0.5 µs: the waveform of (a) with an interference pulse (TC-GEN-13) 20 µs after the start of every half bit, of 0.5, 1.0, 1.5 or 2.0 µs. (c) N = 15: the same with 7.0 and 7.5 µs | (a) `track` shows the generator levels. Every half bit of V1 lasts exactly its duration in cycles (58 µs = 116 cycles, 100 µs = 200 cycles); the first change comes after edge 2 + N counted from the first edge of V1. (b) 0.5–1.5 µs: `track` as in (a). 2.0 µs: `track` shows the waveform with the interference pulses, each lasting 4 cycles. (c) 7.0 µs: as in (a). 7.5 µs: with the interference pulses, each lasting 15 cycles | TC-GEN-01, TC-GEN-13, TC-GEN-16, TC-GEN-17 (V1); `docs/protocols.md` 2.1 (the shortest half bit a decoder must accept is 52 µs, far above 7.5 µs); D-017; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-14 | Function 10: MM pulses pass at every filter setting | Reference packet V3 (TC-GEN-28) with 100 µs of rest level (0) before and after it, at every N = 0–15 | `track` shows the generator levels. Every phase between the first and the last edge lasts exactly its duration in cycles (13 µs = 26 cycles, 91 µs = 182 cycles); the first change comes after edge 2 + N counted from the first edge of V3 | TC-GEN-28 (V3); TC-TIME-06 (15 cycles < 26 cycles); D-017; D-030 A1, A2 | `tests/unit/test_input_sync.py` (unit) |
| TC-SYNC-15 | The filter can count to every value of `glitch_cycles` (D-017: all of 0–15 are valid) | Build `InputSync` (a) with `timing.py` as it is (`GLITCH_CYCLES_MAX` = 15); (b) with `GLITCH_CYCLES_MAX` temporarily set to 14, below the largest value of the 4-bit port | (a) It builds. (b) Building stops with a `ValueError`, because the port can carry 15 and the constant says 14; `timing.py` stops in the same way when values do not fit (ARCHITECTURE.md 4.2) | D-017; issue #27 (counter width from `GLITCH_CYCLES_MAX`); `interfaces.INPUT_SYNC` (4-bit port); independent review of issue #27 (m2) | `tests/unit/test_input_sync.py` (unit) |

### TICK – `TickGen`

Counting convention for these cases: cycle 1 is the first clock cycle after
the release of reset, cycle *n* the *n*-th. An output "is 1 in cycle *n*" if
a synchronous consumer sees it as 1 at the clock edge that ends cycle *n*
(in an Amaranth testbench: the value read before the *n*-th `tick()` after
reset). P = `TICK_1US_CYCLES` (2), K = `TICK_1MS_TICKS_1US` (1000). Tests
take P and K from `timing.py`, so that the cases still hold if `F_CLK_HZ`
changes.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-TICK-01 | `tick_1us`: period, phase and width | Free run for 3 · P · K cycles after reset (6000 cycles) | `tick_1us` is 1 exactly in the cycles that are a multiple of P (2, 4, 6, …) and 0 in all others. The first `tick_1us` is in cycle P, one full period after reset. It is never 1 in two consecutive cycles. | ARCHITECTURE.md 4.2, 5.2; `interfaces.TICK_GEN`; D-031 | `tests/unit/test_tick_gen.py` (unit) |
| TC-TICK-02 | `tick_1ms`: period, phase and width | As TC-TICK-01 | `tick_1ms` is 1 exactly in the cycles that are a multiple of P · K (2000, 4000, 6000) and 0 in all others. The first `tick_1ms` is in cycle P · K, one full millisecond after reset. | ARCHITECTURE.md 4.2, 5.2; D-031 | `tests/unit/test_tick_gen.py` (unit) |
| TC-TICK-03 | Every `tick_1ms` coincides with a `tick_1us` | As TC-TICK-01 | In every cycle in which `tick_1ms` is 1, `tick_1us` is 1 too. Between two `tick_1ms` there are exactly K `tick_1us`, counting the one that coincides with the later `tick_1ms`. | ARCHITECTURE.md 5.2 ("jeder `tick_1ms` fällt auf einen `tick_1us`"); `interfaces.TICK_GEN` | `tests/unit/test_tick_gen.py` (unit) |
| TC-TICK-04 | Defined safe state after reset; a reset never shortens the next interval | Reset as in D-008 (asynchronously asserted, synchronously released). (a) Reset held for 10 cycles, both right after power-on and during operation, including a reset that starts in a cycle in which a strobe would be 1. (b) Free run, then reset for 1 cycle at a point in the middle of a period, in cycle 617 · P + 1 after reset (cycle 1235 at P = 2), 1 cycle after a `tick_1us`; then free run. Reset points are chosen so that a reset without effect would give a visibly different phase | (a) Both outputs 0 in every cycle while reset is active. (b) After the release, the outputs behave exactly as in TC-TICK-01 and TC-TICK-02, counted from the new release: first `tick_1us` in cycle P, first `tick_1ms` in cycle P · K. No `tick_1ms` occurs before that. | ARCHITECTURE.md 5.2, 6.1; D-008; D-031 | `tests/unit/test_tick_gen.py` (unit) |
| TC-TICK-05 | No drift over a long run | Free run for 100 ms (100 · P · K cycles) | Exactly 100 · K `tick_1us` and exactly 100 `tick_1ms`; the last `tick_1ms` is in cycle 100 · P · K | ARCHITECTURE.md 4.2 | `tests/unit/test_tick_gen.py` (unit) |
| TC-TICK-06 | A clock too slow for one-cycle strobes is rejected | Build `TickGen` with `TICK_1US_CYCLES` replaced by 1 (fewer than 2 clock cycles per microsecond); for comparison with the real value P | With 1: building fails with an error that names `TICK_1US_CYCLES`, so `tick_1us` can never be 1 in every cycle. With P: building succeeds | ARCHITECTURE.md 5.2 (strobes one clock cycle wide); `interfaces.TICK_GEN`; review of PR #32 (m1) | `tests/unit/test_tick_gen.py` (unit) |

### DCC – `DccReceiver`

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DCC-01 | S4: a signal in another format is never taken as DCC | MM solenoid and locomotive packets from the signal generator, alone and between DCC packets | No command and no `packet_ok` from `DccReceiver`; DCC packets before and after are received | `docs/protocols.md` 3.1 (every MM pulse has a 13 µs or 26 µs phase, outside every DCC window, 2.1); D-025 | open: test follows with `DccReceiver` |
| TC-DCC-02 | Function 3: address conversion with `dcc_offset` = 0 (MS2 numbering) | `dcc_offset` = 0; basic accessory packets as sent by the MS2: `81 F8 79`, `81 F9 78`, `81 F0 71`, `80 E8 68`, `81 E8 69`, `8B EF 64` | Commands (`turnout`, `position`, `activate`): (0, 0, 1), (0, 1, 1), (0, 0, 0), (252, 0, 1), (256, 0, 1), (299, 1, 1), i.e. MS2 turnout n gives `turnout` = n − 1 | `docs/protocols.md` 2.4 (measured: `81 F9 78`, `80 E8 68`, `81 E8 69`, `8B EF 64` in `m1_*`; `81 F8 79` and `81 F0 71` in `m2_dcc_t0001_red_short.csv` and `m3_dcc_t0001_t0002_interleave.csv`); D-033 | open: test follows with `DccReceiver` |
| TC-DCC-03 | Function 3: wrap-around and `dcc_offset` = 1 | Activate packets for A = 0, 1, 2, 3, 4 and 2047 (A = 0, R = 0: `80 F8 78`), first with `dcc_offset` = 0, then with `dcc_offset` = 1 | `dcc_offset` = 0: `turnout` 2044, 2045, 2046, 2047, 0, 2043; `dcc_offset` = 1: `turnout` 0, 1, 2, 3, 4, 2047 | RCN-213 2.1 (linear numbering, A = 0…3 = user addresses 2045–2048); D-033 | open: test follows with `DccReceiver` |
| TC-DCC-04 | Functions 7 (debug signals) and 9 (LED mode 3, D-020): `error` only in a started packet (D-033) | (a) signal without any DCC packet: replay of `m4_dcc_idle.csv`, and MM packets from the signal generator; (b) a DCC packet with a correct preamble and start bit but a wrong checksum; (c) the same with a half bit of 75 µs after the start bit; (d) replay of `m2_dcc_t0001_red_long.csv` and `m1_dcc_t0300_red_green.csv`, where MM and mfx follow every correct DCC packet | (a) no `error` strobe and no `diag` error event; (b) exactly one `error` strobe and one `CHECKSUM_ERR`, no command; (c) exactly one `error` strobe and one `TIMING_ERR`, no command; in (b) and (c) the next correct packet is received; (d) no `error` strobe and no `diag` error event, one `packet_ok` for every DCC packet (14 and 12) | D-033; `docs/protocols.md` 5 (no DCC idle stream at the MS2); RCN-211 2, 6 | open: test follows with `DccReceiver` |
| TC-DCC-05 | S4 and function: short pulses of 3.8 µs | At the `track` input of `DccReceiver`, in both polarities: a segment of 100 µs cells with 50 µs halves, a pulse of 3.8 µs, a constant level of 6.0 ms of the opposite level, then a correct basic accessory packet; the same with the 3.8 µs pulse between two copies of a command. In addition on integration level (`InputSync` with the default glitch filter + `DccReceiver`): replay of `m4_dcc_idle.csv` around 993.954 ms, followed by a correct packet | The packets are received; the 3.8 µs pulse gives no command, no `error` strobe and no `diag` error event | `docs/protocols.md` 4 (measured: 3.80–3.85 µs pulses before a 6 ms level, e.g. `m13_mfx_loco.csv` 626.707 ms); D-033 | open: test follows with `DccReceiver` |

### MM – `MmReceiver` (only if included)

`MmReceiver` is tested as a black box through its signature ports only
(`track`, `tick_1us`, `mm_enable`, `cmd`, `debug`, `diag`). The following
conventions apply to all cases of this area (D-045).

- **Time.** One clock cycle (c) is 0.5 µs (D-011). The test drives `tick_1us`
  as `TickGen` does (high for one cycle every `TICK_1US_CYCLES` cycles, D-031)
  and `mm_enable` = 1 unless a case says otherwise. `track` changes only at
  clock edges. Windows from `timing.py` (TC-TIME-12): period 188–228 c, shorter
  part 16–78 c, away part of a long 18th pulse 110–212 c (pulse 18 is judged
  by its away part only), pause 600 c. The copy gap of 2000 µs is measured
  with `tick_1us` (D-045), so its resolution is 1 µs: a copy up to 1 µs
  beyond the limit may be accepted or rejected depending on the phase of
  `tick_1us`. "Just outside" is 1 c for the windows counted in cycles and
  2 µs (4 c) for the copy gap.
- **Rest level and pulses.** The rest level is the level `track` has held
  without change for at least `MM_PAUSE_MIN_CYCLES` cycles. A pulse starts
  when `track` leaves the rest level and consists of the part away from rest
  followed by the part back at rest; the next pulse starts when `track` leaves
  rest again. *s*ₖ is the cycle in which pulse *k* of a packet starts. A
  **short** pulse has its away part in the shorter-part window, a **long**
  pulse its back part. Nothing is assumed about which level is high: every
  case with a generated signal is run as described and inverted.
- **Signals.** Unless a case says otherwise, packets use the measured MS2
  values of `docs/protocols.md` 3.4 rounded to cycles: period 207 c
  (103.5 µs), short away part 26 c, long away part 181 c; a command is 8
  packets with *s*₁ of each copy 1 700 c (850 µs, t1) after *s*₁₈ of the
  packet before it within a double packet and 3 196 c (1 598 µs, t2) between
  double packets; every signal starts after at least 2 000 c at rest.
  Packets are written as 9 positions, e.g. `1 open 0 0 | 0 1 1 0 1` (trits of
  positions 1–4, then binary positions 5–9). The test signal generator
  (`tools/siggen/mm.py`) may be used for the pulse coding; its default
  timing (secondary values) is replaced by the values above.
- **Decoding** (D-045 item 3): address value *v* = Σ trit(*i*) · 3^(*i*−1)
  with open = 2; *a* = *v* for *v* = 1–79, *a* = 80 for *v* = 0; *v* = 80 has
  no effect. Expected command: `turnout` = 4 (*a* − 1) + pos7 + 2 · pos8 if
  pos9 = 1, `turnout` = 4 (*a* − 1) if pos9 = 0; `position` = pos6;
  `activate` = pos9; `all_off` = 0; `proto` = MM. Position 5 = 1 gives no
  command. These rules are the measured MS2 mapping of `docs/protocols.md`
  3.4 (MS2 turnout *n* gives `turnout` = *n* − 1).
- **Pairs** (D-045 item 4): a valid packet whose *s*₁ is at most
  `MM_COPY_GAP_MAX_US` after *s*₁₈ of the directly preceding valid packet
  and that is equal to it gives one command, if the preceding packet did not
  itself give a command. A valid packet that differs from such an unused
  preceding packet within the copy gap is a checksum error; it then counts
  as the unused preceding packet for the next one.
- **Expected outputs** (ARCHITECTURE.md 5.2; `interfaces.ReceiverDebug`,
  `interfaces.DiagEvent`; D-021, D-033, D-045):
  - *Valid packet* (18 pulses inside the windows, no pulse start in
    *s*₁₈ … *s*₁₈ + `MM_PAUSE_MIN_CYCLES` − 1, coding valid): exactly 9
    `debug.bit` strobes and one `debug.packet_ok` strobe, the latter in
    *s*₁₈ + `MM_PAUSE_MIN_CYCLES` … *s*₁₈ + `MM_PAUSE_MIN_CYCLES` + 4.
  - *Command* (pair rule): in addition exactly one `cmd` element and one
    `diag` event `PACKET_OK`, both in the window of the `packet_ok` strobe of
    the second packet, with `proto` = MM and `diag.data` = `turnout` + 2048 ·
    `position` + 4096 · `activate` + 8192 · `all_off`.
  - *Started packet with an error*: a packet has started when *s*₂ − *s*₁ is
    inside the period window and the shorter part of pulse 1 inside its
    window. From then on, any pulse outside the windows is a `TIMING_ERR`, a position
    with an invalid pulse combination or a pulse start in *s*₁₈ + 1 …
    *s*₁₈ + `MM_PAUSE_MIN_CYCLES` − 1 is a `FRAMING_ERR`, and the pair rule
    gives `CHECKSUM_ERR`. Each gives exactly one `debug.error` strobe and one
    `diag` event of that kind with `proto` = MM and `data` = 0 in the same
    cycle, at most 4 cycles after the cycle in which the pulse that shows
    the fault is judged, no `packet_ok` (except for `CHECKSUM_ERR`, where
    the packet itself is valid), no `cmd`. A pulse *k* < 18 is judged when it
    is complete: at *s*ₖ₊₁, or at *s*ₖ + `MM_PERIOD_MAX_CYCLES` + 1 if no
    pulse has started by then; pulse 18 is judged when its away part ends,
    or at *s*₁₈ + `MM_LONG_PART_MAX_CYCLES` + 1 if it has not ended by then.
    So a fault of the away part of pulse *k* < 18 is reported at *s*ₖ₊₁, not
    when the track returns (decided by Prof. Keil on 2026-12-04, MM test
    session F1). A `debug.bit` strobe for every position whose second pulse
    was judged valid before the fault.
  - *Anything else* (signals before a rest level is established, pulses
    that do not start a packet, MM locomotive packets, mfx, DCC, the 3.8 µs
    pulses): no output at all.
  - After an error, after `mm_enable` = 0 and after reset, a packet starts only
    after a new rest period of `MM_PAUSE_MIN_CYCLES`.
- Tests take all numbers from `interfaces.py` and `timing.py`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-MM-01 | S4 and function: short pulses of 3.8 µs | As TC-DCC-05 (both polarities, both test levels), with an MM solenoid command (8 packets) instead of the DCC packet | The command is received; the 3.8 µs pulse gives no command and no `error` strobe | `docs/protocols.md` 4 (measured); D-033 | `tests/unit/test_mm_receiver.py` (unit; capture part: integration with `InputSync`) |
| TC-MM-02 | Function: addresses and coils | Commands (8 packets each) with pos9 = 1 for (a) every address value *v* = 0–79 with coil (pos6, pos7, pos8) = (0, 0, 0) and (1, 1, 1); (b) *v* = 1, 2, 3, 64, 65, 0 with all 8 coils. (a) may be marked slow and also run for a subset of 10 values | Per command 4 `cmd` elements with the expected command of the decoding rule, 8 `packet_ok`, 72 `bit`, no `error` | D-045; `docs/protocols.md` 3.2, 3.4 (measured examples: turnout 1 → *v* 1, 5 → 2, 9 → 3, 256 → 64, 257 → 65, 320 → 0) | `tests/unit/test_mm_receiver.py` (unit; (a) slow except 10 values) |
| TC-MM-03 | Off packet names the first turnout of the address (D-014) | Commands with pos9 = 0 for *v* = 1, 2, 64, 0 and all 8 combinations of pos6–pos8; among them the measured off packet of turnout 4 green `1 0 0 0 \| 0 1 0 0 0` | `turnout` = 4 (*a* − 1), `position` = pos6, `activate` = 0, 4 elements per command | D-014, D-045; `docs/protocols.md` 3.4 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-04 | Pairs and copy gap | (a) One command of 8 packets; (b) a single valid packet; (c) two equal packets with the copy *s*₁ at `MM_COPY_GAP_MAX_US` − 1 µs and at `MM_COPY_GAP_MAX_US` + 2 µs after *s*₁₈; (d) 3 equal packets; (e) two commands for different turnouts, the second starting 1 700 c after the last packet of the first | (a) 4 commands; (b) 1 `packet_ok`, no command, no error; (c) command inside the limit, none just outside (and no error); (d) 1 command; (e) 4 + 4 commands, no error (the last packet of the first command was used) | D-045 item 4 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-05 | Different copies | (a) Packet A then packet B ≠ A within the copy gap, then B again; (b) A, B, A, B, … for 8 packets, A and B differing in one position each time (every position 1–9 once over the runs) | (a) `CHECKSUM_ERR` at the second packet (with its `packet_ok`), then one command B; (b) no command; a `CHECKSUM_ERR` for each packet from the second on | D-045 items 4, 5; [Meyer digit_1] | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-06 | Valid packets without effect | Commands with (a) position 5 = 1, (b) *v* = 80 (`open open open open`) | 8 `packet_ok`, 72 `bit`, no command, no error | D-045 item 3; D-038 (analogy) | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-07 | Polarity and rest level | (a) Every command of TC-MM-02 (b) inverted; (b) a command whose first packet follows a rest period of only `MM_PAUSE_MIN_CYCLES` − 1 cycles after reset or after other signal; (c) the same with exactly `MM_PAUSE_MIN_CYCLES`; (d) a command, then 10 ms of the opposite level, then a command in the opposite polarity | (a) as not inverted; (b) no output for the first packet; packets 2–8 give 3 commands; (c) all 4 commands; (d) both commands received | D-045 item 2 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-08 | Window limits | In packet 1 of a command, at pulse *k* = 5 (and separately *k* = 1 and *k* = 17): (a) period 188 c and 228 c; (b) 187 c and 229 c; (c) short away part 16 c and 78 c, long back part 16 c and 78 c; (d) 15 c and 79 c; pulse 18: (e) long away part 110 c and 212 c, short away part 16 c and 78 c; (f) 109 c and 213 c, 15 c and 79 c | (a), (c), (e): all 4 commands. (b), (d), (f): for *k* ≥ 2 and pulse 18 a `TIMING_ERR` in packet 1 with the `bit` strobes of the positions complete before the fault; for *k* = 1 no output for packet 1. In both cases packets 2–8 give 3 commands (pairs 2–3, 4–5, 6–7), no further error | D-045 items 1, 5 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-09 | Faulty packets | In packet 1 of a command: (a) position 2 short-long; (b) position 6 long-short; (c) packet cut after 10 pulses (rest follows); (d) a 19th pulse 300 c after *s*₁₈; (e) the same 600 c after *s*₁₈ | (a) `FRAMING_ERR`, 1 `bit`; (b) `FRAMING_ERR`, 5 `bit`; (c) `TIMING_ERR`, 4 `bit` (pulse 10 is never complete); (d) `FRAMING_ERR`, 9 `bit`, no `packet_ok`; (e) packet 1 valid (the extra pulse does not start a packet, no output for it). Outputs of the following packets per the pair rule | D-045 item 5; D-033 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-10 | Other signals are ignored (S4) | (a) An MM locomotive command (period 416 c, same coding, 4 double packets); (b) 100 ms of mfx-like biphase cells (100 µs cells, 50 µs halves, random bits, sync pattern) ; (c) DCC basic accessory packets (generator, 17 sync bits); (d) `m4_mm_idle.csv` and `m13_mfx_loco.csv` replayed through `InputSync` with the default filter (slow) | No output at all (no strobe, no `cmd`, no `diag`) | D-045 items 1, 5; `docs/protocols.md` 3.4, 4 | `tests/unit/test_mm_receiver.py` (unit; (d) integration with `InputSync`, slow) |
| TC-MM-11 | `mm_enable` | (a) `mm_enable` = 0 during a whole command; (b) `mm_enable` set to 0 during packet 3 for 100 c, then 1 again | (a) no output at all; (b) one command from packets 1–2; for packet 3 only the `debug.bit` strobes of the positions judged before `mm_enable` goes to 0, and no output from then on while 0 and for the rest of packet 3; packets 4–8 give 2 commands (pairs 4–5, 6–7) | D-045 item 6; ARCHITECTURE.md 5.2 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-12 | Safe state after reset | (a) Reset for 5 cycles in the middle of packet 2 of a command, then the rest of the command; (b) `track` toggling during reset | (a) for packet 2 only the `debug.bit` strobes of the positions judged before the reset, no output during reset and none for the rest of packet 2 (packet 1 is forgotten); packets 3–8 give 3 commands; (b) no output during reset | ARCHITECTURE.md 4.1; D-045 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-13 | MS2 captures | `m8_*`, `m9_*`, `m10_dcc_loco_mm_acc.csv` replayed through `InputSync` (default filter) and `MmReceiver`, both polarities of the optocoupler (slow) | The commands of `docs/protocols.md` 3.4: 4 `cmd` elements for each command whose 8 packets lie inside the record, at least 1 for one cut by the record start or end, with turnout *n* − 1, `position` 0 for red and 1 for green, `activate` 1 for on and 0 (first turnout of the address) for off; no `error` | `tests/captures/README.md`; `docs/protocols.md` 3.4 | `tests/unit/test_mm_receiver.py` (integration with `InputSync`, slow) |
| TC-MM-14 | Long random run (S4) | 2 s of random pulse trains with periods and parts drawn inside and just outside the windows, random packet lengths 1–20 pulses and random pauses, several seeds | Every `cmd` element corresponds to two equal valid packets per the pair rule, checked with a reference model written from the conventions of this area; never a `cmd` element otherwise | S4; D-045 | `tests/unit/test_mm_receiver.py` (unit, slow) |

### MUX – `ProtocolMux`

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-MUX-01 | D-018, D-033: repetitions and long press | Default `REPEAT_WINDOW_MS` (100 ms). Identical activate commands at the `ProtocolMux` input at the times of a long press: three bursts starting at 0, 778 and 1739 ms, each of 4 copies a few milliseconds apart, as a receiver outputs them (measured gaps of 2.37, 2.49 and 2.37 ms between the packets plus the packet duration, well under `REPEAT_WINDOW_MS`); then the deactivate command twice, the same way, at 2236 ms | Exactly four commands passed on: activate at 0, 778 and 1739 ms (each with its first copy) and deactivate at 2236 ms | `docs/protocols.md` 2.6 and 5 (measured, `m2_dcc_t0001_red_long.csv`); D-018; D-033 | open: test follows with `ProtocolMux` |

### COIL – `CoilSequencer`

Counting convention for these cases: a command is "in cycle *c*" if its
element on `local` has `valid` = 1 in cycle *c*. An output "is 1 in cycle
*n*" as in area TICK (in an Amaranth testbench: the value read before the
*n*-th `tick()`). Coil *k* = 2 · `index` + `position`, i.e. `coils[k]`.
The testbench drives `tick_1ms` itself; "regular ticks" means one
`tick_1ms` every P · K = 2000 cycles (area TICK). For a pulse started in
cycle *c*, the *j*-th tick is the *j*-th cycle after *c* (not *c* itself)
in which `tick_1ms` = 1. T = `pulse_len` · `CONFIG_TIME_STEP_MS` is the
pulse duration in ms for a valid `pulse_len` (5–100, D-016, D-017), and
T₀ = `PULSE_MS_DEFAULT` = 250 for every invalid value (D-025). `pulse_len`
is the value present in the command cycle *c* (taken over at the start of
the pulse, D-016; the clock edge at the end of *c* switches the coil on,
D-036); later changes do not affect a running pulse. Rule for
the pulse end (D-036): a coil switched on by a command in cycle *c* is 1 from
cycle *c* + 1 up to and including the cycle of the (T + 1)-th tick, so with
regular ticks it is on for more than T ms and at most T + 1 ms. Every change
of `coils` takes effect one cycle after its cause (D-036). Tests take all
numbers from `timing.py` and `interfaces.py`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-COIL-01 | S2: hard limit independent of `TickGen` | Activate command in cycle *c*, `tick_1ms` held at 0 (so the normal pulse never ends), no further commands; once for coil 0 and once for coil 15 | The coil is 1 in cycles *c* + 1 to *c* + `MAX_PULSE_CYCLES` (exactly 2 400 000 cycles) and 0 from then on. In cycle *c* + `MAX_PULSE_CYCLES`, and only there, `diag` carries one element: `kind` = `COIL_TIMEOUT`, `data[3:0]` = coil number (0 or 15), `data[15:4]` = 0, `proto` = 0 | D-024, D-026; `interfaces.DiagEvent`; D-036 (cycle of the event, `proto`) | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-02 | S3: all coils off after reset, also without clock | (a) Reset held for 10 cycles after power-on with commands and `tick_1ms` on the inputs. (b) Reset asserted during a pulse, between two clock edges, held for 10 cycles, then released; no further command | (a) `coils` = 0, `active` = 0, `diag.valid` = 0 in every cycle during reset and after the release. (b) `coils` and `active` are 0 immediately after the reset is asserted, before the next clock edge; after the release the coil stays off (the earlier pulse does not come back) | S3; ARCHITECTURE.md 4.1; D-008 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-03 | Switch-on: correct coil, only one coil | For each of the 16 coils (`index` 0–7, `position` 0 and 1): activate command in cycle *c*, regular ticks, wait until the pulse has ended | Exactly coil 2 · `index` + `position` is 1 from cycle *c* + 1; all other bits of `coils` are 0 in every cycle. `active` = 1 exactly in the cycles in which a bit of `coils` is 1. No `diag` element | ARCHITECTURE.md 5.2; `interfaces.COIL_SEQUENCER`; S1; D-036 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-04 | Pulse duration with the default; S5 (coil part) | `pulse_len` = 25 (default), activate command in cycle *c*, no further command, regular ticks, (a) first tick in cycle *c* + 1, (b) a tick in cycle *c* itself, so the first counted tick is in *c* + 2000, (c) first tick in *c* + 1000 | The coil is 1 up to and including the cycle of the 251st tick and 0 from the next cycle: (a) on for 1 + 250 · 2000 = 500 001 cycles, (b) on for 251 · 2000 = 502 000 cycles, (c) on for 501 000 cycles. In all cases more than 250 ms and at most 251 ms. No `diag` element | D-016; D-036; S5 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-05 | `pulse_len` range; invalid values act like the default | Activate command with `pulse_len` = 5, 100, 6 and 99, and with the invalid values 0, 4, 101 and 127; regular ticks, first tick in cycle *c* + 1 | Valid values: the coil is 1 up to and including the (T + 1)-th tick with T = 50, 1000, 60, 990 ms. Invalid values: exactly as with 25 (up to and including the 251st tick) | D-016, D-017, D-025; D-036 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-06 | `pulse_len` is taken over at the start of the pulse | (a) Pulse started with `pulse_len` = 25; 10 ms later `pulse_len` changes to 5, then to 100. (b) After the pulse has ended, a new activate command with `pulse_len` = 100. (c) As (a), but 20 ms after the start an activate command for another coil, with `pulse_len` = 100 at that moment | (a) The pulse ends at the 251st tick as without the change. (b) The new pulse ends at its 1001st tick. (c) The new coil gets its own pulse of 1000 ms, counted from its command (ends at its 1001st tick) | D-016 ("übernommen beim Pulsbeginn"); D-015; D-036 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-07 | Repeated activate command for the running coil is ignored | (a) Pulse of coil 5 started in cycle *c*; activate commands for coil 5 again after 1, 100 and 249 ms; regular ticks. (b) As (a) with `tick_1ms` held at 0, repetitions after 1 000 000 and 2 399 999 cycles. (c) After the end of the pulse in (a), one more activate command for coil 5 | (a) `coils` unchanged by every repetition; the pulse ends at the 251st tick counted from *c*. (b) The coil is on exactly in cycles *c* + 1 to *c* + `MAX_PULSE_CYCLES` (the count is not restarted); one `COIL_TIMEOUT`. (c) A new full pulse of coil 5 | D-013; D-026; ARCHITECTURE.md 5.2 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-08 | Off command ends the running pulse, whatever turnout | During a pulse of coil 5 (`index` 2, `position` 1), an off command (`activate` = 0, `all_off` = 0) in cycle *c* for (a) `index` 2 `position` 1, (b) `index` 2 `position` 0, (c) `index` 7 `position` 0. (d) An off command while no coil is on | (a)–(c) `coils` = 0 and `active` = 0 from cycle *c* + 1; no `diag` element. (d) Nothing changes. A later activate command gives a normal full pulse | D-014; ARCHITECTURE.md 5.2 ("sofort aus"); D-036 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-09 | `all_off` ends the running pulse | (a) During a pulse, a command with `all_off` = 1 (other fields 0) in cycle *c*. (b) The same while no coil is on. (c) During a pulse, `all_off` = 1 with `activate` = 1 and any `index`/`position` (not produced by `AddressFilter`, checked for robustness) | (a) `coils` = 0 from cycle *c* + 1; no `diag` element. (b) Nothing changes. (c) As (a): `all_off` = 1 always switches off and never on | D-012; ARCHITECTURE.md 5.2; S1 (safe direction) | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-10 | Activate command for another coil replaces the pulse | During a pulse of coil 5, an activate command in cycle *c* for (a) coil 4 (same turnout, other position), (b) coil 14. Regular ticks; and (c) the same as (b) with `tick_1ms` held at 0 | In cycle *c* + 1 coil 5 is 0 and the new coil is 1: there is no cycle with both coils on and no cycle with none. (a), (b) The new coil gets a full pulse counted from *c* (ends at its 251st tick). (c) The new coil is on exactly in cycles *c* + 1 to *c* + `MAX_PULSE_CYCLES`; one `COIL_TIMEOUT` with the new coil number | D-015; D-026; S1 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-11 | Command in the cycle in which the pulse ends | Pulse of coil 5 with regular ticks; in the cycle of its 251st tick (a) an activate command for coil 5, (b) an activate command for coil 9, (c) an off command. With `tick_1ms` held at 0, in cycle *c* + `MAX_PULSE_CYCLES` (d) an activate command for coil 5, (e) an activate command for coil 9, (f) an off command for coil 5, (g) a command with `all_off` = 1 | (a) Ignored: coil 5 is 0 from the next cycle, no new pulse. (b) Coil 9 is 1 from the next cycle with a full pulse (D-015). (c) Coil 5 is 0 from the next cycle. (d) Ignored: coil 5 is 0 from the next cycle, one `COIL_TIMEOUT` for coil 5. (e) Coil 9 is 1 from the next cycle with a new count; one `COIL_TIMEOUT` for coil 5. (f), (g) Coil 5 is 0 from the next cycle, no coil is switched on; one `COIL_TIMEOUT` for coil 5 (D-036: reported whenever the hard limit is reached) | D-012, D-013, D-015; D-036 (state at the start of the cycle decides; `COIL_TIMEOUT` whenever the hard limit is reached) | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-12 | After a `COIL_TIMEOUT` the coil can be used again | After TC-COIL-01, an activate command for the same coil with regular ticks | A normal full pulse (ends at the 251st tick); no further `COIL_TIMEOUT` | D-024, D-026 | `tests/unit/test_coil_sequencer.py` (unit) |
| TC-COIL-13 | S1, S2 over long random sequences | (a) At least 100 random runs of 20 000 cycles: random commands on `local` (all field values, gaps from 0 cycles up), random `pulse_len` 0–127 changing at random, `tick_1ms` in random cycles (often enough that many pulses end within a run), random resets. (b) 3 runs of 3 000 000 cycles with random commands at long intervals and `tick_1ms` missing for stretches longer than `MAX_PULSE_CYCLES`. (Lengths chosen so that TC-COIL-13 takes a few minutes in the simulator) | In every cycle at most one bit of `coils` is 1, `active` = 1 exactly when a bit is 1, and no coil is 1 for more than `MAX_PULSE_CYCLES` consecutive cycles. Without reset, `coils` and `diag` match a reference model written in the test from TC-COIL-01 to TC-COIL-12 | S1, S2; ARCHITECTURE.md 7.1 (Sicherheitstests) | `tests/unit/test_coil_sequencer.py` (unit) |

### LED – `StatusLed`

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-LED-01 | `StatusLed` is in the command path and must not change commands (S1, S4) | In each of the four LED modes, a sequence of commands on `cmd_in` with all field values, including `all_off`, and gaps of 0 and more cycles | `cmd_out` carries the identical payload with `valid` in the same clock cycle, for every element | ARCHITECTURE.md 5.2; D-025 | open: test follows with `StatusLed` |

### AF – `AddressFilter`

Counting convention: a command is "in cycle *c*" if its element on `cmd` has
`valid` = 1 in cycle *c*; an output "is offered in cycle *n*" if `local.valid`
= 1 in cycle *n* (in an Amaranth testbench: the value read before the *n*-th
`tick()`, as in area TICK). The block of a turnout is `turnout` // 8, its
index `turnout` mod 8 (ARCHITECTURE.md 5.2). A command "for the block" has
`turnout` // 8 = `block`; `turnout` has 11 bits, so turnouts 512–2047 belong to
no block (`block` ≤ 63). The expected `local` element for a command in cycle
*c* is offered in cycle *c* + 1 (D-040). Unless a case says otherwise,
`block` is constant, `proto` = DCC, and between commands `cmd.valid` = 0 with
a payload that differs from every command of the case. Tests take all numbers
from `interfaces.py`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-AF-01 | Function: forward commands for the block | For `block` = 0, 1, 37 and 63: one command for each of the 8 turnouts of the block, each with the 4 combinations of (`position`, `activate`), `all_off` = 0, one command every 3 cycles | For each command in cycle *c* exactly one `local` element, offered in cycle *c* + 1: `index` = `turnout` mod 8, `position` and `activate` unchanged, `all_off` = 0; no other element | ARCHITECTURE.md 5.2; `interfaces.ADDRESS_FILTER`, `LocalCommand`; D-040 | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-02 | S1, S4: no command for another block | For `block` = 0, 1, 37 and 63: activate and off commands for the turnouts directly below and above the block (8 · `block` − 1 if ≥ 0, 8 · `block` + 8), for 8 · ((`block` + 1) mod 64) + `index` for every index, and for turnouts 512 + 8 · `block`, 1024 + 8 · `block`, 1536 + 8 · `block` + 7 and 2047 (same low bits as the block, but outside 0–511) | No `local` element at all | ARCHITECTURE.md 5.2; D-014 (an off command only acts on the decoder's own block); S1, S4 | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-03 | D-012: `all_off` is forwarded for every block | For `block` = 0 and 63: commands with `all_off` = 1 and (a) `turnout`, `position`, `activate` = 0, as the receivers send it; (b) `turnout` = 2047, `position` = 1, `activate` = 1 (fields that the contract does not allow, to show that they do not matter) | For each command in cycle *c* exactly one `local` element in cycle *c* + 1 with `all_off` = 1 and `index`, `position`, `activate` = 0 | D-012; `LocalCommand` docstring (with `all_off` = 1 the other fields are 0); D-040 | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-04 | `proto` does not matter | The commands of TC-AF-01 (for `block` = 1) and TC-AF-02 (for `block` = 1) once with `proto` = DCC and once with `proto` = MM | Identical `local` output for both values of `proto` | ARCHITECTURE.md 5.2 (`LocalCommand` has no `proto`) | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-05 | Commands in consecutive cycles | `block` = 5; commands in 16 consecutive cycles: turnouts 40–47 alternating with commands for turnout 48 and `all_off`: 40, 48, 41, all_off, 42, 48, …, 47, all_off | Every command for the block and every `all_off` gives its own element exactly one cycle later, in the same order; no element is lost, merged or repeated; commands for 48 give none | D-040; `interfaces` conventions (streams are `always_ready`, one element per cycle with `valid` = 1) | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-06 | Only `valid` elements count | `block` = 5; for 50 cycles `cmd.valid` = 0 with random payloads, including payloads for turnouts 40–47 and with `all_off` = 1 | No `local` element | `interfaces` conventions (an element is one cycle with `valid` = 1) | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-07 | `block` is taken in the command cycle | Command for turnout 40 in cycle *c*; (a) `block` = 5 in cycle *c* and 6 from *c* + 1; (b) `block` = 6 in cycle *c* and 5 from *c* + 1 | (a) one element with `index` = 0 in cycle *c* + 1; (b) no element | D-040 | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-08 | Defined safe state after reset (S3, S4) | (a) Reset of `sync` held for 10 cycles while `cmd` offers a command for the block in every cycle; (b) a command for the block in the last cycle before the reset is asserted; (c) a command for the block in the first cycle in which reset is no longer active | (a) No `local` element in any cycle while reset is active, and none in the first cycle after it: commands offered during reset are dropped. (b) No element while reset is active. (c) Exactly one element, in the next cycle | ARCHITECTURE.md 4.1; D-008; CLAUDE.md (defined safe state after reset) | `tests/unit/test_address_filter.py` (unit) |
| TC-AF-09 | S1, S4 over random sequences | Fixed seeds; at least 20 runs of 2 000 cycles each: random `block`, changed at random cycles; in each cycle with probability 1/2 a command with random fields (all 2048 turnouts, all `proto` values, `all_off` with probability 1/16, its other fields then 0) | `local` equals the rule of this area applied cycle by cycle: for every command in cycle *c* that is for the `block` of cycle *c* or has `all_off` = 1, exactly the expected element in cycle *c* + 1; no other element | the rules of TC-AF-01 to TC-AF-07 | `tests/unit/test_address_filter.py` (unit) |

### AREA – Local size estimate

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-AREA-01 | The estimate counts flip-flops, cells and latches correctly | (a) A test module that only stores a 5-bit input in a 5-bit register every clock cycle, alone and as submodule of a module without own logic. (b) A netlist with exactly one latch. (c) Yosys cell type names (Yosys calls its basic gates `$_…_`): flip-flops `$_DFF_P_` (plain), `$_DFF_PN0_` (asynchronous reset, as D-008 produces), `$_SDFFE_PP0P_` (synchronous reset and enable), `$_FF_`; latches `$_DLATCH_P_`, `$_DLATCHSR_PPP_`, `$_SR_PP_`; gate `$_AND_`; bookkeeping cell `$scopeinfo` | (a) 5 flip-flops and 5 cells in both cases (bookkeeping cells are not counted), no latches. (b) 1 latch; the tool ends with an error. (c) each type is classified as named; `$scopeinfo` is not a cell | Issue #22; definition of the test modules; review of PR #23 (m1–m3) | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-02 | The estimate covers the whole design | Run the estimate on all modules of `hdl/weichendekoder` | One entry each for the 12 modules of ARCHITECTURE.md 5.2 and for `Top`; no latches | Issue #22; ARCHITECTURE.md 5.2 | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-03 | Comparison with saved figures | Figures of two modules, compared with a baseline in which one module had 3 flip-flops and 10 cells fewer and the other module is missing | The table shows +3 and +10 for the first module and the full figures as change for the missing one; compared with an empty current set, the baseline module is listed as removed with −5 flip-flops and −20 cells | Issue #22; review of PR #23 (n2) | `tests/unit/test_area_estimate.py` (unit) |

### CONV – Capture converter

Expected values come from the file layout in the MHO98 user guide, section
23.2.4 (tables 23.1–23.4), and from the definition of the edge list in
`tests/captures/README.md`. The synthetic test files are built in the test from
that layout, independent of the converter. The byte order is not stated in the
guide; the converter assumes little-endian and checks it against the file size
field. The reference export (TC-CONV-06) confirms it.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-CONV-01 | Read the Rigol `.bin` format | (a) Synthetic file: file header "RG", 1 waveform; waveform header of 140 bytes (128 documented + 12 unspecified), 5 points, x increment 0.1 µs, x origin −0.2 µs, channel "CH1", model field "MHO98:SERIAL0001"; data header buffer type 1 (32-bit float), 4 bytes per point; samples −10, −1, 0.5, 3, 12 V. (b) Two waveforms "CH1" (1, 2 V) and "CH2" (3, 4 V) one after the other | (a) Channel "CH1" with exactly these 5 samples, sample interval 0.1 µs, origin −0.2 µs, model "MHO98" without the serial number. (b) Both channels with their samples | [MHO98] 23.2.4, tables 23.1–23.4 | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-02 | Reject files that do not match the layout | Cookie not "RG"; file size field differs from the real size; waveform type not 1 (normal); number of buffers not 1; y unit not 1 (volts); data header size 0; buffer type not 1; bytes per point not 4; extra bytes after the last waveform; the same channel twice; a channel name that is not in the file | An error naming the problem; no edge list | [MHO98] 23.2.4; review of PR #26 (m1) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-03 | Edge at the zero crossing (RCN-210 2.2: times between zero crossings) | Samples every 100 ns: −10, −10, −2, +2, +10, +10 V, hysteresis ±3 V | One rising edge; the level is 0 before and 1 after; the edge time is the linearly interpolated 0 V crossing between −2 V and +2 V, i.e. 250 ns after the first sample; end 600 ns | RCN-210 2.2; `tests/captures/README.md` (edge list definition) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-04 | Hysteresis suppresses small disturbances | Level −10 V with a spike to +2.5 V (inside ±3 V hysteresis), then a spike to +4 V for one sample, back to −10 V | The +2.5 V spike gives no edge; the +4 V spike gives a rising edge at 471 ns and a falling edge at 529 ns (worked out in the test) | `tests/captures/README.md` (edge list definition) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-05 | Correct result in every block size | 60 random track-like signals (±16 V halves with noise, runs of exactly 0 V, pauses of 0 V), converted with block sizes 1, 2, 3, 7, 64, 1000 and the default | Every result equals that of a plain sample-by-sample implementation of the rules in `tests/captures/README.md`, written separately in the test | `tests/captures/README.md` (edge list definition); review of PR #26 (m3) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-06 | The binary reader agrees with the oscilloscope's own CSV | Reference export (D-029): the first 50 000 samples (1 ms, 20 ns per sample) of one MS2 record that the oscilloscope saved both as `.bin` and as CSV, committed in `tests/fixtures/reference_export/` with the serial number in the `.bin` header replaced by zeros | Same number of samples (50 000); every value equal to the CSV within half a unit of its last printed digit; same time of the first sample and same sample interval, within the printed precision (for the time of the first sample ±50 ns, so an error of one 20 ns sample is not detectable, D-029); both polarities present (below −15 V and above +15 V) | [MHO98] 23.2.2, 23.2.4; D-028; D-029 | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-07 | Edge list format | Converted signal of TC-CONV-03 | Lines starting with `#` give the metadata in this order: source, model (without serial number), channel, sample interval, number of samples, hysteresis, minimum `Z` duration, range of CH1 (−10 .. 10 V), converter version; then header `time_ns,level`; first row `0,0`; edge row `250,1`; end row `600,1` | `tests/captures/README.md` (edge list definition) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-08 | Times without track voltage are kept (M6, M12) | (a) +10 V, then 30 µs at 0.5 V (inside the band), +10 V, then 10 µs at 0.5 V, −10 V. (b) 25 µs at 0 V, 1 µs at +10 V, 25 µs at 0 V | (a) `Z` at 500 ns, `1` at 30 500 ns; the 10 µs pause gives no `Z` but a normal falling edge at 40 905 ns. (b) starting level `Z`, `1` at 25 000 ns, `Z` at 26 000 ns | `tests/captures/README.md` (`Z` at least 20 µs); review of PR #26 (M3) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-09 | Runs of exactly 0 V are handled symmetrically | −10 V, three samples of exactly 0 V, +10 V; and the same falling | Both edges in the middle of the run, at 200 ns | `tests/captures/README.md` (edge list definition); review of PR #26 (m2) | `tests/unit/test_capture_to_edges.py` (unit) |
| TC-CONV-10 | Difference of two channels (connection B) | CH1 = 10, 10, −10, −10 V; CH2 = −6, −6, 6, 6 V; and a file in which CH2 has a different number of points | Difference 16, 16, −16, −16 V gives a falling edge at 150 ns, metadata channel "CH1-CH2"; the metadata give the range of each channel on its own (CH1 −10 .. 10 V, CH2 −6 .. 6 V) for the clipping check; different time axes are rejected | `docs/measurement_plan.md` 2.2 (connection B, clipping check); review of PR #26 (N1) | `tests/unit/test_capture_to_edges.py` (unit) |

### DOC – Generated documentation

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DOC-03 | The diagram tool uses the pinned renderer version | Ask the renderer found by `tools/render_diagrams.py` for its version | It equals the version of `wavedrom-cli` in `package.json`; otherwise the tool stops with an error | Issue #7; D-009; review of PR #16 (m1) | `tests/unit/test_diagrams.py` (unit) |
| TC-DOC-01 | Diagrams in `docs/` are generated only from their sources | Render every `docs/diagrams/*.json5` with the pinned `wavedrom-cli` | Every result is byte-identical to the committed `.svg`; there is no `.svg` without a `.json5` source | Issue #7; D-009 | `tests/unit/test_diagrams.py` (unit) |
| TC-DOC-02 | The diagram check detects deviations | In a copy of a rendered diagram directory: (a) change an SVG, (b) delete an SVG, (c) add an SVG without source, (d) add a source that cannot be rendered | The check reports (a) "out of date", (b) "missing", (c) "no source", (d) "render failed" and fails; on the unchanged copy it passes | Issue #7; D-009 | `tests/unit/test_diagrams.py` (unit) |

### GEN – Test signal generator

The generator (`tools/siggen/`, issue #19) produces the stimulus for the receiver
tests. Its own correctness is checked against the standards here, so that the
receiver tests do not rest on an unchecked generator (ARCHITECTURE.md 7.3).

Conventions used in this section:

- A waveform is a sequence of segments (level, duration in ns). Level 1 is the
  positive and level 0 the negative track polarity. For DCC, "positive" is the
  phase defined in [RCN-210 2.3] (right rail positive in the first half bit); for
  MM it is terminal B positive with respect to 0 [Meyer digit_1] (both in
  `docs/protocols.md` 2.1 and 3.1). The level at `ui_in[0]` behind the optocoupler
  is a separate mapping (TC-GEN-16).
- Levels, bits and durations are integers; durations and times are nanoseconds.
  Switches that ask for a deliberate violation (omitted end bit, short packet,
  glitch on an edge) are `True` or `False`; `0` and `1` are rejected there, so
  that they cannot be mistaken for bit values.
- DCC bits are written MSB first as in [RCN-211 2]; "S" and "L" denote a short
  and a long MM pulse.
- MM coil index = coil number of [Meyer digit_5] minus 1 (0…7).
- MM statements come from secondary sources (`docs/protocols.md` 3); they are
  hypotheses until capture M8 confirms them. If a capture disagrees, the capture
  wins and these test cases are updated.
- The MM pulse durations 104 µs and 208 µs are Scorzoni's rounded values. The
  sources span 103.95–104.167 µs per solenoid pulse (`docs/protocols.md` 3.1),
  i.e. −0.05 % to +0.16 %. The generator uses the rounded values; capture M8
  decides. The spread was found by the independent derivation of the expected
  values and the independent review (issue #19).
- Expected values marked "derived by hand" were worked out from the named
  source without the generator and were confirmed by the independent derivation
  or review (issue #19).

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-GEN-01 | DCC bit timing, nominal | Bits `1`, `0`, start level 1, default timing | Segments (1, 58000), (0, 58000), (1, 100000), (0, 100000) ns; every bit starts with the same level, so two consecutive zero crossings in the same direction separate the bits | [RCN-210 2, 2.1, 2.2, 5] (nominal half bits 58 µs and 100 µs) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-02 | DCC start polarity | As TC-GEN-01 with start level 0 | Same durations, every level inverted | [RCN-210 2] (decoder does not know the polarity of the first half), [RCN-210 2.3] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-03 | DCC half-bit durations at and outside the tolerance limits | (a) Bits `1 1 0 0 1 0`, per-bit overrides: bit 0 halves (52000, 64000), bit 1 (51000, 65000), bit 2 (90000, 10000000), bit 3 (89000, 100000), bit 4 (58000, 64000), bit 5 (100000, 9900000). (b) Bits `1 0 1`, override bit 1 (95000, 96000) | Each overridden half has exactly the given duration and level; bits without override keep the nominal durations. Notes for later receiver test cases: in bit 0 each half is at a limit and the halves differ by 12 µs; since D-039 the receiver must accept it (RCN-210 2.1, no difference limit); bit 4 differs by exactly 6 µs; bit 5 is a "0" with a stretched second half | [RCN-210 2.1, 2.2, 5] (decoder input limits 52–64 µs and 90–10000 µs, stretched "0", 95 µs minimum at the track); [S-9.1 Table 2.1: tr1d] via `docs/protocols.md` 2.1 (6 µs) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-04 | DCC packet framing and checksum | Data bytes `00110111`, `01100111`; (a) 17 sync bits; (b) number of sync bits not given | (a) and (b): bit sequence `11111111111111111 0 00110111 0 01100111 0 01010000 1`; the default number of sync bits is 17. This is also the 7-bit locomotive ignore case | [RCN-211 2, Bild 1] (example for 7-bit address 55, `docs/protocols.md` 2.2); [RCN-211 2, item 1] (≥ 17 sent) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-05 | DCC number of sync bits | Data bytes as TC-GEN-04 with 9, 10, 12 and 17 sync bits | The sequence starts with exactly 9, 10, 12 or 17 `1` bits, followed by the packet start bit `0` | [RCN-211 2, item 1] (≥ 12 accepted, < 10 rejected, ≥ 17 sent) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-06 | DCC wrong checksum on request | Data bytes as TC-GEN-04, checksum given explicitly as (a) `01010001`, (b) `00000000` | The given checksum byte appears verbatim before the end bit: (a) `… 0 01010001 1`, (b) `… 0 00000000 1`; XOR over all three bytes is not 0 | [RCN-211 2] (checksum rule; decoder must ignore on mismatch) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-07 | DCC incomplete or too short packet on request | (a) Data bytes as TC-GEN-04, end bit omitted. (b) One data byte `1000-0001` with an explicit request for a short packet | (a) The sequence of TC-GEN-04 without its last `1` bit. (b) `11111111111111111 0 10000001 0 10000001 1` (one data byte and its checksum, 2 bytes, below the minimum of 3). Without the explicit request, (b) is an error (TC-GEN-12). If the next bit on the track is a `1`, for example the first sync bit of a packet that follows directly, the omitted end bit is not visible: the signal equals a complete packet followed by one sync bit less. A `0` in place of the end bit is built by appending `0` to the sequence without end bit | [RCN-211 2, item 6] (end bit; it may count as the first sync bit of an immediately following packet, `docs/protocols.md` 2.2); [RCN-211 2] (at least 3 bytes, `docs/protocols.md` 2.2); ARCHITECTURE.md 7.2 (incomplete packet) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-08 | DCC basic accessory address encoding | Basic accessory packet for A10…A0 (user address in brackets, linear numbering) = 4 (1), 5 (2), 8 (5), 255 (252), 256 (253), 259 (256), 260 (257), 511 (508), 512 (509), 2047 (2044), 0 (2045), 3 (2048), each with D and R in all four combinations | Bytes as in the RCN-213 2.1 tables: 4 → `1000-0001 1111-D00R`; 5 → `1000-0001 1111-D01R`; 8 → `1000-0010 1111-D00R`; 255 → `1011-1111 1111-D11R`; 256 → `1000-0000 1110-D00R`; 259 → `1000-0000 1110-D11R`; 260 → `1000-0001 1110-D00R`; 511 → `1011-1111 1110-D11R`; 512 → `1000-0000 1101-D00R`; 2047 → `1011-1111 1000-D11R`; 0 → `1000-0000 1111-D00R`; 3 → `1000-0000 1111-D11R`. The bytes depend only on A10…A0; the user address only helps to find the table row | [RCN-213 2.1] (both address tables; A = 0 and 3 are the rows for user addresses 2045 and 2048, `docs/protocols.md` 2.4) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-09 | DCC D and R bits | Basic accessory packet A = 4 with (D, R) = (1, 0) and (0, 1) | Bytes `1000-0001 1111-1000` and `1000-0001 1111-0001`; checksums `0111-1001` and `0111-0000` | [RCN-213 2.1] (D = byte 2 bit 3, R = byte 2 bit 0); [RCN-211 2] (checksum) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-10 | DCC extended accessory packet (ignore case) | (a) A = 4, data `0000-0000`. (b) A = 1365 (A10…A8 = `101`, A7…A2 = `010101`, A1 A0 = `01`), data `1100-1010` | (a) `1000-0001 0111-0001 0000-0000`. (b) `1001-0101 0010-0011 1100-1010` (derived by hand from the bit weights) | [RCN-213 2.2] (first extended address 4 = `1000-0001 0111-0001`; bit weights, `docs/protocols.md` 2.5) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-11 | DCC idle and reset packets (ignore and reset cases) | Idle packet and reset packet with computed checksum | Idle: `0 11111111 0 00000000 0 11111111 1` after the sync bits; reset: `0 00000000 0 00000000 0 00000000 1` after the sync bits | [RCN-211 4.1, 4.2] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-12 | DCC invalid generator input | Basic accessory A = −1, 2048 or 4.0; D = 2 or 1.0; R = 2; extended accessory A = 2048 or data 256; data byte 256 or −1; no data byte (empty list or empty iterator); one data byte without request for a short packet; −1 sync bits or `True` as number of sync bits; end bit or short-packet request given as `0`, `1` or another value that is not `True` or `False`; checksum 256; start level 2; bit value 2 or 1.0; half-bit override for a bit index beyond the sequence | The generator raises an error instead of producing a signal | [RCN-213 2.1, 2.2] (11-bit address, one-bit D and R, 8-bit data); [RCN-211 2] (at least 3 bytes); issue #19 (integer values); conventions above (switches) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-13 | Glitch insertion | Waveform of TC-GEN-01, glitch at 20000 ns with width 2000 ns; second glitch across the edge at 58000 ns (start 57000 ns, width 2000 ns) | Level inverted exactly in [20000, 22000) and [57000, 59000); unchanged elsewhere; total duration unchanged; merged segments (1, 20000), (0, 2000), (1, 35000), (0, 1000), (1, 1000), (0, 57000), (1, 100000), (0, 100000). A glitch that starts or ends exactly on an edge is rejected (TC-GEN-18), because it would move the edge instead of adding a pulse. Only edges inside the waveform are checked: the level before and after it is unknown, so a glitch at its start or end is accepted. Glitches belong on the joined signal, after all packets have been put together | ARCHITECTURE.md 7.2 (interference pulses); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-14 | Truncation | Waveform of TC-GEN-01 truncated at 150000 ns | Segments (1, 58000), (0, 58000), (1, 34000); total duration 150000 ns | ARCHITECTURE.md 7.2 (aborted packet); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-15 | Edge list | Waveform (1, 58000), (0, 58000), (0, 100000), (1, 100000) with start time (a) 0, (b) 1000 | (a) Edge list (0, 1), (58000, 0), (216000, 1); end time 316000. (b) (1000, 1), (59000, 0), (217000, 1); end time 317000. Integer nanoseconds; adjacent segments with the same level merged; the first entry is the level at the start time, not necessarily an edge; the last level holds until the end time, there is no entry at the end time | Issue #19 (output format) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-16 | Mapping to the input pin | Waveform of TC-GEN-01 mapped with "active low" | Every level inverted, all times unchanged; mapping with "active high" leaves it unchanged | ARCHITECTURE.md 5.3 (`ui_in[0]` active low; to be confirmed by capture M11); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-17 | DCC complete packet as waveform | (a) Basic accessory packet A = 4, D = 1, R = 0 (bytes of TC-GEN-09), 17 sync bits, start level 1, default timing. (b) The same data bytes with start level 0, 12 sync bits, checksum given as `0000-0000`, no end bit, override of bit 13 (first bit of byte 1) with (52000, 64000) | Reference vectors V1 and V2 below: bit sequence, number of segments, total duration and the listed entries of the edge list | [RCN-210 2, 2.1, 2.2]; [RCN-211 2]; [RCN-213 2.1]; values derived by hand from TC-GEN-01, -03, -06, -07 and -09 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-18 | Invalid waveform input | Level 2, `True` or 1.0; duration 0, −5, 1.5 or `True`; truncation at 0 or after the end; glitch starting before 0, ending after the end or with width 0; glitch starting at 58000 or ending at 58000 (an edge) in the waveform of TC-GEN-01; permission to touch an edge given as `1` or `"no"` instead of `True` or `False`; edge list with start time −1 or 0.5; unknown pin mapping; joining a waveform with something that is not a waveform, with "+" or in one step | The generator raises an error. With an explicit permission to touch an edge, the glitch at 58000 with width 2000 gives (1, 60000), (0, 56000), (1, 100000), (0, 100000), i.e. the edge moves by 2 µs | Issue #19 (integer nanoseconds); ARCHITECTURE.md 7.2 (interference pulses must be pulses); conventions above (switches) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-19 | DCC packet with three data bytes (14-bit locomotive address range, ignore case) | Data bytes `1100-0011`, `1110-1000`, `0110-0111` | `11111111111111111 0 11000011 0 11101000 0 01100111 0 01001100 1` (checksum derived by hand). First byte 195 lies in the 14-bit locomotive range 192–231. Locomotive packets are built from raw bytes; the generator has no function that encodes locomotive commands | [RCN-211 2] (framing, checksum over any length); [RCN-211 3] (address ranges, `docs/protocols.md` 2.3); instruction byte taken from [RCN-211 2, Bild 1] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-20 | MM pulse shapes (secondary) | One long and one short pulse at solenoid rate and at locomotive rate | Solenoid: long = (1, 91000), (0, 13000); short = (1, 13000), (0, 91000). Locomotive: long = (1, 182000), (0, 26000); short = (1, 26000), (0, 182000) | [Scorzoni Definitions] (pulse 8 clocks of 13 µs / 26 µs; long high for 7, short for 1 clock, high part first; `docs/protocols.md` 3.1) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-21 | MM polarity at rest (secondary) | (a) Solenoid double packet of TC-GEN-26. (b) Rest of 500000 ns followed by the solenoid packet of TC-GEN-24 | (a) Every pulse starts with level 1 (shown in full by TC-GEN-28); both pauses have level 0; the waveform ends with level 0. (b) Edge list starts with (0, 0), then (500000, 1). A packet waveform starts with the high part of its first pulse: the level before it is not part of the packet, and the test or caller puts rest level in front (needed after DCC, see note) | [Meyer digit_1] (terminal B at about −15 V at rest, +15 V during a pulse; `docs/protocols.md` 3.1). Note: the transition from DCC to MM without pause (ARCHITECTURE.md 7.2) gets its own test case once measurement M10 shows it | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-22 | MM trits (secondary) | Trits `0`, `1`, open | `0` → S S; `1` → L L; open → L S | [Meyer digit_1]; [Scorzoni Definitions] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-23 | MM address trits (secondary) | Address values 34, 0 and 80 | 34 → trits 1, open, 0, 1 (pulses L L, L S, S S, L L); 0 → 0, 0, 0, 0; 80 → open, open, open, open | [Scorzoni "Address part"] (example 34 = 1·27 + 0·9 + 2·3 + 1·1, sent with the lowest digit first, open = 2) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-24 | MM solenoid packet layout (secondary) | Solenoid packet address 34, coil index 1, enable 1; coil index 6, enable 0 | Positions 1–9: 1, open, 0, 1, 0, 1, 0, 0, 1 → pulses `LL LS SS LL SS LL SS SS LL`; coil index 6 sets positions 6, 7, 8 to 0, 1, 1 and position 9 to 0 | [Meyer digit_2, digit_5 table "Weichenspulenauswahl"]; [Scorzoni "About the trits"] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-25 | MM packet duration (secondary) | One solenoid packet at solenoid rate and at locomotive rate | 18 pulses; durations 1872000 ns and 3744000 ns. The data rate has no default and must always be given, because it is what separates solenoid from locomotive packets | [Scorzoni Definitions] (104 µs / 208 µs per pulse, 18 pulses per packet); `docs/protocols.md` 3.1 (data rate) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-26 | MM double packet (secondary) | (a) Solenoid packet of TC-GEN-24 at solenoid rate, pauses t1 = 600000 ns, t2 = 2000000 ns. (b) The same positions at locomotive rate, t1 = 1525000 ns, t2 = 4025000 ns | Packet, level 0 for t1, identical packet, level 0 for t2; each packet equal to reference vector V3 (a) or V4 (b); 74 segments; total duration (a) 2 · 1872000 + 600000 + 2000000 = 6344000 ns, (b) 2 · 3744000 + 1525000 + 4025000 = 13038000 ns. t1 and t2 are counted from the end of the 18th pulse period, so the time at level 0 after the last high part is longer by the low part of the last pulse (13 µs after a long, 91 µs after a short pulse at solenoid rate). The generator has no default for t1, t2 and the data rate | [Scorzoni Definitions] ("double packet"); [Scorzoni "Function of DIP switch No. 3"] (locomotive pauses 1525 µs and 4025 µs, used only as example values); `docs/protocols.md` 3.3 (solenoid pause values not known, capture M8) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-27 | MM invalid generator input | Address −1, 81 or 4.0; coil index −1 or 8; enable 2; trit value 3 or 1.0; 8 or 10 positions; pulse value 2; pulse duration 100001 ns (not divisible into 8 clocks) or 0; data rate or pauses not given | The generator raises an error instead of producing a signal | [Scorzoni "Address part"] (81 addresses); [Meyer digit_5] (8 coils); [Scorzoni Definitions] (8 clocks per pulse, 9 positions); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-28 | MM complete packet as waveform (secondary) | Solenoid packet of TC-GEN-24 at solenoid rate | Reference vector V3 below, all 36 segments | [Scorzoni Definitions]; [Meyer digit_1]; values derived by hand from TC-GEN-20 and TC-GEN-24 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-29 | Joining many waveforms | (a) Join the waveforms of TC-GEN-01, TC-GEN-02 and TC-GEN-14 in one step. (b) Join 2000 copies of reference vector V1 in one step | (a) The segments of the three waveforms in this order, not merged; the same result as joining them one after the other with "+". (b) 180000 segments, total duration 2000 · 6480000 = 12960000000 ns | Issue #19 (long sequences for the safety tests, ARCHITECTURE.md 7.1) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-30 | Independence from the HDL sources | Import the generator in a fresh Python interpreter | No module of `amaranth` or of `hdl/weichendekoder` is loaded | ARCHITECTURE.md 7.3 ("unabhängig vom HDL-Code") | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-31 | Level at a given time | Waveform of TC-GEN-01; times 0, 57999, 58000, 115999, 116000 and 315999 ns; times −1, 316000 and 0.5 | Levels 1, 1, 0, 0, 1, 0 (a segment includes its start and excludes its end); the three other times raise an error | Issue #19 (sampling the stimulus in receiver tests); values from TC-GEN-01 | `tests/unit/test_siggen.py` (unit) |

#### GEN reference vectors

Literal expected values for complete packets. Times in ns. A DCC "1" bit is
(L, 58000), (¬L, 58000) and a "0" bit (L, 100000), (¬L, 100000), where L is the
start level (TC-GEN-01, TC-GEN-02).

**V1** (TC-GEN-17 a): basic accessory A = 4, D = 1, R = 0, 17 sync bits, start
level 1.

```
bits:      11111111111111111 0 10000001 0 11111000 0 01111001 1
           45 bits: 30 × "1", 15 × "0"
segments:  90, no two adjacent segments with the same level
duration:  30 · 116000 + 15 · 200000 = 6480000
edges:     (0, 1), (58000, 0), (116000, 1), …
           start bit:          (1972000, 1), (2072000, 0)
           last two bits:      (6248000, 1), (6306000, 0), (6364000, 1), (6422000, 0)
           end time 6480000
```

**V2** (TC-GEN-17 b): same data bytes, start level 0, 12 sync bits, checksum
`0000-0000`, no end bit, bit 13 overridden with (52000, 64000).

```
bits:      111111111111 0 10000001 0 11111000 0 00000000
           39 bits: 19 × "1", 20 × "0"
segments:  78
duration:  19 · 116000 + 20 · 200000 = 6204000
edges:     (0, 0), (58000, 1), …
           bit 13:             (1592000, 0), (1644000, 1), next bit (1708000, 0)
           last bit:           (6004000, 0), (6104000, 1)
           end time 6204000
```

**V3** (TC-GEN-28, TC-GEN-26 a): MM solenoid packet address 34, coil index 1,
enable 1, solenoid rate; pulses `LL LS SS LL SS LL SS SS LL`.

```
(1, 91000), (0, 13000),  (1, 91000), (0, 13000),    position 1: "1"
(1, 91000), (0, 13000),  (1, 13000), (0, 91000),    position 2: open
(1, 13000), (0, 91000),  (1, 13000), (0, 91000),    position 3: "0"
(1, 91000), (0, 13000),  (1, 91000), (0, 13000),    position 4: "1"
(1, 13000), (0, 91000),  (1, 13000), (0, 91000),    position 5: 0
(1, 91000), (0, 13000),  (1, 91000), (0, 13000),    position 6: 1
(1, 13000), (0, 91000),  (1, 13000), (0, 91000),    position 7: 0
(1, 13000), (0, 91000),  (1, 13000), (0, 91000),    position 8: 0
(1, 91000), (0, 13000),  (1, 91000), (0, 13000),    position 9: 1
```

**V4** (TC-GEN-26 b): the positions of V3 at locomotive rate: every 91000 of V3
becomes 182000 and every 13000 becomes 26000.
