# Measurement plan – MS2 captures at the track

Step-by-step plan for the captures M1–M14 (`docs/protocols.md`, section 7).
The captures are recorded **at the track with an oscilloscope**, not behind an
optocoupler (D-028). Only the edge list derived from each capture goes into the
repository; the raw oscilloscope data is not kept.

References:

- **[MS2]**: Märklin, *Bedienungsanleitung Mobile Station 2 (Version 3.121
  oder höher)*, 60653/60657/66950/66955, document 335842/1126/Sc8Ef. Page
  numbers refer to the German part. The manual is not stored in the
  repository.
- **[MHO98]**: Rigol, *MHO98 User Guide* (English edition titled "MHO98用户手册");
  section numbers as printed. Not stored in the repository.
- **[74461]**: Märklin, *Einbau-Digital-Decoder 74461*, operating instructions;
  page numbers of the German part. Not stored in the repository.
- `docs/protocols.md` for the protocol background and the open questions.

## 1. What the MS2 manual tells us

| Fact | Consequence for the plan | Source |
|---|---|---|
| The accessory protocol is one global setting, MM or DCC. The factory default is MM. It is independent of the locomotive protocol. | All DCC accessory captures form one block and all MM accessory captures another. In M10, MM and DCC accessories cannot be mixed; only accessories in one format plus a locomotive in another. | [MS2] p. 12 |
| The keyboard offers accessory addresses 1–320, in MM as well as DCC. Each keyboard page holds 16 addresses. Shift + knob selects quickly. | Turnout *n* is on keyboard page ⌈*n*/16⌉. | [MS2] p. 4, 12, 13 |
| Märklin's turnout decoder 74461 can be set to MM addresses 1–256 for the Control Unit 6021 / Central Station 1, or 1–320 for Central Station 2/3 and Mobile Station 2. | The MS2 sends MM turnouts beyond 256, which the older sources do not cover (`docs/protocols.md` 3.2). M8 includes 257 and 320. | [74461] p. 5 |
| The 74461 accepts at most 20 V eff. on the digital circuit. | The track voltage is expected below about ±20 V, within the 10:1 probe and 5 V/div setting. | [74461] p. 4 |
| A turnout is switched with the two buttons below its symbol. | "red" = left button (round/diverging), "green" = right button (straight). Check on the display and record it. | [MS2] p. 13 |
| The manual has no setting for a switching time. | How long the MS2 keeps a coil on, and whether it sends an off command, can only be measured (M2, M9). | [MS2] (no entry) |
| Operation with track box 60113/60116 and power supply DC 18 V; track connections B (centre conductor) and 0 (rails). | Measure between B and 0. | [MS2] p. 4 |
| The software version is shown under Setup → MS2 Information. | Record it for every capture session. | [MS2] p. 20 |

## 2. Setup

### 2.1 Equipment

- MS2 with track box 60113/60116 and the original DC 18 V power supply.
- A short piece of track. Use no locomotive and no other decoder unless a
  step asks for one, so that the MS2 sends only what the step needs.
- Oscilloscope Rigol MHO98 with a 10:1 probe on CH1.

### 2.2 Connection and earthing

The oscilloscope's ground clip is connected to protective earth. Before
connecting it:

1. The track box must be powered **only** from its own power supply. Check
   that nothing else that is earthed is connected to the layout or the MS2:
   no PC, no programmer and no second power supply.
2. Probe tip to **B** (centre conductor), ground clip to **0** (rails).
3. Only if one of the points in 1 cannot be ensured, use a differential probe
   instead.

Level convention: positive voltage B against 0 = level 1. This is the same
convention as the signal generator (`tools/siggen/waveform.py`). Record the
connection in the capture description; MM depends on the polarity.

### 2.3 Oscilloscope settings (all captures)

| Setting | Value |
|---|---|
| Channels | **only CH1 on** (all others off), so the full memory of 500 Mpts is available [MHO98 7.4] |
| CH1 | DC coupling, probe 10:1, 5 V/div, offset 0 V |
| Memory depth | **50 Mpts** for all captures except M14; **500 Mpts** for M14 [MHO98 7.4] |
| Time base | chosen so that the record covers the length given per measurement; then read the sample rate in the acquisition label ("A" icon) and check that it is **≥ 4 MSa/s**, preferably 10 MSa/s. Memory depth ≥ sample rate × time base × number of divisions [MHO98 7.4] |
| Acquisition | normal, no averaging, no high-resolution mode |
| Trigger | edge, CH1, rising, level 0 V, sweep **Single** |
| Horizontal position | trigger at the left edge of the record (about 5 %) |

