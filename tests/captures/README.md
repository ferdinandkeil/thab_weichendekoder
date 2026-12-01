# MS2 captures

Captures of the track signal recorded at the Märklin layout with a logic
analyser behind the optocoupler. They are the primary independent reference
for the receivers (ARCHITECTURE.md section 8).

Captures are never modified, only added. If the signal generator disagrees
with a capture, the capture wins.

## File format

- CSV with timestamp and level, sample rate at least 4 MHz (ARCHITECTURE.md 8, D-025);
  **recommended ≥ 4 MHz**, so that the DCC tolerance limits of a few µs can be
  resolved (`docs/protocols.md` 2.1 and 7)
- Column layout: to be defined with the first capture
- File name: to be defined with the first capture

## Required set (by Tue 2026-12-01)

- DCC and MM, each for turnouts 1, 2, 4, 5, 8, 9 and one high number (e.g. 300),
  both buttons (ARCHITECTURE.md 8)
  - MM reaches only turnouts 1–256 (`docs/protocols.md` 3.2); for MM the highest
    capture is turnout 256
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
- Setup: (MS2 firmware, track box, optocoupler circuit, logic analyser, sample rate)
- MS2 settings: (protocol, address range, other relevant settings)
- Action: (turnout number as shown on the MS2, button red/green, format DCC/MM,
  anything else happening on the track)
- Notes:
```

No captures yet.
