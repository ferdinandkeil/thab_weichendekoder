# Protocol knowledge

This document collects everything the design relies on about DCC, Märklin-Motorola
(MM) and the behaviour of the Märklin Mobile Station 2 (MS2). Every statement
names its source: a standard with section, or a capture in `tests/captures/`.
Anything without a source is listed under *Open questions* and must not be
assumed silently (CLAUDE.md, rule 5).

## 1. Sources

| Key | Document | Version / date | Notes |
|---|---|---|---|
| | NMRA S-9.1 (electrical standard) | | open: add version |
| | NMRA S-9.2 (communication standard) | | open: add version |
| | NMRA S-9.2.1 (extended packet formats, accessory packets) | | open: add version |
| | RCN-210 (DCC bit timing) | | open: add version |
| | RCN-213 (accessory decoder packets) | | open: add version |
| | MM protocol description | | open: no normative source identified yet |

## 2. DCC

### 2.1 Bit timing

To be filled in, with source.

### 2.2 Packet structure (preamble, bytes, checksum)

To be filled in, with source.

### 2.3 Basic accessory decoder packets

To be filled in, with source.

### 2.4 Packets the decoder must ignore (locomotive, idle, reset)

To be filled in, with source.

## 3. Märklin-Motorola (MM)

### 3.1 Bit timing and pulse widths

To be filled in, with source or capture.

### 3.2 Accessory (solenoid) packet format, bit order, pauses

To be filled in, with capture (open point O4).

## 4. MS2 behaviour

### 4.1 Turnout number to DCC address mapping

To be filled in, with capture (open point O3).

### 4.2 Turnout number to MM address mapping

To be filled in, with capture.

### 4.3 Packet repetition and timing between commands

To be filled in, with capture.

## 5. Open questions

| No. | Question | Status |
|---|---|---|
| O3 | Which turnout numbering does the MS2 use for DCC? | open, capture planned by Tue 2026-12-01 |
| O4 | Bit order and pause times of MM accessory packets | open, capture planned by Wed 2026-12-02 |