The track signal changes all the time, so the trigger fires immediately after
**Single** is pressed. The procedure is therefore always:

1. Press **Single**.
2. Immediately afterwards, carry out the action at the MS2.
3. The oscilloscope stops at the end of the record.

With 50 Mpts, a record of 4–6 s gives 8–12 MSa/s. With 500 Mpts, a record of
about 100 s gives 5 MSa/s. Never go below 4 MSa/s. Record the sample rate
actually used.

### 2.4 Export and conversion

Export in the oscilloscope's **binary waveform format** (`.bin`), not CSV. A
CSV export of tens of millions of points takes minutes per file on the
oscilloscope and produces files of about 1 GB; the binary format holds the raw
ADC values with scale, offset and sample rate in its header, at 1–2 bytes per
point.

1. **Once, at the start of the session (reference for the converter):**
   1. Record a short capture of about 1 ms (a few thousand points).
   2. Export **this same record twice**: once as `.bin` and once as CSV,
      both with all memory points.
   3. Send both files to the converter session. The test of
      `tools/capture_to_edges.py` checks that the binary reader gives exactly
      the values of the CSV (issue #25).
2. **For every capture:** Storage → Save → Save Wave, data source
   **"Memory"** (not "Screen"), format **`*.bin`**, to the USB stick
   [MHO98 23.2.2]. Only "Memory" saves all points.
   - The `.bin` file holds 32-bit floating-point values, 4 bytes per point
     [MHO98 23.2.4].
   - A 50-Mpts capture is therefore about 200 MB, and a 500-Mpts capture
     (M14) about 2 GB.
   - Use a USB stick with enough free space, formatted with exFAT or NTFS if
     possible.
3. Convert it into the edge list, the capture file in the repository:
   `python tools/capture_to_edges.py <file>.bin tests/captures/<name>.csv`.
   - The default hysteresis is ±3 V; change it only with `--hysteresis` and
     record the value in the description.
   - A 50-Mpts file takes a few seconds.
4. Delete the raw file once the capture's pull request is merged; it is not
   kept (D-028).

### 2.5 File names and description

File name: `m<no>_<format>_<detail>.csv` in `tests/captures/`, for example:

- `m1_dcc_t0005_green.csv` for M1, DCC, turnout 5, green button
- `m3_dcc_t0001_red_repeat.csv`
- `m8_mm_t0256_red.csv`

For every file, add an entry to `tests/captures/README.md` using the template
there. Add to the template:

- the sample rate and memory depth actually used,
- the probe connection (tip to B, clip to 0),
- the converter settings (thresholds and hysteresis),
- the timing of the button press: press and release, or a long press.

Record the MS2 software version once per session.

## 3. Measurements

Do the DCC block first, then switch the accessory protocol and do the MM
block. Before each block, set the accessory protocol:
**Shift + Setup → Magnetartikelprotokoll → DCC or MM** ([MS2] p. 12).

"Press" means a short press of about 0.2 s. "Long press" means about 2 s.

### 3.1 DCC block (accessory protocol: DCC)

| No. | Steps at the MS2 | Record length | Files | Answers |
|---|---|---|---|---|
| M1 | For each turnout 1, 2, 4, 5, 8, 9, 253, 254, 255, 256, 257, 300: select it, Single, press **red**; repeat with **green** | 4 s | `m1_dcc_t<nnnn>_<red/green>.csv` (24 files) | O3, linear vs. non-linear numbering (`docs/protocols.md` 2.4), meaning of the R bit |
| M2 | Turnout 1: Single, **long press** red (about 2 s); then the same with a short press | 6 s | `m2_dcc_t0001_red_long.csv`, `…_short.csv` | does the MS2 send D = 0, and when; how long are D = 1 packets sent (Q2, `CoilSequencer`) |
| M3 | Turnout 1: Single, press green once, wait | 4 s | `m3_dcc_t0001_green_repeat.csv` | number and spacing of the repetitions → `REPEAT_WINDOW_MS` (D-018) |
| M3b | Turnout 1 red, then turnout 2 red within about 0.5 s | 4 s | `m3_dcc_t0001_t0002_interleave.csv` | are the repetitions of two commands interleaved? (D-018, open point) |
| M4 | No action; idle signal only | 1 s | `m4_dcc_idle.csv` | half-bit durations at the track (B against 0), both polarities. The optocoupler part follows later (D-028) |
| M5 | Contained in M1 and M4; no extra capture | – | – | number of sync bits (Q3) |
| M6 | Contained in M4 and M14; check for gaps or a RailCom cutout | – | – | pauses that must not count as errors |
| M7 | Contained in M4 (idle) and M14 (locomotive packets); additionally: Single, then press **Stop** and **Go** at the MS2 | 4 s | `m7_dcc_stop_go.csv` | which packets the MS2 sends besides accessory commands (reset?) |
| M12 | Single, then switch off the power supply of the track box | 2 s | `m12_power_off.csv` | the track signal when power fails (S5) |

### 3.2 MM block (accessory protocol: MM)

| No. | Steps at the MS2 | Record length | Files | Answers |
|---|---|---|---|---|
| M8 | For each turnout 1, 2, 4, 5, 8, 9, 256, 257, 320: Single, press **red**; repeat with **green** | 4 s | `m8_mm_t<nnnn>_<red/green>.csv` (18 files) | O4 (bit order, pulse widths, pauses t1/t2); MM numbering into groups of 4 (D-025, D-014); what is sent above 256 |
| M9 | Turnout 1: Single, **long press** red; then a short press | 6 s | `m9_mm_t0001_red_long.csv`, `…_short.csv` | is an off packet (enable = 0) sent, and when (Q5, `CoilSequencer`) |
| M9b | Turnout 1 red, then turnout 2 green within about 0.5 s | 4 s | `m9_mm_t0001_t0002.csv` | the MM off and switch-over behaviour within one MM address (Q5, D-015) |
| M4-MM | No action; signal without commands | 1 s | `m4_mm_idle.csv` | what the track carries in MM mode without commands |

### 3.3 With locomotives (only if available)

| No. | Steps | Record length | Files | Answers |
|---|---|---|---|---|
| M10 | One locomotive with a **DCC** decoder running, accessory protocol **MM**: switch turnout 1 red and green. Then the opposite: an MM locomotive with accessory protocol DCC | 4 s each | `m10_dcc_loco_mm_acc.csv`, `m10_mm_loco_dcc_acc.csv` | switching between formats without a pause |
| M13 | One **mfx** locomotive running, no accessory command | 1 s | `m13_mfx_loco.csv` | mfx bit times and the pauses around embedded commands (`docs/protocols.md` 4) |
| M14 | Normal operation: locomotives running, switch several turnouts; 500 Mpts at 5 MSa/s, about 100 s per record; repeat to cover several minutes | about 100 s | `m14_<format>_<n>.csv` | long capture tests (ARCHITECTURE.md 8) |

### 3.4 Deferred

| No. | Why deferred |
|---|---|
| M4 (optocoupler part) | delay and asymmetry of the optocoupler; needs the optocoupler (D-028) |
| M11 | levels and polarity at the optocoupler output; needs the optocoupler (D-028) |

## 4. Order of work and time

1. **Setup and check (about 15 min):**
   - earthing check (2.2)
   - record the MS2 version
   - a first test capture
   - the reference export (2.4, step 1): one short record as `.bin` and as
     CSV, sent to the converter session together with the MHO98 user manual
     (PDF, kept outside the repository), so that `tools/capture_to_edges.py`
     follows the documented binary format
2. **DCC block:** about 30 files, roughly 1 hour.
3. **MM block:** about 22 files, roughly 45 min. M8 is the most urgent,
   because the MM decision on Thu 03.12. depends on it.
4. **Locomotive captures:** if locomotives are available.

## 5. Open points

- The MHO98 manual does not state the byte order of the `.bin` file, and it
  lists the waveform header as 140 bytes although its fields add up to
  128 bytes [MHO98 23.2.4]. The converter reads the header sizes from the
  file and is checked against the reference export (2.4, step 1; issue #25).
- Whether the power supply of the track box is isolated from protective
  earth is not stated in [MS2]. Ensure it with the check in 2.2.
