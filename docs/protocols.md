# Protocol knowledge

This document collects everything the design relies on about DCC, Märklin-Motorola
(MM), mfx and the behaviour of the Märklin Mobile Station 2 (MS2). Every statement
names its source in square brackets: a standard with section, a secondary source,
or a capture in `tests/captures/`. Statements from secondary sources are marked
**(secondary)** and are hypotheses until a capture confirms them. Anything without
a source is listed under *Open questions* and must not be assumed silently
(CLAUDE.md, rule 5).

Status 2026-11-29: DCC from standards; MM and mfx from secondary sources only;
MS2 behaviour not yet measured. 2026-11-30: statements used by the test signal
generator added (issue #19): nominal "0" half bit and polarity convention (2.1),
the RCN-211 example packet (2.2), the address layout of extended accessory packets
(2.5), pulse order, polarity at rest and exact pulse duration for MM (3.1).
2026-12-03: first MS2 captures (sessions 2026-12-02 and 2026-12-03, issue #29),
listed in `tests/captures/README.md`. Measured values are marked **(measured)**
and name the capture files; `m1_*` stands for all `m1_dcc_t*_red_green.csv`,
`m8_*` for all `m8_mm_t*_red_green.csv`. They describe one MS2 (software 5.6)
with its track box, measured at the track (B against 0, D-028).
2026-12-04: decoder limits of 2.1 aligned with RCN-210 (no limit for the
difference of the halves of a "1"; the whole "0" bit is not checked, D-039).
2026-12-05: 2.6 corrected: the copies of one DCC command follow back to back,
without MM or mfx signals in between (issue #45).

## 1. Sources

### 1.1 Standards (normative)

| Key | Document | Version | Where |
|---|---|---|---|
| [RCN-210] | RailCommunity RCN-210, DCC-Protokoll – Bit-Übertragung | 01.12.2019 | <https://normen.railcommunity.de/RCN-210.pdf> |
| [RCN-211] | RailCommunity RCN-211, DCC-Protokoll – Paketstruktur, Adressbereiche und globale Befehle | 27.07.2026 | <https://normen.railcommunity.de/RCN-211.pdf> |
| [RCN-213] | RailCommunity RCN-213, DCC-Protokoll – Betriebsbefehle für Zubehördecoder | 01.09.2023 | <https://normen.railcommunity.de/RCN-213.pdf> |
| [S-9.1] | NMRA S-9.1, Electrical Standards for Digital Command Control | 16.06.2026 (marked DRAFT in the footer) | <https://www.nmra.org/sites/default/files/standards/sandrp/DCC/S/s-9.1_electrical_standards_for_digital_command_control.pdf> |
| [S-9.2] | NMRA S-9.2, Communications Standards for Digital Command Control | 2004-07 | <https://www.nmra.org/sites/default/files/standards/sandrp/DCC/S/s-92-2004-07.pdf> |
| [S-9.2.1] | NMRA S-9.2.1, DCC Extended Packet Formats | 24.01.2025 | <https://www.nmra.org/sites/default/files/standards/sandrp/DCC/S/s-9.2.1_dcc_extended_packet_formats.pdf> |

The RCN documents are the German counterparts of the NMRA standards; where they
differ, both values are given. We do not know which of the two the MS2 follows.

### 1.2 Secondary sources (not normative)

| Key | Document | Basis stated by the author | Notes |
|---|---|---|---|
| [Scorzoni] | A. Scorzoni, "The Manual of the New Märklin-Motorola Format", version 3.7, © 1995–2000. Archived: <https://web.archive.org/web/20260422044838/https://spazioinwind.libero.it/scorzoni/motorola.htm> | Format of the Control Unit 6021; the author states it "has been thoroughly verified and tested" (foreword, testing by S. Chiti-Batelli); the data stream of the 6021 was analysed with a sniffer program by R. Hamerling ("Description of the sequence of packets") | No official Märklin specification exists according to the author (foreword). Describes the 6021, not the MS2. |
| [74461] | Märklin, *Einbau-Digital-Decoder 74461*, operating instructions (multilingual), page numbers of the German part. Not stored in the repository | Manufacturer's manual of a current Märklin turnout decoder for C-track; supports fx (MM) and DCC | Manufacturer data, but only about the decoder's settings, not about the track format |
| [Meyer] | c't editorial pages "Märklin Digital – Was Sie schon immer über die Digitalsteuerung Ihrer Modellbahn wissen wollten" (author "cm"), updated 18.05.1999: <https://www.heise.de/ct/Redaktion/cm/buch/digit_1.html> (data transmission), `digit_2.html` (addresses and data), `digit_5.html` (turnout decoders) | Märklin Central Unit and the Motorola MC145026/MC145027 encoder/decoder chips | A second source; agrees with [Scorzoni] where both cover the same point. |
| [Krauss] | S. Krauß et al., "Beschreibung des mfx®-Schienensignals", version 2.3, 17.06.2017. <https://www.skrauss.de/modellbahn/Schienenformat.pdf> (German original; English machine translation: <https://www.skrauss.de/modellbahn/Trackprotocol.pdf>) | Observations by a private team; not an official format specification (notice) | Copyright: text may not be reproduced; only facts are cited here. |
| [Hackaday] | S. Strassle Rojas, "Intro to Märklin Motorola", hackaday.io, 16.08.2022, <https://hackaday.io/project/186781-marklin-turnout-controller/log/209828-intro-to-mrklin-motorola> | "old web pages that other Märklin DIY enthusiasts created" | Not used as a source; its pulse fractions contradict [Scorzoni] (see 3.1). |

## 2. DCC

### 2.1 Bit timing

A bit consists of two halves separated by a zero crossing; two consecutive zero
crossings in the same direction separate bits [RCN-210 2]. The decoder does not
know the polarity of the first half [RCN-210 2; S-9.1 2, footnote 3]. To be less
sensitive to interference, both polarities should be evaluated [RCN-210 1.2].

Durations of one half bit:

| Quantity | Command station output | At the track | Decoder must accept | Source |
|---|---|---|---|---|
| "1" half bit | 56–60 µs (nominal 58) | 55–61 µs | **52–64 µs** | [RCN-210 2.1, 5]; [S-9.1 Table 2.1: t1 55–61, tr1 52–64] |
| Difference between the two halves of a "1" | ≤ 3 µs (transmitted) | – | **≤ 6 µs** in S-9.1 only (a minimum the decoder must accept); RCN-210 sets no decoder limit, every half of 52–64 µs is accepted. Our decoder checks no difference (D-039) | transmitted: [RCN-210 2.1]; [S-9.1 Table 2.1: t1d]; decoder: [S-9.1 Table 2.1: tr1d] only |
| "0" half bit, normal | 97–114 µs (RCN) / 95–123 µs (NMRA) | 95–116 µs | **90–10000 µs**; for compatibility with other protocols RCN-210 lists 119 µs as decoder maximum | [RCN-210 2.2, 5]; [S-9.1 Table 2.1: t0, tr0, footnote 5] |
| "0" half bit, stretched (analog loco) | up to 9898 µs | up to 9900 µs | (included above) | [RCN-210 2.2, 5] |
| Whole "0" bit | ≤ 12000 µs | | | [RCN-210 2.2]; [S-9.1 t0total]. Our decoder checks each half (≤ 10000 µs), not the sum: recorded deviation (D-039) |

Notes:

- The NMRA raised the transmitted maximum of a non-stretched "0" half bit to 123 µs
  in June 2026; RCN-210 keeps 116 µs at the track [S-9.1 footnote 5]. This does not
  change the decoder acceptance range.
- All times are measured between zero crossings of the track voltage [RCN-210 2.2].
  Our receiver sees the output of an optocoupler instead; delay and asymmetry of the
  optocoupler shift the measured half bits (measurement M4).
- **(measured)** MS2 at the track, all DCC packets in `m1_*`, `m2_*`, `m3_*`,
  `m7_dcc_stop_go.csv` and `m10_mm_loco_dcc_acc.csv` (194 packets). "1" half
  bits, measured on the sync bits: 57.0–59.6 µs with B positive and
  58.6–61.1 µs with B negative (medians 58.8 and 59.8 µs); difference between
  the two halves of a sync bit at most 3.0 µs. Including the "1" bits of the
  data and the end bit, the B-positive maximum is 59.7 µs. "0" half bits
  99.5–100.4 µs. All within the decoder ranges
  above; the longest "1" half is 0.1 µs above the 61 µs at the track of
  [S-9.1 Table 2.1].
- Decoders must recognise at least 95 % of addressed packets with edges of
  ≥ 2 V/µs and interference below 25 % of the amplitude [RCN-210 3].
- Nominal half-bit durations: 58 µs for a "1" [RCN-210 2.1, 5] and **100 µs for a
  "0"** ("In einem Nullbit beträgt die nominelle Dauer beider Hälften 100 µs")
  [RCN-210 2.2, 5]. The test signal generator uses these as defaults.
- Polarity convention: the phase of a bit is "positive" if the right rail (red
  wire) is positive with respect to the left rail (black wire) in the first half
  bit, "negative" otherwise [RCN-210 2.3]. Reception does not depend on it
  [RCN-210 2.3]; the convention is only used to name the two levels of a
  generated signal.

![DCC "1" and "0" bit](diagrams/dcc_bits.svg)

*Figure 1: DCC "1" and "0" bit with nominal half-bit durations, drawn with
1 tick = 7.25 µs (a "0" half is therefore drawn as 101.5 µs). The decoder accepts
"1" halves of 52–64 µs and "0" halves of 90–10000 µs; for compatibility with other
protocols RCN-210 lists 119 µs as the "0" half maximum (table above). Sources:
[RCN-210 2.1, 2.2, 5]; [S-9.1 Table 2.1].*

### 2.2 Packet structure

`{sync bits} 0 byte 0 byte … 0 checksum 1` [RCN-211 2; S-9.2]

| Element | Rule | Source |
|---|---|---|
| Sync bits (preamble) | Command station sends **≥ 17** "1" bits (RCN) / **≥ 14** (NMRA) | [RCN-211 2, item 1]; [S-9.2 "Preamble"] |
| | **(measured)** the MS2 sends 19–21 complete "1" bits before the start bit (194 packets; in 62 of them one further "1" half bit precedes, which belongs to the signal before) | same captures as 2.1 |
| | Decoder **must accept** a packet with ≥ 12 sync bits and **must not accept** fewer than 10 | [RCN-211 2, item 1]; [S-9.2] |
| Packet start bit | "0" directly after the sync bits | [RCN-211 2, item 2] |
| Bytes | 8 bits, MSB first; separated by a "0" bit | [RCN-211 1.3; 2, items 4–5] |
| Packet end bit | "1"; may count as the first sync bit of an immediately following packet | [RCN-211 2, item 6]; [S-9.2 footnote 3] |
| Length | at least 3 bytes including the checksum | [RCN-211 2] |
| Checksum | XOR of all preceding bytes (any packet length); XOR over all bytes including the checksum is 0; on mismatch the decoder **must ignore** the packet | [RCN-211 2]; for 3-byte packets also [S-9.2 "Error Detection Data Byte"] |
| After an error | after a missing/invalid separator "0", missing end bit or wrong checksum, the decoder must recognise the next sync bits as a new packet | [RCN-211 6]; [S-9.2] |
| Non-conforming signal | a signal that does not follow RCN-210 or this structure must not be interpreted as a DCC packet | [RCN-211 1.2] |
| Other formats | between end bit and next sync bits, other formats (e.g. MM, mfx) and switched-off track voltage are allowed; before another format the DCC signal continues ≥ 26 µs after the end bit | [RCN-211 2, item 6; 6]; [S-9.2] |

![DCC packet structure](diagrams/dcc_packet.svg)

*Figure 2: Structure of a DCC packet with two bytes and checksum, as used for basic
accessory packets (not to scale). Bytes are sent MSB first. Sources:
[RCN-211 1.3, 2]; [S-9.2].*

Example given by the standard: the speed and direction command "für die 7-Bit-Adresse
55 vorwärts mit Fahrstufe 14" (for 7-bit address 55, forward, speed step 14) is
`11111111111111111 0 00110111 0 01100111 0 01010000 1`, shown with the minimum of
17 sync bits [RCN-211 2, Bild 1]. Only its framing and checksum are used in this
project; the meaning of the instruction byte is defined in RCN-212, which is not
a source of this document.

### 2.3 Address ranges (first byte)

| First byte | Meaning | Source |
|---|---|---|
| 0 | broadcast to locomotive decoders | [RCN-211 3] |
| 1–127 | locomotive decoders, 7-bit address | [RCN-211 3] |
| **128–191** (`10xx-xxxx`) | **accessory decoders** (basic, extended, NOP) | [RCN-211 3] |
| 192–231 | locomotive decoders, 14-bit address | [RCN-211 3] |
| 232–252 | reserved | [RCN-211 3] |
| 253 | extended commands [S-9.2.1.1] | [RCN-211 3] |
| 254 | automatic logon [RCN-218] | [RCN-211 3] |
| 255 | idle packet | [RCN-211 3, 4.2] |

Special packets:

- **Reset packet** `00000000 00000000 00000000`: "muss auch von den Zubehördecodern
  beachtet werden" (must also be observed by accessory decoders); all decoders
  return to their power-on state, and "zur Vorbereitung auf den Programmiermodus
  sind alle Verbraucher abzuschalten" (to prepare for programming mode, all loads
  must be switched off) [RCN-211 3, 4.1]. All accessory decoders must support the
  reset command [RCN-213 1.2]. See open question Q1.
- **Idle packet** `11111111 00000000 11111111`: the decoder must not perform any
  action [RCN-211 4.2].

### 2.4 Basic accessory decoder packet

Format: `10AA-AAAA 1AAA-DAAR` (plus checksum) [RCN-213 2.1; S-9.2.1 2.4.1]

| Bit | Meaning | Source |
|---|---|---|
| `D` (byte 2, bit 3) | 1 = activate, 0 = deactivate the addressed output | [RCN-213 2.1]; [S-9.2.1 2.4.1] |
| `R` (byte 2, bit 0) | output within the pair: **0 = diverging** (Abzweig), **1 = straight** (gerade) | [RCN-213 2.1]; [S-9.2.1 2.4.1] |
| Address | 11 bits A10…A0: A7–A2 = byte 1 bits 5–0; A10–A8 = byte 2 bits 6–4 **inverted** (ones' complement); A1–A0 = byte 2 bits 2–1 | [RCN-213 2.1]; [S-9.2.1 2.4.1] |

![Basic accessory packet, byte 1](diagrams/dcc_accessory_byte1.svg)

![Basic accessory packet, byte 2](diagrams/dcc_accessory_byte2.svg)

*Figure 3: Bit layout of the basic accessory packet, byte 1 (top) and byte 2
(bottom); bit 7 is sent first. A10…A8 are sent inverted. Sources: [RCN-213 2.1];
[S-9.2.1 2.4.1].*

This matches `AccessoryCommand.position` in ARCHITECTURE.md 5.1 (0 = round/diverging,
1 = straight). **(measured)** The MS2 red button sends R = 0, the green button
R = 1 (`m1_*`, all 12 turnouts; `m1_dcc_t0001_red_green.csv` contains only green).

**User address and A10…A0.** The first address, shown to the user as "1", is
A10…A0 = 4 (`1000-0001 1111-D00R`) [RCN-213 2.1; S-9.2.1 2.4.1]. Two conventions
exist for the user addresses above 252 [RCN-213 2.1 table; S-9.2.1 Table 2.2]:

| User address | Linear | Non-linear (deprecated) |
|---|---|---|
| 1…252 | A = user + 3 | A = user + 3 |
| 253…256 | A = 256…259 | **A = 0…3** |
| 257…508 | A = user + 3 | A = user + 3 |
| 509…512 | A = 512…515 | **A = 256…259** |
| … | | |
| 2045…2048 | **A = 0…3** | A = 1789…1792 |

In linear numbering the first four addresses A = 0…3 are reached at the end of the
range, as user addresses 2045–2048 ("Die vier ersten Adressen (0 bis 3) können am
Ende des Adressbereichs angesprochen werden"; table rows 2045–2048) [RCN-213 2.1].

**A = 2047 is reserved.** In linear numbering the user addresses run up to
2044 (A = 2047) and then wrap to A = 0…3, "wobei die Adresse 2047 als Adresse
für den Notaus-Befehl übersprungen wird" (address 2047 is skipped because it
is the address of the emergency-stop command) [RCN-213 2.1, Ausgabe
01.09.2023]. RCN-213 does not define that command itself. `DccReceiver`
treats A = 2047 as an ordinary address without effect (Q7, D-038).

New designs must use linear addressing; the decoder itself only knows A10…A0
[RCN-213 2.1; S-9.2.1 2.4.1]. **The two conventions only differ for user addresses
253–256, 509–512, … and 2045–2048.** A capture of a turnout number like 300 cannot
tell them apart.

**(measured)** The MS2 numbers DCC turnouts like the standard's user address
with **linear** numbering: MS2 turnout n gives A = n + 3 for all measured
turnouts 1, 2, 4, 5, 8, 9, 253, 254, 255, 256, 257 and 300 (`m1_*`). Turnouts
253–256 give A = 256–259, not A = 0–3, which rules out the non-linear
convention. Examples: turnout 1 red, activate `81 F8 79`
(`m2_dcc_t0001_red_short.csv`, `m3_dcc_t0001_t0002_interleave.csv`; the
record `m1_dcc_t0001_red_green.csv` holds only green); turnout 253 red,
activate `80 E8 68`; turnout 300 green, activate `8B EF 64`.

Relation to our design (open point O3, decided in D-033): MS2 turnout n gives
A = n + 3, and `DccReceiver` sets `turnout` = (A − 4) mod 2048 with
`dcc_offset` = 0. ARCHITECTURE.md assumes that other command stations assign
turnout numbers differently (section 2, item 3) and provides `dcc_offset` = 1 for
a shift by 4 turnout numbers (5.3), i.e. A = n − 1 and `turnout` = A. Which
command stations count this way is not documented in the sources used here.

**Switch-off behaviour.** For pure switching outputs, the output "sollte … eine
gewisse Zeit nach einem Aktivierungsbefehl (D = 1) automatisch wieder abgeschaltet
werden. Diese Zeit muss konfigurierbar sein, sofern der Decoder nicht für eine
spezifische Anwendung fest vorkonfiguriert ist." (should be switched off
automatically some time after an activate command; this time must be configurable
unless the decoder is preconfigured for a specific application). Repeated
activate commands make the output stay on longer; if the deactivate command is
used, it determines the switching time [RCN-213 2.1]. For decoders permanently
connected to a turnout, a configuration option to swap the turnout position must
be provided [RCN-213 2.1]. See open question Q2.

### 2.5 Accessory packets the decoder must ignore

- Extended accessory decoder packets `10AA-AAAA 0AAA-0AA1 DDDD-DDDD` (3 bytes plus
  checksum) [RCN-213 2.2; S-9.2.1 2.4.2]: not supported by us; must be ignored
  [RCN-213 1.2].
  The address bits have the same positions as in the basic packet (2.4): byte 1
  bits 5–0 = A7…A2; byte 2 bits 6–4 = A10…A8 inverted, bits 2–1 = A1…A0. The
  first address 4 is `1000-0001 0111-0001` [RCN-213 2.2].
- NOP `10AA-AAAA 0AAA-1AAT` [RCN-213 2.3; S-9.2.1 2.4.6]: ignored by non-RailCom decoders.
- Any accessory packet with a length other than two bytes plus checksum (e.g.
  configuration commands [RCN-214]).

Distinguishing rule: a basic accessory packet has first byte `10xx-xxxx`, second
byte bit 7 = 1 [RCN-213 2.1–2.3], and **exactly two bytes before the checksum**:
operating commands and configuration variable access or XPOM commands "can only be
made via the length of the packet" [S-9.2.1 2.4, footnotes 17–20]. This matters
for S4: a longer packet with the same first two bytes must never trigger a coil.

### 2.6 Repetition and timing between packets

- Packets should be repeated as often as possible [RCN-211 6].
- A decoder must react to every addressed packet if the time between the end bit
  of one packet and the start bit of the next is at least 5 ms [RCN-211 6; S-9.2].
- Command stations can be configured to send at least one complete packet every
  30 ms [RCN-211 6].
- Idle packets are used e.g. to create a gap of more than 5 ms between two commands
  to the same decoder [RCN-211 4.2].
- **(measured)** The MS2 sends an activate command (D = 1) **4 times** and the
  matching deactivate command (D = 0) **2 times**, with one exception
  (turnout 257, section 5). Between the end bit of one
  copy and the start bit of the next are 2.37 ms or 2.49 ms (pattern 2.37,
  2.49, 2.37 ms). These gaps hold only the preamble of the next copy (20 or 21
  "1" bits of about 118.6 µs, measured in 2.1): the copies of one command
  follow each other back to back, without other signals in between. MM and
  mfx signals appear only between commands, usually also between the last
  activate copy and the first deactivate copy; once (turnout 257 green in
  `m1_dcc_t0257_red_green.csv`, about 3299 ms) the deactivate command
  follows the activate copies back to back as well. There are no DCC idle
  packets (`m1_*`, `m2_*`, `m3_*`, `m10_mm_loco_dcc_acc.csv`). Behaviour over time: section 5.

## 3. Märklin-Motorola (MM) – secondary sources and MS2 captures

No official specification exists [Scorzoni foreword]. Sections 3.1–3.3 are
**(secondary)** and describe the Märklin Central Unit / Control Unit 6021 and the
Motorola MC145026/MC145027 chips, not the MS2. Section 3.4 gives what the MS2
captures show (open point O4).

### 3.1 Pulses, trits and data rate

- A command consists of 9 positions, sent first to last; positions 1–4 are trits
  (address), positions 5–9 are binary [Meyer digit_1; Scorzoni "About the trits"].
  Each position is two pulses, so a packet is 18 pulses [Meyer digit_1; Scorzoni
  Definitions].
- Trit values: "0" = two short pulses, "1" = two long pulses, "open" = one long and
  one short pulse [Meyer digit_1; Scorzoni Definitions], the long one first ("a long
  pulse followed by a short pulse") [Scorzoni Definitions].
  For address arithmetic the trit values count as digits 0, 1 and 2 ("open" = 2),
  with position 1 as the lowest digit (example in [Scorzoni "Address part"]:
  address 34 = 1·27 + 0·9 + 2·3 + 1·1, sent as "1", "open", "0", "1").
- Binary "1" = long pulse, high for 7 of 8 clock periods; binary "0" = short pulse,
  high for 1 of 8 [Scorzoni Definitions, drawing]. In both drawings the high part
  comes first (clock periods 1–7 resp. 1) [Scorzoni Definitions, drawings].
- Polarity: at rest terminal B is at about −15 V with respect to 0; during a pulse
  the polarity changes to +15 V [Meyer digit_1]. "High" in the pulse descriptions
  therefore means B positive. [Scorzoni "Idle state"] describes the idle state of
  the old Motorola protocol as "continuous negative voltage on the track (red socket
  negative with respect to brown socket)"; which socket is terminal B is not stated
  in the sources used here, so only [Meyer digit_1] is used for the polarity.
- Exact pulse duration: [Scorzoni Definitions] gives both the baud rates (38400 baud
  for locomotive, 76800 baud for solenoid packets) and the clock durations 26 µs
  and 13 µs, which are rounded values of 1/38400 s and 1/76800 s. With 8 clocks per
  pulse the baud rates give 208.333 µs and 104.167 µs per pulse (**derived**).
  4810 bit/s per position [Meyer digit_1] gives 103.95 µs per solenoid pulse
  (**derived**). The sources therefore span 103.95–104.167 µs; the
  table below uses Scorzoni's rounded values. Capture M8 decides.
- **Solenoid packets use twice the data rate of locomotive packets**; locomotive
  decoders reject them as too fast, solenoid decoders reject locomotive packets as
  too slow [Meyer digit_1, digit_5; Scorzoni Definitions].

| Quantity | Locomotive packets | Solenoid packets | Source |
|---|---|---|---|
| Duration of one pulse | 208 µs | **104 µs** | [Scorzoni Definitions] |
| Duration of one position (two pulses) | 416 µs | **208 µs** | derived from the line above; consistent with 2405 / 4810 bit/s [Meyer digit_1] |
| Encoder clock (MC145026 pin 11) | 19.23 kHz | 38.48 kHz | [Meyer digit_1] |
| Duration of a double packet | 8.8 ms | 4.4 ms | [Meyer digit_1] |

![MM pulses and trits](diagrams/mm_pulses.svg)

*Figure 4: MM long and short pulse and the three trit values (secondary sources).
One tick is 1/8 of a pulse: 13 µs in solenoid packets, 26 µs in locomotive
packets (Scorzoni's "half clock" / "base clock"; not the MC145026 oscillator
frequency in the table above). Sources: [Scorzoni Definitions]; [Meyer digit_1].*

[Hackaday] gives other pulse fractions (1/17 and 15/17 of the bit time) without a
source; it is not used.

### 3.2 Solenoid packet

| Position | Content | Source |
|---|---|---|
| 1–4 | decoder address, trinary; position 1 is the least significant trit, i.e. the digits are sent in the reverse of the usual written order | [Meyer digit_2; Scorzoni "Address part"] |
| 5 | always 0 (1 would be a function decoder) | [Meyer digit_2; Scorzoni] |
| 6, 7, 8 | coil 1…8 of the decoder, binary, position 6 = LSB | [Meyer digit_5 table; Scorzoni: D0 D1 D2, D2 = MSB] |
| 9 | enable: 1 = coil on, 0 = coil off | [Meyer digit_2, digit_5; Scorzoni: S] |

![MM solenoid packet](diagrams/mm_solenoid_packet.svg)

*Figure 5: MM solenoid packet with 9 positions of two pulses each, sent twice with
pauses t1 and t2 (not to scale; secondary sources; pause durations on the MS2
are capture M8).
Sources: [Meyer digit_1, digit_2, digit_5]; [Scorzoni "About the trits",
Definitions].*

Coil selection [Meyer digit_5, table "Weichenspulenauswahl"]:

| Pos. 6 | Pos. 7 | Pos. 8 | Coil | Turnout of the decoder | Function |
|---|---|---|---|---|---|
| 0 | 0 | 0 | 1 | 1 | round/red |
| 1 | 0 | 0 | 2 | 1 | straight/green |
| 0 | 1 | 0 | 3 | 2 | round/red |
| 1 | 1 | 0 | 4 | 2 | straight/green |
| 0 | 0 | 1 | 5 | 3 | round/red |
| 1 | 0 | 1 | 6 | 3 | straight/green |
| 0 | 1 | 1 | 7 | 4 | round/red |
| 1 | 1 | 1 | 8 | 4 | straight/green |

So one decoder address covers 4 turnouts; position 6 selects red/green, which
corresponds to `AccessoryCommand.position` (0 = round/red, 1 = straight/green).
64 decoder addresses are used for solenoids [Meyer digit_1; Scorzoni "Address part"],
i.e. 256 turnouts, on the Control Unit 6021. **The MS2 uses more:** Märklin's
turnout decoder 74461 can be set to "1-256 fx (MM) (Control Unit 6021 / Central
Station 1)" or "1-320 fx (MM) (Central Station 2/3 / Mobile Station 2)" [74461
p. 5]. 320 turnouts are 80 decoder addresses of 4 turnouts; four trits give
3⁴ = 81 values, so the MS2 uses almost the whole trit address range
(**derived**). How the MS2 maps its turnout numbers 1–320 to address and coil is
not covered (measurement M8, including 257 and 320).

