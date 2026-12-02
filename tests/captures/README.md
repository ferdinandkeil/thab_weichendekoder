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
- DCC and MM, each one capture of several minutes of operation with running
  locomotives and switching commands

The full list of measurements and the question each one answers is in
`docs/protocols.md`, section 7 (M1–M14).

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

No captures yet.
