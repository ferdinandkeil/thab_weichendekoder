<!-- Based on the Tiny Tapeout GF Verilog template (Apache-2.0); modified: project description. -->
<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

Preliminary text (placeholder design, issue #1); the full description follows with the final design.

Turnout (accessory) decoder for Märklin model railways. It receives DCC (and optionally Märklin-Motorola) accessory commands from the track signal and drives the solenoid coils of 8 turnouts through two chained 74HCT595 shift registers.

The current placeholder keeps all coil and shift register outputs at 0, configures all bidirectional pins as inputs and passes the track input `ui_in[0]` through two flip-flops to the status LED `uo_out[3]`.

## How to test

Placeholder design: apply a clock, release `rst_n`, and toggle `ui_in[0]`. The status LED `uo_out[3]` follows it after two clock cycles; all other outputs stay 0.

## External hardware

Optocoupler for the track signal, two 74HCT595 shift registers with logic-level MOSFETs and freewheeling diodes, DIP switches for address block and options, status LED, UART header.
