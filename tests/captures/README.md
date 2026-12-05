# MS2 captures

Captures of the track signal recorded at the Märklin layout with an
oscilloscope at the track, between centre conductor B and rails 0 (D-028).
They are the primary independent reference for the receivers
(ARCHITECTURE.md section 8). The procedure is in `docs/measurement_plan.md`.

Captures are never modified, only added. If the signal generator disagrees
with a capture, the capture wins.

## File format

- CSV with timestamp and level, sample rate at least 4 MHz (ARCHITECTURE.md 8, D-025);
  **recommended ≥ 4 MHz**, so that the DCC tolerance limits of a few µs can be
  resolved (`docs/protocols.md` 2.1 and 7)
- Each file is an **edge list** produced by `tools/capture_to_edges.py` from the
  oscilloscope's binary export (`.bin`). Time is in integer ns and level 1 means B positive
  against 0, the same convention as the signal generator.
- **Edge list format:**
  - Lines starting with `#` hold metadata: source file name, oscilloscope
    model (without serial number), channel or channel difference, sample
    interval, number of samples, hysteresis, minimum duration of `Z`, the
    lowest and highest voltage of each channel used (`range_<channel>_v`, to
    check for clipping) and converter version.
  - Levels: `1` means the voltage is above +H, `0` below −H (H =
    hysteresis). `Z` means no voltage: the voltage stays inside the band
    −H…+H for at least 20 µs, for example in a cutout or after a power
    failure.
  - Then follows the header line `time_ns,level`.
  - The first row is time 0, at the first sample, with the starting level.
    This is the level of the first sample outside the hysteresis band, or
    `Z` if the capture starts without voltage.
  - Then comes one row per edge, with times rounded to whole ns:
    - **Between 0 and 1:** the level changes only when the voltage leaves
      the hysteresis band on the other side. The edge time is the 0 V
      crossing before that (zero crossings as in RCN-210 2.2), linearly
      interpolated between the two samples around it. If there is a run of
      samples that are exactly 0 V, the edge is in the middle of the run.
    - **To and from `Z`:** a `Z` row is at the first sample inside the band,
      and the next row is at the first sample outside it again.
    - Every replay of a capture in a test must handle the three levels `0`,
      `1` and `Z`.
  - The last row repeats the last level and gives the end of the capture,
    which is the number of samples × the sample interval.
- The raw oscilloscope files are kept locally, outside the repository, until
  the submission on Mon 07.12. (D-028).
- File name: `m<no>_<format>_<detail>.csv`, see `docs/measurement_plan.md` 2.5

## Required set (by Tue 2026-12-01)

- DCC and MM, each for turnouts 1, 2, 4, 5, 8, 9 and one high number (e.g. 300),
  both buttons (ARCHITECTURE.md 8)
  - MM: turnouts 1, 2, 4, 5, 8, 9, 256, 257 and 320; the MS2 addresses MM
    turnouts 1–320 (`docs/protocols.md` 3.2)
- **DCC only: in addition turnouts 253, 254, 255, 256 and 257**: only these distinguish the
  linear from the non-linear DCC address convention; 300 gives the same packet in
  both (`docs/protocols.md` 2.4)
- Normal operation with running locomotives and switching commands (M14):
  18 records of 10 s, 10 with DCC and 8 with MM accessory commands, together
  3 minutes (D-047)

The full list of measurements and the question each one answers is in
`docs/protocols.md`, section 7 (M1–M14).

## Independent decode

`decode_captures.py` in this folder decodes edge lists independently of the
design (`docs/test_cases.md`, area CAP, *Independent decode*): DCC packets,
MM accessory packets with the pair rule of D-045, cut and damaged packets,
once for each replay polarity of TC-CAP-01. It reads only the edge lists and
uses no code from `hdl/`, `tools/` or other tests. It is an evaluation tool,
not a test: no test imports it, and pytest does not collect it. It was used
to derive the table *CAP capture cases* of `docs/test_cases.md`; the tests
of TC-CAP-01 take their expected values only from that table. Placed here
with the approval of Prof. Keil (2026-12-05) as a reading of D-048.

