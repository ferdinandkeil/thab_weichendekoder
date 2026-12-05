# Measurement plan – MS2 captures at the track

Step-by-step plan for the captures M1–M14 (`docs/protocols.md`, section 7).
The captures are recorded **at the track with an oscilloscope**, not behind an
optocoupler (D-028). Only the edge list derived from each capture goes into the
repository. The raw oscilloscope files are kept locally, outside the
repository, until the submission on Mon 07.12. (2.4).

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
| The keyboard offers accessory addresses 1–320, "320 Adressen (MM oder DCC)". Each keyboard page holds 16 addresses. Shift + knob selects quickly. | Turnout *n* is on keyboard page ⌈*n*/16⌉. | [MS2] p. 4, 12, 13 |
| Märklin's turnout decoder 74461 can be set to MM addresses 1–256 for the Control Unit 6021 / Central Station 1, or 1–320 for Central Station 2/3 and Mobile Station 2. | The MS2 sends MM turnouts beyond 256, which the older sources do not cover (`docs/protocols.md` 3.2). M8 includes 257 and 320. | [74461] p. 5 |
| The 74461 accepts at most 20 V eff. on the digital circuit. | The track voltage is expected below about ±20 V, within the 10:1 probe and 5 V/div setting. | [74461] p. 4 |
| A turnout is switched with the two buttons below its symbol ("Schalten"). | Which button is red (round/diverging) and which is green (straight) is not stated in [MS2]. Check it on the display symbol at the start of the session and record it. | [MS2] p. 13 |
| The manual has no setting for a switching time. | How long the MS2 keeps a coil on, and whether it sends an off command, can only be measured (M2, M9). | [MS2] (no entry) |
| Operation with track box 60113/60116 and power supply DC 18 V; track connections B (centre conductor) and 0 (rails). | Measure between B and 0. | [MS2] p. 4 |
| The software version is shown under Setup → MS2 Information. | Record it for every capture session. | [MS2] p. 20 |

## 2. Setup

### 2.1 Equipment

- MS2 with track box 60113/60116 and the original DC 18 V power supply.
- A short piece of track. Use no locomotive and no other decoder unless a
  step asks for one, so that the MS2 sends only what the step needs.
- Oscilloscope Rigol MHO98 with 10:1 probes, and the ground cable supplied
  with it.

### 2.2 Connection and earthing

**Safety first.** The MHO98 is a non-isolated oscilloscope:
- the ground of every input is connected to its chassis and to USB;
- over its Type-C power supply it is **not** earthed;
- the supplied ground cable must connect it to earth **before** anything else
  is connected;
- a probe's ground lead must not be connected to a point that carries a
  voltage against earth [MHO98 1.1].

The track signal is bipolar between B and 0. It is therefore very likely that
the track box drives both through an output bridge, so that rail 0 itself
switches between the track box's supply potentials. This is derived, not
stated in [MS2].

1. **Earth the oscilloscope** with the supplied ground cable before
   connecting any probe [MHO98 1.1].
2. **Choose one connection** depending on the equipment and the earthing on
   site. The choice is made at the layout; record it in every capture
   description:

   | Connection | When allowed | Converter |
   |---|---|---|
   | **A – differential probe** between B and 0 | always; the cleanest method. Its input range must cover the track voltage (about ±20 V) plus the common-mode voltage | `--channel CH1` |
   | **B – two probes, CH1 − CH2**: CH1 tip on B, CH2 tip on 0, both ground clips on the oscilloscope's ground terminal only, not on the track | always safe; the track is connected to earth only through the 10 MΩ of the probes. The track circuit then floats, and a switch-mode supply can put a 50 Hz common-mode voltage of tens of volts on it. **Clipping check required** (step 4). Files are twice as large, and at most 250 Mpts are available with two channels [MHO98 7.4] | `--diff CH1 CH2` |
   | **C – one probe**, tip on B, ground clip on rail 0 | only if the whole track circuit is isolated from earth: the track box supply carries the class II symbol (double square) and has no earth contact, **and** nothing else earthed is connected to the layout or the MS2 (no PC, programmer or second power supply) | `--channel CH1` |

