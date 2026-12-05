<!-- Based on the Tiny Tapeout GF Verilog template (Apache-2.0); modified: project description. -->
<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

A turnout (accessory) decoder for Märklin model railways controlled by a Märklin Mobile Station 2 (MS2). It reads the track signal through an optocoupler, decodes DCC basic accessory packets (RCN-213) and, if the Märklin-Motorola (MM) receiver is included, MM accessory packets, and switches the solenoid coils of 8 turnouts (16 coils) of one address block.

The design runs at 2 MHz. Signal path:

1. **Input:** `ui[0]` is synchronised and filtered against short glitches. Both receivers work in either polarity of the optocoupler.
2. **Receivers:** the DCC receiver accepts only complete packets with at least 10 sync bits and a correct checksum. The MM receiver accepts only two equal copies of a packet. A faulty or incomplete packet never switches a coil.
3. **Repetition filter:** the MS2 repeats each command several times; a repetition within a configurable window (default 100 ms) is ignored.
4. **Address filter:** only commands for the 8 turnouts of the block set on `ui[7:2]` are taken (block *b*: MS2 turnouts 8*b* + 1 to 8*b* + 8). A DCC reset packet switches everything off.
5. **Coil sequencer:** at most one coil is on at any time. A coil stays on for the configured pulse length (default 250 ms) and never longer than a hard limit of 1200 ms, which cannot be configured or switched off.
6. **Outputs:** the 16 coil states go to two chained 74HCT595 shift registers (`uo[2:0]`), refreshed at least every millisecond. The coils of the first two turnouts are also available directly on `uo[7:4]`.

Safety: no two coils are ever on at the same time, no coil is on longer than 1200 ms, all coils are off after reset, faulty packets never switch, and a lost track signal never starts a new action. While reset is held or the clock stops, the chip cannot switch the 74HCT595 off: an external watchdog on `SR_LATCH` must disable the coil outputs when latch pulses stop for 5 ms.

The status LED (`uo[3]`) flashes for 200 ms on every command by default; other modes show correct packets, receive errors or the active coil. `uio[3:1]` give one-cycle debug strobes for each decoded bit, each correct packet and each receive error. If the diagnostic UART is included, `uio[4]` sends one text line per event at 19200 baud, 8N1.

**Configuration (optional):** without configuration all defaults apply. A 24-bit word sent MSB first in SPI mode 0 on `uio[7:5]` (CS low, SCK, MOSI) changes them: bits 23–20 magic code `1101`, bits 19–13 pulse length in 10 ms (50–1000 ms), bits 12–7 repetition window in 10 ms (10–630 ms), bits 6–3 glitch filter in clock cycles (0–15), bits 2–1 LED mode (0 command, 1 coil, 2 packet, 3 error), bit 0 must be 0. Words with another length or a wrong magic code are ignored; an invalid field takes its default.

## How to test

On the Tiny Tapeout demo board, with the clock set to 2 MHz:

1. Connect the track signal of the MS2 track box through an optocoupler (3.3 V logic level) to `ui[0]`. Never apply 5 V or track voltage to a pad.
2. Set the address block on `ui[7:2]` (0 = MS2 turnouts 1–8) and leave `ui[1]` at 0.
3. Switch a turnout of the block on the MS2. The status LED flashes, `uio[2]` pulses for each correct packet, and `uo[7:4]` show the coils of the first two turnouts for the pulse length.
4. For MM: select MM as accessory protocol on the MS2 and set `uio[0]` = 1 (if the MM receiver is included).
5. With two 74HCT595 on `uo[2:0]` all 16 coils can be observed (QA of the first 595 = coil 0, round of the first turnout).

The RP2350 on the demo board can send the configuration word on `uio[7:5]` and read the UART on `uio[4]`; its pins on `uio[4:1]` must stay inputs.

## External hardware

Optocoupler for the track signal (3.3 V output), two 74HCT595 shift registers with logic-level MOSFETs and freewheeling diodes for the coils, an external watchdog (retriggerable monoflop on `SR_LATCH`, about 5 ms) that enables the coil drivers only while latch pulses arrive, DIP switches for address block and DCC offset, status LED. Keep the coil supply off while another Tiny Tapeout project is selected or the selection changes.