Usage: `python3 tests/captures/decode_captures.py [-v] tests/captures/m14_*.csv`

## Capture descriptions

One entry per capture file, using this template:

```
### <file name>

- Date:
- Setup: (MS2 software version, track box, oscilloscope, connection A/B/C
  from `docs/measurement_plan.md` 2.2, sample rate and memory depth actually
  used)
- Conversion: (converter version, hysteresis, `--channel` or `--diff`)
- MS2 settings: (protocol, address range, other relevant settings)
- Action: (turnout number as shown on the MS2, button red/green, format DCC/MM,
  short or long press, anything else happening on the track)
- Notes:
```

Three sessions so far. Common to all: Märklin MS2 with track box, Rigol MHO98
(model only; serial number not recorded here), connection A from
`docs/measurement_plan.md` 2.2 (differential probe between B and 0 on CH1,
probe factor 20; 10 V/div on 2026-12-02 and 2026-12-03, not noted on
2026-12-05), memory depth 50 Mpts, converted in the
devcontainer with `tools/capture_to_edges.py --channel CH1` (default
hysteresis ±3 V).

- **2026-12-02:** two records, started by hand (`RigolDS10`, `RigolDS20`).
  MS2 software version 5.6 (read on 2026-12-03; confirmed by Prof. Keil to be
  the same on 2026-12-02).
- **2026-12-03:** records taken with a step-by-step assistant that remote-
  controls the oscilloscope (measurement folder outside the repository):
  single trigger on the track signal, trigger point 5 % from the left edge,
  then the action at the MS2. MS2 software version 5.6.
  - **Deviation from `docs/measurement_plan.md` 3:** red and green of one
    turnout are in one file (`_red_green`, about 1 s apart) instead of two
    files, and records are 5 s (0.5 s/div) instead of 4 s. Decided by
    Prof. Keil on 2026-12-03, because it was not possible to see on site
    whether a separate record contained the command.
  - **Further deviations from `docs/measurement_plan.md`, not decided in
    advance:** M2 and M9 were recorded as 10 s at 5 MSa/s (1 s/div) instead
    of 6 s at preferably 10 MSa/s; CH1 was set to 10 V/div instead of the
    5 V/div of plan 2.3 for connection A. Neither affects the data: every
    record has at least 5 MSa/s (≥ 4 MSa/s required), and the voltage ranges
    of about ±19 V are far from the ±50 V the setting can show, so nothing
    is clipped.
  - Not recorded: turnout 3 (not in the plan); M14 (long operation) and the
    optocoupler measurements (deferred, D-028).
- **2026-12-05:** M14, normal operation (D-047): 18 records of 10 s at
  5 MSa/s (1 s/div), 10 with accessory protocol DCC (`m14_dcc_01` …
  `m14_dcc_10`) and 8 with MM (`m14_mm_01` … `m14_mm_08`), taken with the
  same assistant (`assistent_m14.py`, same trigger setting). MS2 software
  version 5.6.
  - **Locomotives:** following the measurement step, all available
    locomotives (mfx and MM) were running at medium speed throughout, with
    occasional changes of speed or of a locomotive function; which
    locomotives actually ran was not noted. No DCC locomotive was on the
    track: the records contain no DCC locomotive packet.
  - **Actions:** the planned action was announced by the assistant at the
    start of each record. In five records the second turnout announced
    could not be reached at the MS2 within the 10 s, so a turnout that could
    be reached quickly was pressed instead (`m14_dcc_02`, `m14_dcc_03`,
    `m14_dcc_04`, `m14_mm_02`, `m14_mm_03`); in `m14_mm_01` the second
    press came a little earlier than planned. The actions given below are
    the ones actually performed, confirmed by Prof. Keil on 2026-12-05.
    `m14_dcc_03` is the second attempt; the first was discarded.
  - Each record was decoded independently of the design with
    `decode_captures.py` (section *Independent decode* above); every noted action has its packets and
    every accessory packet is explained by a noted action. The expected
    commands are in the table *CAP capture cases* of `docs/test_cases.md`.

