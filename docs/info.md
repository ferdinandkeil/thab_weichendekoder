<!-- Based on the Tiny Tapeout GF Verilog template (Apache-2.0); modified: project description. -->
<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

A turnout (accessory) decoder for Märklin model railways controlled by a Märklin Mobile Station 2 (MS2). It reads the track signal through an optocoupler, decodes DCC basic accessory packets (RCN-213) and Märklin-Motorola (MM) solenoid packets, and switches the solenoid coils of 8 turnouts (16 coils) of one address block.

The design runs at 2 MHz. Signal path:

1. **Input:** `ui[0]` is synchronised and filtered against short glitches. Both receivers work in either polarity of the optocoupler.
2. **Receivers:** the DCC receiver accepts only complete packets after a preamble of at least 10 one-bits and with a correct checksum. The MM receiver accepts only two equal copies of a packet. A faulty or incomplete packet never switches a coil. `uio[0]` (`MM_ENABLE`) switches MM reception on; DCC is always on.
3. **Repetition filter:** the MS2 repeats each command several times; a repetition within a configurable window (default 100 ms) is ignored.
4. **Address filter:** only commands for the 8 turnouts of the block set on `ui[7:2]` are taken. With `ui[1]` = 0, block *b* holds MS2 turnouts 8*b* + 1 to 8*b* + 8 (DCC and MM). With `ui[1]` = 1, the DCC turnout numbers are taken from the packet address without the MS2's offset of 4, so the block moves by 4 MS2 turnouts (block *b*: MS2 turnouts 8*b* − 3 to 8*b* + 4; block 0 holds MS2 turnouts 2045–2048 and 1–4). The MS2 sends MM turnouts 1–320 only, so blocks 40–63 work with DCC only. A DCC reset packet switches off the running coil.
5. **Coil sequencer:** at most one coil is on at any time. A coil stays on for the configured pulse length (default 250 ms). An off command for a turnout of the block ends the pulse early; the MS2 sends one when the button is released, about 250–420 ms after a short press, so pulses may be shorter than the setting. A hard limit of 1200 ms per pulse can neither be configured nor switched off.
6. **Outputs:** the 16 coil states go to two chained 74HCT595 shift registers (`uo[2:0]`), refreshed at least every millisecond. Coil *k* belongs to turnout *k* div 2 of the block, even *k* = round (red), odd *k* = straight (green). Coil 15 is shifted first; coil 0 ends at QA of the first 595, coil 15 at QH of the second (QH' of the first feeds SER of the second). The coils of the first two turnouts (coils 0–3) are also available directly on `uo[7:4]`.

**Safety.** While this design is selected on the Tiny Tapeout chip and clocked: no two coils are on at the same time, all coils are off after reset, faulty or incomplete packets never switch, a lost or disturbed track signal starts no new action, and each pulse ends at most 1200 ms after its start. If a new command for the same coil arrives right after its pulse ended, the two pulses can merge at the pins into one longer on time. The limit applies to each pulse, not to their sum: while a button is held, the MS2 repeats the command about every 0.75–0.96 s, and each repetition after the end of a pulse starts a new one. With a pulse length of about 750 ms or more the coil is then on for more than half of the time, and up to nearly all of it, for as long as the button is held, so use coils with end-position switch-off or keep the pulse length short. All times, including the hard limit, are counted in clock cycles: run the design at exactly 2 MHz and do not change the clock while the coil supply is on, because a slower clock lengthens every pulse and the limit in proportion, and the external watchdog switches off only when the clock falls below about 0.4 MHz. While reset is held or the clock stops, the chip cannot switch the 74HCT595 off, and with a stopped clock not the direct pins either; the 74HCT595 outputs are also undefined after power-up. These cases are covered only by the external watchdog (see below); with it a coil is on for at most about 1205 ms. Another selected Tiny Tapeout project drives the same pins, so keep the coil supply off while another project is selected or the selection changes.

**Status LED and debug pins.** The status LED (`uo[3]`) lights for at least 200 ms on every command received, for any address, by default; other modes show the active coil, correct packets or receive errors. `uio[3:1]` give one-cycle (500 ns) strobes for each decoded packet bit (DCC: not the preamble; MM: one per position, i.e. per two pulses), each correct packet and each receive error; observe them with a logic analyser at 4 MHz or more. `MM_ENABLE` = 1 switches the debug pins and LED modes 2 and 3 from the DCC to the MM receiver.

**Diagnostic UART.** `uio[4]` sends one text line per event at 19200 baud, 8N1 (idle high, also during reset). Every line has 9 characters: the source (`C` coil sequencer, `D` DCC receiver, `M` MM receiver), the event kind as one hex digit (0 command received, 1 checksum error, 2 framing error, 3 timing error, 4 coil switched off by the hard limit), a space, 16 data bits as four hex digits, CR LF. For a command the data bits are the turnout number (0-based, bits 10–0), the position (bit 11, 1 = green), activate (bit 12) and "all off" (bit 13, DCC reset packet); for kind 4 the coil number (bits 3–0); otherwise 0. Examples: `D0 1805` = DCC command, turnout 5 (MS2 turnout 6), green, on; `M0 0804` = MM off command (an MM off command always names the first turnout of its group of four and keeps the position, so releasing green on any of the turnouts 4–7 (MS2 turnouts 5–8) gives this line, releasing red gives `M0 0004`); `D1 0000` = DCC checksum error. A line takes 4.68 ms; events that arrive while a line is being sent are dropped. The UART only observes and never influences a coil.

**Configuration (optional).** Without configuration all defaults apply. A 24-bit word sent MSB first in SPI mode 0 on `uio[7:5]` (CS low, SCK at most 250 kHz, MOSI) changes them; it is evaluated when CS goes high. If the configuration is not used, keep CS (`uio[7]`) high. Bits 23–20 magic code `1101`, bits 19–13 pulse length in 10 ms (50–1000 ms), bits 12–7 repetition window in 10 ms (10–630 ms), bits 6–3 glitch filter in clock cycles (0–15), bits 2–1 LED mode (0 command, 1 coil, 2 packet, 3 error), bit 0 must be 0. A word with another length, a wrong magic code or bit 0 = 1 is discarded; a field outside its range takes its default.

## How to test

On the Tiny Tapeout demo board:

1. Select this project, set the clock to 2 MHz and release `rst_n`.
2. Connect the track signal of the MS2 track box through an optocoupler (3.3 V logic level) to `ui[0]` on the input PMOD, and keep DIP switch 1 off: on the demo board v3 each DIP switch connects its `ui` pin to 3.3 V through 1 kΩ. Never apply 5 V or track voltage to a pad.
3. Set the address block on `ui[7:2]` with DIP switches 3–8 (0 = MS2 turnouts 1–8) and leave `ui[1]` (DIP switch 2) and `uio[0]` at 0. The demo board has no pull-down resistors on these pins: a switch that is off leaves its pin open. Add external pull-downs of 10 kΩ on the input PMOD (a closed switch then still gives about 3.0 V); do not rely on the internal pull-downs of the RP2350, which can hold an open pin at about 2 V on some steppings (erratum RP2350-E9). An open pin can read as 1 and select a wrong block, so turnouts of another block switch. Drive `uio[0]` from the RP2350 as an output.
4. On the MS2, select DCC as accessory protocol (the MS2 uses MM by default) and switch a turnout of the block. The status LED lights, and `uo[7:4]` show the coils of the first two turnouts for the pulse length.
5. For MM: select MM as accessory protocol on the MS2 and set `uio[0]` = 1.
6. With two 74HCT595 on `uo[2:0]` all 16 coils can be observed.

The RP2350 on the demo board can send the configuration word on `uio[7:5]` and read the UART on `uio[4]`; its pins on `uio[4:1]`, on all `ui` pins and on all `uo` pins must stay inputs (it would otherwise drive against the track signal, the DIP switches or the coil outputs). With the solder jumpers of the demo board closed (as delivered), the 7-segment display shows the status LED on segment D and the direct coils on segments E, F, G and DP; segments A–C flicker with the shift register lines.

## External hardware

- Optocoupler for the track signal (3.3 V output). It must keep the pulse widths: the receivers accept DCC half bits of 52–64 µs ("1") and MM pulses from 8 µs. Use a fast type with logic output; a slow phototransistor type can distort the pulses beyond these limits. Not yet measured with an optocoupler.
- Two 74HCT595 shift registers with logic-level MOSFETs and freewheeling diodes for the coils (also for the direct pins `uo[7:4]`). Put a pull-down (e.g. 10–100 kΩ) from each MOSFET gate to GND: while /OE is inactive (watchdog off, and after power-up) the 595 outputs are high-impedance, and a floating gate can keep a coil on. The same applies to the drivers of the direct pins if they can be switched off. The MOSFETs on `uo[7:4]` get only 3.3 V at the gate and must be fully on at that voltage (R_DS(on) specified at 2.5 V or below).
- External watchdog: a retriggerable monoflop that triggers on the rising edge of `SR_LATCH`, is inactive after power-up, and enables /OE of the 595s and the drivers of the direct pins only while latch pulses arrive; 5 ms without a pulse switches all coil outputs off. `SR_LATCH` is a 3.3 V signal; a monoflop supplied from 5 V needs TTL-level inputs (e.g. 74HCT123, not 74HC123).
- DIP switches for address block, `DCC_OFFSET` and `MM_ENABLE`; status LED. These inputs are read without synchroniser: set them before switching on the track signal and change them only while no command is on the track.
