# MS2 captures

Captures of the track signal recorded at the Märklin layout with a logic
analyser behind the optocoupler. They are the primary independent reference
for the receivers (ARCHITECTURE.md section 8).

Captures are never modified, only added. If the signal generator disagrees
with a capture, the capture wins.

## File format

- CSV with timestamp and level, sample rate at least 1 MHz
- Column layout: to be defined with the first capture
- File name: to be defined with the first capture

## Required set (by Tue 2026-12-01)

- DCC and MM, each for turnouts 1, 2, 4, 5, 8, 9 and one high number (e.g. 300),
  both buttons
- DCC and MM, each one capture of several minutes of operation with running
  locomotives and switching commands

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