3. **For C only:** with the track box running and before clipping on, measure
   the DC and AC voltage between rail 0 and the oscilloscope's ground terminal
   with a multimeter.
   - Do **not** measure current: if the circuit is not isolated, that would
     short the track box output through the meter.
   - A steady voltage of the order of the track voltage means the circuit is
     earthed somewhere: **do not use C**.
   - A floating circuit can also show a small, unsteady "phantom" voltage
     through capacitive coupling.
   - **If in doubt, use A or B.**
4. **For B only, clipping check:** a clipped channel makes the difference
   wrong without any visible sign in the edge list.
   1. Look at CH1 and CH2 **each on its own** with a coarse scale, for example
      20 V/div, for a few seconds.
   2. Note the highest and lowest voltage of each channel.
   3. Choose the smallest V/div at which both channels stay fully on the
      screen, with margin.
   4. If no setting shows both channels without clipping, use connection A.
   5. Record the V/div in the capture description.

   After each conversion, compare the `range_CH1_v` and `range_CH2_v`
   metadata with the screen range. A value at the edge of the screen means
   the channel clipped, and the capture must be repeated.

Level convention: positive voltage B against 0 = level 1. This is the same
convention as the signal generator (`tools/siggen/waveform.py`). MM depends on
the polarity, so the probe on B must be the one whose channel is used (CH1),
and channel invert must be off (2.3).

### 2.3 Oscilloscope settings (all captures)

| Setting | Value |
|---|---|
| Channels | A and C: **only CH1 on**, so up to 500 Mpts are available. B: **CH1 and CH2 on**, up to 250 Mpts [MHO98 7.4] |
| CH1 (and CH2) | DC coupling, **Invert off**, offset 0 V. Probe ratio: 10X for the passive probes (B, C); for a differential probe (A) its own ratio. 5 V/div for A and C; for B the V/div from the clipping check (2.2, step 4) |
| Memory depth | **50 Mpts** for all captures, M14 included (M14 in pieces of 10 s, see its row) [MHO98 7.4] |
| Roll | **OFF** in the Horizontal menu. With "Auto" the instrument rolls at 50 ms/div and slower, and the trigger is not used [MHO98 7.6] |
| Time base | chosen so that the record covers the length given per measurement; then read the sample rate in the acquisition label ("A" icon) and check that it is **≥ 4 MSa/s**, preferably 10 MSa/s. Memory depth ≥ sample rate × time base × number of divisions [MHO98 7.4] |
| Acquisition | normal, no averaging, no high-resolution mode |
| Trigger | edge, CH1, rising, level 0 V, sweep **Single** |
| Horizontal position | trigger at the left edge of the record (about 5 %) |

With Roll OFF and a time base of 200 ms/div or slower, the MHO98 works in
**slow sweep mode** [MHO98 7.6]. The guide does not say whether the sample rate
and memory depth are kept there. **Dry run during setup,** for each record length used in the plan (4 s,
6 s and, for M14, 10 s):
1. Set up one capture of that length.
2. Save it as `.bin`.
3. Check that the sample rate in the acquisition label is at least 4 MSa/s and
   that the converter reports the expected number of samples.

If the sample rate drops below 4 MSa/s, use the longest time base below
200 ms/div instead, which gives about 1 s per record:
- Repeat the action in several records until it is covered.
- For M2 and M9, use a long press of about 0.7 s, so that the press and the
  release fit into one record. Record that in the description.
- For M14, record several shorter pieces.

The track signal changes all the time, so the trigger fires immediately after
**Single** is pressed. The procedure is therefore always:

1. Press **Single**.
2. Immediately afterwards, carry out the action at the MS2.
3. The oscilloscope stops at the end of the record.

With 50 Mpts, a record of 4–6 s gives 8–12 MSa/s. With 500 Mpts, a record of
about 100 s gives 5 MSa/s (with 250 Mpts about 50 s). Never go below 4 MSa/s. Record the sample rate
actually used.

### 2.4 Export and conversion