The analysis of these captures is in `docs/protocols.md` (sections 2–5).

### m8_mm_t0001_sequence.csv

- Date: 2026-12-02
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 50 MSa/s, 50 Mpts, 1 s record; raw file `RigolDS10.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.6947 … 19.0893 V
- MS2 settings: accessory protocol MM; an mfx locomotive registered and standing
- Action: turnout 1, red and green buttons, several short presses; the exact order was not noted (MM)
- Notes: record not triggered on the accessory command (the MS2 sends packets all the time, so a trigger on the track signal fires at once); contains the end of one command and further commands of turnout 1 (see `docs/protocols.md` 3). Converted from `RigolDS10.bin`, the record from which the reference export was cut (D-029)

### m8_mm_t0002_sequence.csv

- Date: 2026-12-02
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 50 MSa/s, 50 Mpts, 1 s record; raw file `RigolDS20.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.7813 … 19.1973 V
- MS2 settings: accessory protocol MM; an mfx locomotive registered and standing
- Action: turnout 2, red and green buttons, several short presses; the exact order was not noted (MM)
- Notes: record not triggered on the accessory command (the MS2 sends packets all the time, so a trigger on the track signal fires at once); converted from `RigolDS20.bin`

### m1_dcc_t0001_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0001_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.2547 … 18.68 V
- MS2 settings: accessory protocol DCC
- Action: turnout 1: red, short press; about 1 s pause; green, short press (DCC)
- Notes: **only the green command is contained** (red press missed or before the record); red for turnout 1 is in `m2_dcc_t0001_red_short.csv` and `m3_dcc_t0001_t0002_interleave.csv`. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0002_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0002_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1467 … 18.852 V
- MS2 settings: accessory protocol DCC
- Action: turnout 2: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0004_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0004_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.3413 … 18.9173 V
- MS2 settings: accessory protocol DCC
- Action: turnout 4: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0005_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0005_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1467 … 18.896 V
- MS2 settings: accessory protocol DCC
- Action: turnout 5: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0008_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0008_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1467 … 18.7453 V
- MS2 settings: accessory protocol DCC
- Action: turnout 8: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0009_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0009_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.212 … 18.8307 V
- MS2 settings: accessory protocol DCC
- Action: turnout 9: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0253_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0253_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1907 … 18.788 V
- MS2 settings: accessory protocol DCC
- Action: turnout 253: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0254_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0254_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.2547 … 18.8093 V
- MS2 settings: accessory protocol DCC
- Action: turnout 254: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0255_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0255_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.852 V
- MS2 settings: accessory protocol DCC
- Action: turnout 255: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0256_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0256_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.0827 … 18.7453 V
- MS2 settings: accessory protocol DCC
- Action: turnout 256: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0257_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0257_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.212 … 18.7667 V
- MS2 settings: accessory protocol DCC
- Action: turnout 257: red, short press; about 1 s pause; green, short press (DCC)
- Notes: the green press gave the activate command ×4, directly followed by the deactivate command ×4 (first copies 28 ms apart), and the deactivate command ×2 again 271 ms after the first activate copy (see `docs/protocols.md` 5). Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m1_dcc_t0300_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m1_dcc_t0300_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.212 … 18.788 V
- MS2 settings: accessory protocol DCC
- Action: turnout 300: red, short press; about 1 s pause; green, short press (DCC)
- Notes: as expected: activate and deactivate commands for red and for green. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m2_dcc_t0001_red_long.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m2_dcc_t0001_red_long_b.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1467 … 18.7453 V
- MS2 settings: accessory protocol DCC
- Action: turnout 1: red, long press (held about 2 s), then released (DCC)
- Notes: second attempt (raw file name ends in `_b`); the first attempt contained no accessory command and was discarded. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m2_dcc_t0001_red_short.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m2_dcc_t0001_red_short.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.212 … 18.8307 V
- MS2 settings: accessory protocol DCC
- Action: turnout 1: red, short press, then wait (DCC)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m3_dcc_t0001_green_repeat.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m3_dcc_t0001_green_repeat.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1907 … 18.9387 V
- MS2 settings: accessory protocol DCC
- Action: turnout 1: green, one short press, then wait (DCC)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m3_dcc_t0001_t0002_interleave.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m3_dcc_t0001_t0002_interleave.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.788 V
- MS2 settings: accessory protocol DCC
- Action: turnout 1 red, then within about 0.5 s turnout 2 red, short presses (DCC)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m4_dcc_idle.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 50 MSa/s, 50 Mpts, 1 s record; raw file `m4_dcc_idle.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.788 V
- MS2 settings: accessory protocol DCC
- Action: no action
- Notes: no DCC packet contained (see `docs/protocols.md` 5). Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m7_dcc_stop_go.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m7_dcc_stop_go.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.7227 V
- MS2 settings: accessory protocol DCC
- Action: Stop at the MS2, about 1 s pause, Go
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m12_power_off.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 25 MSa/s, 50 Mpts, 2 s record; raw file `m12_power_off.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.0827 … 18.788 V
- MS2 settings: accessory protocol DCC
- Action: power supply of the track box switched off (and on again after the record)
- Notes: the track voltage disappears twice (see `docs/protocols.md` 5). Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0001_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0001_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.6213 … 19.0253 V
- MS2 settings: accessory protocol MM
- Action: turnout 1: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0002_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0002_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.2547 … 18.9387 V
- MS2 settings: accessory protocol MM
- Action: turnout 2: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0004_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0004_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.2333 … 18.8307 V
- MS2 settings: accessory protocol MM
- Action: turnout 4: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0005_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0005_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.104 … 18.788 V
- MS2 settings: accessory protocol MM
- Action: turnout 5: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0008_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0008_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.852 V
- MS2 settings: accessory protocol MM
- Action: turnout 8: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0009_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0009_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.8093 V
- MS2 settings: accessory protocol MM
- Action: turnout 9: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0256_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0256_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.8093 V
- MS2 settings: accessory protocol MM
- Action: turnout 256: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0257_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0257_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.2547 … 18.96 V
- MS2 settings: accessory protocol MM
- Action: turnout 257: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m8_mm_t0320_red_green.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m8_mm_t0320_red_green.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.852 V
- MS2 settings: accessory protocol MM
- Action: turnout 320: red, short press; about 1 s pause; green, short press (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m9_mm_t0001_red_long.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m9_mm_t0001_red_long.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.2547 … 19.132 V
- MS2 settings: accessory protocol MM
- Action: turnout 1: red, long press (held about 2 s), then released (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m9_mm_t0001_red_short.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m9_mm_t0001_red_short.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.384 … 19.0027 V
- MS2 settings: accessory protocol MM
- Action: turnout 1: red, short press, then wait (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m9_mm_t0001_t0002.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m9_mm_t0001_t0002.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.4267 … 19.0893 V
- MS2 settings: accessory protocol MM
- Action: turnout 1 red, then within about 0.5 s turnout 2 green, short presses (MM)
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m4_mm_idle.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 50 MSa/s, 50 Mpts, 1 s record; raw file `m4_mm_idle.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.1253 … 18.788 V
- MS2 settings: accessory protocol MM
- Action: no action
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m13_mfx_loco.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 50 MSa/s, 50 Mpts, 1 s record; raw file `m13_mfx_loco_b.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.9747 … 18.68 V
- MS2 settings: accessory protocol MM; an mfx locomotive running according to the measurement step; **whether it actually ran is not known**; the signal shows nothing that would confirm it
- Action: no switching, the mfx locomotive running
- Notes: second attempt (raw file name ends in `_b`); the first attempt was discarded. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m10_dcc_loco_mm_acc.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m10_dcc_loco_mm_acc.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -19.0387 … 18.7227 V
- MS2 settings: accessory protocol MM; **no DCC locomotive on the track** (Prof. Keil, 2026-12-03), so only the MM accessory part of M10 was recorded
- Action: turnout 1: red, about 1 s pause, green (MM accessory); length of the presses not recorded
- Notes: contains no DCC packet, as expected without a DCC locomotive. Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m10_mm_loco_dcc_acc.csv

- Date: 2026-12-03
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 10 MSa/s, 50 Mpts, 5 s record; raw file `m10_mm_loco_dcc_acc.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.996 … 18.8093 V
- MS2 settings: accessory protocol DCC; a locomotive with MM decoder running according to the measurement step; **whether it actually ran is not known** (MM locomotive packets are in every capture, with or without a running locomotive)
- Action: turnout 1: red, about 1 s pause, green (DCC accessory); length of the presses not recorded
- Notes: – Record triggered on the track signal and started before the action (assistant `assistent.py`, measurement folder outside the repository).

### m14_dcc_01.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_01.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.6733 … 18.7013 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 1: red, short press at once; after about 4 s turnout 1 green, short press (DCC)
- Notes: as planned. Decode: turnout 1 red activate ×4 (from 1539 ms) and deactivate ×2, green activate ×4 (from 6416 ms) and deactivate ×2; 12 DCC packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_02.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_02.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.6587 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 5: red, short press at once; then turnout 20 green, short press (DCC)
- Notes: **deviates from the plan** (turnout 256 green): turnout 256 could not be reached at the MS2 within the 10 s, so turnout 20 was pressed instead; actual action confirmed by Prof. Keil on 2026-12-05. Decode: turnout 5 red activate ×4 (from 1118 ms) and deactivate ×2, turnout 20 green activate ×4 (from 7123 ms) and deactivate ×2; 12 DCC packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_03.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_03_b.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5227 … 18.7667 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 257: red, long press (held about 2 s) at once; after about 5 s turnout 258 green, short press (DCC)
- Notes: second attempt (raw file name ends in `_b`); the first attempt (planned: turnout 300 green, not reachable within the 10 s) was discarded; actual action confirmed by Prof. Keil on 2026-12-05. Decode: turnout 257 red activate ×4 sent four times while held (from 513, 1252, 2164 and 3123 ms), deactivate ×2 (3601 ms), turnout 258 green activate ×4 (from 8318 ms) and deactivate ×2; 24 DCC packets. Turnout 257 gave the regular 4 and 2 copies here (compare `m1_dcc_t0257_red_green.csv`, `docs/protocols.md` 5). Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_04.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_04.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.7453 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 2: red at once; about 0.5 s later turnout 3 green (DCC)
- Notes: **deviates from the plan** (turnout 9 green): turnout 9 could not be reached at the MS2 in time, so turnout 3 was pressed; actual action confirmed by Prof. Keil on 2026-12-05. Decode: turnout 2 red activate ×4 (from 1641 ms) and deactivate ×2, then turnout 3 green activate ×4 (from 2128 ms) and deactivate ×2, not interleaved; 12 DCC packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_05.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_05.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.608 … 18.7667 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: after about 2 s Stop at the MS2, then Go; no turnout (DCC)
- Notes: track voltage off (`Z`) from 2740.6 ms to 6452.0 ms (3.7 s); two DCC idle packets `FF 00 FF` after Go (6456 and 6462 ms), as in `m7_dcc_stop_go.csv`; no accessory command. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_06.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_06.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.544 … 18.7227 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: no turnout; only locomotives running (DCC)
- Notes: no DCC packet contained. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_07.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_07.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.608 … 18.7227 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 8: red, short press at once; after about 3 s turnout 9 red, short press (DCC; block boundary)
- Notes: as planned. Decode: turnout 8 red activate ×4 (from 1294 ms) and deactivate ×2, turnout 9 red activate ×4 (from 4163 ms) and deactivate ×2; 12 DCC packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_08.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_08.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.7227 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 3: red, short press at once; after about 1 s green, short press; after about 1 s red again, short press (DCC)
- Notes: as planned. Decode: turnout 3 red (from 1130 ms), green (from 2515 ms), red (from 4141 ms), each activate ×4 and deactivate ×2; 18 DCC packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_09.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_09.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.608 … 18.68 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: no turnout; only locomotives running (DCC)
- Notes: no DCC packet contained. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_dcc_10.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_dcc_10.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.6293 … 18.7227 V
- MS2 settings: accessory protocol DCC; locomotives running (see the session paragraph above)
- Action: turnout 253: red, short press at once; after about 4 s turnout 254 green, long press (held about 2 s) (DCC)
- Notes: as planned. Decode: turnout 253 red activate ×4 (from 466 ms) and deactivate ×2, turnout 254 green activate ×4 sent three times while held (from 5120, 5898 and 6859 ms) and deactivate ×2 (7175 ms); 20 DCC packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_01.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_01.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.652 … 18.7453 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: turnout 1: red, short press at once; after about 3 s turnout 1 green, short press (MM)
- Notes: the second press came a little earlier than the planned 4 s (noted during the session). Decode: turnout 1 red on (from 1427 ms) and off, green on (from 4712 ms) and off, 8 packets each; 32 MM accessory packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_02.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_02.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.7227 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: turnout 4: red, short press at once; then turnout 99 green, short press (MM)
- Notes: **deviates from the plan** (turnout 320 green): turnout 320 could not be reached at the MS2 within the 10 s, so turnout 99 was pressed; actual action confirmed by Prof. Keil on 2026-12-05. Decode: turnout 4 red on (from 705 ms) and off packets of address 1, turnout 99 green on (from 8140 ms) and off packets of address 25, 8 packets each; 32 MM accessory packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_03.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_03.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.608 … 18.8093 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: turnout 257: red, long press (held about 2 s) at once; then turnout 278 green, short press (MM)
- Notes: **deviates from the plan** (turnout 8 green): turnout 8 could not be reached at the MS2 in time, so turnout 278 was pressed; actual action confirmed by Prof. Keil on 2026-12-05. Decode: turnout 257 red on sent three times while held (from 724, 1476 and 2442 ms), off packets of address 65 (3152 ms), turnout 278 green on (from 8306 ms) and off packets of address 70, 8 packets each; 48 MM accessory packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_04.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_04.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.608 … 18.8307 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: no turnout; only locomotives running (MM)
- Notes: no MM accessory packet contained. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_05.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_05.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.716 … 18.8093 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: turnout 1: red at once; directly afterwards (within about 0.5 s) turnout 2 green (MM; same MM address)
- Notes: as planned. Decode: turnout 1 red on (from 732 ms) and off (995 ms), turnout 2 green on (from 1038 ms) and off (1310 ms), 8 packets each, not interleaved; 32 MM accessory packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_06.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_06.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.7667 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: turnout 5: green, long press (held about 2 s) at once; after about 4 s turnout 9 red, short press (MM)
- Notes: as planned. Decode: turnout 5 green on sent three times while held (from 588, 1330 and 2288 ms), off (2999 ms), turnout 9 red on (from 6545 ms) and off, 8 packets each; 48 MM accessory packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_07.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_07.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.788 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: turnout 3: red, short press at once; after about 1 s green, short press; after about 1 s red again, short press (MM)
- Notes: as planned. Decode: turnout 3 red (from 331 ms), green (from 2333 ms), red (from 4109 ms), each on and off packets of address 1, 8 packets each; 48 MM accessory packets. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).

### m14_mm_08.csv

- Date: 2026-12-05
- Setup: MS2 with track box; MS2 software 5.6; Rigol MHO98, connection A (differential probe between B and 0 on CH1); 5 MSa/s, 50 Mpts, 10 s record; raw file `m14_mm_08.bin`
- Conversion: converter version 3, hysteresis ±3 V, `--channel CH1`; voltage range -18.5653 … 18.7453 V
- MS2 settings: accessory protocol MM; locomotives running (see the session paragraph above)
- Action: no turnout; only locomotives running (MM)
- Notes: no MM accessory packet contained. Record triggered on the track signal and started before the action (assistant `assistent_m14.py`, measurement folder outside the repository).
