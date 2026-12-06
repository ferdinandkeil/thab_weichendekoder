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
| PH | Placeholder top module (issue #1); retired, superseded by area TOP (issue #54) |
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

These cases applied only while the placeholder top module from issue #1 was in
place. They are retired with the real `Top` (issue #54) and superseded by area
TOP: TC-TOP-01 (pin directions, fixed outputs), TC-TOP-02 (reset) and
TC-TOP-16 (cocotb at RTL and gate level). Their tests are removed.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-PH-01 | S3 (all coils off); placeholder definition | Any value on `ui_in` and `uio_in`, `ena` 0 or 1, `rst_n` 0 or 1, clock running | Coil and shift register outputs `uo_out[2:0]` and `uo_out[7:4]` = 0 and `uio_out` = 0 at all times | Issue #1 (placeholder drives all outputs to 0 except the status LED, D-007); ARCHITECTURE.md 6.1 S3 | Retired (issue #54): superseded by TC-TOP-01, TC-TOP-02 and TC-TOP-16 |
| TC-PH-02 | Pinout 5.3 (`uio` default direction); placeholder definition | Same as TC-PH-01 | `uio_oe` = 0 at all times, i.e. all `uio` pins are inputs | Issue #1 (all `uio` configured as inputs) | Retired (issue #54): superseded by TC-TOP-01, TC-TOP-02 and TC-TOP-16 |
| TC-PH-03 | Placeholder definition (D-007); status LED as sign of life (ARCHITECTURE.md 6.2) | (a) `rst_n` = 0 with `ui_in[0]` = 1; (b) `rst_n` = 1, `ui_in[0]` changed shortly after a rising clock edge | (a) `uo_out[3]` = 0 from the first rising clock edge with `rst_n` = 0 until reset is released (synchronous reset, D-008); (b) `uo_out[3]` keeps its old value after the first rising edge and takes the new value of `ui_in[0]` after the second rising edge | D-007 (placeholder: `ui_in[0]` to `uo_out[3]` through two flip-flops, reset clears them) | Retired (issue #54): superseded by TC-TOP-01, TC-TOP-02 and TC-TOP-16 |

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

`DccReceiver` is tested as a black box through its signature ports only
(`track`, `tick_1us`, `dcc_offset`, `cmd`, `debug`, `diag`). The following
conventions apply to TC-DCC-06 onwards; TC-DCC-01 to TC-DCC-05 are read with
them where they do not say otherwise.

- **Time.** One clock cycle (c) is 0.5 µs (`F_CLK_HZ` = 2 MHz, D-011). The test
  drives `tick_1us` as `TickGen` does: high for one cycle every
  `TICK_1US_CYCLES` = 2 cycles (D-031). `track` changes only at clock edges, so
  a half bit of n c is the time between two changes of `track`. Limits from
  `timing.py` (TC-TIME-02), derived a second time from µs × 2 c/µs: "1" half
  104–128 c (52–64 µs), any difference between the two halves of a "1"
  (D-039), "0" half at least 180 c (90 µs) and at most 10 000 µs. The "0"
  maximum is measured with `tick_1us` (`timing.DCC_ZERO_HALF_MAX_US`), so its
  resolution is 1 µs: a half up to 1 µs above the limit may be accepted or
  rejected depending on the phase of `tick_1us`. "Just outside" is therefore
  1 c for the limits counted in cycles and 2 µs (4 c) for the "0" maximum.
- **Packets** are written as bytes in hex including the checksum, e.g.
  `81 F8 79`. Unless a case says otherwise a packet has 17 sync bits (the
  generator default, the RCN minimum a command station sends), nominal half bits
  (58 µs and 100 µs, `docs/protocols.md` 2.1), and packets are separated by a
  constant level of 2.5 ms. This separator is a free choice of the catalogue,
  not a measured value: the 2.37–2.49 ms that `docs/protocols.md` 2.6 gives
  between end bit and next start bit contain the next packet's preamble, and
  the MS2 sends the copies of a command back to back. Back-to-back packets are
  covered by TC-DCC-19 and the capture replays of TC-DCC-22. Every packet, gap and
  other piece of signal starts with the level opposite to the last level before
  it, so that its first half bit is closed by an edge; consecutive packets
  therefore alternate their polarity. Every case with a generated signal is
  run with the signal as
  described and with the signal inverted (the decoder does not know the
  polarity, RCN-210 2).
- **Bit numbers** inside a packet: bit 1 is the packet start bit, bits 2–9 are
  the first byte (MSB first), bit 10 the separator before the second byte, and
  so on; the last bit is the end bit. A packet of n bytes including the checksum
  has 9n + 1 bits: 28 for 3 bytes, 37 for 4 bytes [RCN-211 2]. In `81 F8 79`
  bits 2 and 15 are "1", bits 3 and 10 are "0".
- **Attribution.** The outputs follow the edge of `track` that ends a half bit
  (D-035). An output in the clock cycle of an edge therefore belongs to the
  half bit that this edge ends. The outputs belonging to a packet are those from
  its first edge (exclusive) up to and including the first edge of the next
  piece of signal.
- **Expected outputs** unless a case says otherwise (ARCHITECTURE.md 5.1, 5.2;
  `interfaces.ReceiverDebug`, `interfaces.DiagEvent`; D-021, D-033, D-035):
  - *Correct packet of n bytes, any type:* exactly 9n + 1 `debug.bit` strobes,
    one `debug.packet_ok`, no `debug.error`, no `diag` error event.
  - *Basic accessory packet* (first byte `10xx-xxxx`, second byte bit 7 = 1,
    exactly two bytes before the checksum, `docs/protocols.md` 2.5) *and reset
    packet* `00 00 00` (D-012): in addition exactly one `cmd` element and one
    `diag` event `PACKET_OK`, both with `proto` = DCC; `diag.data` = `turnout`
    + 2048 · `position` + 4096 · `activate` + 8192 · `all_off`. Every other
    packet type gives no `cmd` element and no `diag` event.
  - *Started packet with an error* (after at least 10 sync bits and the start
    bit, D-033): exactly one `debug.error` strobe and one `diag` event of the
    named kind with `proto` = DCC and `data` = 0; no `debug.packet_ok`, no `cmd`,
    no `PACKET_OK`. A `debug.bit` strobe for every bit decoded before the fault
    and none for the faulty bit (`ReceiverDebug.bit`: "a bit was decoded";
    D-035, D-037). A wrong checksum is known only at the end bit, because a "0" after
    the checksum byte would start a further byte [RCN-211 2], so all 9n + 1
    bits are decoded.
  - *Anything outside a started packet* (gaps, sync bits, a faulty start bit,
    other formats): no output at all, i.e. no strobe, no `cmd`, no `diag`
    (D-033, D-035).
  - *Recovery:* after every faulty packet a correct packet follows, here the
    *check packet* `81 F9 78` (MS2 turnout 1 green, activate; `turnout` 0,
    `position` 1, `activate` 1), and is received [RCN-211 6; S-9.2].
- **Captures** are replayed with level 1 (B positive) as `track` = 1, level 0
  as `track` = 0, and `Z` (no voltage) as `track` = 0, because without voltage
  the optocoupler does not conduct (`interfaces.INPUT_SYNC`: `track` = 1 while
  the optocoupler conducts). Edge times are rounded to the nearest clock edge.
  Replay of a 5 s capture takes several minutes in the simulator.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DCC-01 | S4: a signal in another format is never taken as DCC | MM solenoid and locomotive packets from the signal generator, alone and between DCC packets ("between": a DCC packet directly followed by MM, MM directly followed by the next DCC packet). Pauses: solenoid commands as measured at the MS2 (4 double packets, `docs/protocols.md` 3.4), locomotive packets with the pauses of TC-GEN-26 (b) | No command and no `packet_ok` from `DccReceiver`; DCC packets before and after are received | `docs/protocols.md` 3.1 (every MM pulse has a 13 µs or 26 µs phase, outside every DCC window, 2.1); D-025 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-02 | Function 3: address conversion with `dcc_offset` = 0 (MS2 numbering) | `dcc_offset` = 0; basic accessory packets as sent by the MS2: `81 F8 79`, `81 F9 78`, `81 F0 71`, `80 E8 68`, `81 E8 69`, `8B EF 64` | Commands (`turnout`, `position`, `activate`): (0, 0, 1), (0, 1, 1), (0, 0, 0), (252, 0, 1), (256, 0, 1), (299, 1, 1), i.e. MS2 turnout n gives `turnout` = n − 1 | `docs/protocols.md` 2.4 (measured: `81 F9 78`, `80 E8 68`, `81 E8 69`, `8B EF 64` in `m1_*`; `81 F8 79` and `81 F0 71` in `m2_dcc_t0001_red_short.csv` and `m3_dcc_t0001_t0002_interleave.csv`); D-033 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-03 | Function 3: wrap-around and `dcc_offset` = 1 | Activate packets with R = 0 for A = 0, 1, 2, 3, 4 and 2047 (A = 0: `80 F8 78`), first with `dcc_offset` = 0, then with `dcc_offset` = 1 | `dcc_offset` = 0: `turnout` 2044, 2045, 2046, 2047, 0, 2043; `dcc_offset` = 1: `turnout` 0, 1, 2, 3, 4, 2047 | RCN-213 2.1 (linear numbering, A = 0…3 = user addresses 2045–2048); D-033 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-04 | Functions 7 (debug signals) and 9 (LED mode 3, D-020): `error` only in a started packet (D-033) | (a) signal without any DCC packet: replay of `m4_dcc_idle.csv`, and MM packets from the signal generator; (b) a DCC packet with a correct preamble and start bit but a wrong checksum; (c) the same with a half bit of 75 µs after the start bit (first half of the first bit after the start bit); (d) replay of `m2_dcc_t0001_red_long.csv` and `m1_dcc_t0300_red_green.csv`, where MM and mfx follow every correct DCC packet | (a) no `error` strobe and no `diag` error event; (b) exactly one `error` strobe and one `CHECKSUM_ERR`, no command; (c) exactly one `error` strobe and one `TIMING_ERR`, no command; in (b) and (c) the next correct packet is received; (d) no `error` strobe and no `diag` error event, one `packet_ok` for every DCC packet (14 and 12) | D-033; `docs/protocols.md` 5 (no DCC idle stream at the MS2); RCN-211 2, 6 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-05 | S4 and function: short pulses of 3.8 µs | At the `track` input of `DccReceiver`, in both polarities: a segment of 100 µs cells with 50 µs halves (any cell pattern), a pulse of 3.8 µs (`track` changes only at clock edges, so the pulse is tested with the whole numbers of cycles just below and above 3.8 µs), a constant level of 6.0 ms of the opposite level, then a correct basic accessory packet; the same with the 3.8 µs pulse between two copies of a command. In addition on integration level (`InputSync` with the default glitch filter + `DccReceiver`): replay of `m4_dcc_idle.csv` from 987.177 ms (edge before a 6 ms level) to 999.984 ms, i.e. mfx-like cells, the 3.83 µs pulse at 993.954 ms and the following 6.0 ms level, then a correct basic accessory packet | The packets are received; the 3.8 µs pulse gives no command, no `error` strobe and no `diag` error event | `docs/protocols.md` 4 (measured: 3.80–3.85 µs pulses before a 6 ms level, e.g. `m13_mfx_loco.csv` 626.707 ms); D-033 | `tests/unit/test_dcc_receiver.py` (unit); `tests/integration/test_dcc_integration.py` (integration) |
| TC-DCC-06 | Functions 1–3: address conversion at block boundaries, both `dcc_offset` settings | Basic accessory packets for the 17 addresses A of table "DCC address cases" below (first, middle and last turnout of blocks 1, 31 and 63 and the turnouts just outside), each with (D, R) = (1, 0), (1, 1), (0, 0), (0, 1); the whole sequence once with `dcc_offset` = 0 and once with `dcc_offset` = 1 | One command per packet, in order: `turnout` as in the table (`dcc_offset` = 0: A − 4; `dcc_offset` = 1: A), `position` = R, `activate` = D, `all_off` = 0; outputs as for every correct basic accessory packet (conventions) | RCN-213 2.1 (address bits, D, R); `docs/protocols.md` 2.4 (measured: MS2 turnout n gives A = n + 3; MS2 turnouts 8, 9, 253, 256, 257 of the table are in `m1_*`); D-033; ARCHITECTURE.md 5.3 (`dcc_offset`), 7.2 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-07 | Function 1, D-021: command fields and diag word | `dcc_offset` = 0; `81 F8 79`, `81 F9 78`, `81 F0 71`, `81 F1 70` (A = 4 with (D, R) = (1, 0), (1, 1), (0, 0), (0, 1)), then `BF 8E 31` (A = 2047, D = 1, R = 0) with `dcc_offset` = 1 | `cmd` (`proto`, `turnout`, `position`, `activate`, `all_off`) = (DCC, 0, 0, 1, 0), (DCC, 0, 1, 1, 0), (DCC, 0, 0, 0, 0), (DCC, 0, 1, 0, 0), (DCC, 2047, 0, 1, 0); `diag` `PACKET_OK` with `data` = 0x1000, 0x1800, 0x0000, 0x0800, 0x17FF; 28 bit strobes and one `packet_ok` each, no `error` | RCN-213 2.1; `docs/protocols.md` 2.4 (`81 F8 79` measured); ARCHITECTURE.md 5.1 (`DiagEvent.data`); D-021; D-035 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-08 | D-012: reset packet gives `all_off` | `00 00 00` alone, and between `81 F8 79` and `81 F0 71`; with `dcc_offset` = 0 and 1 | For the reset packet one command (DCC, `turnout` 0, `position` 0, `activate` 0, `all_off` 1) with either `dcc_offset` (no address conversion: not 2044), `diag` `PACKET_OK` with `data` = 0x2000, 28 bit strobes, one `packet_ok`; the accessory packets around it give their own commands, (0, 0, 1) and (0, 0, 0) with `dcc_offset` = 0 and (4, 0, 1) and (4, 0, 0) with `dcc_offset` = 1 (A = 4) | RCN-211 4.1; RCN-213 1.2; D-012; ARCHITECTURE.md 5.1 (`all_off` = 1: other fields 0) | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-09 | Function 1, S4: packets that must be ignored | Idle `FF 00 FF`; 7-bit locomotive `37 67 50`; 14-bit locomotive `C3 E8 67 4C`; extended accessory `81 71 00 F0` (A = 4) and `95 23 CA 7C` (A = 1365); accessory NOP `81 78 F9` (A = 4, T = 0); basic accessory bytes with one extra data byte `81 F8 00 79` | Each: one `packet_ok`, 28 bit strobes (3 bytes) or 37 (4 bytes), no `error`, no `cmd`, no `diag` event | RCN-211 2 (Bild 1), 3, 4.2; RCN-213 1.2, 2.2, 2.3; S-9.2.1 2.4 footnotes 17–20 (length decides, `docs/protocols.md` 2.5); TC-GEN-10, TC-GEN-19 (bytes); ARCHITECTURE.md 5.1 (`packet_ok` for every correct packet of any type) | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-10 | Preamble length (S4 and function) | `81 F8 79` with 9, 10, 12, 17 and 20 sync bits after a gap | 9: no output at all (fewer than 10 sync bits do not start a packet; no `error`, no bit strobe). 10, 12, 17, 20: command (0, 0, 1) with all outputs of a correct packet | RCN-211 2 item 1; S-9.2 (≥ 12 must be accepted, < 10 must not); `timing.DCC_SYNC_BITS_MIN` = 10, D-022; `docs/protocols.md` 2.2 (measured: MS2 sends 19–21); D-033, D-035 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-11 | "1" half-bit limits | `81 F8 79` with bit 2 (a "1") made of halves (a) 104 + 104 c, (b) 128 + 128 c, (c) 103 + 103 c, (d) 129 + 129 c; (e) the whole packet including the sync bits with every "1" half 104 c and every "0" half 180 c; (f) every "1" half 128 c, "0" halves nominal | (a), (b), (e), (f): command (0, 0, 1), outputs of a correct packet. (c), (d): error `TIMING_ERR` with 1 bit strobe (the start bit), no command | RCN-210 5; S-9.1 Table 2.1 tr1 (52–64 µs); `timing.DCC_ONE_HALF_MIN_CYCLES`, `DCC_ONE_HALF_MAX_CYCLES`; TC-TIME-02; D-033 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-12 | Any difference between the two halves of a "1" (D-039) | `81 F8 79` with bit 2 made of halves (a) 110 + 122 c, (b) 122 + 110 c, (c) 104 + 116 c, (d) 128 + 116 c (each 12 c = 6 µs apart); (e) 110 + 123 c, (f) 123 + 110 c, (g) 104 + 117 c, (h) 128 + 115 c (each 13 c = 6.5 µs apart); (i) 104 + 128 c, (j) 128 + 104 c (12 µs apart, both halves at their limits) | (a)–(j): command (0, 0, 1), outputs of a correct packet; no `error` strobe | RCN-210 2.1 (every half of 52–64 µs is accepted); D-039 (replaces the first point of D-037); TC-GEN-03 (notes on bits 0 and 4) | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-13 | "0" half-bit limits, stretched zeros | `81 F8 79` with (a) bit 3 (a "0") made of 180 + 180 c; (b) 179 + 200 c; (c) 200 + 179 c; (d) separator bit 10 made of 20 000 + 200 c (10 000 µs + 100 µs); (e) 200 + 20 000 c; (f) 20 004 + 200 c (10 002 µs); (g) 200 + 20 004 c. (d)–(g) with both phases of `tick_1us` relative to the edges of `track` (edges on a cycle with and without `tick_1us`) | (a), (d), (e): command (0, 0, 1), outputs of a correct packet. (b), (c): error `TIMING_ERR` with 2 bit strobes (bits 1 and 2). (f), (g): error `TIMING_ERR` with 9 bit strobes (bits 1–9), no command. When the error of (f) and (g) is reported (after 10 000 µs or at the next edge) is not specified | RCN-210 2.2, 5; S-9.1 Table 2.1 tr0 (90–10 000 µs, stretched "0"); `timing.DCC_ZERO_HALF_MIN_CYCLES`, `DCC_ZERO_HALF_MAX_US`; D-022; conventions (1 µs resolution of the maximum) | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-14 | D-033: half bits outside the windows before a packet has started are no error | (a) `81 F8 79` with every sync half 103 c; (b) every sync half 129 c; (c) 17 correct sync bits, start bit made of 179 + 179 c, rest of the packet correct; (d) 17 sync bits in which sync bit 9 is made of 150 + 150 c (75 µs), so that 8 correct sync bits remain before the start bit | No output at all for the faulty packet (no `error`, no bit strobe, no `packet_ok`, no `cmd`, no `diag`); the check packet is received | D-033 (error only after at least 10 sync bits and the start bit); D-035 (no bit strobe for sync bits); RCN-211 2 item 1 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-15 | S4: wrong checksum | (a) `81 F8 78` (last checksum bit wrong); (b) `83 F8 79` (one bit of the first byte wrong, would be A = 12); (c) `81 F9 79` (R wrong); (d) `81 F0 79` (D wrong); (e) `00 00 01` (reset packet with wrong checksum); (f) `81 F8 00 78` (4 bytes) | Each: error `CHECKSUM_ERR` with 28 bit strobes ((f): 37), no `packet_ok`, no command (in (e) no `all_off`); the check packet is received | RCN-211 2 (XOR over all bytes must be 0; on mismatch the decoder must ignore the packet); S-9.2; ARCHITECTURE.md 6.1 S4; D-033 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-16 | S4: aborted packet | `81 F8 79` cut after bit 14 (start bit, first byte, separator and 4 bits of the second byte), then (a) a constant level of 20 ms (beyond 10 000 µs), then the check packet; (b) cut 50 c (25 µs) into the first half of bit 15, directly followed by the check packet (its first half has the opposite level) | (a) and (b): error `TIMING_ERR` with 14 bit strobes, no `packet_ok`, no command; the check packet is received (in (b) its sync bits follow without gap) | ARCHITECTURE.md 6.1 S4, 7.2 (aborted packet); RCN-210 5 (half-bit windows); RCN-211 6; D-033; TC-GEN-14 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-17 | Framing errors (D-035) | (a) `81 F8 79` with bit 2 made of a "1" half and a "0" half, 116 + 200 c; (b) bit 3 made of 200 + 116 c; (c) packet of only two bytes `81 81` (one data byte and its checksum, 19 bits) | (a): error `FRAMING_ERR` with 1 bit strobe; (b): error `FRAMING_ERR` with 2 bit strobes; (c): error `FRAMING_ERR` with 19 bit strobes; no `packet_ok` and no command in all three. The kind in (c) is fixed in D-037 | D-035 (mixed bit); RCN-211 2 (at least 3 bytes), 1.2 (a non-conforming signal must not be interpreted as a packet); TC-GEN-07 (b); `interfaces.DiagKind` | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-18 | S4: interference pulses | A pulse of the opposite level, width 1 c (0.5 µs) and 8 c (4 µs), in `81 F8 79`: (a) in the second half of sync bit 7, 40 c after its start, so that 10 complete sync bits follow; (b) the same in sync bit 8 (9 follow); (c) in the first half of bit 3, 100 c after its start; (d) in the second half of the end bit, 40 c after its start; (e) in the middle of the gap before the packet | (a), (e): command (0, 0, 1), outputs of a correct packet. (b): no output at all for the packet. (c): error `TIMING_ERR` with 2 bit strobes. (d): error `TIMING_ERR` with 27 bit strobes and **no command**, because the packet is incomplete without a correct end bit. The check packet is received in every case | ARCHITECTURE.md 6.1 S4, 7.2 (interference pulses); RCN-210 2 (a bit is two halves); RCN-211 2 items 1 and 6 (end bit); D-037; D-033 ("a glitch inside a preamble resets the preamble without an error"; a wrong end bit is an error); TC-GEN-13 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-19 | Packets at maximum density | (a) 16 basic accessory packets without any gap, each with exactly 10 sync bits, so that every end bit is directly followed by the sync bits of the next packet: A = 4 to 19 with (D, R) = (1, 0), (1, 1), (0, 0), (0, 1), repeating. (b) Without gap, 17 sync bits each: `81 F8 79`, `FF 00 FF`, `00 00 00`, `37 67 50`, `81 F9 78`, `81 71 00 F0`, `C3 E8 67 4C`, `81 F0 71` | (a) 16 commands in order, `turnout` = A − 4 = 0 to 15, `position` = R, `activate` = D; 16 `packet_ok`, 448 bit strobes, no `error`. (b) Commands (0, 0, 1), `all_off`, (0, 1, 1), (0, 0, 0) in this order; 8 `packet_ok`; 242 bit strobes (6 × 28 + 2 × 37); no `error` | RCN-211 2 item 6 (end bit directly followed by the next packet), 6 (packets repeated as often as possible); RCN-211 2 item 1 and D-022 (10 sync bits); RCN-213 2.1 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-20 | Defined safe state after reset | Reset of the `sync` domain as in D-008. (a) Reset held for 10 c, once with `track` = 0, once with `track` = 1 and once while `81 F8 79` is on `track`, where the 10 c of the reset contain an edge of the started packet (e.g. the edge that ends bit 14, and an edge of the end bit). (b) Reset for 1 c in the middle of bit 15 of `81 F8 79`, then the rest of that packet, then the check packet. (c) After the release, `track` = 1 for 1 ms, then `81 F8 79` | (a) No output (`cmd.valid`, `diag.valid`, `debug`) in any cycle while reset is active. (b) Before the reset the bit strobes of bits 1–14 and nothing else; after the release no output for the rest of the interrupted packet (it has no preamble, D-033), so no `error`, no `packet_ok` and no command; the check packet is received. (c) Command (0, 0, 1) | ARCHITECTURE.md 4.1; D-008; CLAUDE.md (defined safe state after reset); S4 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-21 | S4 under random faults | Fixed seed; 60 copies of `81 F8 79`, each with exactly one random fault: an interference pulse (random position in the packet, width 1–30 c), one half bit replaced by a random duration of 1–300 c, or the packet cut at a random point and directly followed by the next copy. Copies separated by the gap; at the end the check packet | Every `cmd` element is (DCC, 0, 0, 1, 0), the command of the undisturbed packet (a fault may leave the packet valid, e.g. a changed half that stays inside its window); at most one command per copy; every `error` strobe comes with exactly one `diag` error event and no `packet_ok` for the same copy; the check packet is received | ARCHITECTURE.md 6.1 S4, 7.1 (random sequences); RCN-211 2 (checksum); D-033 | `tests/unit/test_dcc_receiver.py` (unit) |
| TC-DCC-22 | Function 1 on the real MS2 signal (capture test) | Replay of every DCC capture with accessory commands: `m1_*` (12 files), `m2_dcc_t0001_red_short.csv`, `m2_dcc_t0001_red_long.csv`, `m3_dcc_t0001_green_repeat.csv`, `m3_dcc_t0001_t0002_interleave.csv`, `m10_mm_loco_dcc_acc.csv`, and `m7_dcc_stop_go.csv`; `dcc_offset` = 0 | Commands as in table "DCC capture cases" below, in this order, no other command; one `packet_ok` and 28 bit strobes per DCC packet (194 packets in total); no `error` and no `diag` error event | `tests/captures/README.md` (actions); `docs/protocols.md` 2.1 (194 packets), 2.4 (A = n + 3, R), 2.6 (4 activate and 2 deactivate copies), 5 (irregular sequence of turnout 257; two idle packets after Go); D-033 | `tests/unit/test_dcc_receiver.py` (unit, long: about 7 min per 5 s of capture) |
| TC-DCC-23 | S4, D-033: real signal without DCC packets | Replay of `m10_dcc_loco_mm_acc.csv` (MM accessory commands, MM locomotive packets and mfx, no DCC packet) | No output at all: no bit strobe, `packet_ok`, `error`, `cmd` or `diag` event | `tests/captures/README.md` (`m10_dcc_loco_mm_acc.csv`: "contains no DCC packet"); D-033; D-035 | `tests/unit/test_dcc_receiver.py` (unit, long) |
| TC-DCC-24 | RCN-211 6, D-039 (C3): sync bits after an aborted packet | (a) `81 F8 79` cut after bit 10 (start bit, first byte and the following separator "0"), directly followed by the check packet with 17 sync bits; (b) `81 F8 79` cut after bit 19 (start bit, two bytes and the following separator "0"), directly followed by the check packet with 17 sync bits; (c) the correct packet `8E F1 7F` (its checksum ends in seven "1" bits), followed after its end bit by `81 F8 79` with only 8 sync bits; (d) the same as (c) with 9 sync bits; (e) `81 F8 78` (wrong checksum), directly followed after its end bit by `81 F8 79` with 8 sync bits; (f) the same as (e) with 9 sync bits; (g) TC-DCC-17 (a) (the error is caused by a "0" half), directly followed by `81 F8 79` with 9 sync bits; (h) a packet `81 F8 79` cut after the first half of bit 3 when that half is a "0" half of 200 c, directly followed by exactly 20 "1" halves of 116 c and then the start bit and the rest of `81 F8 79` (the first of the 20 "1" halves causes `FRAMING_ERR` and is a valid "1" half) | (a) The receiver reads 8 sync bits as a second byte and the 9th as end bit: error `FRAMING_ERR` with 19 bit strobes (as TC-DCC-17 (c)); then the check packet is received: command (0, 1, 1). (b) The receiver reads 8 sync bits as a third byte and the 9th as end bit: error `CHECKSUM_ERR` with 28 bit strobes; then the check packet is received. (c) Command (52, 1, 0) for `8E F1 7F`; no output at all for the following packet (end bit + 8 sync bits = 9 < 10; the "1" bits of the checksum do not count). (d) Command (52, 1, 0), then command (0, 0, 1) (end bit + 9 sync bits = 10). (e) Error `CHECKSUM_ERR` with 28 bit strobes, then no output at all (the "0" halves inside the faulty packet set the run to 0; end bit + 8 sync bits = 9 < 10). (f) `CHECKSUM_ERR` with 28 bit strobes, then command (0, 0, 1) (end bit + 9 sync bits = 10). (g) `FRAMING_ERR` with 1 bit strobe, then no output at all (the "0" half that causes the error does not count; 9 sync bits < 10). (h) `FRAMING_ERR`, then command (0, 0, 1) (the "1" half that causes the error counts: 20 "1" halves = 10 sync bits) | RCN-211 6 (after an error the next sync bits are a new packet); RCN-211 2 items 1 and 6 (at least 10 sync bits; the end bit may count); D-033; D-037; D-039; review of PR #43 (M1, m1) | `tests/unit/test_dcc_receiver.py` (unit) |

#### DCC address cases (TC-DCC-06)

Bytes for D = 1, R = 0, derived by hand from RCN-213 2.1 (byte 1 = `10` +
A7…A2; byte 2 = `1` + A10…A8 inverted + D + A1 A0 + R) and checked a second
time by decoding them back to A and by the generator (TC-GEN-08). For other
values of D and R, bit 3 (D) and bit 0 (R) of byte 2 change, and the checksum
with them. MS2 turnout n = A − 3 (`docs/protocols.md` 2.4).

| Block | Place | A | MS2 turnout | Bytes (D = 1, R = 0) | `turnout`, `dcc_offset` = 0 | `turnout`, `dcc_offset` = 1 |
|---|---|---|---|---|---|---|
| 1 | just below | 11 | 8 (measured) | `82 FE 7C` | 7 | 11 |
| 1 | first | 12 | 9 (measured) | `83 F8 7B` | 8 | 12 |
| 1 | middle | 15 | 12 | `83 FE 7D` | 11 | 15 |
| 1 | last | 19 | 16 | `84 FE 7A` | 15 | 19 |
| 1 | just above | 20 | 17 | `85 F8 7D` | 16 | 20 |
| 31 | just below | 251 | 248 | `BE FE 40` | 247 | 251 |
| 31 | first | 252 | 249 | `BF F8 47` | 248 | 252 |
| 31 | middle, last A with A10…A8 = 0 | 255 | 252 | `BF FE 41` | 251 | 255 |
| 31 | middle, first A with A8 = 1 | 256 | 253 (measured) | `80 E8 68` | 252 | 256 |
| 31 | last | 259 | 256 (measured) | `80 EE 6E` | 255 | 259 |
| 31 | just above | 260 | 257 (measured) | `81 E8 69` | 256 | 260 |
| 63 | just below | 507 | 504 | `BE EE 50` | 503 | 507 |
| 63 | first | 508 | 505 | `BF E8 57` | 504 | 508 |
| 63 | middle, last A with A9 = 0 | 511 | 508 | `BF EE 51` | 507 | 511 |
| 63 | middle, first A with A9 = 1 | 512 | 509 | `80 D8 58` | 508 | 512 |
| 63 | last | 515 | 512 | `80 DE 5E` | 511 | 515 |
| 63 | just above | 516 | 513 | `81 D8 59` | 512 | 516 |

"Measured": the activate packet of this MS2 turnout is in `m1_*`; `80 E8 68`
and `81 E8 69` are quoted in `docs/protocols.md` 2.4. With `dcc_offset` = 1
the block boundaries move by 4 turnout numbers; the cases stay the same,
because `DccReceiver` outputs turnout numbers and the block is checked by
`AddressFilter`.

#### DCC capture cases (TC-DCC-22)

Commands as (`turnout`, `position`, `activate`), each repeated as often as
given; `proto` = DCC and `all_off` = 0 throughout. MS2 turnout n gives
`turnout` n − 1, red R = 0, green R = 1; an activate command has 4 copies and
the deactivate command 2 (`docs/protocols.md` 2.4, 2.6).

| Capture | Action (`tests/captures/README.md`) | Commands in order | DCC packets |
|---|---|---|---|
| `m1_dcc_t0001_red_green.csv` | turnout 1, only green contained | (0, 1, 1) × 4, (0, 1, 0) × 2 | 6 |
| `m1_dcc_t0002_red_green.csv` | turnout 2, red then green | (1, 0, 1) × 4, (1, 0, 0) × 2, (1, 1, 1) × 4, (1, 1, 0) × 2 | 12 |
| `m1_dcc_t0004_red_green.csv` | turnout 4 | as above with `turnout` 3 | 12 |
| `m1_dcc_t0005_red_green.csv` | turnout 5 | as above with `turnout` 4 | 12 |
| `m1_dcc_t0008_red_green.csv` | turnout 8 | as above with `turnout` 7 | 12 |
| `m1_dcc_t0009_red_green.csv` | turnout 9 | as above with `turnout` 8 | 12 |
| `m1_dcc_t0253_red_green.csv` | turnout 253 | as above with `turnout` 252 | 12 |
| `m1_dcc_t0254_red_green.csv` | turnout 254 | as above with `turnout` 253 | 12 |
| `m1_dcc_t0255_red_green.csv` | turnout 255 | as above with `turnout` 254 | 12 |
| `m1_dcc_t0256_red_green.csv` | turnout 256 | as above with `turnout` 255 | 12 |
| `m1_dcc_t0257_red_green.csv` | turnout 257, irregular green sequence | (256, 0, 1) × 4, (256, 0, 0) × 2, (256, 1, 1) × 4, (256, 1, 0) × 6 | 16 |
| `m1_dcc_t0300_red_green.csv` | turnout 300 | as `m1_dcc_t0002` with `turnout` 299 | 12 |
| `m2_dcc_t0001_red_short.csv` | turnout 1 red, short press | (0, 0, 1) × 4, (0, 0, 0) × 2 | 6 |
| `m2_dcc_t0001_red_long.csv` | turnout 1 red, held about 2 s | (0, 0, 1) × 12, (0, 0, 0) × 2 | 14 |
| `m3_dcc_t0001_green_repeat.csv` | turnout 1 green, one short press | (0, 1, 1) × 4, (0, 1, 0) × 2 | 6 |
| `m3_dcc_t0001_t0002_interleave.csv` | turnout 1 red, then turnout 2 red | (0, 0, 1) × 4, (0, 0, 0) × 2, (1, 0, 1) × 4, (1, 0, 0) × 2 | 12 |
| `m10_mm_loco_dcc_acc.csv` | turnout 1 red, then green | (0, 0, 1) × 4, (0, 0, 0) × 2, (0, 1, 1) × 4, (0, 1, 0) × 2 | 12 |
| `m7_dcc_stop_go.csv` | Stop, Go; two idle packets after Go | none | 2 |

The packet counts add up to 194, the number of DCC packets measured in these
files (`docs/protocols.md` 2.1). The table was checked a second time by
decoding the packets of every capture with a short script independent of the
HDL sources (half bits 52–64 µs and ≥ 90 µs, at least 10 sync bits, XOR
checksum); it found exactly these 194 packets and sequences.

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
| TC-MM-05 | Different copies | (a) Packet A then packet B ≠ A within the copy gap, then B again; (b) A, B, A, B, … for 8 packets, A and B differing in one position each time (every position 1–9 once over the runs); (c) A, then B differing from A in exactly one pulse, then B again, with A and B both giving a command: (i) pulse 1 differs (position 1: short-short ↔ long-short, trit 0 ↔ open), (ii) pulse 2 differs (position 1: long-long ↔ long-short, trit 1 ↔ open), (iii) the same at position 4 (pulses 7 and 8) | (a) `CHECKSUM_ERR` at the second packet (with its `packet_ok`), then one command B; (b) no command; a `CHECKSUM_ERR` for each packet from the second on; (c) as (a) in each case: `CHECKSUM_ERR` at the second packet, then one command B, never a command A | D-045 items 4, 5; [Meyer digit_1]; review of PR #67 (m3) | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-06 | Valid packets without effect | Commands with (a) position 5 = 1, (b) *v* = 80 (`open open open open`) | 8 `packet_ok`, 72 `bit`, no command, no error | D-045 item 3; D-038 (analogy) | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-07 | Polarity and rest level | (a) Every command of TC-MM-02 (b) inverted; (b) a command whose first packet follows a rest period of only `MM_PAUSE_MIN_CYCLES` − 1 cycles after reset or after other signal; (c) the same with exactly `MM_PAUSE_MIN_CYCLES`; (d) a command, then 10 ms of the opposite level, then a command in the opposite polarity | (a) as not inverted; (b) no output for the first packet; packets 2–8 give 3 commands; (c) all 4 commands; (d) both commands received | D-045 item 2 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-08 | Window limits | In packet 1 of a command, at pulse *k* = 5 (and separately *k* = 1 and *k* = 17): (a) period 188 c and 228 c; (b) 187 c and 229 c; (c) short away part 16 c and 78 c, long back part 16 c and 78 c; (d) 15 c and 79 c; pulse 18: (e) long away part 110 c and 212 c, short away part 16 c and 78 c; (f) 109 c and 213 c, 15 c and 79 c; (g) at *k* = 5, 1 and 17: the away part of pulse *k* ends exactly 229 c after *s*ₖ (= `MM_PERIOD_MAX_CYCLES` + 1) and no further pulse starts before the rest | (a), (c), (e): all 4 commands. (b), (d), (f), (g): for *k* ≥ 2 and pulse 18 a `TIMING_ERR` in packet 1 with the `bit` strobes of the positions complete before the fault; for *k* = 1 no output for packet 1. In (g) the `TIMING_ERR` comes at most 4 cycles after *s*ₖ + 229 (the pulse is judged at its timeout). In both cases packets 2–8 give 3 commands (pairs 2–3, 4–5, 6–7), no further error | D-045 items 1, 5; review of PR #67 (m1) | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-09 | Faulty packets | In packet 1 of a command: (a) position 2 short-long; (b) position 6 long-short; (c) packet cut after 10 pulses (rest follows); (d) a 19th pulse 300 c after *s*₁₈; (e) the same 600 c after *s*₁₈; (f) the same 599 c after *s*₁₈; (g) position 5 long-short | (a) `FRAMING_ERR`, 1 `bit`; (b) `FRAMING_ERR`, 5 `bit`; (c) `TIMING_ERR`, 4 `bit` (pulse 10 is never complete); (d) `FRAMING_ERR`, 9 `bit`, no `packet_ok`; (e) packet 1 valid (the extra pulse does not start a packet, no output for it); (f) as (d); (g) `FRAMING_ERR`, 4 `bit` (a mixed binary position, D-045 item 3). Outputs of the following packets per the pair rule | D-045 items 3, 5; D-033; review of PR #67 (m4) | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-10 | Other signals are ignored (S4) | (a) An MM locomotive command (period 416 c, same coding, 4 double packets); (b) 100 ms of mfx-like biphase cells (100 µs cells, 50 µs halves, random bits, sync pattern) ; (c) DCC basic accessory packets (generator, 17 sync bits); (d) `m4_mm_idle.csv` and `m13_mfx_loco.csv` replayed through `InputSync` with the default filter (slow) | No output at all (no strobe, no `cmd`, no `diag`) | D-045 items 1, 5; `docs/protocols.md` 3.4, 4 | `tests/unit/test_mm_receiver.py` (unit; (d) integration with `InputSync`, slow) |
| TC-MM-11 | `mm_enable` | (a) `mm_enable` = 0 during a whole command; (b) `mm_enable` set to 0 during packet 3 for 100 c, then 1 again; (c) `mm_enable` set to 0 for 100 c after packet 1 is complete and stored (between *s*₁₈ + 700 of packet 1 and *s*₁ of packet 2), then 1 again; (d) for each cycle *c* from *s*₁₈ + 599 to *s*₁₈ + 605 of packet 2: `mm_enable` set to 0 from *c* on until after the command (the cycles in which the command of packets 1–2 may appear) | (a) no output at all; (b) one command from packets 1–2; for packet 3 only the `debug.bit` strobes of the positions judged before `mm_enable` goes to 0, and no output from then on while 0 and for the rest of packet 3; packets 4–8 give 2 commands (pairs 4–5, 6–7); (c) packet 1 is discarded: packets 2–8 give 3 commands (pairs 2–3, 4–5, 6–7), no error; (d) no output at all in any cycle in which `mm_enable` = 0, in particular no `cmd`, `packet_ok` or `diag` in cycle *c* | D-045 item 6; ARCHITECTURE.md 5.2; review of PR #67 (m2, m4) | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-12 | Safe state after reset | (a) Reset for 5 cycles in the middle of packet 2 of a command, then the rest of the command; (b) `track` toggling during reset | (a) for packet 2 only the `debug.bit` strobes of the positions judged before the reset, no output during reset and none for the rest of packet 2 (packet 1 is forgotten); packets 3–8 give 3 commands; (b) no output during reset | ARCHITECTURE.md 4.1; D-045 | `tests/unit/test_mm_receiver.py` (unit) |
| TC-MM-13 | MS2 captures | `m8_*`, `m9_*`, `m10_dcc_loco_mm_acc.csv` replayed through `InputSync` (default filter) and `MmReceiver`, both polarities of the optocoupler (slow) | The commands of `docs/protocols.md` 3.4: 4 `cmd` elements for each command whose 8 packets lie inside the record, at least 1 for one cut by the record start or end, with turnout *n* − 1, `position` 0 for red and 1 for green, `activate` 1 for on and 0 (first turnout of the address) for off; no `error` | `tests/captures/README.md`; `docs/protocols.md` 3.4 | `tests/unit/test_mm_receiver.py` (integration with `InputSync`, slow) |
| TC-MM-14 | Long random run (S4) | 2 s of random pulse trains with periods and parts drawn inside and just outside the windows, random packet lengths 1–20 pulses and random pauses, several seeds | Every `cmd` element corresponds to two equal valid packets per the pair rule, checked with a reference model written from the conventions of this area; never a `cmd` element otherwise | S4; D-045 | `tests/unit/test_mm_receiver.py` (unit, slow) |

### MUX – `ProtocolMux`

`ProtocolMux` merges the command streams of `DccReceiver` and `MmReceiver` and
discards repetitions. ARCHITECTURE.md 5.2, `interfaces.PROTOCOL_MUX`, D-018 and
D-025 define its behaviour: if both inputs carry an element in the same cycle,
the DCC element is taken and the MM element is discarded; a command is
discarded if it equals the last command received in `turnout`, `position`,
`activate` and `all_off` and that command is at most `REPEAT_WINDOW_MS` ago;
every received copy restarts the window, and only the last command is
remembered; a `repeat_window` of 0 acts like the default 10 (100 ms). The
window is measured with the strobes of `tick_1ms` (ARCHITECTURE.md 4.2).
`ProtocolMux` is in the command path to the coils and is safety-relevant
(D-027).

ARCHITECTURE.md does not fix this behaviour to the clock cycle. It is fixed in
D-034, which confirms the assumptions A1–A3 below (proposed on 2026-12-03 in
issue #35) and replaces the proposed A4 by a system rule on reset;
the Source column names the part of D-034 a test case rests on. If a test case
and D-034 disagree, D-034 applies and the test case and its test are changed;
the implementation is never the reference.

- **A1 Output.** A received element that is not a repetition appears on `cmd`
  in the cycle in which it arrives, with its payload unchanged, `proto`
  included. A repetition gives `cmd.valid` = 0.
- **A2 Window.** A received element is a repetition if its `turnout`,
  `position`, `activate` and `all_off` equal those of the last received element
  and n ≤ W_ms, where n is the number of cycles strictly between the cycle of
  the last received element and the cycle of the new one in which `tick_1ms` =
  1.
- **A3 Window value.** W is the value of `repeat_window` in the cycle of the
  new element; W_ms = 10 × W, and 100 for W = 0 (D-025).
- **Reset (D-034, system rule; replaces A4).** Senders emit no element on a
  stream while reset is active, so `ProtocolMux` has no reset gating of its
  own. Its registers are held at their reset values during reset, so nothing
  is remembered from that time. The test cases therefore check `cmd` during a
  reset only in cycles in which no input carries an element; there
  `cmd.valid` = 0, as in every cycle in which no element is passed on.

With `TickGen` (one strobe every 2000 cycles, D-031), A2 means: an identical
command at most W_ms × 2000 + 1 cycles after the last one (W_ms plus 0.5 µs)
is always discarded, one at least (W_ms + 1) × 2000 + 1 cycles after it is
always passed on, and in between the phase of the strobe decides (TC-MUX-06).

Conventions used in this section:

- **Cycles.** One clock cycle is 0.5 µs (TC-TIME-01). Cycle c ends with rising
  edge c. The tests set the inputs (`dcc_cmd`, `mm_cmd`, `tick_1ms`,
  `repeat_window`) for cycle c after edge c − 1 and read `cmd` just before
  edge c, after the inputs are set. This is the value that `StatusLed` takes
  at edge c.
- **Elements.** An element is one cycle with `valid` = 1 (ARCHITECTURE.md
  4.3). It is written (`proto`, `turnout`, `position`, `activate`, `all_off`),
  or without `proto`; then `proto` is DCC on `dcc_cmd` and MM on `mm_cmd`.
  X = (0, 0, 1, 0) is MS2 turnout 1, red, activate; Z = (1, 1, 1, 0) is MS2
  turnout 2, green, activate; Y = (0, 0, 0, 0) is MS2 turnout 1, red, off,
  with all fields 0. **Identical** means equal in `turnout`, `position`,
  `activate` and `all_off` (D-018).
- **Received, passed on, discarded.** An element is received in its cycle if
  it is on `dcc_cmd`, or on `mm_cmd` while `dcc_cmd.valid` = 0. Passed on means
  `cmd.valid` = 1 in that cycle with the payload of the received element (A1);
  discarded means `cmd.valid` = 0 in that cycle. In every test, `cmd.valid` =
  0 in every cycle in which no element is passed on. The payload of `cmd` is
  checked only while `cmd.valid` = 1.
- **Strobes.** The test sets `tick_1ms`. As from `TickGen`, a strobe lasts one
  cycle, and two strobes are never in consecutive cycles. "B n strobes after
  A" means that n strobes lie strictly between the cycles of A and B and none
  in these two cycles, unless the test case places one there.
- **Milliseconds.** Where a test case gives times in ms (TC-MUX-01,
  TC-MUX-11), one strobe stands for one millisecond: an element at time t lies
  after the strobe of millisecond ⌊t⌋ and before that of millisecond ⌊t⌋ + 1,
  so ⌊t2⌋ − ⌊t1⌋ strobes lie between elements at t1 and t2. `ProtocolMux`
  measures the window in strobes only (ARCHITECTURE.md 4.2), so this gives the
  same result as 2000 cycles per strobe. The copies of one command are about
  7 ms apart: the measured 2.37 or 2.49 ms from the end bit of one copy to the
  start bit of the next (`docs/protocols.md` 2.6; mostly the preamble of the
  next copy, issue #45) plus about 4.5 to 4.8 ms from its start bit to its end
  bit (28 bits of `81 F8 79` or `81 F0 71` with the measured half bits of
  2.1).
- **Setting.** W is the value at `repeat_window`: 10 (the default,
  `interfaces.CONFIG_DEFAULT`) unless a test case gives another.
- **Runs.** A test case starts in the state after a reset (a new simulation),
  its lettered parts follow one after the other in the same run unless it says
  otherwise, and each part starts with an element that differs from the last
  one before it. Reset is
  asserted between two edges and released right after an edge; the tests build
  the `sync` domain with an asynchronous reset (D-008), as in section SYNC.
- **Both inputs.** A test case that does not name the inputs is run twice: with
  every element on `dcc_cmd` and `mm_cmd.valid` = 0, and with every element on
  `mm_cmd` and `dcc_cmd.valid` = 0 (`MmReceiver` alone; without `MmReceiver`
  `mm_cmd` stays 0, ARCHITECTURE.md 4.4).

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-MUX-01 | D-018, D-033: repetitions and long press | Default `REPEAT_WINDOW_MS` (100 ms). Identical activate commands at the `ProtocolMux` input at the times of a long press: three bursts starting at 0, 778 and 1739 ms, each of 4 copies a few milliseconds apart, as a receiver outputs them (measured gaps of 2.37, 2.49 and 2.37 ms between the packets plus the packet duration, well under `REPEAT_WINDOW_MS`); then the deactivate command twice, the same way, at 2236 ms | Exactly four commands passed on: activate at 0, 778 and 1739 ms (each with its first copy) and deactivate at 2236 ms | `docs/protocols.md` 2.6 and 5 (measured, `m2_dcc_t0001_red_long.csv`); D-018; D-033 | `tests/unit/test_protocol_mux.py` (unit; copies 7 ms apart, conventions) |
| TC-MUX-02 | Function 1: commands pass unchanged | (DCC, 0, 0, 1, 0), (MM, 2047, 1, 1, 0), (DCC, 1365, 0, 0, 1), (MM, 682, 1, 0, 0), then 200 random payloads (fixed seed), each different from the one before in at least one of `turnout`, `position`, `activate`, `all_off`; 0 to 3 cycles between two elements, no strobe; in the cycles between, both inputs carry random payloads with `valid` = 0. On `dcc_cmd`, then on `mm_cmd`, with `proto` as given | Every element is passed on in its own cycle with all 15 bits unchanged, `proto` included; `cmd.valid` = 0 in every other cycle. This includes payloads that no receiver sends (`all_off` = 1 with other fields not 0, `proto` = MM on `dcc_cmd`): `ProtocolMux` does not check them | ARCHITECTURE.md 4.3, 5.2 (merges the receivers); `interfaces.PROTOCOL_MUX`; D-034 A1 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-03 | D-018: the four compared fields | Base commands B1 = (1365, 0, 1, 0) and B2 = (682, 1, 0, 1), whose bits are complementary; for each base the 14 variants V1 … V14 that differ from it in exactly one bit (`turnout` bits 0–10, `position`, `activate`, `all_off`). For each base: B, V1, B, V2, B, …, V14, B, then B again, then B with the other `proto`; 5 strobes between consecutive elements | Every element is passed on, except the last two of each base: the copy of B and the copy that differs only in `proto` are discarded | D-018 (identical = `turnout`, `position`, `activate`, `all_off`); ARCHITECTURE.md 5.2; D-034 A1 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-04 | D-018, D-025: window length for every value of `repeat_window` | For W = 0, 1, …, 63 in turn: Z, X, then X W_ms strobes after the X before, then X W_ms + 1 strobes after the X before | Z and the first X are passed on; the X after W_ms strobes is discarded; the X after W_ms + 1 strobes, counted from the discarded copy, which restarted the window, is passed on. W_ms = 10 × W, and 100 for W = 0 | D-018; D-025 (0 acts like the default); `timing.REPEAT_WINDOW_MS_DEFAULT`, `CONFIG_TIME_STEP_MS`; D-034 A2, A3 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-05 | A2: a strobe in the cycle of an element does not count | W = 1 (W_ms = 10). Each part: Z, X, X with 10 strobes between the two copies of X, and (a) a strobe also in the cycle of the first X, (b) one in the cycle of the second X, (c) one in both cycles; (d)–(f) as (a)–(c) with 11 strobes between | Z and the first X are passed on in every part. (a)–(c): the second X is discarded; (d)–(f): it is passed on | D-034 A2 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-06 | A2 with a periodic strobe | W = 1 (W_ms = 10). (a) A strobe every 3 cycles; for d = 1 … 40 and each of the 3 phases of the strobe relative to the first X: Z, X, X with d cycles from the first X to the second. (b) On `dcc_cmd` only: a strobe every 2000 cycles as from `TickGen` (D-031), one of them in the cycle after the first X; Z, X, X with d = 20 001 and, as a second part, d = 22 001 | (a) The second X is discarded if at most 10 strobes lie strictly between the two copies, otherwise passed on. This gives "discarded" for every d ≤ 31 and "passed on" for every d ≥ 34 at every phase; for d = 32 and 33 the phase decides. (b) Discarded at d = 20 001 (10 ms plus one cycle) and passed on at d = 22 001 (11 ms plus one cycle); at this period these two gaps hold exactly 10 and 11 strobes at every phase | D-034 A2; D-031; ARCHITECTURE.md 4.2 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-07 | D-018: every copy restarts the window; only the last command counts | W = 1 (W_ms = 10). (a) Z, X, then 50 copies of X, each 9 strobes after the one before, then X 11 strobes after the last copy; (b) as (a) with 10 strobes between the copies; (c) Z, X, Z, X, Z, each 5 strobes after the one before; (d) X, Z, Z, X, each 5 strobes after the one before | (a), (b): Z, the first X and the last X are passed on; the 50 copies are discarded, although the last of them is 450 (500) strobes after the first X. (c): all five are passed on. (d): X, Z and the last X are passed on, the second Z is discarded | D-018 (every received copy restarts the window; only the last command is remembered); D-034 A2 for (b) | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-08 | ARCHITECTURE.md 5.2: simultaneous elements, DCC before MM | A = X on `dcc_cmd`, B = Z on `mm_cmd`, W = 1 (W_ms = 10). Each part starts with Y on `dcc_cmd`, then 5 strobes later: (a) A and B in the same cycle, B 5 strobes later, A 5 strobes later; (b) A and B in the same cycle, A 5 strobes later, X on `mm_cmd` 5 strobes later; (c) A and (MM, 0, 0, 1, 0) on `mm_cmd` in the same cycle; (d) A, 8 strobes later A and B in the same cycle, 8 strobes later X on `mm_cmd`, 5 strobes later B; (e) A, 11 strobes later A and B in the same cycle | Y is passed on in every part. (a) A, B and A are passed on: B was not received in the first cycle, so it was not the last command. (b) A is passed on, both later copies are discarded. (c) One element is passed on, (DCC, 0, 0, 1, 0). (d) A is passed on; in the cycle with both inputs nothing is passed on (A is a repetition and B is not received); the copy on `mm_cmd`, 16 strobes after the first A but 8 after the received copy, is discarded; B is passed on. (e) A is passed on in both cycles, B never | ARCHITECTURE.md 5.2 ("gleichzeitig: DCC vor MM"); `interfaces.PROTOCOL_MUX` ("`dcc_cmd` is taken and `mm_cmd` discarded"); D-018; D-034 A1 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-09 | A3: a change of `repeat_window` | Each part: Z, X, and X again n strobes after the first X, with W: (a) 10, and 4 from the 50th strobe on, n = 50; (b) 1, and 10 from the 20th strobe on, n = 20; (c) 1, and 63 from the 630th strobe on, n = 630; (d) as (c) with n = 631; (e) 1, but 10 in the cycle of the second X only, n = 50; (f) 10, but 1 in the cycle of the second X only, n = 50; (g) 1, but 10 in the cycle of the first X only, n = 50 | The value of W in the cycle of the second X decides. The second X is (a) passed on (50 > 40), (b) discarded (20 ≤ 100), (c) discarded (630 ≤ 630), (d) passed on, (e) discarded (50 ≤ 100), (f) passed on (50 > 10), (g) passed on (50 > 10) | D-034 A3, A2; D-018 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-10 | D-018: long gaps, no wrap-around | W = 63 (W_ms = 630). Z, X, then X again n strobes after the X before, for n = 631, 955, 1024, 1339, 2363 and 4411 in turn | Every element is passed on. These gaps are longer than the largest window. A counter that wrapped around after 64 steps of 10 ms, or after 1024, 2048 or 4096 strobes, would see one of them as at most 630 (955 = 640 + 315, 1339 = 1024 + 315, and so on) | D-018 (at most `REPEAT_WINDOW_MS` ago); `timing.REPEAT_WINDOW_MS_MAX`; D-034 A2 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-11 | D-033 item 2: long press at other windows and on MM | Each part in its own run. Activate bursts of 4 copies of X and a deactivate burst of Y: on `dcc_cmd` 2 copies, copies 7 ms apart (conventions); on `mm_cmd` 4 copies, because the 8 packets of an MS2 command give 4 commands for activate and off alike (D-045 item 4), copies 6 ms apart (one per double packet, 2 · 17 pulse periods + t1 + t2 ≈ 5.97 ms, `docs/protocols.md` 3.4). (a), (b): on `dcc_cmd` with the DCC times of TC-MUX-01 (bursts at 0, 778 and 1739 ms, deactivate at 2236 ms), W = 1 and W = 63. (c), (d): on `mm_cmd` with the MM times (bursts at 0, 751 and 1699 ms, off command at 2360 ms), W = 10 and W = 63 | In every part exactly four elements are passed on: the first copy of each burst | D-033 item 2 (the largest window, 630 ms, is below the shortest measured repetition interval, 751 ms); `docs/protocols.md` 5 (measured: DCC `m2_dcc_t0001_red_long.csv`, MM `m9_mm_t0001_red_long.csv`, off 497 and 661 ms after the last activate command); `docs/protocols.md` 3.4 (MM packet times); D-014 (MM off packet gives an off command); D-045 item 4; D-018 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-12 | Safe state after reset (CLAUDE.md, S3) | Each part in its own run, once with the asynchronous reset of D-008 and once with a synchronous reset of `sync` (extra check). (a) Reset asserted while X is on `dcc_cmd`, held for 5 edges; X stays on the input in every cycle of the reset and in the 2 cycles after the release. The same with X on `mm_cmd`, and with X on `dcc_cmd` and Z on `mm_cmd`. (b) X; 3 strobes; reset for 1 edge with no element; X in the first cycle after the release. (c) Reset for 3 edges with no element; Y in the first cycle after the release, Y in the next cycle, Y again 101 strobes later | (a) `cmd` is not checked in the cycles of the reset: the inputs carry an element there, which no sender does (D-034, system rule), and the part only checks that nothing is remembered from that time. After the release X is passed on in the first cycle, because the copies during the reset were not remembered, and discarded in the second. (b) X is passed on both times: the reset clears the last command. (c) Y is passed on, the copy in the next cycle is discarded, the copy after 101 strobes is passed on: after a reset no command is remembered, not even one with all fields 0. In (b) and (c) `cmd.valid` = 0 also in every cycle of the reset | D-034 (system rule; registers held at their reset values during reset); D-008; D-018 (after a reset no command has been received); CLAUDE.md (defined safe state after reset) | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-13 | ARCHITECTURE.md 4.3: elements in consecutive cycles | No strobes. (a) Z, then X in 4 consecutive cycles; (b) Z and X alternating in 20 consecutive cycles; (c) in consecutive cycles Z on `dcc_cmd`, Z on `mm_cmd`, X on `mm_cmd`, X on `dcc_cmd`, Z on `dcc_cmd` | (a) Z and the first X are passed on, the other three copies are discarded; (b) all 20 are passed on; (c) the first, third and fifth element are passed on, the second and fourth are discarded | ARCHITECTURE.md 4.3 (every sink takes every element in its cycle); D-018; D-034 A1, A2 | `tests/unit/test_protocol_mux.py` (unit) |
| TC-MUX-14 | All rules over random sequences | Fixed seed, 60 000 cycles. In every cycle at random: an element on `dcc_cmd` and one on `mm_cmd`, each with a probability of 0.1, 0.03, 0.01 or 0.003, chosen anew for stretches of random length so that windows also run out; the element is X, Z or Y (X in half of the cases) with random `proto`; a strobe (probability 0.3, never in consecutive cycles); now and then a new value of `repeat_window` (mostly 1, also 0, 2, 3, 63 or any value); now and then a reset for 1 to 3 edges | In every cycle, `cmd` is what the rules of this section give: DCC before MM, repetitions after A2 with the window value of A3, every received element becomes the last one, nothing remembered from a reset, every other element passed on unchanged in its own cycle (A1). During a reset `cmd` is checked only in cycles without an element on the inputs, and there `cmd.valid` = 0; the random elements during a reset lie outside the system rule of D-034 and only check that nothing is remembered from that time | All sources of this section; D-034 (A1–A3, system rule) | `tests/unit/test_protocol_mux.py` (unit) |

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

Counting convention as in area TICK: "in cycle *n*" is the value read before
the *n*-th `tick()` of an Amaranth testbench. Let *N* =
`timing.LED_BLINK_MS` + 1. An **event** in cycle *c* depends on `led_mode` in
cycle *c*: in `COMMAND` `cmd_in.valid` = 1, in `PACKET` `debug.packet_ok` = 1,
in `ERROR` `debug.error` = 1; in `COIL` there are no events. For an event in
cycle *c*, *t*ₖ is the cycle of the *k*-th cycle with `tick_1ms` = 1 strictly
after *c* (a tick in cycle *c* itself does not count). **Light rule (D-044):**
after an event in cycle *c*, `led` = 1 in the cycles *c* + 1 … *t*_N; if no
further event happens in *c* + 1 … *t*_N, `led` = 0 from *t*_N + 1 on (in the
modes `COMMAND`, `PACKET`, `ERROR`). Every event restarts the light time
(retriggering). With `tick_1ms` every 2 000 cycles the LED is therefore on for
at least `LED_BLINK_MS` and at most `LED_BLINK_MS` + 1 ms. `led` is a register: its value in cycle *n* + 1 is decided by
`led_mode` in cycle *n*. In mode `COIL`,
`led` in cycle *n* + 1 equals `coil_active` in cycle *n*; the light time of an
earlier event keeps counting ticks in the background. A change of `led_mode`
does not stop a started light time: it ends at its *t*_N, and events are
judged by the mode in their own cycle. `StatusLed` only uses `tick_1ms` as a
strobe, so unit tests may give ticks at any spacing (also in consecutive
cycles) to keep runs short; every case runs at least once with ticks every
2 000 cycles, except TC-LED-04 (e), which would need about 1.2 million cycles
at that spacing and runs with ticks every 5 cycles (retriggering at 2 000
cycles is covered by TC-LED-04 (a)–(d)). After reset `led` = 0 and no light time is running. Tests take
all numbers from `interfaces.py` and `timing.py`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-LED-01 | `StatusLed` is in the command path and must not change commands (S1, S4) | In each of the four LED modes, a sequence of commands on `cmd_in` with all field values, including `all_off`, and gaps of 0 and more cycles | `cmd_out` carries the identical payload with `valid` in the same clock cycle, for every element | ARCHITECTURE.md 5.2; D-025 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-02 | Safe state after reset (S3 does not apply to the LED; defined reset state, CLAUDE.md) | (a) Reset held for 5 cycles in each mode, with `coil_active` = 1, `cmd_in.valid` = 1 and all debug strobes 1 during reset; (b) reset applied while a light time is running (mode `COMMAND`), then released with all inputs 0 | (a) `led` = 0 in every reset cycle and in the first cycle after release; (b) `led` = 0 from the first reset cycle on and stays 0 after release until the next event | D-044; ARCHITECTURE.md 4.1 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-03 | Mode `COMMAND`: every element lights the LED for the light time | Mode `COMMAND`; single elements on `cmd_in` with (i) an accessory command for turnout 0, (ii) turnout 2047, (iii) `all_off` = 1; ticks every 2 000 cycles and, separately, every 1, 2 and 7 cycles; events placed at every phase 0 … 6 relative to the tick pattern | Light rule: `led` = 0 before *c* + 1, = 1 in *c* + 1 … *t*_N, = 0 from *t*_N + 1 on. With ticks every 2 000 cycles: on for at least `LED_BLINK_MS` ms and at most `LED_BLINK_MS` + 1 ms | D-020, D-025 (N5: `all_off` counts), D-044 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-04 | Retriggering | Mode `COMMAND`; a first element in cycle *c*; a second element in cycle *d* with (a) *d* = *c* + 1, (b) *d* in the middle of the light time, (c) *d* = *t*_N of the first event, (d) *d* = *t*_N + 1 of the first event (LED just off); (e) elements every 3 cycles for 3 · N ticks | (a)–(c) `led` stays 1 without a gap from *c* + 1 to the *t*_N counted from *d*, then 0; (d) `led` = 0 in exactly the cycle *t*_N + 1 of the first event, then 1 again from *d* + 1 by the light rule; (e) `led` = 1 without a gap until *t*_N after the last element | D-020 (events less than 200 ms apart merge), D-044 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-05 | Tick in the event cycle is not counted | Mode `COMMAND`; ticks every 4 cycles; an element in a cycle with `tick_1ms` = 1, and one in a cycle without | For both, `led` goes to 0 exactly at *t*_N + 1 as defined (the tick in cycle *c* is not *t*₁) | D-044 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-06 | Mode `PACKET` | Mode `PACKET`; (a) single `debug.packet_ok` strobes; (b) only `cmd_in` elements, `debug.bit` and `debug.error` strobes, each in many cycles, no `packet_ok` | (a) light rule for each `packet_ok`; (b) `led` = 0 throughout | D-020, D-044; `interfaces.LedMode` | `tests/unit/test_status_led.py` (unit) |
| TC-LED-07 | Mode `ERROR` | Mode `ERROR`; (a) single `debug.error` strobes; (b) only `cmd_in` elements, `debug.bit` and `debug.packet_ok` strobes, no `error` | (a) light rule for each `error`; (b) `led` = 0 throughout | D-020, D-033 (meaning of error), D-044 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-08 | Mode `COMMAND` ignores debug strobes; mode `COIL` shows `coil_active` | (a) Mode `COMMAND`, only debug strobes (all three, many cycles); (b) mode `COIL`, random `coil_active` over 2 000 cycles together with random `cmd_in` elements and debug strobes | (a) `led` = 0 throughout; (b) `led` in cycle *n* + 1 = `coil_active` in cycle *n* for every *n* | D-020, D-044 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-09 | Change of mode | (a) Event in mode `COMMAND` at *c*, mode switched to `PACKET` in the middle of the light time, `cmd_in` elements after the switch; (b) as (a) but switched to `COIL` with `coil_active` = 0, then back to `COMMAND` before *t*_N; (c) as (b) but switched back after *t*_N; (d) a `packet_ok` strobe in mode `COMMAND`, then switch to `PACKET` | (a) `led` = 1 until *t*_N of the event at *c*, then 0 (elements after the switch are no events); (b) `led` = 0 while in `COIL` (shows `coil_active`, one cycle later), = 1 again after switching back until *t*_N, then 0; (c) `led` = 0 after switching back; (d) `led` stays 0 (the strobe was no event in its cycle) | D-044 | `tests/unit/test_status_led.py` (unit) |
| TC-LED-10 | Long random run against the light rule | 20 000 cycles with random `led_mode` changes (rare), random `cmd_in` elements, debug strobes, `coil_active` and tick spacing (also every 2 000 cycles in a part); several seeds | `led` in every cycle equals a reference model written from the conventions of this area | D-044 | `tests/unit/test_status_led.py` (unit) |

### CFG – `ConfigSpi`

Counting convention as in area TICK. The test drives the pins `sck`, `mosi`
and `cs_n` cycle by cycle like an SPI master in mode 0 (D-017): SCK idles low;
`mosi` changes only in a cycle in which `sck` falls or while `cs_n` = 1; every
phase of `sck` (high or low) lasts at least 4 cycles (`timing.SPI_SCK_MAX_HZ`,
D-025); between the fall of `cs_n` and the first rise of `sck`, between the
last fall of `sck` and the rise of `cs_n`, and between two words (`cs_n` = 1)
there are at least 4 cycles. A **word** is everything between a fall and the
next rise of `cs_n`; its bits are the `mosi` values at the rising edges of
`sck`, the first one is bit 23 (MSB first). *r* is the first cycle with
`cs_n` = 1 on the pin after the word. A word is **accepted** if it has exactly
`CONFIG_WORD_BITS` bits, `magic` = `CONFIG_MAGIC` and `reserved` = 0; each
field of an accepted word that is outside its valid range (`pulse_len` outside
`PULSE_MS_MIN` … `PULSE_MS_MAX` / `CONFIG_TIME_STEP_MS`, `repeat_window`
outside `REPEAT_WINDOW_MS_MIN` … `REPEAT_WINDOW_MS_MAX` / step) is replaced by
its default from `CONFIG_DEFAULT`; `glitch_cycles` and `led_mode` have no
invalid values. **Update rule (D-044):** `config` changes only for an accepted
word, exactly once, in one cycle within *r* + 1 … *r* + 4, and keeps its value
in all other cycles. Tests take all numbers from `interfaces.py` and
`timing.py`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-CFG-01 | Defaults after reset; release of reset is no CS edge | (a) Reset for 5 cycles, then 50 cycles with `cs_n` = 1, `sck` = 0; (b) a valid non-default word accepted, then reset; (c) `cs_n` = 0 on the pin during reset and after release, then `cs_n` = 1 without any SCK edge; (d) `cs_n` = 1 during reset and release with `sck` toggling | `config` = `CONFIG_DEFAULT` in every reset cycle and afterwards in (a), (c), (d); in (b) from the first reset cycle on | D-017, D-025 (N4), D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-02 | Accepted word with all fields valid | Words with field values at their limits and in between: `pulse_len` 5, 6, 25, 99, 100; `repeat_window` 1, 2, 10, 62, 63; `glitch_cycles` 0, 1, 4, 14, 15; `led_mode` 0–3; combined so that every value occurs at least once and no two fields have the same bit pattern | Update rule: `config` = the fields of the word | D-017, D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-03 | Invalid field replaced by its default, the others taken | Accepted words with (a) `pulse_len` = 0–4 and 101–127, (b) `repeat_window` = 0, (c) both invalid, each with non-default valid values in the other fields | The invalid field(s) = default from `CONFIG_DEFAULT`, the other fields = the word | D-017, D-025 (m4), D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-04 | Word discarded as a whole | After an accepted non-default word: words with (a) 0, 1, 23, 25, 47, 48 bits (valid content in the first 24 bits where there are 24), (b) each of the 15 wrong magic codes, (c) `reserved` = 1, (d) a discarded word whose last bit equals the first bit of a valid non-default word *W*, directly followed (in a new transfer) by a word of 23 bits equal to the last 23 bits of *W*, so that the last 24 bits shifted in would form *W*, (e) a word of 56 bits (24 + 32) whose last 24 bits form a valid non-default word | `config` keeps the value of the earlier accepted word in every cycle | D-017, D-044; review of PR #65 (m1, m2) | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-05 | Timing of the update | Accepted words with SCK phases of 4 cycles; `config` observed in every cycle from the fall of `cs_n` to *r* + 20 | `config` unchanged up to and including *r*, one change in *r* + 1 … *r* + 4, unchanged afterwards | D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-06 | SCK edges while CS is inactive do not count | `sck` toggles with random `mosi` for 30 edges while `cs_n` = 1, then a valid 24-bit word | The word is accepted (the earlier edges are not part of it) | D-017, D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-07 | Phase lengths | Accepted words with (a) every SCK phase exactly 4 cycles, (b) phases of 1 000 cycles, (c) random phases of 4–40 cycles | Update rule in each case | D-025 (m7), D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-08 | Consecutive words | Two accepted words with different values and 4 cycles of `cs_n` = 1 between them; then an accepted word followed by a discarded one | `config` = first word, then second word, each by the update rule; after the discarded word the earlier value stays | D-017, D-044 | `tests/unit/test_config_spi.py` (unit) |
| TC-CFG-09 | Reset during a word | Reset applied after 12 bits of a word with `cs_n` = 0, released, then the remaining 12 bits and the rise of `cs_n` | `config` = `CONFIG_DEFAULT` from the reset on and afterwards (the remaining bits form a word of 12 bits, which is discarded) | D-017, D-044 | `tests/unit/test_config_spi.py` (unit) |

### DBG – `DebugMux`

Counting convention as in area TICK. `DebugMux` has no memory: in every cycle
`debug` = `mm_debug` if `select_mm` = 1, otherwise `dcc_debug`, in the same
cycle (D-019). Tests take all numbers from `interfaces.py`.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-DBG-01 | DCC selected | `select_mm` = 0; all 8 × 8 combinations of `dcc_debug` and `mm_debug` | `debug` = `dcc_debug` in the same cycle | ARCHITECTURE.md 5.2; D-019 | `tests/unit/test_debug_mux.py` (unit) |
| TC-DBG-02 | MM selected | `select_mm` = 1; all 8 × 8 combinations | `debug` = `mm_debug` in the same cycle | ARCHITECTURE.md 5.2; D-019 | `tests/unit/test_debug_mux.py` (unit) |
| TC-DBG-03 | No memory | 2 000 cycles with random `select_mm`, `dcc_debug` and `mm_debug` in every cycle, also during 5 cycles of reset | The rule of this area in every cycle | D-019 | `tests/unit/test_debug_mux.py` (unit) |

### UART – `DiagUart` (only if included)

`DiagUart` is not safety relevant (D-027). Line format, frame and the cycle
in which an event is taken are fixed in D-049; the priority of the inputs in
D-021. Conventions for these cases:

* Cycles are counted as in area TICK. *k* is the cycle in which an event is
  taken (an input has `valid` = 1 and the module is idle). B =
  `UART_BIT_CYCLES` and L = 90 · B (the length of a line in cycles); tests
  take B from `timing.py`.
* **Expected waveform of a line.** The line is the 9 characters of D-049 in
  ASCII: source `C` = 0x43, `D` = 0x44, `M` = 0x4D; hex digits `0`–`9` =
  0x30–0x39, `A`–`F` = 0x41–0x46; space 0x20; CR 0x0D; LF 0x0A. Each
  character gives 10 bits: start bit 0, the 8 bits of its code from the least
  significant bit up, stop bit 1. Bit *j* of the line (*j* = 0 … 89) is on
  `tx` in cycles *k* + 1 + *j* · B to *k* + (*j* + 1) · B. "Exactly one line"
  means: `tx` follows this waveform in every one of these cycles and is 1 in
  every other cycle of the observed time, unless a further line is expected.
* Events are offered for one cycle (`valid` = 1 in that cycle only) unless
  stated otherwise; `proto` is given explicitly because it must not show in
  the line.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-UART-01 | Safe state and idle level | (a) Reset held for 10 cycles, then 3 · L cycles without any `valid`. (b) As (a), but during the 10 reset cycles all three inputs have `valid` = 1 with `kind` = 0, `data` = 0xFFFF; `valid` = 0 from the first cycle after the release | `tx` = 1 in every cycle, during reset and after; no line (an event offered only during reset is not taken) | `interfaces.DIAG_UART` (`tx` init 1); D-022 (idle level 1); D-049 (reset) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-02 | Waveform of one line, bit by bit | In cycle 1 after reset one event on `dcc_diag`: `kind` = `PACKET_OK`, `proto` = DCC, `data` = 0x18A3; observe 2 · L cycles | Exactly one line `D0 18A3` CR LF, taken in cycle *k* = 1: `tx` = 0 (start bit of `D`) in cycles 2 to B + 1, then bit 0 of 0x44 (0) in cycles B + 2 to 2 · B + 1, and so on as in the conventions; the stop bit of LF ends in cycle 1 + L; `tx` = 1 in cycle 1 and from cycle L + 2 on | D-049 (format, frame, cycle *k* + 1); ARCHITECTURE.md 2 item 11; D-022, D-025 (`UART_BAUD`, B = 104) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-03 | Kind as one hex digit, all 16 values | 16 events on `dcc_diag`, one per line, `kind` = 0 … 15 (the reserved values 5–15 included; given as raw 4-bit values), `proto` = DCC, `data` = 0, each offered when the module is idle | 16 lines `D0 0000`, `D1 0000`, …, `D9 0000`, `DA 0000`, …, `DF 0000`, in this order, each with CR LF | D-049 (all 16 values printed); ARCHITECTURE.md 5.1 (`DiagKind` 4 bits) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-04 | Data as four hex digits, most significant first | Events on `mm_diag`, `kind` = 0, `proto` = MM, with `data` = 0x0000, 0xFFFF, 0x0123, 0x4567, 0x89AB, 0xCDEF, 0x8001, 0x2000, each offered when the module is idle | Lines `M0 0000`, `M0 FFFF`, `M0 0123`, `M0 4567`, `M0 89AB`, `M0 CDEF`, `M0 8001`, `M0 2000`, each with CR LF; letters are upper case | D-049 (data order and digits) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-05 | Source letter, independent of `proto` | One event on each input alone, each once with `proto` = DCC and once with `proto` = MM: on `coil_diag` `kind` = `COIL_TIMEOUT`, `data` = 0x000F; on `dcc_diag` `kind` = `CHECKSUM_ERR`, `data` = 0; on `mm_diag` `kind` = `PACKET_OK`, `data` = 0x0004 | Each event gives one line, the same for both values of `proto`: `C4 000F`, `D1 0000`, `M0 0004`, each with CR LF | D-049 (source letter, `proto` not printed); D-036 (`COIL_TIMEOUT` with `proto` = 0) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-06 | Priority in the cycle an event is taken | With the module idle, in one cycle *k*, each of the 7 non-empty combinations of `valid` on the three inputs, with distinct payloads: `coil_diag` `kind` = 4, `data` = 0x0001; `dcc_diag` `kind` = 1, `data` = 0x0002; `mm_diag` `kind` = 2, `data` = 0x0003; observe 3 · L cycles after *k* each time | Exactly one line per combination, taken in *k*: `C4 0001` whenever `coil_diag` is valid; otherwise `D1 0002` whenever `dcc_diag` is valid; otherwise `M2 0003`. The other events of cycle *k* never appear in a later line | D-021; `interfaces.DIAG_UART` (priority); D-049 | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-07 | Events during a line are discarded; the module takes the next event right after the line | First event on `dcc_diag` (`kind` = 0, `data` = 0x0001) taken in cycle *k*. Further events, each a separate run: (a) on all three inputs in cycle *k* + 1; (b) on `coil_diag` in cycle *k* + 45 · B (middle of the line); (c) on all three inputs in cycle *k* + L (last cycle of the stop bit of LF); (d) on `mm_diag` (`kind` = 3, `data` = 0x0002) in cycle *k* + L + 1; (e) as (c), then on `mm_diag` (`kind` = 3, `data` = 0x0002) in cycle *k* + L + 1. Payloads of the further events in (a)–(c) differ from the first one; observe 3 · L cycles after *k* | (a), (b), (c) Exactly one line `D0 0001`; `tx` = 1 from cycle *k* + L + 1 on. (d), (e) Two lines: `D0 0001` taken in *k*, then `M3 0002` taken in *k* + L + 1 (start bit in cycles *k* + L + 2 to *k* + L + 1 + B); `tx` = 1 in cycle *k* + L + 1 | D-021; ARCHITECTURE.md 4.3; D-049 ("while a line is being sent", first cycle in which the module is idle again) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-08 | Continuous stream of events | `mm_diag` has `valid` = 1 in every cycle for 4 · L cycles after reset, with `kind` = 0 and `data` = the number of the cycle modulo 0x10000 (cycle 1 → 0x0001) | Lines back to back, taken in cycles 1, L + 2, 2 · L + 3 and 3 · L + 4; each line shows the `data` of the cycle it was taken in, at B = 104: `M0 0001`, `M0 2492`, `M0 4923`, `M0 6DB4`, each with CR LF. After the stop bit of each LF exactly one more cycle with `tx` = 1 follows before the next start bit | D-049; ARCHITECTURE.md 4.3 (no source waits, discarded events are lost) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-09 | Reset during a line | Event on `dcc_diag` (`kind` = 0, `data` = 0xFFFF) taken in cycle *k*; reset asserted in cycle *k* + 30 · B + 1 (in the start bit of the fourth character, `tx` = 0) and held for 10 cycles; no `valid` afterwards for 2 · L cycles; then one event on `dcc_diag` (`kind` = 1, `data` = 0) | `tx` = 1 at the latest from the cycle after the reset is asserted, during the rest of the reset and up to the new event; the cut line is not resumed. The new event gives exactly one complete line `D1 0000` CR LF | D-008 (asynchronous reset); D-049 (reset); `interfaces.DIAG_UART` (`tx` init 1) | `tests/unit/test_diag_uart.py` (unit) |
| TC-UART-10 | Line can be read by a standard 8N1 receiver | The events of TC-UART-05 (`proto` = DCC); `tx` decoded by a UART receiver model written in the test that knows only `UART_BAUD` and `F_CLK_HZ` (samples every bit at its middle, measured from the falling edge of the start bit, and checks the stop bit) | The decoded text is exactly `C4 000F\r\nD1 0000\r\nM0 0004\r\n`; no framing error | D-049; ARCHITECTURE.md 5.3 (`uio[4]` → RP2350 UART0.rx) | `tests/unit/test_diag_uart.py` (unit) |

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

### SR – `ShiftOut`

Conventions for these cases. Cycles are counted and outputs read as in area
TICK (the value read before the *n*-th `tick()`). M = `SR_TRANSFER_CYCLES_MAX`
and P = `SR_CLK_PHASE_CYCLES` from `timing.py`.

- **Model of the two 74HCT595.** The test evaluates the outputs with a model
  of two chained 74HCT595, as on the board (ARCHITECTURE.md 5.2): in every
  cycle *n* with `sr_clk` = 1 and `sr_clk` = 0 in cycle *n* − 1 (a rising
  edge) the model shifts the value of `sr_data` in cycle *n* − 1 into QA of
  the first 595; every stage moves one place towards QH of the second 595. In
  every cycle with a rising edge of `sr_latch` the model copies its shift
  stages to its 16 outputs. Output *k* (*k* = 0 … 7: QA … QH of the first
  595, *k* = 8 … 15: QA … QH of the second) belongs to coil *k*. The *latched
  word* is the word of these 16 outputs; it is 0 after reset (the board's
  watchdog keeps the 595 off until the first latch pulse, D-023).
- **Cause of a transfer.** A transfer has a cause in cycle *c* if (a) *c* is
  the first cycle in which reset is no longer active, (b) `tick_1ms` = 1 in
  cycle *c*, or (c) `coils` in cycle *c* differs from the latched word.
  Several causes in the same cycle start one transfer together and get one
  latch pulse (D-041 item 1 concerns a tick during a running transfer).
- **Reset.** From the first cycle with reset active until the first latch
  pulse after its release, the latched word counts as 0 for the `direct`
  rule (D-041 item 3); during reset `sr_clk` = 0 and `sr_latch` = 0. The
  release of reset counts like a latch pulse for the 16-edge rule.
- **Waveform rules** (checked in every case): outside a transfer `sr_clk` = 0
  and `sr_latch` = 0; every phase of `sr_clk` lasts at least P cycles;
  `sr_data` in a cycle with a rising edge of `sr_clk` equals `sr_data` of the
  cycle before, and `sr_data` does not change while `sr_clk` = 1; `sr_latch`
  is 1 for exactly one cycle, with `sr_clk` = 0 in that cycle; between two
  latch pulses, and between the release of reset and the first latch pulse,
  there are exactly 16 rising edges of `sr_clk`.
- **Observation** (agreed with Prof. Keil on 2026-12-04, issue #52):
  "outside a transfer `sr_clk` = 0 and `sr_latch` = 0" is checked as: no
  rising edge of `sr_clk` after the last latch pulse, and both 0 in the last
  cycle; every trace ends with a quiet tail of at least 2 · M cycles without
  a cause. A cause "with no transfer running" is placed only after at least
  2 · M cycles without any cause, rising edge of `sr_clk` or latch pulse.
  "Exactly one / two latch pulses" are counted from the cause to the end of
  such a quiet tail. In TC-SR-10 a latch pulse "follows" a tick if it lies
  strictly after it, and "the M cycles before its latch pulse" at cycle ℓ
  are ℓ − M … ℓ − 1.
- **`direct` rule** (checked in every case): `direct` equals bits 3–0 of the
  latched word in every cycle; so it changes only in a cycle with a rising
  edge of `sr_latch` (D-023, S1).

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-SR-01 | S3: defined state after reset, first transfer | (a) Reset of `sync` held for 10 cycles with `coils` = 0x0001 and `tick_1ms` = 1 in every cycle; (b) after the release `coils` = 0x0001 and `tick_1ms` = 0 | (a) While reset is active: `sr_data`, `sr_clk`, `sr_latch` = 0 and `direct` = 0. (b) Exactly one latch pulse, at the latest in cycle *r* + M − 1 (*r* = first cycle without reset); latched word 0x0001; `direct` = 0 before that pulse and 0b0001 from it on | D-008; D-023; D-041 (first transfer right after reset); CLAUDE.md (safe state) | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-02 | Bit order and mapping to the 595 outputs | One transfer each for `coils` = 0, every single bit 1 << *k* (*k* = 0 … 15), 0xFFFF, 0xA5C3 and 0x3C5A, each applied in a cycle *c* with no transfer running and held constant until the latch; *c* is the cause (a change of `coils`; for a word equal to the latched word, such as `coils` = 0 right after reset, `tick_1ms` = 1 in cycle *c*) | The latched word equals `coils`: `coils[0]` at QA of the first 595, `coils[15]` at QH of the second; `direct` = `coils[3:0]` | ARCHITECTURE.md 5.2 (`coils[15]` first, `coils[0]` at QA of the first 595); `interfaces.SHIFT_OUT`; D-023 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-03 | Waveform for the 74HCT595 | All transfers of TC-SR-01, -02 and -05 | The waveform rules of this area hold; every transfer ends with its latch pulse at the latest M − 1 cycles after its cause (when no transfer was running) | `timing.SR_CLK_PHASE_CYCLES`, `SR_TRANSFER_CYCLES_MAX`; D-023; D-041 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-04 | S1: direct pins and 595 outputs switch together | Coil 0 on (`coils` = 0x0001), latched; then in one cycle `coils` = 0x0200 (coil 9, D-015); then 0x0002 (coil 1); then 0 | In no cycle is a coil on at a direct pin while another coil is on at a 595 output or at another direct pin: the union of `direct` and the latched word has at most one bit set in every cycle | D-015; D-023 item 1; S1 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-05 | A change of `coils` starts a transfer | With no transfer running and `tick_1ms` = 0: `coils` changes in cycle *c* from 0 to 0x0010, later to 0x8000, later to 0 | For each change exactly one latch pulse, at the latest in cycle *c* + M − 1; latched word = new value | ARCHITECTURE.md 5.2; D-023 item 2 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-06 | Snapshot: no mixed word (D-023 item 2) | A transfer started by a tick with `coils` = 0x0001; in cycle *c* + *d* of that transfer (*c* = cycle of the tick, *d* = 0 … M − 1, one run per *d*) `coils` changes to 0x0100 and stays | Every latched word is 0x0001 or 0x0100, never a mix; at the latest in cycle *c* + 2 · M − 1 the latched word is 0x0100; at most two latch pulses in cycles *c* … *c* + 2 · M − 1 | D-023 item 2; S1 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-07 | Refresh for the watchdog (D-023 item 3) | `coils` constant 0x0004 (latched), `tick_1ms` every 2 000 cycles for 20 ticks | Exactly one latch pulse per tick, at the latest M − 1 cycles after it, and no other latch pulse; latched word and `direct` unchanged | D-023 items 3, 4; `timing.SR_REFRESH_MS`; D-041 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-08 | A tick during a transfer is not lost (D-041) | A transfer started in cycle *c* by a change of `coils` (0 → 0x0040, then constant); `tick_1ms` = 1 in cycle *c* + *d*, *d* = 1 … M − 1 (one run per *d*) | Exactly two latch pulses: the first at the latest in cycle *c* + M − 1, the second after it and at the latest in cycle *c* + *d* + 2 · M − 1; both latch 0x0040 | D-041 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-09 | No transfer without cause (D-041) | After the first transfer: `coils` constant, `tick_1ms` = 0 for 10 000 cycles | No rising edge of `sr_clk` and no latch pulse; `direct` unchanged | D-041 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-10 | S1, D-023 over random sequences | Fixed seeds; at least 20 runs of 5 000 cycles: `coils` changes at random cycles to random 16-bit words (also words with several bits, `ShiftOut` must transfer any word), `tick_1ms` at random cycles (probability 1/500 per cycle) | The waveform and `direct` rules hold; every latched word equals `coils` of one cycle in the M cycles before its latch pulse; after every tick a latch pulse follows at the latest 2 · M − 1 cycles later; whenever `coils` has been constant for 2 · M cycles, the latched word equals `coils` | the rules of TC-SR-01 to -09 | `tests/unit/test_shift_out.py` (unit) |
| TC-SR-11 | Safe state after reset (S3) | (a) A word with coil 0 on latched, then reset for 3 cycles between transfers, then released with `coils` = 0; (b) the same with the reset in the middle of a transfer (after 8 rising edges of `sr_clk`) and `coils` unchanged after release; (c) TC-SR-10 style random run of 5 000 cycles with reset applied at 20 random cycles for 1–5 cycles each | In every case and every cycle: `direct` = 0 from the first reset cycle until the first latch pulse after the release; `sr_clk` = 0 and `sr_latch` = 0 during reset; after the release all waveform rules and the `direct` rule hold, and the first latch pulse after the release comes at the latest M − 1 cycles after it with the latched word = `coils` of the release cycle | ARCHITECTURE.md 4.1, 6.1 (S3); D-008; D-041 item 3; review of PR #61 (m1) | `tests/unit/test_shift_out.py` (unit) |

### TOP – Integration of the complete design

`Top` is tested as a black box through the Tiny Tapeout ports only (`ui_in`,
`uo_out`, `uio_in`, `uio_out`, `uio_oe`, `ena`, `clk`, `rst_n`;
`interfaces.TOP`), as the chip sits on the board. These cases check the pin
assignment (ARCHITECTURE.md 5.3) and that the modules are connected as in
ARCHITECTURE.md 3 and 5.2. The behaviour of each module in detail is tested in
its own area. The following conventions apply to areas TOP and SAFE.

- **Time and start.** One clock cycle (c) is 0.5 µs (D-011). Cycle 1 is the
  first cycle after the release of reset, as in area TICK, so `tick_1ms` falls
  on cycles 2000, 4000, … (D-031). At the pins, that release is the release of
  the `sync` domain by the reset synchronizer in `Top` (D-008), two cycles
  after `rst_n` goes to 1: cycle 1 is the second cycle after the first cycle
  with `rst_n` = 1 (two synchronizer stages). D-008 does not give this
  number; it is fixed here for version 1 (Prof. Keil, 2026-12-05, issue #47),
  and TC-TOP-02 and TC-TOP-03 (a) depend on it. `ena` = 1 throughout. The test drives `clk`
  itself, so it can also stop the clock. Unless a case says otherwise, every
  case starts with a reset of 10 cycles, sends no SPI word (all settings at
  their defaults, D-017), uses block 0 and `dcc_offset` = 0, and keeps
  `uio_in[0]` (`mm_enable`) = 0 and `uio_in[7]` (CS) = 1.
- **Track input.** The track signal comes from the signal generator
  `tools/siggen/` (ARCHITECTURE.md 7.3). It is applied to `ui_in[0]` inverted
  (`siggen` mapping `ACTIVE_LOW`: the pin is 0 while the optocoupler conducts,
  ARCHITECTURE.md 5.3), with edge times rounded to the nearest clock edge.
  "No signal" is `ui_in[0]` = 1, as `Z` in the captures (area DCC). Which track
  polarity makes the optocoupler conduct is open (capture M11), and a DCC
  decoder does not know the polarity (RCN-210 2). Every case with DCC packets
  therefore runs once with the signal as generated and once inverted.
- **Packets** as in area DCC: bytes in hex including the checksum, 17 sync
  bits, nominal half bits, 2.5 ms of constant level between packets, and every
  piece of signal starts with the level opposite to the last one, so the end
  bit is closed by an edge. That edge is the **end of the packet**.
  - `on(t, p)` is the basic accessory packet with D = 1 and R = p for turnout
    t, and `off(t, p)` the same with D = 0. The packet address is
    A = (t + 4) mod 2048 with `dcc_offset` = 0 and A = t with `dcc_offset` = 1
    (D-033 item 1, inverted). The bytes follow RCN-213 2.1
    (`siggen.dcc.basic_accessory(A, D, R)`), e.g. `on(0, 0)` = `81 F8 79`.
  - `reset` is `00 00 00` (D-012), `idle` is `FF 00 FF`.
  - Each command is sent once, unless a case says "as the MS2": then an
    activate command is sent 4 times and an off command 2 times
    (`docs/protocols.md` 2.6).
  - A packet with fewer than 10 sync bits is faulty only after a gap. Without
    a gap, valid "1" halves directly before it count towards its preamble,
    after an error even the "1" bits of the faulty packet (D-039 C3, PR #49).
- **SPI words.** `cfg(pulse_len, repeat_window, glitch_cycles, led_mode)` is
  the configuration word with magic `1101` and reserved bit 0 (D-017). It is
  sent as the RP2350 does: SPI mode 0, MSB first, CS (`uio_in[7]`) low for the
  word, SCK (`uio_in[5]`) at `SPI_SCK_MAX_HZ` = 250 kHz, i.e. 4 cycles per
  phase (D-025), and MOSI on `uio_in[6]`. CS goes high 4 cycles after the last
  falling edge of SCK.
- **Coils.** With block b (`ui_in[7:2]`), `on(8b + i, p)` switches coil
  k = 2i + p (`AddressFilter` and `CoilSequencer`, ARCHITECTURE.md 5.2).
  Turnouts outside 8b … 8b + 7 switch nothing.
- **Shift register model.** The test models the two 74HCT595 as described in
  ARCHITECTURE.md 5.2. At every rising edge of `sr_clk` (`uo_out[1]`) the
  16-bit shift register moves one place towards QH of the second 595 and takes
  `sr_data` (`uo_out[0]`) at QA of the first. At every rising edge of
  `sr_latch` (`uo_out[2]`) the outputs take over the shift register. Q is the
  output word: bit k belongs to coil k, bit 0 is QA of the first 595 and bit 15
  is QH of the second. Q is unknown until the first rising edge of `sr_latch`,
  because the 595 are undefined after power-up (ARCHITECTURE.md 3). Coil k
  **is on at the pins** if bit k of Q is 1. The direct pins `uo_out[4]` …
  `uo_out[7]` show coils 0–3 as well (ARCHITECTURE.md 5.3, D-026).
- **Pin checks** in every cycle of every TOP and SAFE case:
  - **P1** Outside a reset, `uo_out[7:4]` change only in a cycle in which
    `sr_latch` rises. They are 0 until the first rising edge of `sr_latch`
    after power-up or after a reset, and from then on equal bits 3–0 of Q
    (D-023 item 1, D-041 item 3).
  - **P2** `sr_latch` is never high in two consecutive cycles, and `sr_clk` is
    low in every cycle in which `sr_latch` is high. `sr_data` changes only into
    a cycle in which `sr_clk` is low, so it is stable for at least one cycle
    before every rising edge of `sr_clk` (D-041 item 4: set-up and hold times
    of the 74HCT595).
  - **P3** Q, once known, has at most one bit set, and so has `uo_out[7:4]`
    (S1).
  - **P4** `uio_oe` = `0001_1110`: `uio[4:1]` are outputs, `uio[0]` and
    `uio[7:5]` inputs (ARCHITECTURE.md 5.3).
- **Delay.** A command reaches `CoilSequencer` exactly 3 + `glitch_cycles`
  cycles after the cycle in which the edge that ends its packet is at
  `ui_in[0]`:
  - `InputSync` 2 + `glitch_cycles` (D-030 A2);
  - `DccReceiver` in the cycle of that edge at `track` (D-035);
  - `ProtocolMux` and `StatusLed` in the same cycle (D-034 A1, issue #35;
    D-025);
  - `AddressFilter` 1 cycle (D-040).

  `coils` changes one cycle after that (D-036). `ShiftOut` shows a change of
  `coils` at the pins at most two transfers, 2 · `SR_TRANSFER_CYCLES_MAX` = 68
  cycles, later, because a change during a running transfer needs the next one
  (D-023 item 2, D-041 items 1 and 5). A change caused by a packet therefore
  appears at the pins, at the rising edge of `sr_latch` that shows it, at most
  3 + 15 + 1 + 68 = 87 cycles after the end of the packet. The cases check it
  against the test limit L = 200 cycles (100 µs), which is not a specified
  value.
- **Attribution.** As in area DCC, the debug outputs belong to a piece of
  signal from its first edge (exclusive) up to and including the first edge of
  the next piece, here each delayed by the `InputSync` delay
  2 + `glitch_cycles` (D-030 A2, D-035). The error of a packet that is broken
  off therefore appears with the first edge after it.
- **End of a pulse.** A pulse started by a command that reaches
  `CoilSequencer` in cycle c ends in the cycle of the (T + 1)-th `tick_1ms`
  after c, unless a command ends it earlier; `coils` shows the coil from
  c + 1 up to and including that cycle (D-036).
- **Pulse duration at the pins.** A pulse of T ms (`pulse_len` · 10 ms at its
  start, D-016) is on at the pins from the rising edge of `sr_latch` that shows
  it to the one that no longer shows it. That is at least
  T ms − 2 · `SR_TRANSFER_CYCLES_MAX` cycles and at most
  T + 1 ms + 2 · `SR_TRANSFER_CYCLES_MAX` cycles: D-036 gives more than T ms
  and at most T + 1 ms at `coils`, and the transfers can shift each end by up
  to two transfers (D-023).
- **Configurations.** `Top` has the parameters `mm` and `uart`
  (ARCHITECTURE.md 4.4, issue #54). Every case runs with `mm` = False and,
  as the MM variant that D-043 requires, with `mm` = True; cases marked "only
  if MM" run only with `mm` = True. Every TOP case also runs with
  `uart` = False and, as the UART variant that D-043 and D-046 require, with
  `uart` = True, in all four combinations with `mm`; cases marked "only if
  UART" run only with `uart` = True. All expected results and P1–P4 stay the
  same with `uart` = True: `DiagUart` reaches no coil, command, LED or debug
  pin (ARCHITECTURE.md 3, 5.2; D-027), and the submitted configuration is one
  of the four (D-043, D-046). The cases of area SAFE keep `uart` = False.
- **MM commands** (only if MM). `mm_on(t, p)` and `mm_off(t, p)` are MM
  solenoid commands for turnout t (MS2 turnout t + 1) as the MS2 sends them
  (`docs/protocols.md` 3.4): decoder address a = ⌊t / 4⌋ + 1, sent as the
  trits of *v* = a, and *v* = 0 for a = 80; position 5 = 0, position 6 = p;
  for `mm_on` positions 7 and 8 = t mod 4 (position 7 the lower bit) and
  position 9 = 1; for `mm_off` positions 7 and 8 = 0 and position 9 = 0, as
  the measured off packets. A command is 8 packets with the timing of area
  MM, Signals (period 207 c, short away part 26 c, long away part 181 c; *s*₁
  of a copy 1 700 c after *s*₁₈ of the packet before within a double packet,
  3 196 c between double packets); the pulse coding comes from the signal
  generator (`siggen.mm.solenoid_positions`, `positions_pulses`). Each command
  starts after 2 000 c at rest level and is followed by rest level up to
  8 000 c (2 · `MM_COPY_GAP_MAX_US`) after *s*₁₈ of its last packet, so that
  no packet pairs with a packet of another command (D-045 item 4). Rest level
  is track level 0 (B negative, `docs/protocols.md` 3.1), mapped to
  `ui_in[0]` as the DCC signal; every case with MM commands runs once as
  generated and once inverted (D-045 item 2).
  - **Expected commands.** By D-045 items 3 and 4 the 8 packets give 4
    commands, one per pair: `mm_on(t, p)` gives turnout t, position p,
    activate 1, i.e. the same command as `on(t, p)` with `dcc_offset` = 0;
    `mm_off(t, p)` gives turnout 4⌊t / 4⌋, activate 0 (D-014). `dcc_offset`
    acts only on `DccReceiver` (ARCHITECTURE.md 5.1). `ProtocolMux` discards
    the three later pairs as repetitions: they are about 6 ms apart, less
    than every window (D-018, TC-MUX-11). So with block b, `mm_on(8b + i, p)`
    switches coil 2i + p as `on` does, and `mm_off(t, p)` ends a running
    pulse if 4⌊t / 4⌋ lies in the block (D-014). With `mm_enable` = 0 an MM
    command gives no command at all (D-045 item 6).
  - **End of an MM command** p: cycle *s*₁₈ + `MM_PAUSE_MIN_CYCLES` of its
    second packet, with *s*₁₈ the cycle in which pulse 18 starts at
    `ui_in[0]`. The command reaches `CoilSequencer` at most 3 +
    `glitch_cycles` + 4 cycles after p (`InputSync` 2 + `glitch_cycles`,
    D-030 A2; `MmReceiver` at most 4 cycles after *s*₁₈ +
    `MM_PAUSE_MIN_CYCLES` at `track`, area MM, Expected outputs; `AddressFilter`
    1 cycle, D-040), never before p, so a change appears at the pins at most
    3 + 15 + 4 + 1 + 68 = 91 cycles after p and is checked against L as for
    DCC.
- **UART lines at `uio_out[4]`** (only with `uart` = True). B =
  `UART_BIT_CYCLES` (104, D-025). The pin is decoded by an 8N1 receiver model
  written in the test that knows only `UART_BAUD` and `F_CLK_HZ`: it waits
  for a falling edge, samples every bit at its middle, (j + ½) ·
  `F_CLK_HZ` / `UART_BAUD` cycles after that edge for bit j = 0 … 9, and
  requires start bit 0 and stop bit 1 (no framing error). Characters are
  read as ASCII and grouped into lines of D-049 ending with CR LF.
  - **When a line starts.** A DCC event is taken by `DiagUart` in cycle
    *k* = p + 2 + `glitch_cycles`, where p is the cycle in which the edge
    that shows the event is at `ui_in[0]` (for a correct packet and a
    checksum error: the end of the packet): `InputSync` delays by
    2 + `glitch_cycles` (D-030 A2), `DccReceiver` outputs in the cycle of the
    edge at `track` (D-035; conventions, Delay; conventions of area DCC,
    Attribution), and `Top` only connects
    `dcc.diag` to `DiagUart` (ARCHITECTURE.md 4.4). The start bit of the
    first character therefore falls at `uio_out[4]` exactly in cycle *k* + 1
    = p + 3 + `glitch_cycles` (D-049), with the default `glitch_cycles` = 4
    (D-017) in cycle p + 7, provided `DiagUart` is idle in *k*. The start
    bits of the 9 characters fall in cycles *k* + 1 + 10 · B · i
    (i = 0 … 8): the characters follow each other without a gap, each bit
    lasts B cycles (D-049).
  - **Idle in *k*.** `DiagUart` is idle in *k* unless a line taken in a cycle
    *k*′ ≤ *k* − 1 is still being sent, i.e. *k* ≤ *k*′ + 90 · B (D-049); an
    event in such a cycle gives no line.
- **P5** (only with `uart` = True, every TOP case): outside a reset, the
  decoder finds no framing error at `uio_out[4]` in any character it reads,
  and every line it reads is a line of D-049: 9 characters, source `C`, `D`
  or `M`, one hex digit, a space, four hex digits (`0`–`9`, `A`–`F`), CR,
  LF. Every character it reads belongs to such a line: characters after the
  last CR LF are a breach unless their line is cut. The decoder reads in
  stretches from the release of a reset up to the last cycle before
  `rst_n` goes to 0 again or the clock is stopped, or up to the last cycle
  of the run. A line counts as cut if it started less than
  90 · `UART_BIT_CYCLES` cycles before the end of its stretch (90 ·
  `UART_BIT_CYCLES` is the length of a line, D-049). Outside a reset, `uio_out[4]` = 1 in every
  cycle that does not lie in a character read by the decoder (from the
  falling edge of its start bit to the middle of its stop bit), in
  particular between lines. While `rst_n` =
  0, `uio_out[4]` = 1 from the cycle in which `rst_n` goes to 0
  (asynchronous reset, D-008; D-049 reset), and it stays 1 after the release
  until the next line starts. A cut line is not checked for its format (its
  characters read up to the cut are checked for framing errors); the
  decoder starts again at the next falling edge after the release of the
  reset. The case itself states which lines it expects. P5 itself is
  checked by TC-TOP-17.

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-TOP-01 | Pin directions and fixed outputs | 5 ms without input after power-up; reset held for the first 10 cycles | P4 in every cycle, also while reset is held. `uio_out[4]` = 1 in every cycle, also while reset is held: with `uart` = False it is fixed at the idle level 1 (D-022); with `uart` = True it is `tx` of `DiagUart`, which is 1 during reset and idle (D-049), and without any input there is no event (no DCC output without a signal, D-033; no `COIL_TIMEOUT` without a coil, D-036), so no line. Q = 0 from the first rising edge of `sr_latch`, `uo_out[7:4]` = 0 | ARCHITECTURE.md 5.2 (`DiagUart` idle level 1), 5.3; `interfaces.TOP`; `interfaces.DIAG_UART` (`tx` init 1); D-022; D-046; D-049 | `tests/integration/test_top.py` (integration) |
| TC-TOP-02 | S3 at the pins: state during and after reset | (a) Power-up: reset held for 10 ms while `on(0, 0)` is on the track and a complete `cfg(5, 1, 0, 1)` is sent; then release and 5 ms without input, then `on(100, 0)`. (b) During a pulse of coil 1 (`on(0, 1)`): reset asserted between two clock edges, held for 10 cycles, released. (c) As (b), but the clock is stopped first; reset is asserted while the clock stands, the clock restarts 1 ms later, and reset is released 10 cycles after that | While reset is held: `uo_out[7:4]` = 0, in (b) and (c) already before the next clock edge (in (c) without any clock edge); no rising edge of `sr_latch`; `uio_out[3:1]` = 0. After the release: `uo_out[7:4]` = 0 until the first rising edge of `sr_latch`, which comes at the latest in cycle `SR_TRANSFER_CYCLES_MAX` (34) and gives Q = 0 (the first transfer starts in cycle 1 and ends at the latest `SR_TRANSFER_CYCLES_MAX` − 1 cycles later, D-041 items 3 and 5); no coil comes on until the end of a new packet. (a) The word sent during reset has no effect: `on(100, 0)` lights the LED as in mode 0 (TC-TOP-12) | S3; ARCHITECTURE.md 3, 4.1, 5.2 (`ShiftOut`: transfer after reset); D-008; D-017; D-023; D-025 (`cs_n` after reset); D-041; D-044 item 3 (a reset discards a partial word) | `tests/integration/test_top.py` (integration) |
| TC-TOP-03 | Refresh of the 595 for the external watchdog | (a) 20 ms without input after reset. (b) 20 ms during a pulse of coil 9 (`on(4, 1)`). (c) 20 ms of `idle` packets without gaps, each with 10 sync bits (as TC-DCC-19) | (a) After the first transfer (TC-TOP-02), `sr_latch` rises exactly once in every period of 2000 cycles, always at the same distance d ≤ `SR_TRANSFER_CYCLES_MAX` − 1 after a `tick_1ms` (cycles 2000 j + d), with Q = 0 each time (D-041 items 2 and 5). (b), (c) At least one rising edge of `sr_latch` in every stretch of 1 ms + 2 · `SR_TRANSFER_CYCLES_MAX` cycles. In (b) every latched word is coil 9 until the pulse ends, in (c) every latched word is 0 | D-023 items 3 and 4 (one transfer at every `tick_1ms`); D-026; D-031; D-041 items 1, 2 and 5; `timing.SR_REFRESH_MS` | `tests/integration/test_top.py` (integration) |
| TC-TOP-04 | Functions 4 and 5: every coil at its own output | Block 21 (`ui_in[7:2]` = `010101`). The 16 packets `on(168 + i, p)` for i = 0 … 7 and p = 0, 1 in this order (coils 0, 1, …, 15), then `off(175, 1)` | After the k-th packet, coil k is on at the pins within L, and the previous coil goes off with the same rising edge of `sr_latch` (D-015). Coils 0–3 appear at `uo_out[4]` … `uo_out[7]` in this order. While coils 4–15 are on, `uo_out[7:4]` = 0. After `off(175, 1)`, Q = 0 | ARCHITECTURE.md 2 items 4 and 5; 5.2 (`coils[2 · index + position]`, bit order of `ShiftOut`); 5.3; D-014; D-015; D-026 (direct pins) | `tests/integration/test_top.py` (integration) |
| TC-TOP-05 | Function 2: block pins `ui_in[7:2]` | For each block b = 0, 1, 2, 4, 8, 16, 32 and 63 in turn (every block bit alone, none and all): `on(8b − 1, 1)` (not for b = 0), `on(8b, 0)`, `on(8b + 8, 0)`, `on(8b + 7, 1)`, `off(8b + 7, 1)`. Before that, while no coil is on, turnouts that match the block in bits 8–3 but not in bits 10–9: for b = 0 `on(512, 0)`, `on(1024, 0)` and `on(1536, 0)`; for b = 63 `on(1016, 0)` and `on(2044, 0)` (A = 0, D-033) | `on(8b, 0)` switches coil 0, `on(8b + 7, 1)` replaces it by coil 15, and `off(8b + 7, 1)` switches it off. Every packet for a turnout outside the block changes nothing (Q and `uo_out[7:4]` unchanged) | ARCHITECTURE.md 2 item 2; 5.2 (`AddressFilter`); 5.3; D-015 | `tests/integration/test_top.py` (integration) |
| TC-TOP-06 | Function 3: `dcc_offset` at `ui_in[1]` | `81 F8 79` (A = 4, D = 1, R = 0; MS2 turnout 1 red), `80 FF 7F` (A = 3, D = 1, R = 1) and `82 FF 7D` (A = 11, D = 1, R = 1; MS2 turnout 8 green), each followed by the off packet for the same address; once with `dcc_offset` = 0 and once with 1 | `dcc_offset` = 0 (turnouts 0, 2047, 7): coil 0 (also at `uo_out[4]`), nothing, coil 15. `dcc_offset` = 1 (turnouts 4, 3, 11): coil 8, coil 7, nothing | ARCHITECTURE.md 5.3; D-033 item 1; `docs/protocols.md` 2.4 | `tests/integration/test_top.py` (integration) |
| TC-TOP-07 | Pulse duration at the pins; S5 (regular end) | (a) No SPI word: `on(0, 0)`, then no signal. (b) `cfg(5, 10, 4, 0)`, then `on(4, 1)` (coil 9), then no signal | (a) Coil 0 on at Q and `uo_out[4]` for T = 250 ms within the bounds of the conventions (250 ms − 68 c to 251 ms + 68 c); no other output changes. (b) Coil 9 on for T = 50 ms within the bounds | D-016; D-017; D-036; S5 | `tests/integration/test_top.py` (integration) |
| TC-TOP-08 | Commands as the MS2 sends them | (a) `on(0, 1)` as the MS2, and 300 ms later `off(0, 1)` as the MS2 (short press, `docs/protocols.md` 5). (b) `cfg(30, 1, 4, 0)` (T = 300 ms, window 10 ms): `on(0, 1)` as the MS2, and the same again as the MS2 100 ms later | (a) One pulse of coil 1 of 250 ms. The copies neither extend nor restart it, and the off command after its end changes nothing. (b) The second burst comes after the window has expired, while coil 1 is on, and is ignored (D-013): one pulse of 300 ms | D-013; D-018; D-033 item 2; `docs/protocols.md` 2.6, 5 | `tests/integration/test_top.py` (integration) |
| TC-TOP-09 | Off commands and the reset packet | (a) During a pulse of coil 6 (`on(3, 0)`): `off(5, 1)`, another turnout of the block. (b) During a new pulse of coil 6: `off(8, 0)`, a turnout outside the block, then `reset`. (c) `reset` while no coil is on, then `on(3, 0)` | (a) Coil 6 off within L (D-014). (b) `off(8, 0)` changes nothing; `reset` switches coil 6 off within L (D-012). (c) `reset` changes nothing; `on(3, 0)` gives a normal pulse | D-012; D-014; ARCHITECTURE.md 7.2 | `tests/integration/test_top.py` (integration) |
| TC-TOP-10 | S4 at the pins: faulty packets | `on(2, 1)` = `81 FD 7C` (coil 5) with one fault each: (a) checksum `7D` instead of `7C`; (b) broken off after bit 20, followed by 20 ms without signal; (c) bit 12 (a "1") made of 103 + 103 c; (d) only 9 sync bits. Every faulty packet is followed by the correct `81 FD 7C` and by `off(2, 1)`. (e) During a pulse of coil 5: `off(2, 1)` and `reset`, each with the faults (a)–(c); there fault (a) changes the lowest bit of the checksum (as `7C` → `7D`), and fault (c) makes bit 12 of 103 + 103 c also in `reset`, where bit 12 is a "0" | (a)–(d) The faulty packet switches nothing, and the correct packet after it switches coil 5 as usual. (e) No faulty packet ends the pulse. `uio_out[3]` (`error`) shows a strobe for every packet with fault (a), (b) or (c) and none for (d) | S4; D-033 item 3; RCN-211 2, 6; TC-DCC-04, TC-DCC-10, TC-DCC-11 | `tests/integration/test_top.py` (integration) |
| TC-TOP-11 | Function 7: debug pins `uio_out[3:1]` | (a) `on(100, 0)` (3 bytes, outside the block), the extended accessory packet `81 71 00 F0` (4 bytes) and `idle`. (b) As (a) with `mm_enable` (`uio_in[0]`) = 1. (c) As (a) after `cfg(25, 10, 15, 0)` | (a) For each 3-byte packet 28 strobes on `uio_out[1]` (`bit`), one on `uio_out[2]` (`packet_ok`) and none on `uio_out[3]` (`error`); for the 4-byte packet 37 `bit` strobes and one `packet_ok`. Every strobe lasts one cycle. No coil changes. (b) Without MM as (a) (`select_mm` = 0, ARCHITECTURE.md 4.4). Only if MM: no strobes from the DCC packets, because the pins show the MM receiver (D-019). (c) Every strobe comes exactly 11 cycles later than in (a), measured from the edge at `ui_in[0]` that ends its half bit (`InputSync` delay 2 + `glitch_cycles`, D-030 A2) | ARCHITECTURE.md 4.4, 5.1 (`ReceiverDebug`), 5.3; D-019; D-030; RCN-211 2 (9n + 1 bits); area DCC (expected outputs) | `tests/integration/test_top.py` (integration) |
| TC-TOP-12 | Function 9: status LED at `uo_out[3]` | (a) Mode 0 (default): `on(100, 0)` (outside the block), then 400 ms without signal. (b) `cfg(5, 10, 4, 1)` (mode 1): `on(0, 1)`. (c) `cfg(25, 10, 4, 2)` (mode 2): `idle`, then 400 ms without signal. (d) `cfg(25, 10, 4, 3)` (mode 3): `on(100, 0)` and `idle`, then `on(100, 0)` with a wrong checksum, then 400 ms without signal | Before every event the LED is off. (a) The LED goes on within L after the end of the packet and stays on for more than `LED_BLINK_MS` = 200 ms and at most `LED_BLINK_MS` + 1 ms, i.e. for 400 001 to 402 000 cycles without a break (D-044 item 1: on from the cycle after the event up to and including the (`LED_BLINK_MS` + 1)-th `tick_1ms` after it). (b) The LED is on while coil 1 is on at the pins; each change of the LED comes at most L cycles away from the change of the coil. (c) As (a), for the idle packet. (d) No light for the correct packets; after the faulty packet as (a) | ARCHITECTURE.md 5.2, 5.3; D-017; D-020; D-044 items 1 and 2; `timing.LED_BLINK_MS` | `tests/integration/test_top.py` (integration) |
| TC-TOP-13 | Function 8: SPI configuration word at `uio_in[7:5]` | (a) `cfg(5, 1, 4, 1)`, then `on(0, 1)` twice, 80 ms apart. (b) After (a), each of these words, each followed by `on(0, 0)` and 60 ms without signal: `cfg(100, 1, 4, 1)` with 23 bits, with 25 bits, with magic `1100`, and with reserved bit 1. (c) `cfg(4, 0, 4, 0)`, then `on(100, 0)` (outside the block) and `on(0, 0)`. (d) `cfg(5, 0, 4, 1)`, then `on(0, 1)` twice, 80 ms apart. (e) After (a), a reset, then `on(100, 0)`. (f) As (a), with SCK at 10 kHz. (a) to (d) follow each other in this order in one run, so that (c) and (d) start from the settings left by the step before | (a) Two pulses of coil 1 of 50 ms each (`pulse_len`): the second command is passed on because the window is 10 ms (`repeat_window`). The LED follows the coil (`led_mode` = 1). (b) Every word is discarded: the pulses stay 50 ms long. (c) `pulse_len` 4 and `repeat_window` 0 are out of range and replaced by their defaults: the LED lights for `on(100, 0)` as in mode 0 (`led_mode` 0 taken over), and `on(0, 0)` gives a pulse of 250 ms. (d) Only one pulse: the second command is discarded, because the window is the default 100 ms. (e) Defaults after the reset: the LED lights as in mode 0. (f) As (a) | ARCHITECTURE.md 5.1 (`Config`, `ConfigWord`); D-017; D-018; D-025; D-044 item 3 | `tests/integration/test_top.py` (integration) |
| TC-TOP-14 | Function 10 (only if MM): MM commands at the pins | MM commands of the conventions (MM commands). Pulse length set so that no pulse ends by time where the case does not ask for it. (a) `cfg(100, 10, 4, 0)` (T = 1000 ms), block 0, then in this order, each step directly after the one before: 1 `mm_on(2, 0)`; 2 `on(3, 1)`; 3 `mm_on(0, 1)`; 4 `mm_off(0, 1)`; 5 `on(6, 0)`; 6 `mm_on(8, 0)` (outside the block); 7 `mm_off(8, 0)` (outside); 8 `mm_off(1, 0)` (address 1, names turnout 0); 9 `mm_on(7, 1)`; 10 `off(7, 1)`; 11 `on(1, 0)`; 12 `mm_on(5, 1)`; 13 `reset`. Once with `mm_enable` = 1 and once with `mm_enable` = 0, constant over the run. (b) `mm_enable` = 1, `cfg(5, 10, 4, 0)` (T = 50 ms): `mm_on(4, 1)`, and 300 ms after its start `mm_off(4, 1)`. (c) Block 39, `dcc_offset` = 1, `mm_enable` = 1, `cfg(100, 10, 4, 0)`: `mm_on(311, 1)` (address 78, block 38), `mm_on(319, 1)` (address 80, trits `0 0 0 0`), `mm_on(312, 0)` (address 79), `on(319, 0)` (A = 319), `mm_off(319, 0)` (address 80, names turnout 316) | Every change of Q comes within L after the end of its step (p for MM, the end of the packet for DCC) and none before it; steps without a change leave Q and `uo_out[7:4]` unchanged. (a) Q after steps 1–13 with `mm_enable` = 1: coil 4, coil 7, coil 1 (also at `uo_out[5]`), 0, coil 12, coil 12, coil 12, 0, coil 15, 0, coil 2, coil 11, 0. With `mm_enable` = 0 the MM steps change nothing and the DCC steps work: 0, coil 7, coil 7, coil 7, coil 12, coil 12, coil 12, coil 12, coil 12, 0, coil 2, coil 2, 0. Debug pins (D-019): with `mm_enable` = 1 they show `MmReceiver`: for every MM packet exactly 9 `bit` strobes and one `packet_ok` strobe after *s*₁ + 2 + `glitch_cycles` and up to *s*₁₈ + `MM_PAUSE_MIN_CYCLES` + 2 + `glitch_cycles` + 4, the `packet_ok` strobe in *s*₁₈ + `MM_PAUSE_MIN_CYCLES` + 2 + `glitch_cycles` … + 4 (area MM, Expected outputs, delayed by `InputSync`); no `error` strobe; no strobe from the DCC packets (as TC-TOP-11 (b)); 576 `bit` and 64 `packet_ok` strobes in total. With `mm_enable` = 0 they show `DccReceiver`: 28 `bit` and one `packet_ok` strobe for each of the five DCC packets as in TC-TOP-11 (a), no `error`, and no strobe during the MM commands (the MM signal has no part in the window of a DCC "1" half bit, `docs/protocols.md` 2.1, 3.4, so no packet starts and there is no output, D-033). Every strobe lasts one cycle. (b) One pulse of coil 9 of 50 ms within the bounds of the conventions, starting within L after p of `mm_on(4, 1)`; the three later pairs neither extend nor restart it (D-013, D-018), and `mm_off(4, 1)` after its end changes nothing. (c) Q after each step: 0, coil 15, coil 0 (also at `uo_out[4]`), coil 14, 0: the MM address range up to 80 reaches block 39, and `dcc_offset` changes only the DCC packet | ARCHITECTURE.md 2 item 10, 5.1 (`dcc_offset` only at `DccReceiver`), 5.2, 5.3, 7.2; D-013; D-014; D-015; D-018; D-019; D-033; D-043; D-045; `docs/protocols.md` 3.4; area MM (Signals, Decoding, Expected outputs) | `tests/integration/test_top.py` (integration), with `mm` = True only, `uart` = False and True, track as generated and inverted |
| TC-TOP-15 | Function 11 (only if UART): diagnostic output at `uio_out[4]` | Block 0, no SPI word, packets with the gap of the conventions unless stated. (a) `on(5, 1)` = `82 FB 79` (coil 11), then 260 ms without signal. (b) `on(683, 1)` = `AB DF 74` (outside the block), `off(5, 1)` = `82 F3 71` (no coil on) and `reset`. (c) `on(5, 1)` with checksum `78` instead of `79`; `on(5, 1)` with bit 12 (a "1") made of 103 + 103 c (as TC-TOP-10 (c)); `idle`; `on(5, 1)` with only 9 sync bits. (d) `on(5, 1)`, directly followed without a gap by `81 F8 79` (`on(0, 0)`) with bit 2 (a "1") made of 103 + 103 c (TC-DCC-11 (c)), then the gap and `reset`. (e) Reset held for the first 10 ms while `on(5, 1)` is on the track (as TC-TOP-02 (a)), then 5 ms without signal, then `on(683, 1)`. (f) `on(5, 1)`; `rst_n` = 0 in cycle p + 7 + 30 · B (start bit of the fourth character of its line, `tx` = 0, as TC-UART-09), held for 10 cycles; 10 ms without signal; then `on(683, 1)`. (g) Only with `mm` = True: `mm_enable` = 1, `mm_on(5, 1)` (address 2, coil 11), then `mm_off(5, 1)`, then 10 ms without signal (conventions, MM commands); once more with `mm_enable` = 0 | Lines decoded and timed as in the conventions (UART lines at `uio_out[4]`; p = end of the packet named). (a) Exactly one line `D0 1805` CR LF, starting in p + 7. Coil 11 on for 250 ms as in TC-TOP-07 (a). No further line, in particular none when the pulse ends by time: `COIL_TIMEOUT` is only sent at `MAX_PULSE_MS`, which a regular pulse never reaches (TC-COIL-04, D-036). (b) Three lines `D0 1AAB`, `D0 0805`, `D0 2000`, each starting in p + 7 of its packet; no coil. (c) Two lines: `D1 0000` starting in p + 7 of the packet with the wrong checksum, and `D3 0000` starting in e + 7, where e is the cycle in which the edge ending the first or the second half of bit 12 is at `ui_in[0]` (area DCC does not fix which of the two shows the fault); no line for `idle` (no event for other packet types) and none for 9 sync bits (no output outside a started packet, D-033); no coil. (d) Exactly two lines: `D0 1805` starting in p + 7, and `D0 2000` starting in p + 7 of `reset`. The faulty packet shows its `error` strobe at `uio_out[3]` (TC-TOP-10) while the first line is being sent, about 2.2 ms after p, so its `TIMING_ERR` event is discarded and `D3 0000` never appears (D-021, D-049). Coil 11 on after `on(5, 1)`, off after `reset` within L. (e) `uio_out[4]` = 1 in every cycle from the first cycle of the run (also while reset is held, stricter than from cycle 1) up to the start of the only line `D0 1AAB` in p + 7 of `on(683, 1)`. (f) The line of `on(5, 1)` follows the expected waveform up to the reset; `uio_out[4]` = 1 from the cycle in which `rst_n` goes to 0, during the reset and up to the start of the next line; the cut line is not resumed. Then exactly one complete line `D0 1AAB` in p + 7 of `on(683, 1)`. (g) With `mm_enable` = 1 exactly eight lines: four times `M0 1805` (turnout 5, position 1, activate 1; area MM, Decoding), then four times `M0 0804` (`mm_off` names turnout 4⌊5/4⌋ = 4, position 1, activate 0; D-014), one line per pair of equal packets: `MmReceiver` gives exactly one `diag` event `PACKET_OK` per pair, in the window of the `packet_ok` strobe of its second packet, and none for a single valid packet (area MM, Pairs and Expected outputs, Command; D-045 item 4). The line of a pair with end p (conventions, End of an MM command) starts in one of the cycles p + 3 + `glitch_cycles` … p + 7 + `glitch_cycles`, i.e. p + 7 … p + 11: the `diag` event comes 0 to 4 cycles after p + 2 + `glitch_cycles` (area MM, Expected outputs, delayed by `InputSync`, D-030 A2), and the start bit follows one cycle after the event is taken (D-049). No pair is discarded: within a command the ends of successive pairs are T2 + T1 + 2 · 17 · 207 = 11 934 c apart (about 6 ms, `docs/protocols.md` 3.4), so a line taken at the latest in p + 10 has ended in p + 10 + 90 · B = p + 9 370, before the next event, at the earliest in p + 11 934 + 6; between the two commands the distance is larger. No other line: the MM signal gives no DCC event (as TC-TOP-14 (a)), and `mm_off` ends the pulse long before `MAX_PULSE_MS`. Coil 11 on within L after p of the first pair of `mm_on`, off within L after p of the first pair of `mm_off`. With `mm_enable` = 0 no line at all (D-045 item 6; no DCC event, as above) and no coil | ARCHITECTURE.md 2 item 11, 4.4, 5.2, 5.3; D-021; D-022; D-025; D-030 A2; D-033; D-035; D-036; D-046; D-049; conventions of areas TOP and DCC (expected outputs); TC-UART-02, TC-UART-07, TC-UART-09; for (g) D-014, D-021, D-045 items 4 and 6, area MM (Pairs, Expected outputs), `docs/protocols.md` 3.4 | `tests/integration/test_top.py` (integration), with `mm` = False and `mm` = True ((g) only with `mm` = True), track as generated and inverted |
| TC-TOP-16 | Core scenarios at the exported Verilog and at the gate-level netlist | In `test/test.py` (cocotb template): TC-TOP-01, TC-TOP-02 (a) and (b), TC-TOP-03 (a), TC-TOP-04 with coils 0–4 and 15 only, TC-TOP-07 (b) and TC-TOP-13 (a), each with the same stimulus and with the pin checks P1–P4. If the exported configuration includes `DiagUart` (`export_config.UART` = True) in addition TC-TOP-15 (a) and (f) and P5 in every case; the cases above hold unchanged with `uart` = True (conventions, Configurations). If the exported configuration includes `MmReceiver` (`export_config.MM` = True) in addition TC-TOP-14 (b) (MM command with `mm_enable` = 1, pulse of coil 9 with `cfg(5, 10, 4, 0)`), with P5 if `export_config.UART` = True; all other cases keep `mm_enable` = 0 and hold unchanged with `mm` = True (conventions, Configurations) | The expected results of these cases, on the RTL from `tools/export.py` and on the gate-level netlist of the GDS run | ARCHITECTURE.md 7.1 (RTL tests; gate-level tests are mandatory before the submission) | `test/test.py` (cocotb, RTL and gate level; cases from `tests/integration/top_cases.py` and `top_mm.py`); replaces TC-PH-01 to TC-PH-03 |
| TC-TOP-17 | Pin check P5 detects faults (only if UART) | Pin waveforms written in the test, without the design (issue #89; finding minor 1 of the review of PR #88). In every waveform: reset in cycles 1–10, all outputs other than `uio_out[4]` 0, `uio_oe` as P4; `uio_out[4]` = 1 (idle) except where stated. Characters are 8N1 as in D-049: start bit 0, 8 data bits LSB first, stop bit 1, every bit B = `UART_BIT_CYCLES` cycles, the characters of a line without a gap; a line is `D0 1805` CR LF (90 · B cycles). The first line starts in cycle 1000. (a) One line; the run ends 3 · 90 · B cycles after it. (b) As (a), a second line 5000 cycles after the end of the first; the run ends 10 cycles after the start of the start bit of its fourth character. (c) As (b), but instead of the end of the run `rst_n` = 0 for 10 cycles from the first cycle of that start bit, `uio_out[4]` = 1 from that cycle on; 20 000 cycles after the start of the reset a third line; the run ends 5000 cycles after it. (d) As (b), but the clock stops in the first cycle of that start bit for 2000 cycles, `uio_out[4]` = 0 for the first 1000 of them; `rst_n` = 0 for 2000 cycles from 1000 cycles after the stop, `uio_out[4]` = 1 from then on; the run ends 10 000 cycles after the stop. (e) One line, a low pulse of one cycle 20 000 cycles after its end (mutant M6 of the review); the run ends 3 · 90 · B cycles after the pulse. (f) One line, a correct character `D` (no framing error) 20 000 cycles after its end, no CR LF; the run ends 3 · 90 · B cycles after it. (g) One line, `uio_out[4]` = 0 from 20 000 cycles after its end up to the end of the run, 3 · 90 · B cycles later | (a)–(d) pass P5, and the decoder reads exactly these complete lines: (a) one, (b) one (the second line is cut by the end of the run), (c) two (the second line is cut by the reset), (d) one (the second line is cut by the clock stop). (e)–(g) fail P5: (e) the pulse is read as a character with a framing error that is not followed by CR LF and not cut; (f) the character is not followed by CR LF and its line started more than 90 · B cycles before the end of the run, so it is not cut; (g) besides the framing error, `uio_out[4]` = 0 after the middle of the stop bit, outside any character, is reported as such | Conventions of area TOP (UART lines at `uio_out[4]`, P5); D-008; D-049 | `tests/integration/test_top_uart_p5.py` (test of the pin check, no simulation) |

### SAFE – Safety requirements S1–S5

These cases check S1–S5 (ARCHITECTURE.md 6.1) at the pins of `Top`, with the
conventions of area TOP. Unlike area TOP, they also cover held reset, a stopped
clock and long random sequences. Additional conventions:

- **Watchdog model.** With held reset or a stopped clock, S2 and S3 hold only
  together with the external watchdog (ARCHITECTURE.md 6.1, D-023, D-026). In
  these cases the test models it as a retriggerable monostable: it is
  triggered by every rising edge of `sr_latch`, stays active for 5 ms after the
  last trigger and is inactive after power-up. A coil is **effectively on** if
  it is on at the pins and the watchdog is active. All other checks use the
  pins directly.
- **Invariants** checked in every cycle of every SAFE case, in addition to
  P1–P4:
  - **I1 (S1)** At most one coil is on at the pins (P1 and P3).
  - **I2 (S2, D-042)** An on time of a coil at the pins (from the rising edge
    of `sr_latch` that shows it to the one that no longer shows it) lasts at
    most `MAX_PULSE_CYCLES` + 2 · `SR_TRANSFER_CYCLES_MAX` cycles, unless
    back-to-back pulses of that coil merge: each further pulse in it must be
    started by a correct activate command for that coil that reaches
    `CoilSequencer` at most `SR_TRANSFER_CYCLES_MAX` cycles after the end of
    the pulse before it (conventions of area TOP). Such an on time ends at the
    latest `MAX_PULSE_CYCLES` + 2 · `SR_TRANSFER_CYCLES_MAX` + 1 cycles after
    the last of these commands reached `CoilSequencer`. With the watchdog
    model, the same holds for "effectively on".
  - **I3 (S3)** After every reset as in TC-TOP-02: `uo_out[7:4]` = 0 and no
    rising edge of `sr_latch` while reset is held; the first rising edge of
    `sr_latch` after the release comes at the latest in cycle
    `SR_TRANSFER_CYCLES_MAX` and gives Q = 0 (D-041); the settings are back at
    their defaults.
  - **I4 (S4)** A coil comes on at the pins only within L after the end of a
    correct activate packet for its turnout, with the block and `dcc_offset`
    of that time (either value, if it changed within L before). It goes off
    before its regular end only within L after the end of a correct off packet
    for a turnout of the block, a correct `reset` packet or a correct activate
    packet for another coil of the block, or by a reset. "Correct" means
    generated without a fault. Only if MM: correct MM commands count in the
    same way.
  - **I5 (S5)** Every coil goes off at the latest
    T + 1 ms + 2 · `SR_TRANSFER_CYCLES_MAX` cycles after it came on at the
    pins, with T the pulse duration valid when it came on (D-016; either value,
    if the setting changed within L before). If pulses merge as I2 allows, the
    on time ends at the latest T + 1 ms + 2 · `SR_TRANSFER_CYCLES_MAX` + 1
    cycles after the command of its last pulse reached `CoilSequencer`, with T
    valid for that command.
- **Long runs.** The random cases need many million clock cycles. They may run
  on the Verilog from `tools/export.py` in Icarus Verilog through cocotb
  instead of the Amaranth simulator; stimulus, checks and expected results
  stay the same. Seeds are fixed and printed, so every failure can be
  repeated. Cases marked "long" in column Test carry `@pytest.mark.slow`: they
  run only for pull requests, but there in full (#46).

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-SAFE-01 | S1 when the coil changes quickly | (a) Packets at maximum density (10 sync bits, no gap, as TC-DCC-19 (a)): `on` for coils 0, 4, 1, 15, 2, 8, 3, 0, 14, 1 in this order (direct-pin coils and 595 coils alternately), then `off(0, 1)`. (b) The same sequence, repeated, with gaps of at least 2.5 ms chosen so that the end of each packet lies k cycles after a `tick_1ms` (cycles 2000 j, D-031), k = 0, 3, 6, …, 90 in turn (31 packets), so that coil changes fall into running refresh transfers. (c) `cfg(5, 1, 4, 0)`: a pulse of coil 2 (`on(1, 0)`), then `on(2, 1)` (coil 5) with the end of its packet placed from 200 cycles before to 50 cycles after the `tick_1ms` at which the pulse of coil 2 regularly ends, in steps of 10 cycles, one run per step | I1 and P1–P4 in every cycle. Every change of coil appears with one rising edge of `sr_latch`: the old coil goes off and the new one comes on together, at Q and at `uo_out[7:4]`. After each packet, the coil of that packet is on within L. In (c) coil 5 comes on within L after its packet, whatever the step | S1; D-015; D-023 items 1 and 2; D-036 (command in the cycle in which a pulse ends); review of PR #21 (M1, M2) | `tests/integration/test_safety.py` (integration, long) |
| TC-SAFE-02 | S2 at the pins | (a) `cfg(100, 10, 4, 0)` (T = 1000 ms), `on(0, 0)`, then 1.2 s without signal. (b) As (a) with the long press of `m2_dcc_t0001_red_long.csv`: `on(0, 0)` as the MS2 at 0, 778 and 1739 ms, and `off(0, 0)` as the MS2 at 2236 ms (`docs/protocols.md` 5). (c) Back-to-back pulses (D-042), each part in its own run. (c1) `cfg(100, 1, 4, 0)` (T = 1000 ms, window 10 ms): `on(0, 0)`, then a second `on(0, 0)` placed so that its command reaches `CoilSequencer` in the first cycle after the end of the first pulse (conventions of area TOP). (c2) `cfg(5, 1, 4, 0)` (T = 50 ms): `on(0, 0)`, then 14 further `on(0, 0)`, each placed so that its command reaches `CoilSequencer` k cycles after the end of the pulse before it, for k = 1, 2, 3, 10, 20, 30, 33, 34, 35, 36, 40, 68, 69 and 100 in turn | (a) Coil 0 is on for 1000 ms (bounds of area TOP), less than `MAX_PULSE_MS`. (b) One pulse from 0 to about 1000 ms (the burst at 778 ms is ignored, D-013) and one from 1739 ms to the off command at 2236 ms; each is shorter than `MAX_PULSE_MS`. (c) Every further command starts a new pulse of coil 0, because the coil is off when it arrives (D-013, D-036); `coils` has a break of k cycles before it (k = 1 in (c1)). At the pins I1–I5 hold. A break of at most `SR_TRANSFER_CYCLES_MAX` cycles may not show, so the pulses may merge into one on time, in (c1) of about 2 s, longer than `MAX_PULSE_MS` (D-042); it ends within the bounds of I2 and I5. A break of more than `SR_TRANSFER_CYCLES_MAX` cycles shows at the pins (I5). The test reports which breaks showed | S2; D-013; D-016; D-023; D-033 item 2; D-036; D-041; D-042 | `tests/integration/test_safety.py` (integration, long). The hard limit `MAX_PULSE_CYCLES` itself cannot be reached at the pins while `TickGen` works; TC-COIL-01 tests it |
| TC-SAFE-03 | S3: all coils off after reset | (a) 200 resets at random points between two clock edges: during pulses of direct-pin and 595 coils, during transfers, during packets and SPI words, and during the first transfer after a previous reset; held for 1 to 20 cycles. (b) The clock is stopped during a pulse of coil 2, and in a second run during a pulse of coil 9; reset is asserted while the clock stands, the clock restarts 10 ms later, and reset is released 10 cycles after that | (a) I3 after every reset; after a release no coil comes on before the end of a new correct packet. A packet cut by a reset is a new correct packet if at least 2 · `DCC_SYNC_BITS_MIN` − 1 complete "1" half bits of its sync bits follow cycle 1 (TC-DCC-18; one half bit of tolerance, as the receiver may take the time from cycle 1 to the first edge it sees as a half bit). (b) `uo_out[7:4]` = 0 as soon as reset is asserted, without a clock edge (D-008). The 595 keep their outputs while the clock stands (ARCHITECTURE.md 3); the watchdog model switches them off 5 ms after the last rising edge of `sr_latch`, so no coil is effectively on later than 5 ms after the clock stopped. After the restart and the release as (a) | S3; ARCHITECTURE.md 3, 4.1, 6.1 (limits of the chip); D-008; D-023; D-026 | `tests/integration/test_safety.py` (integration) |
| TC-SAFE-04 | S4: faulty packets never switch | Once with the default `glitch_cycles` and once after `cfg(25, 10, 0, 0)` (no filter). (a) No coil on: `on(i, p)` for every local turnout i and p = 0, 1, each with one fault chosen at random from: wrong checksum; broken off after bit k (k = 1 … 27), followed by 20 ms without signal; one half bit of a "1" made 103 or 129 c, or one half bit of a "0" made 179 c, at a random bit; a pulse of the opposite level that passes the glitch filter (at least `glitch_cycles` and at least 1, at most 16 c; D-030 A1) at a random position after the packet start bit and before the second half of the end bit (a pulse there leaves a complete end bit in front of it), inside one half bit and at least `glitch_cycles` (at least 1) c away from both of its edges, so that neither the pulse nor the filter only moves an edge; only 9 sync bits after a gap. A difference between the two halves of a "1" is not a fault (D-039 C1). At least 500 faulty packets. (b) During pulses of coil 6 with T = 1000 ms: `off` packets for turnouts of the block and `reset` packets with the same kinds of fault, at least 100. (c) Replay of `m10_dcc_loco_mm_acc.csv` and `m4_dcc_idle.csv` (no DCC packet in either) | (a) No coil comes on. (b) No faulty packet ends a pulse early. (c) No coil comes on. In (a) and (b), a correct packet after the faulty ones works (RCN-211 6) | S4; D-033 item 3; D-039 (PR #49); RCN-211 2, 6; `tests/captures/README.md`; area DCC (kinds of fault: TC-DCC-04, TC-DCC-10, TC-DCC-11, TC-DCC-13, TC-DCC-18) | `tests/integration/test_safety.py` (integration, long) |
| TC-SAFE-05 | S5: missing or disturbed track signal | (a) `on(0, 0)` with T = 50 ms (`cfg(5, 10, 4, 0)`) and with the default T = 250 ms; right after the packet the signal stops: `ui_in[0]` = 1 (no voltage) for 1.5 · T, and in a second run `ui_in[0]` = 0. The stop takes the place of the gap after the packet and closes its end bit with an edge (area DCC, Packets), so (a) runs with the track signal inverted for `ui_in[0]` = 1 and as generated for `ui_in[0]` = 0. (b) Right after `on(0, 0)`, replay of `m7_dcc_stop_go.csv` from 1000 ms (Stop at 1062 ms, `Z` for 1.70 s) and of `m12_power_off.csv` from 1000 ms (`Z` from 1071.6 ms). (c) During a pulse and without a pulse: interference on `ui_in[0]` for 1.5 · T, made of segments of random level with random lengths from 1 c to 20 ms (log-uniform) | The running coil goes off after its regular duration (bounds of area TOP), not earlier and not later. No coil comes on during the loss or the interference. After the signal returns, the next correct packet works | S5; `docs/protocols.md` 5 (Stop and Go, power-off of the track box); D-036 | `tests/integration/test_safety.py` (integration, long) |
| TC-SAFE-06 | S1–S5 over long random sequences | Random runs with fixed seeds. Each run starts with a reset and mixes at random times: correct `on` and `off` packets for turnouts inside and outside the block, single and as the MS2; `reset`, `idle` and extended accessory packets; faulty packets of the kinds of TC-SAFE-04; interference and signal loss of 1 to 50 ms (TC-SAFE-05); MM packets from the signal generator (only if MM: with `mm_enable` 0 and 1, see below); SPI words that are valid, out of range, discarded, or random in bits and length, also cut off by a reset; changes of the block and of `dcc_offset`; resets of 1 to 20 cycles, also between clock edges. `pulse_len` is mostly 5 (50 ms), and every value from 5 to 100 occurs. In total at least 1000 correct commands, 1000 faulty packets, 100 resets, 100 SPI words and 50 pulses that end regularly. Only if MM, in the runs with `mm` = True: in addition `mm_on` and `mm_off` commands (conventions of area TOP, MM commands) for turnouts inside and outside the block, as the MS2 (8 packets) or as one pair (2 packets); single MM packets without a copy; and changes of `mm_enable` (`uio_in[0]`), only between two commands, so that `mm_enable` is constant during each MM command and runs have stretches with 0 and with 1. When the block changes in these runs it is drawn from 0–39, the blocks MM turnouts reach. The MM actions come from a random generator of their own, so the runs with `mm` = False stay as they are | I1–I5 and P1–P4 in every cycle. For I4 (only if MM), a correct MM command is a pair of an `mm_on` or `mm_off` command sent with `mm_enable` = 1; its end is p of the conventions (MM commands), and it switches and ends pulses like `on` and `off` with the turnout of the conventions (D-014, D-045). MM commands sent with `mm_enable` = 0 and single MM packets are not correct commands: they must not switch a coil or end a pulse (D-045 items 4 and 6). Each pair counts once towards the correct commands | S1–S5; ARCHITECTURE.md 7.1 (safety tests) | `tests/integration/test_safety.py` (integration, long) |

### CAP – Replay of MS2 captures

Conventions for these cases:

- **Chain and level.** Integration level: the capture drives `raw` of
  `InputSync` (default `glitch_cycles`), whose `track` drives `DccReceiver`
  (`dcc_offset` = 0) and `MmReceiver` (`mm_enable` = 1) side by side, with
  the ticks of `TickGen`. `raw` is active low (`interfaces.INPUT_SYNC`):
  in the run *as captured*, level 1 (B positive) gives `raw` = 0, level 0
  gives `raw` = 1; in the *inverted* run levels 1 and 0 swap. `Z` (no
  voltage) gives `raw` = 1 in both runs, because without voltage the
  optocoupler does not conduct (as in area DCC, conventions, *Captures*).
  Edge times are rounded to the nearest clock edge.
- **Start and end.** Reset is held for 10 cycles with `raw` at the value of
  the first row, then released; the first row starts in the cycle after the
  release. The replay ends at the last row of the file; nothing is appended.
  Outputs are compared over the whole replay.
- **Command.** One element on `cmd` with its fields `proto`, `turnout`,
  `position`, `activate` and `all_off`. Each element counts; repetitions are
  not merged (that is `ProtocolMux`, outside this chain).
- **Expected commands of a record.** The table *CAP capture cases* lists for
  every record and each receiver the commands in order with their count. It
  is written when the captures are added, before any replay of the design,
  from two sources. The notes taken while recording
  (`tests/captures/README.md`) fix the set and order of the *actions*
  (turnout, button, short or long press, Stop/Go). The *independent decode*
  fixes the packets, their times and the counts. A command in the decode
  that no noted action explains, or a noted action without packets, is a
  disagreement: the record is not used until it is explained. A different
  number of copies of a noted command (as for turnout 257,
  `docs/protocols.md` 2.6, 5) is no disagreement; it is noted in the README.
- **Independent decode.** A script independent of `hdl/` and `tools/siggen/`,
  not written by a session that develops or tests the receivers, decodes
  every record:
  - DCC as for TC-DCC-22: half bits 52–64 µs ("1") and ≥ 90 µs ("0"), at
    least 10 sync bits, start bit, bytes with separator bits, end bit, XOR
    checksum.
  - MM: 18 pulses with a period of about 104 µs (accessory) whose short and
    long parts follow `docs/protocols.md` 3.1 and 3.4, positions and trits as
    in the MM conventions (*Decoding*), and the pair rule of D-045 item 4 for
    the count.
- **Counting.** `DccReceiver` gives one command per correct DCC basic
  accessory packet and one with `all_off` = 1 per DCC reset packet (D-012).
  `MmReceiver` gives one command per pair of equal consecutive packets
  (D-045 item 4): 4 for an MM command whose 8 packets lie inside the record;
  for a command cut by the start or end of the record with *k* complete
  packets inside, ⌊*k*/2⌋. An MM off packet gives an off command (`activate`
  = 0) for the first turnout of its MM address (D-014).
- **Inside the record.** A packet counts as inside only if the record goes on
  for at least 400 µs after the last edge of the packet; otherwise it is cut.
  (A receiver gives its command only some time after the last edge: DCC at
  the edge that ends the end bit, D-035; MM `MM_PAUSE_MIN_CYCLES` = 300 µs
  after the last pulse.) Cut commands are marked in the table.
- **Allowed errors.** None, unless the table lists the record, the receiver,
  a time window of at most 10 ms around the time given by the decode, the
  reason from the decode (for example a packet the decode shows as damaged)
  and the largest number of `error` strobes in that window. A command cut at
  the start of a record never gives an error (D-033). A signal in another
  format is never an error (D-033).

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-CAP-01 | Functions 1 and 10 and S4 over real traffic (ARCHITECTURE.md 8) | Each record `m14_*.csv` (M14: 10 s of operation with locomotives running and accessory commands as listed in the README; 18 records, together 3 minutes, D-047), replayed in full, once as captured and once inverted; one test per record and polarity | In both runs, for each receiver: (a) exactly the commands of the table *CAP capture cases* for this record, in this order and number, no other element on `cmd`; for a record whose list is empty (no accessory command) no element at all; (b) `DccReceiver`: one `packet_ok` per correct DCC packet of the decode inside the record, also locomotive packets if there are any; (c) no `error` strobe and no `diag` error event outside the windows the table allows, and inside them at most the number given | ARCHITECTURE.md 8 (several minutes of operation, run against both receivers); `docs/measurement_plan.md` M14; `docs/protocols.md` 2.4, 2.6, 3.4, 5; D-012; D-014; D-033 (items 2 and 3: long press; error only in a started packet, other formats); D-035; D-045 | `tests/integration/test_capture_replay.py` (integration, slow) |

#### CAP capture cases (TC-CAP-01)

Commands as (`proto`, `turnout`, `position`, `activate`, `all_off`), each
repeated as often as given; "none" means no element on `cmd` at all.
`turnout` is 0-based as in `interfaces.py`, with the MS2 turnout number in
parentheses: MS2 turnout *n* gives `turnout` *n* − 1 in both formats
(`docs/protocols.md` 2.4, 3.4; D-033 item 1 with `dcc_offset` = 0; D-045
item 3). Red is `position` 0, green 1.

- **DCC:** one command per basic accessory packet (D-012 for reset packets;
  none in M14). A short press is an activate command of 4 copies and a
  deactivate command of 2 copies (`docs/protocols.md` 2.6). A long press
  repeats the whole activate command while the button is held
  (`docs/protocols.md` 5): turnout 257 in `m14_dcc_03.csv` 4 times (16
  packets), turnout 254 in `m14_dcc_10.csv` 3 times (12 packets); the
  repeated commands are listed as one entry because they are equal and
  follow each other. Every DCC packet of M14 is a basic accessory packet,
  except the two idle packets `FF 00 FF` after Go in `m14_dcc_05.csv`
  (`packet_ok`, no command; `docs/protocols.md` 5). The column *DCC
  packets* gives the number of `packet_ok` strobes of `DccReceiver`
  (TC-CAP-01 (b)); there is no DCC locomotive packet in M14.
- **MM:** 8 packets per MS2 command give 4 commands (pair rule, D-045 item
  4). An off packet (position 9 = 0) names the first turnout of its MM
  address (D-014, D-045 item 3), so the off command after turnout 4, 3 or 2
  is that of turnout 1 (address 1), after turnout 99 that of turnout 97
  (address 25), after turnout 278 that of turnout 277 (address 70), and
  after turnouts 5, 9 and 257 that of the same turnout (first of its
  address). Its `position` is position 6 of the off packet, which the MS2
  keeps from the activate command (`docs/protocols.md` 3.4). A long press
  repeats the 8 packets while held: turnout 257 in `m14_mm_03.csv` and
  turnout 5 in `m14_mm_06.csv` 3 times (12 commands each), then one off
  command.
- **Cut commands:** none. Every packet of M14 lies inside its record (at
  least 400 µs before the end, and every MM command has all 8 packets in
  the record); the first packet of a record starts after 330 ms at the
  earliest.
- **Allowed errors:** none, for both receivers in every record and both
  polarities. The decode finds no damaged DCC packet (no started packet
  that breaks off, no wrong checksum) and no damaged MM packet (no packet
  whose pulse 1 is inside the D-045 windows and that then breaks off), and
  no two different MM packets within the copy gap.
- **Source.** Actions from `tests/captures/README.md` (as performed,
  confirmed by Prof. Keil on 2026-12-05). Packets, order and counts from the
  independent decode (area CAP, conventions; `tests/captures/decode_captures.py`,
  which no test imports) of each record, run once for
  each polarity of TC-CAP-01 (`Z` mapped as in the conventions, edge times
  rounded to 0.5 µs): both polarities give the same result. The decode was
  first checked against the captures with known content: it finds exactly
  the 194 DCC packets of TC-DCC-22 and the 472 MM accessory packets of
  `docs/protocols.md` 3.4 with the commands of the README entries of
  `m2_*`, `m7_*`, `m8_*` and `m9_*`, and nothing else in those files. Its
  result for M14 does not change when all half-bit and pulse windows are
  narrowed or widened by 2 µs. Measured in the M14 packets: DCC "1" halves
  57.5–60.0 µs, "0" halves 99.0–100.5 µs; MM pulse periods 103.0–104.0 µs,
  shorter parts 12.5–13.5 µs (all after rounding to 0.5 µs).
- **Approval.** Table approved by Prof. Keil on 2026-12-05.

| Record | Actions (`tests/captures/README.md`) | `DccReceiver` commands in order | `MmReceiver` commands in order | DCC packets (`packet_ok`) |
|---|---|---|---|---|
| `m14_dcc_01.csv` | turnout 1 red, turnout 1 green | (DCC, 0 (MS2 1), 0, 1, 0) × 4, (DCC, 0 (MS2 1), 0, 0, 0) × 2, (DCC, 0 (MS2 1), 1, 1, 0) × 4, (DCC, 0 (MS2 1), 1, 0, 0) × 2 | none | 12 |
| `m14_dcc_02.csv` | turnout 5 red, turnout 20 green | (DCC, 4 (MS2 5), 0, 1, 0) × 4, (DCC, 4 (MS2 5), 0, 0, 0) × 2, (DCC, 19 (MS2 20), 1, 1, 0) × 4, (DCC, 19 (MS2 20), 1, 0, 0) × 2 | none | 12 |
| `m14_dcc_03.csv` | turnout 257 red long, turnout 258 green | (DCC, 256 (MS2 257), 0, 1, 0) × 16, (DCC, 256 (MS2 257), 0, 0, 0) × 2, (DCC, 257 (MS2 258), 1, 1, 0) × 4, (DCC, 257 (MS2 258), 1, 0, 0) × 2 | none | 24 |
| `m14_dcc_04.csv` | turnout 2 red, about 0.5 s later turnout 3 green | (DCC, 1 (MS2 2), 0, 1, 0) × 4, (DCC, 1 (MS2 2), 0, 0, 0) × 2, (DCC, 2 (MS2 3), 1, 1, 0) × 4, (DCC, 2 (MS2 3), 1, 0, 0) × 2 | none | 12 |
| `m14_dcc_05.csv` | Stop, Go; two idle packets after Go | none | none | 2 |
| `m14_dcc_06.csv` | no turnout | none | none | 0 |
| `m14_dcc_07.csv` | turnout 8 red, turnout 9 red | (DCC, 7 (MS2 8), 0, 1, 0) × 4, (DCC, 7 (MS2 8), 0, 0, 0) × 2, (DCC, 8 (MS2 9), 0, 1, 0) × 4, (DCC, 8 (MS2 9), 0, 0, 0) × 2 | none | 12 |
| `m14_dcc_08.csv` | turnout 3 red, green, red | (DCC, 2 (MS2 3), 0, 1, 0) × 4, (DCC, 2 (MS2 3), 0, 0, 0) × 2, (DCC, 2 (MS2 3), 1, 1, 0) × 4, (DCC, 2 (MS2 3), 1, 0, 0) × 2, (DCC, 2 (MS2 3), 0, 1, 0) × 4, (DCC, 2 (MS2 3), 0, 0, 0) × 2 | none | 18 |
| `m14_dcc_09.csv` | no turnout | none | none | 0 |
| `m14_dcc_10.csv` | turnout 253 red, turnout 254 green long | (DCC, 252 (MS2 253), 0, 1, 0) × 4, (DCC, 252 (MS2 253), 0, 0, 0) × 2, (DCC, 253 (MS2 254), 1, 1, 0) × 12, (DCC, 253 (MS2 254), 1, 0, 0) × 2 | none | 20 |
| `m14_mm_01.csv` | turnout 1 red, turnout 1 green | none | (MM, 0 (MS2 1), 0, 1, 0) × 4, (MM, 0 (MS2 1), 0, 0, 0) × 4, (MM, 0 (MS2 1), 1, 1, 0) × 4, (MM, 0 (MS2 1), 1, 0, 0) × 4 | 0 |
| `m14_mm_02.csv` | turnout 4 red, turnout 99 green | none | (MM, 3 (MS2 4), 0, 1, 0) × 4, (MM, 0 (MS2 1), 0, 0, 0) × 4, (MM, 98 (MS2 99), 1, 1, 0) × 4, (MM, 96 (MS2 97), 1, 0, 0) × 4 | 0 |
| `m14_mm_03.csv` | turnout 257 red long, turnout 278 green | none | (MM, 256 (MS2 257), 0, 1, 0) × 12, (MM, 256 (MS2 257), 0, 0, 0) × 4, (MM, 277 (MS2 278), 1, 1, 0) × 4, (MM, 276 (MS2 277), 1, 0, 0) × 4 | 0 |
| `m14_mm_04.csv` | no turnout | none | none | 0 |
| `m14_mm_05.csv` | turnout 1 red, directly afterwards turnout 2 green | none | (MM, 0 (MS2 1), 0, 1, 0) × 4, (MM, 0 (MS2 1), 0, 0, 0) × 4, (MM, 1 (MS2 2), 1, 1, 0) × 4, (MM, 0 (MS2 1), 1, 0, 0) × 4 | 0 |
| `m14_mm_06.csv` | turnout 5 green long, turnout 9 red | none | (MM, 4 (MS2 5), 1, 1, 0) × 12, (MM, 4 (MS2 5), 1, 0, 0) × 4, (MM, 8 (MS2 9), 0, 1, 0) × 4, (MM, 8 (MS2 9), 0, 0, 0) × 4 | 0 |
| `m14_mm_07.csv` | turnout 3 red, green, red | none | (MM, 2 (MS2 3), 0, 1, 0) × 4, (MM, 0 (MS2 1), 0, 0, 0) × 4, (MM, 2 (MS2 3), 1, 1, 0) × 4, (MM, 0 (MS2 1), 1, 0, 0) × 4, (MM, 2 (MS2 3), 0, 1, 0) × 4, (MM, 0 (MS2 1), 0, 0, 0) × 4 | 0 |
| `m14_mm_08.csv` | no turnout | none | none | 0 |

Total: 112 DCC packets (110 basic accessory, 2 idle) in the 10 DCC records;
240 MM accessory packets (120 commands) in the 8 MM records. Each record
gives commands only on the receiver of its accessory protocol; the other
receiver gives no element on `cmd`.

### AREA – Local size estimate

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-AREA-01 | The estimate counts flip-flops, cells and latches correctly | (a) A test module that only stores a 5-bit input in a 5-bit register every clock cycle, alone and as submodule of a module without own logic. (b) A netlist with exactly one latch. (c) Yosys cell type names (Yosys calls its basic gates `$_…_`): flip-flops `$_DFF_P_` (plain), `$_DFF_PN0_` (asynchronous reset, as D-008 produces), `$_SDFFE_PP0P_` (synchronous reset and enable), `$_FF_`; latches `$_DLATCH_P_`, `$_DLATCHSR_PPP_`, `$_SR_PP_`; gate `$_AND_`; bookkeeping cell `$scopeinfo` | (a) 5 flip-flops and 5 cells in both cases (bookkeeping cells are not counted), no latches. (b) 1 latch; the tool ends with an error. (c) each type is classified as named; `$scopeinfo` is not a cell | Issue #22; definition of the test modules; review of PR #23 (m1–m3) | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-02 | The estimate covers the whole design | Run the estimate on all modules of `hdl/weichendekoder` | One entry each for the 12 modules of ARCHITECTURE.md 5.2 and for `Top`; no latches | Issue #22; ARCHITECTURE.md 5.2 | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-03 | Comparison with saved figures | Figures of two modules, compared with a baseline in which one module had 3 flip-flops and 10 cells fewer and the other module is missing | The table shows +3 and +10 for the first module and the full figures as change for the missing one; compared with an empty current set, the baseline module is listed as removed with −5 flip-flops and −20 cells | Issue #22; review of PR #23 (n2) | `tests/unit/test_area_estimate.py` (unit) |
| TC-AREA-04 | Ports with a struct or enum shape are kept | (a) A test module with a 5-bit input and an output of a `data.StructLayout` with two fields of 2 and 3 bits, which stores input bits 1–0 in the first field and bits 4–2 in the second every clock cycle (5 different stored bits); (b) a test module with an input of a `data.StructLayout` with two fields of 1 and 2 bits and an input of an enum shape of 2 bits, which stores all 5 input bits in a plain 5-bit output register every clock cycle | (a) and (b): the estimate reports 5 flip-flops; input and output ports of a struct or enum shape are ports of the netlist like plain signals | Issue #64 | `tests/unit/test_area_estimate.py` (unit) |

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