Export in the oscilloscope's **binary waveform format** (`.bin`), not CSV:
- A CSV export of tens of millions of points takes minutes per file on the
  oscilloscope and produces files of about 1 GB.
- The binary format stores the voltages as 32-bit floating-point values,
  4 bytes per point, with the time axis in its header [MHO98 23.2.4].

1. **Once, at the start of the session (reference for the converter):**
   *Done for the session on 2026-12-02: the reference export was cut from
   its first record, which was saved as `.bin` and as CSV (D-029). The steps
   below remain the procedure if the reference export has to be replaced.*
   1. Record a short capture of about 1 ms (a few thousand points).
   2. Export **this same record twice**: once as `.bin` and once as CSV,
      both with all memory points.
   3. Send both files to the converter session. The test of
      `tools/capture_to_edges.py` (TC-CONV-06) checks that the binary reader
      gives exactly the values of the CSV (issue #25).
   4. The pair is committed as a test fixture, with the serial number in the
      `.bin` header replaced by zeros (D-028). The measured values stay
      unchanged.
   5. **No capture is converted for a pull request before TC-CONV-06
      passes.**
2. **For every capture:** Storage → Save → Save Wave, data source
   **"Memory"** (not "Screen"), format **`*.bin`**, to the USB stick
   [MHO98 23.2.2]. Only "Memory" saves all points.
   - The `.bin` file holds 32-bit floating-point values, 4 bytes per point
     [MHO98 23.2.4].
   - A 50-Mpts capture is therefore about 200 MB.
   - Use a USB stick with enough free space, formatted with exFAT or NTFS if
     possible.
3. Convert it into the edge list, the capture file in the repository:
   `python tools/capture_to_edges.py <file>.bin tests/captures/<name>.csv`.
   - Connection A or C: `--channel CH1` (the default); connection B:
     `--diff CH1 CH2`.
   - The default hysteresis is ±3 V; change it only with `--hysteresis` and
     record the value in the description.
   - Times without track voltage (longer than 20 µs inside the hysteresis
     band) appear as level `Z`. This applies to RailCom cutouts, pauses and
     power failures (M6, M12).
   - A 50-Mpts file takes a few seconds.
4. **Keep every raw file** locally, outside the repository, until the
   submission on Mon 07.12. Delete it only after that (D-028). Until then, a
   conversion can be repeated if the converter has to be corrected.

### 2.5 File names and description

File name: `m<no>_<format>_<detail>.csv` in `tests/captures/`, for example:

- `m1_dcc_t0005_green.csv` for M1, DCC, turnout 5, green button
- `m3_dcc_t0001_red_repeat.csv`
- `m8_mm_t0256_red.csv`

For every file, add an entry to `tests/captures/README.md` using the template
there. The template asks for, among others:

- the sample rate and memory depth actually used,
- the connection (A, B or C from 2.2),
- the converter settings (hysteresis, `--channel` or `--diff`),
- the timing of the button press: short or long.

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
| M2 | Turnout 1: Single, **long press** red (about 2 s); then the same with a short press | 6 s | `m2_dcc_t0001_red_long.csv`, `…_short.csv` | does the MS2 send D = 0, and when; how long are D = 1 packets sent (Q2, `CoilSequencer`); repetitions for `REPEAT_WINDOW_MS` (D-018) |
| M3 | Turnout 1: Single, press green once, wait | 4 s | `m3_dcc_t0001_green_repeat.csv` | number and spacing of the repetitions → `REPEAT_WINDOW_MS` (D-018) |
| M3b | Turnout 1 red, then turnout 2 red within about 0.5 s | 4 s | `m3_dcc_t0001_t0002_interleave.csv` | are the repetitions of two commands interleaved? (D-018, open point) |
| M4 | No action; idle signal only | 1 s | `m4_dcc_idle.csv` | half-bit durations at the track (B against 0), both polarities. The optocoupler part follows later (D-028) |
| M5 | Contained in M1 and M4; no extra capture | – | – | number of sync bits (Q3) |
| M6 | Contained in M4 and M14; gaps and a RailCom cutout appear as level `Z` in the edge list | – | – | pauses that must not count as errors |
| M7 | Contained in M4 (idle) and M14 (locomotive packets); additionally: Single, then press **Stop** and **Go** at the MS2 | 4 s | `m7_dcc_stop_go.csv` | which packets the MS2 sends besides accessory commands (reset?) |
| M12 | Single, then switch off the power supply of the track box | 2 s | `m12_power_off.csv` | the track signal when power fails (S5); the end appears as level `Z` |

### 3.2 MM block (accessory protocol: MM)

| No. | Steps at the MS2 | Record length | Files | Answers |
|---|---|---|---|---|
| M8 | For each turnout 1, 2, 4, 5, 8, 9, 256, 257, 320: Single, press **red**; repeat with **green** | 4 s | `m8_mm_t<nnnn>_<red/green>.csv` (18 files) | O4 (bit order, pulse widths, pauses t1/t2); MM numbering into groups of 4 (D-025, D-014); what is sent above 256; repetitions for `REPEAT_WINDOW_MS` (D-018) |
| M9 | Turnout 1: Single, **long press** red; then a short press | 6 s | `m9_mm_t0001_red_long.csv`, `…_short.csv` | is an off packet (enable = 0) sent, and when (Q5, `CoilSequencer`); repetitions for `REPEAT_WINDOW_MS` (D-018) |
| M9b | Turnout 1 red, then turnout 2 green within about 0.5 s | 4 s | `m9_mm_t0001_t0002.csv` | the MM off and switch-over behaviour within one MM address (Q5, D-015) |
| M4-MM | No action; signal without commands | 1 s | `m4_mm_idle.csv` | what the track carries in MM mode without commands |

### 3.3 With locomotives (only if available)

| No. | Steps | Record length | Files | Answers |
|---|---|---|---|---|
| M10 | One locomotive with a **DCC** decoder running, accessory protocol **MM**: switch turnout 1 red and green. Then the opposite: an MM locomotive with accessory protocol DCC | 4 s each | `m10_dcc_loco_mm_acc.csv`, `m10_mm_loco_dcc_acc.csv` | switching between formats without a pause |
| M13 | One **mfx** locomotive running, no accessory command | 1 s | `m13_mfx_loco.csv` | mfx bit times and the pauses around embedded commands (`docs/protocols.md` 4) |
| M14 | Normal operation: locomotives running, accessory commands as given per record (issue #68); 50 Mpts at 5 MSa/s, 10 s per record; 18 records (10 DCC, 8 MM), together 3 minutes. Note for every record which locomotives ran (format) and what was pressed. Shorter pieces than first planned (100 s): a 100-s record is about 2 GB, more than fits comfortably in the internal memory and takes long to fetch; the replay is split into pieces of about 10 s anyway | 10 s each | `m14_<format>_<nn>.csv` | long capture tests (ARCHITECTURE.md 8; TC-CAP-01) |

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
     follows the documented binary format. Done for the session on
     2026-12-02 (D-029); needed again only if the reference export has to
     be replaced
2. **DCC block:** about 30 files, roughly 1 hour.
3. **MM block:** about 22 files, roughly 45 min. M8 is the most urgent,
   because the MM decision on Thu 03.12. depends on it.
4. **Locomotive captures:** if locomotives are available.

## 5. Open points

- Whether slow sweep mode keeps the sample rate and memory depth is not
  stated in [MHO98] 7.6; the dry run in 2.3 checks it.
- *Settled (D-029):* the MHO98 manual does not state the byte order of the
  `.bin` file, and it lists the waveform header as 140 bytes although its
  fields add up to 128 bytes [MHO98 23.2.4]. The first MS2 record
  (2026-12-02) showed:
  - the file is little-endian: the file size field matches the real size,
    and all 50 000 000 values match the oscilloscope's CSV;
  - the header size field in the file reads 140 bytes; the converter reads
    the header sizes from the file.

  TC-CONV-06 checks this against the reference export.
- Whether the power supply of the track box is isolated from protective
  earth is not stated in [MS2]. Ensure it with the check in 2.2.