**Switch-on and switch-off** [Meyer digit_5]: the selected coil is switched on when a
valid command with enable = 1 arrives. It is switched off by a command for the same
decoder with enable = 0, or with a different coil. The Märklin keyboard sends the
off command only when the button is released, so the coil is on while the button is
pressed. With enable = 0 the coil bits have no meaning. [Scorzoni] agrees: S = 0
switches off all outputs of the decoder.

### 3.3 Repetition

- Every command is sent twice; a decoder that does not receive the same command
  twice ignores it [Meyer digit_1; Scorzoni "Description of the sequence of
  packets"]. A double packet is packet, pause t1, the same packet again, pause t2
  [Scorzoni Definitions].
- [Scorzoni] gives pauses only for **locomotive** packets of the 6021:
  t1 = 1525 µs between the two copies; after the pair t2 = 4025 µs and
  t3 = 6025 µs with DIP switch 3 off, t2 = 1025 µs with DIP switch 3 on
  [Scorzoni "Function of DIP switch No. 3"].
- For **solenoid** packets [Meyer digit_1] gives only the total of 4.4 ms per
  double packet. With 18 pulses of 104 µs per packet (1.87 ms), this leaves about
  0.66 ms for the pause between the two copies (**derived**, not stated in a
  source).
- MM commands embedded in an mfx data stream, observed by [Krauss 2.2.9] on central
  units of the mfx era: pause of negative polarity about 6.25 ms, MM command
  (18 bits), pause about 1.57 ms, repetition, pause about 6.18 ms. The source does
  not say whether these were locomotive or solenoid commands.
- Solenoid commands are inserted between locomotive commands after a locomotive
  command has been sent completely [Meyer digit_1].

### 3.4 Measured on the MS2

All **(measured)**; sources: `m8_*`, `m8_mm_t0001_sequence.csv`,
`m8_mm_t0002_sequence.csv`, `m9_*` and `m10_dcc_loco_mm_acc.csv` (59 solenoid
commands, 472 packets, 8024 pulse periods).

| Quantity | Measured | Secondary sources (3.1–3.3) |
|---|---|---|
| Duration of one solenoid pulse (rising edge to rising edge) | 103.44–103.94 µs, median 103.68 µs | 103.95–104.17 µs |
| High part of a short pulse (B positive) | 12.78–13.15 µs, median 12.96 µs (1/8 of a pulse) | 1/8 |
| High part of a long pulse | 90.52–90.94 µs, median 90.72 µs (7/8 of a pulse) | 7/8 |
| Order within a pulse | high part first, then low; B negative at rest | as in 3.1 |
| Duration of one locomotive pulse (all captures) | 204.19–211.23 µs, median 207.36 µs | 208.33 µs |
| t1: rising edge of the last pulse of a packet to the first rising edge of its copy | 849.5–850.8 µs, i.e. about 746.4 µs after the end of the last pulse period | not given for solenoid packets |
| t2: the same from the copy to the next packet of the command | 1597.5–1598.8 µs, i.e. about 1494.4 µs after the end of the last pulse period | not given |
| Packets per command | always **8** (4 double packets: packet, t1, copy, t2, …), 22.39–22.41 ms from the first rising edge to the end of the last pulse period | each command twice |

Measured from the end of the high part of the last pulse instead, t1 is about
760 µs after a long last pulse (position 9 = 1) and about 837 µs after a short
one (position 9 = 0); the rising edges are what stays constant.

**Bit order and coding** (all 59 commands): positions 1–4 trits, 5–9 binary,
long pulse = 1, as in 3.1 and 3.2. Position 5 is always 0.

**Turnout number to address and coil** (`m8_*`, red and green for turnouts 1, 2,
4, 5, 8, 9, 256, 257, 320):

- MS2 turnout n uses decoder address ⌈n / 4⌉ (trits, position 1 the least
  significant digit, "open" = 2, as in 3.1); turnout 320 (address 80) is sent
  as trits `0 0 0 0`. Examples: turnout 1 → `1 0 0 0` (1), turnout 5 →
  `open 0 0 0` (2), turnout 9 → `0 1 0 0` (3), turnout 256 → `1 0 1 open`
  (64), turnout 257 → `open 0 1 open` (65).
- Positions 7 and 8 give the turnout within the address, (n − 1) mod 4, with
  position 7 as the lower bit; position 6 is 0 for red and 1 for green. This
  is the coil table of 3.2 [Meyer digit_5] with red = round.
- Position 9 = 1 in the activate command.

**Off packet:** the 59 commands are 31 activate commands and 28 off packets.
Every activate command whose follow-up lies inside the record is followed by
an off packet (position 9 = 0) with the **same address**, position 6
unchanged and positions 7–8 = 0, also 8 times (all 28 off packets; two
records end before an off packet, one record starts with an off packet, and
in the long press three activate commands are followed by one off packet;
e.g. turnout 4 green:
activate `11 00 00 00 00 11 11 11 11`, off `11 00 00 00 00 11 00 00 00`). The
off packet therefore names the first turnout of the address, which fits the
D-014 mapping (Q5). Timing: section 5.

## 4. mfx on the same track – secondary source only

The second generation of Märklin central units (Central Station 2, Mobile Station
2) registers mfx decoders [Krauss 4.3], so mfx packets can appear on our track.
Our receivers must ignore them. Everything here is **(secondary)** [Krauss],
checked against the German original.

- Biphase mark code, 10 kBd: every 100 µs cell starts with a polarity change; a "1"
  has an additional change in the middle (two 50 µs halves), a "0" has none
  [Krauss 2.2.1].
- Synchronisation pattern: 500 µs sequence "01110" in which the polarity changes
  between the 2nd and 3rd and between the 3rd and 4th bit are omitted, a deliberate
  violation of the coding rule [Krauss 2.2.1].
- Bit stuffing: after 8 consecutive "1" bits a "0" is inserted, so that DCC decoders
  never see a DCC preamble in mfx data [Krauss 2.2.2].
- The track always carries a signal (no voltage gaps); pauses of constant polarity
  below about 100 ms separate MM and mfx commands [Krauss 2.1].

![mfx biphase mark and sync pattern](diagrams/mfx_biphase.svg)

*Figure 6: mfx biphase mark code for the bits 0 0 1 0 1 1 and the sync pattern
0 1 1 1 0 (secondary source). The waveforms are derived from the coding rules in
[Krauss 2.2.1] and agree with the drawings there; one tick is 50 µs, the first tick
shows the level before the first cell.*

Consequence for the DCC receiver (to be covered by test cases): an mfx "1" has
50 µs halves, below the DCC acceptance minimum of 52 µs [RCN-210 2.1]. With the
stuffing rule at most 8 such bits follow each other ([Krauss 2.2.2] also says
"mehr als 9" – more than 9 – are prevented; either way fewer than the 10 sync bits
a DCC packet needs [RCN-211 2, item 1]). So even if optocoupler distortion moved
50 µs into the 52 µs window, the stuffing alone prevents a valid DCC preamble.
Measurement M13 checks the actual half-bit durations.

**(measured)** On the MS2 track, intervals of 48.6–50.5 µs between edges
(median 49.8 µs) occur in every capture of `m4_*` and in `m13_mfx_loco.csv`,
3000–3430 per second; none is between 52 and 64 µs in these files. Together
with intervals of about 100 µs they fit a signal with 100 µs cells; that this
is mfx is **inferred** from [Krauss 2.2.1], not decoded. It is present also
when nothing is done at the MS2 (`m4_*`). Whether the mfx locomotive in
`m13_mfx_loco.csv` was actually running is not known. The capture does not
show which bits these are; the structure in [Krauss] is not checked.

**(measured)** Short pulses: 37 pulses with B positive of **3.80–3.85 µs**
in 19 of the captures, each after an interval of about 99.7 µs and directly
before a constant level of about 6.0 ms; usually two per record, 39–102 ms
apart (e.g. `m13_mfx_loco.csv` at 626.707 ms and 666.627 ms;
`m4_dcc_idle.csv` at 993.954 ms). No other interval below 10 µs occurs in the
captures. Its origin is not known; receivers must not take it as a half bit.

## 5. MS2 behaviour

All **(measured)** with MS2 software 5.6 on 2026-12-02 and 2026-12-03; times
are from the first packet of one command to the first packet of the next.

- **What the track carries besides accessory commands.** With accessory
  protocol DCC and without any action, there is **no DCC packet** on the
  track: neither idle nor locomotive packets, only MM locomotive packets and
  the mfx signal (`m4_dcc_idle.csv`; also between the commands in `m1_*`). The
  only other DCC packets seen are two idle packets `FF 00 FF` directly after
  Go (`m7_dcc_stop_go.csv`, at 2766 ms). No DCC locomotive was on the track in
  any capture, so DCC locomotive packets were not recorded.
- **Short press.** Activate command, then a deactivate command (DCC, D = 0)
  or off packet (MM) for the same turnout follows after DCC 265–423 ms
  (`m1_*` except the irregular sequence below, `m2_dcc_t0001_red_short.csv`,
  `m3_*`, `m10_mm_loco_dcc_acc.csv`) and MM 248–331 ms (`m8_*`,
  `m9_mm_t0001_red_short.csv`, `m9_mm_t0001_t0002.csv`,
  `m10_dcc_loco_mm_acc.csv`). The length of the presses was not measured.
- **Long press (held about 2 s).** The activate command is sent again while the
  button is held, as a complete new command each time (DCC 4 copies, MM 8
  packets): DCC at 0, 778 and 1739 ms (`m2_dcc_t0001_red_long.csv`), MM at 0,
  751 and 1699 ms (`m9_mm_t0001_red_long.csv`). The deactivate command or off
  packet follows 497 ms (DCC) and 661 ms (MM) after the last activate command,
  presumably on release. **Inferred**, not measured (the captures show the
  commands, not a coil): a decoder that follows the commands keeps the coil on
  while the button is held, as [Meyer digit_5] describes for the Märklin
  keyboard (3.2).
- **Two turnouts in quick succession** (pressed within about 0.5 s): the
  commands are **not interleaved**. DCC: turnout 1 activate, turnout 1
  deactivate (307 ms later), then turnout 2 activate 73 ms later
  (`m3_dcc_t0001_t0002_interleave.csv`). MM: turnout 1 on, turnout 1 off
  (273 ms later), then turnout 2 on 25 ms later, i.e. directly after the
  off packets (`m9_mm_t0001_t0002.csv`).
- **One irregular sequence:** turnout 257 green (DCC) gave activate ×4,
  deactivate ×4 starting 28 ms after the first activate copy, and a second
  deactivate ×2 at 271 ms (`m1_dcc_t0257_red_green.csv`, from 3275 ms). Cause
  unknown (very short press, or a button bounce).
- **Stop and Go.** Stop switches the track voltage off: the edge list shows
  `Z` for 1.70 s (`m7_dcc_stop_go.csv`, 1062–2764 ms). After Go the signal
  returns, and the two DCC idle packets follow within 10 ms.
- **Power-off of the track box.** The track voltage disappears for 40 ms
  (`Z` at 1071.6 ms), the signal returns for 500 ms, and the voltage disappears
  for good at 1611.3 ms (`m12_power_off.csv`). The cause of the interruption
  (switch, power supply) is not known.

## 6. Open questions

Decisions are recorded in `docs/decisions.md`; ARCHITECTURE.md was changed
accordingly with the interface pull request (issue #11).

| No. | Question | Why it matters | Status |
|---|---|---|---|
| Q1 | RCN-211 3/4.1 requires accessory decoders to observe the reset packet and switch off all loads; RCN-213 1.2 requires all decoders to support it. ARCHITECTURE.md 7.2 says reset packets must be ignored. | Coil behaviour, test cases | **Decided 2026-11-29 (D-012):** a reset packet switches off a running coil immediately and causes no new action. It is passed on as `AccessoryCommand.all_off = 1` |
| Q2 | RCN-213 2.1: switch-off time configurable unless preconfigured; repeated activate commands extend the output time; option to swap the turnout position. | Conformance statement, `CoilSequencer` | **Decided 2026-11-29:** dedicated function for solenoid turnouts; one activate command gives exactly one pulse; no extension, no multiple pulses; repeated copies are discarded by a retriggering window `REPEAT_WINDOW_MS` that must cover the largest gap between two repetitions (D-018, M3); no option to swap the turnout position. As a commissioning aid, `PULSE_MS` can be adjusted via an SPI configuration word from the demo board's RP2350, always below the fixed `MAX_PULSE_MS`. Scope change recorded in ARCHITECTURE.md 2 (D-013, D-016, D-017). Recorded deviations from RCN-213 2.1: no extension by repetition, no position swap |
| Q3 | Does the MS2 follow RCN (≥ 17 sync bits) or NMRA (≥ 14)? | Only informative; the decoder accepts ≥ 12 | **Answered 2026-12-03 (measured):** 19–21 sync bits, which meets both (2.2) |
| Q4 | In MM, the command station decides how long a coil stays on (on/off commands, [Meyer digit_5]); in our design `CoilSequencer` uses `PULSE_MS`. | `CoilSequencer`, S2 | **Decided 2026-11-29 (D-014):** an off command (DCC D = 0, MM enable = 0) ends a running pulse early; without one the pulse ends after `PULSE_MS`. M2/M9 show how long the MS2 keeps a coil on |
| Q5 | An MM off packet (enable = 0) switches off **all** outputs of the decoder address, i.e. 4 turnouts, and its coil bits have no meaning [Meyer digit_5; Scorzoni "About the trits"]. A command for a different coil of the same address also switches the running coil off [Meyer digit_5]. How is this mapped to `AccessoryCommand`, which addresses a single turnout? | `MmReceiver` interface, Q4 | **Decided 2026-12-01 (D-014):** any off command for a turnout of the decoder's block ends the running pulse; `MmReceiver` reports an MM off packet as an off command for the first turnout of the MM address. A command for another coil replaces the running pulse (D-015) |
| Q6 | Does a DCC deactivate command (D = 0) for one output of a pair end a running pulse on the other output of the same pair? | `CoilSequencer`, Q4 | **Decided 2026-12-01 (D-014):** yes; any off command for a turnout of the decoder's block ends the running pulse |
| Q7 | RCN-213 2.1 reserves A = 2047 for an emergency-stop (Notaus) command that RCN-213 does not define. `DccReceiver` treats `BF 8x` packets as an ordinary basic accessory command for A = 2047, i.e. `turnout` 2043 (`dcc_offset` = 0) or 2047 (`dcc_offset` = 1), which lies outside every block, so no coil reacts | S4, scope of version 1 | **Decided 2026-12-04 (D-038):** no reaction; the packet maps to a turnout outside every block. The reset packet switches all coils off (D-012) |
| O3 | MS2 turnout numbering for DCC (offset, linear or non-linear) | `dcc_offset`, address tests | **Answered 2026-12-03 (measured):** linear, A = n + 3, the standard's user address (2.4). `dcc_offset` decided in D-033 |
| O4 | MM bit order, timing and pauses for solenoid packets on the MS2 | `MmReceiver` | **Answered 2026-12-03 (measured):** 3.4. The acceptance windows of `MmReceiver` are decided in D-045 (`timing.py`, TC-TIME-12) |

## 7. Required captures

Captured at the track (B against 0) with an oscilloscope, because no
optocoupler is available (D-028); step-by-step procedure in
`docs/measurement_plan.md`. Stored as edge lists (ARCHITECTURE.md 8). Sample rate **≥ 4 MHz**, so that the
tolerance limits of a few µs (2.1) can be resolved and the 500 ns debug strobes
on `uio[3:1]` are not missed (D-025).

| No. | Capture | Answers |
|---|---|---|
| M1 | DCC: turnouts 1, 2, 4, 5, 8, 9, **253, 254, 255, 256, 257** and 300, both buttons each | O3 (offset), linear vs. non-linear (2.4), R for red/green |
| M2 | DCC: one press of each button, short and long press; does the MS2 send D = 0 afterwards, and when? | `CoilSequencer`, Q2 |
| M3 | DCC: number and spacing of repetitions of one command | `REPEAT_WINDOW_MS` |
| M4 | DCC: half-bit durations at the track (B against 0), both polarities; distribution over a long capture. The part of the optocoupler follows when one is available (D-028) | tolerances and glitch filter in `timing.py` |
| M5 | DCC: number of sync bits sent by the MS2 | Q3 |
| M6 | DCC: gaps, RailCom cutout or other pauses between packets | must not count as errors |
| M7 | DCC: other packets between commands (idle, locomotive, reset, extended) | ignore cases |
| M8 | MM: turnouts 1, 2, 4, 5, 8, 9, 256, 257 and 320 (the MS2 addresses MM turnouts 1–320, 3.2 [74461 p. 5]), both buttons; pulse widths, bit order, pauses t1/t2, off packets | O4, Q5 |
| M9 | MM: does the MS2 send an "off" packet (S = 0) after a switching command? | `CoilSequencer` |
| M10 | Mixed operation: DCC and MM articles and an mfx locomotive at the same time; transitions between formats | protocol change test cases |
| M11 | Levels and polarity at the optocoupler output with the actual circuit | `InputSync`, active-low assumption |
| M12 | Track signal on MS2 stop, emergency stop and power-off of the track box | S5 |
| M13 | mfx locomotive running: half-bit durations of mfx "1" bits at the track, and the pauses around embedded MM/DCC commands | mfx rejection (section 4), O4 |
| M14 | Normal operation with locomotives and switching commands: 18 records of 10 s (10 DCC, 8 MM), together 3 minutes (D-047) | long capture tests (ARCHITECTURE.md 8) |

Status 2026-12-03: M1–M5, M7–M9 (with M9b), M12 and M13 captured and evaluated
above; M6 contained in the captures (only the `Z` of Stop and power-off, no
RailCom cutout); M10 only partly captured (no DCC locomotive was available);
M11, M14 and the optocoupler part of M4 not captured (D-028).
