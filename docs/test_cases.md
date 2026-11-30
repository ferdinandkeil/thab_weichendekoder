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
  phase defined in [RCN-210 2.3] (V(R) > V(L) in the first half bit); for MM it is
  terminal B positive with respect to 0 [Meyer digit_1]. The level at `ui_in[0]`
  behind the optocoupler is a separate mapping (TC-GEN-16).
- DCC bits are written MSB first as in [RCN-211 2]; "S" and "L" denote a short
  and a long MM pulse.
- MM coil index = coil number of [Meyer digit_5] minus 1 (0…7).
- MM statements come from secondary sources (`docs/protocols.md` 3); they are
  hypotheses until capture M8 confirms them. If a capture disagrees, the capture
  wins and these test cases are updated.
- The MM pulse durations 104 µs and 208 µs use Scorzoni's clock durations of
  13 µs and 26 µs, which are rounded: the baud rates given in the same section
  (76800 and 38400 Bd) give 104.167 µs and 208.333 µs per pulse, i.e. 1875 µs
  instead of 1872 µs per solenoid packet (0.16 %) [Scorzoni Definitions]. The
  generator uses the rounded values; capture M8 decides. Found by the
  independent derivation of the expected values (issue #19).

| ID | Requirement | Input | Expected result | Source | Test |
|---|---|---|---|---|---|
| TC-GEN-01 | DCC bit timing, nominal | Bits `1`, `0`, start level 1, default timing | Segments (1, 58000), (0, 58000), (1, 100000), (0, 100000) ns; every bit starts with the same level, so two consecutive zero crossings in the same direction separate the bits | [RCN-210 2, 2.1, 2.2, 5] (nominal half bits 58 µs and 100 µs) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-02 | DCC start polarity | As TC-GEN-01 with start level 0 | Same durations, every level inverted | [RCN-210 2] (decoder does not know the polarity of the first half), [RCN-210 2.3] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-03 | DCC half-bit durations at and outside the tolerance limits | Bits `1 1 0 0 1 0`, per-bit overrides: bit 0 halves (52000, 64000), bit 1 (51000, 65000), bit 2 (90000, 10000000), bit 3 (89000, 100000), bit 4 (58000, 64000) (asymmetric), bit 5 (100000, 9900000) (stretched second half) | Each overridden half has exactly the given duration and level; bits without override keep the nominal durations | [RCN-210 2.1, 2.2, 5] (decoder input limits 52–64 µs and 90–10000 µs, stretched "0") | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-04 | DCC packet framing and checksum | Data bytes `00110111`, `01100111`, 17 sync bits, checksum computed | Bit sequence `11111111111111111 0 00110111 0 01100111 0 01010000 1` | [RCN-211 2, Bild 1] (example: address 55, forward, speed step 14) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-05 | DCC number of sync bits | Data bytes as TC-GEN-04 with 9, 10, 12 and 17 sync bits | The sequence starts with exactly 9, 10, 12 or 17 `1` bits, followed by the packet start bit `0` | [RCN-211 2, item 1] (≥ 12 accepted, < 10 rejected, ≥ 17 sent) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-06 | DCC wrong checksum on request | Data bytes as TC-GEN-04, checksum given explicitly as `01010001` | The checksum byte in the sequence is `01010001`; XOR over all three bytes is not 0 | [RCN-211 2] (checksum rule; decoder must ignore on mismatch) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-07 | DCC packet without end bit | Data bytes as TC-GEN-04, end bit omitted | The sequence of TC-GEN-04 without its last `1` bit | [RCN-211 2, item 6] (end bit); ARCHITECTURE.md 7.2 (incomplete packet) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-08 | DCC basic accessory address encoding | Basic accessory packet for A10…A0 = 4, 5, 8, 255, 256, 259, 260, 511, 512, 2047, 0, 3, each with D and R in all four combinations | Bytes, linear column of the table: 4 → `1000-0001 1111-D00R`; 5 → `1000-0001 1111-D01R`; 8 → `1000-0010 1111-D00R`; 255 → `1011-1111 1111-D11R`; 256 → `1000-0000 1110-D00R`; 259 → `1000-0000 1110-D11R`; 260 → `1000-0001 1110-D00R`; 511 → `1011-1111 1110-D11R`; 512 → `1000-0000 1101-D00R`; 2047 → `1011-1111 1000-D11R`; 0 → `1000-0000 1111-D00R`; 3 → `1000-0000 1111-D11R` | [RCN-213 2.1] (both address tables) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-09 | DCC D and R bits | Basic accessory packet A = 4 with (D, R) = (1, 0) and (0, 1) | Bytes `1000-0001 1111-1000` and `1000-0001 1111-0001`; checksums `0111-1001` and `0111-0000` | [RCN-213 2.1] (D = byte 2 bit 3, R = byte 2 bit 0); [RCN-211 2] (checksum) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-10 | DCC extended accessory packet (ignore case) | Extended accessory packet A = 4, data `0000-0000` | Bytes `1000-0001 0111-0001 0000-0000` | [RCN-213 2.2] (first extended address 4 = `1000-0001 0111-0001`) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-11 | DCC idle and reset packets (ignore and reset cases) | Idle packet and reset packet with computed checksum | Idle: `0 11111111 0 00000000 0 11111111 1` after the sync bits; reset: `0 00000000 0 00000000 0 00000000 1` after the sync bits | [RCN-211 4.1, 4.2] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-12 | DCC invalid generator input | Basic accessory packet with A = −1 or 2048, D or R = 2; data byte 256 | The generator raises an error instead of producing a signal | [RCN-213 2.1] (11-bit address, one-bit D and R); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-13 | Glitch insertion | Waveform of TC-GEN-01, glitch at 20000 ns with width 2000 ns; second glitch across the edge at 58000 ns (start 57000 ns, width 2000 ns) | Level inverted exactly in [20000, 22000) and [57000, 59000); unchanged elsewhere; total duration unchanged | ARCHITECTURE.md 7.2 (interference pulses); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-14 | Truncation | Waveform of TC-GEN-01 truncated at 150000 ns | Segments (1, 58000), (0, 58000), (1, 34000); total duration 150000 ns | ARCHITECTURE.md 7.2 (aborted packet); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-15 | Edge list | Waveform (1, 58000), (0, 58000), (0, 100000), (1, 100000), start time 0 | Edge list (0, 1), (58000, 0), (216000, 1); end time 316000; integer nanoseconds; adjacent segments with the same level merged | Issue #19 (output format) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-16 | Mapping to the input pin | Waveform of TC-GEN-01 mapped with "active low" | Every level inverted, all times unchanged; mapping with "active high" leaves it unchanged | ARCHITECTURE.md 5.3 (`ui_in[0]` active low; to be confirmed by capture M11); issue #19 | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-20 | MM pulse shapes (secondary) | One long and one short pulse at solenoid rate and at locomotive rate | Solenoid: long = (1, 91000), (0, 13000); short = (1, 13000), (0, 91000). Locomotive: long = (1, 182000), (0, 26000); short = (1, 26000), (0, 182000) | [Scorzoni Definitions] (pulse 8 clocks of 13 µs / 26 µs; long high for 7, short for 1 clock, high part first) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-21 | MM polarity at rest (secondary) | Solenoid double packet, any content | The level before the first pulse, in the pauses and after the last pulse is 0; every pulse starts with level 1 | [Meyer digit_1] (terminal B at about −15 V at rest, +15 V during a pulse) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-22 | MM trits (secondary) | Trits `0`, `1`, open | `0` → S S; `1` → L L; open → L S | [Meyer digit_1]; [Scorzoni Definitions] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-23 | MM address trits (secondary) | Address values 34, 0 and 80 | 34 → trits 1, open, 0, 1 (pulses L L, L S, S S, L L); 0 → 0, 0, 0, 0; 80 → open, open, open, open | [Scorzoni "Address part"] (example 34 = 1·27 + 0·9 + 2·3 + 1·1, sent with the lowest digit first, open = 2) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-24 | MM solenoid packet layout (secondary) | Solenoid packet address 34, coil index 1, enable 1; coil index 6, enable 0 | Positions 1–9: 1, open, 0, 1, 0, 1, 0, 0, 1 → pulses `LL LS SS LL SS LL SS SS LL`; coil index 6 sets positions 6, 7, 8 to 0, 1, 1 and position 9 to 0 | [Meyer digit_2, digit_5 table "Weichenspulenauswahl"]; [Scorzoni "About the trits"] | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-25 | MM packet duration (secondary) | One solenoid packet and one locomotive packet | 18 pulses; durations 1872000 ns and 3744000 ns | [Scorzoni Definitions] (104 µs / 208 µs per pulse, 18 pulses per packet) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-26 | MM double packet (secondary) | Solenoid packet of TC-GEN-24, pauses t1 = 600000 ns, t2 = 2000000 ns | Packet, level 0 for t1, identical packet, level 0 for t2; total duration 2 · 1872000 + 600000 + 2000000 ns. The generator has no default for t1 and t2: they are open until capture M8 | [Scorzoni Definitions] ("double packet"); `docs/protocols.md` 3.3 (pause values not known for MS2 solenoid packets) | `tests/unit/test_siggen.py` (unit) |
| TC-GEN-27 | MM invalid generator input | Address −1 or 81, coil index 8, enable 2, trit value 3 | The generator raises an error instead of producing a signal | [Scorzoni "Address part"] (81 addresses); [Meyer digit_5] (8 coils); issue #19 | `tests/unit/test_siggen.py` (unit) |
