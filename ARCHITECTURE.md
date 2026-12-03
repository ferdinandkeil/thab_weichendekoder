# Projektbeschreibung und Architektur – Weichendekoder auf Tiny Tapeout

Stand: 01.12.2026 · Status: Schnittstellen zur Freigabe vorgelegt (Issue #11)

Dieses Dokument ist die maßgebliche Beschreibung des Projekts. Es legt fest, **was** gebaut wird und **wie die Teile zusammenpassen**. Die Modulschnittstellen in Abschnitt 5 sind der Vertrag zwischen allen Beteiligten und ihren KI-Sitzungen: Wer ein Modul umsetzt, darf sich auf die Schnittstellen der anderen Module verlassen und muss die eigene exakt einhalten.

Das Projekt läuft in zwei Versionen:

- **Version 1** wird auf dem Shuttle **Tiny Tapeout GF 26e** eingereicht. Einreichungsschluss ist **Montag, 07.12.2026, ca. 21 Uhr**. Der Umfang ist bewusst klein und eingefroren (Abschnitt 2).
- **Version 2** mit vollem Funktionsumfang folgt auf einem späteren Shuttle, zusammen mit der Platine (Abschnitt 11).

---

## 1. Ziel und Rahmen

Wir entwickeln einen digitalen Weichendekoder für Märklin-Modellbahnen als ASIC über [Tiny Tapeout](https://tinytapeout.com). Gesteuert wird er von einer **Märklin Mobile Station 2 (MS2)**, die Magnetartikel wahlweise im DCC- oder im Märklin-Motorola-Format (MM) schaltet.

| Punkt | Festlegung |
|---|---|
| Shuttle | Tiny Tapeout GF 26e (GlobalFoundries gf180mcu, 180 nm) |
| Fläche | 4 Tiles (2×2), gekauft; 4 DevKits gekauft |
| HDL | Amaranth 0.5.x (Python), Export nach Verilog |
| Vorlage | Verilog-Vorlage von Tiny Tapeout für GF-Shuttles |
| Zentrale | Märklin Mobile Station 2 mit Gleisbox, Märklin-Anlage vor Ort |
| Codeerstellung | durch KI (Claude Code); Menschen prüfen Spezifikation, Testfälle und Ergebnisse |
| Beteiligte | Prof. Keil, zwei Studierende (freiwillige Kooperation) |
| Lizenz | Apache-2.0 für eigene Dateien; Dateien aus der Tiny-Tapeout-Vorlage behalten ihre ursprüngliche Lizenz und ihre Lizenzvermerke |

Wichtig: Einen FPGA-Prototyp gibt es nicht. Das Design läuft vor der Einreichung nie auf echter Hardware. Die Teststrategie (Abschnitt 7) und die Inbetriebnahmehilfen im Chip (Abschnitt 6) gleichen das so weit wie möglich aus.

## 2. Funktionsumfang Version 1 (eingefroren)

### Muss

1. Empfang von DCC-Basic-Accessory-Paketen (NMRA S-9.2.1, RCN-213)
2. Adressierung eines Blocks von 8 aufeinanderfolgenden Weichennummern; der Block wird über Eingangspins eingestellt
3. Umschaltbarer DCC-Adressversatz (per Pin), weil Zentralen die Weichennummern unterschiedlich zuordnen
4. Spulenausgänge über zwei verkettete 74HCT595 (8 Weichen = 16 Spulen)
5. Die Spulen der Weichen 0 und 1 zusätzlich direkt an Ausgangspins
6. Spulenschutz nach S1–S5 (Abschnitt 6)
7. Debugsignale: drei interne Signale des Empfängers ständig auf Ausgangspins, ohne umschaltbaren Modus (D-019)
8. Konfiguration per SPI vom RP2350 des Demoboards als Inbetriebnahmehilfe: Pulsdauer, Wiederholungsfenster, Glitchfilter, Modus der Status-LED; ohne Rücklesen (D-017)
9. Status-LED mit vier Anzeigemodi (D-020)

### Soll (nur wenn Entscheidungspunkt am Do 03.12. positiv)

10. Empfang von MM-Magnetartikelpaketen, abschaltbar per Pin
11. Diagnose-UART mit einer Textzeile je empfangenem Befehl bzw. Fehler

Voraussetzung für 10: Bis Mi 02.12. liegen MS2-Mitschnitte vor, die Bitreihenfolge und Pausenzeiten der MM-Magnetartikelpakete belegen. Voraussetzung für beide: Die Fläche reicht laut GDS-Bericht.

### Nicht in Version 1

Servos, Befehlswarteschlange, EEPROM, Lernmodus, Lichtsignale. Sie sind für Version 2 vorgesehen. Neue Funktionen werden in Version 1 nicht aufgenommen, auch wenn Fläche übrig bleibt. Freie Fläche ist Reserve für Timing und Fehlerbehebung.

## 3. Systemübersicht

Das Diagramm zeigt die Module aus Abschnitt 5.2 und die Pins aus Abschnitt 5.3. Durchgezogene Pfeile sind Signale zwischen Modulen; davon sind `cmd`, `local` und `diag` Streams. Gestrichelte Pfeile sind stehende Einstellungen aus den Pins oder aus dem SPI-Konfigurationswort. Module der Soll-Stufe sind gestrichelt umrandet. `TickGen` liefert `tick_1us` an die Empfänger und `tick_1ms` an `ProtocolMux`, `StatusLed`, `CoilSequencer` und `ShiftOut`; diese Pfeile sind der Übersicht halber weggelassen.

```mermaid
flowchart LR
  gleis(["Gleis B/0"]) --> opto["Optokoppler (extern)"] --> ui0["ui_in[0]"]
  rp(["RP2350 (Demoboard)"]) --> spi["uio[7:5] SPI"]

  subgraph top["tt_um_ferdinandkeil_weichendekoder (Top: nur Pinzuordnung und Verbindungen)"]
    direction LR
    TG["TickGen"]
    CFG["ConfigSpi"]
    IS["InputSync"]
    DCC["DccReceiver"]
    MM["MmReceiver (soll)"]
    PM["ProtocolMux"]
    LED["StatusLed"]
    AF["AddressFilter"]
    CS["CoilSequencer"]
    SO["ShiftOut"]
    DM["DebugMux"]
    UART["DiagUart (soll)"]

    IS -->|track| DCC
    IS -->|track| MM
    DCC -->|"cmd: Stream(AccessoryCommand)"| PM
    MM -->|"cmd: Stream(AccessoryCommand)"| PM
    PM -->|"cmd"| LED
    LED -->|"cmd (unverändert)"| AF
    AF -->|"local: Stream(LocalCommand)"| CS
    CS -->|"coils (16 Bit)"| SO
    CS -->|active| LED
    DCC -->|debug| DM
    MM -->|debug| DM
    DM -->|debug| LED
    DCC -->|diag| UART
    MM -->|diag| UART
    CS -->|diag| UART
    CFG -.->|glitch_cycles| IS
    CFG -.->|repeat_window| PM
    CFG -.->|led_mode| LED
    CFG -.->|pulse_len| CS
  end

  ui0 --> IS
  spi --> CFG
  pin_off["ui_in[1] dcc_offset"] -.-> DCC
  pin_block["ui_in[7:2] block"] -.-> AF
  pin_mm["uio[0] mm_enable"] -.-> MM
  pin_mm -.->|select_mm| DM

  SO -->|"sr_data, sr_clk, sr_latch"| sr["uo_out[2:0] → 2 × 74HCT595 → 16 Spulen"]
  SO -->|"direct (im Latch-Takt)"| direct["uo_out[7:4] Spulen Weichen 0 und 1"]
  LED --> led["uo_out[3] Status-LED"]
  DM --> dbg["uio[3:1] Debugsignale"]
  UART -->|tx| tx["uio[4] UART TX"]

  classDef soll stroke-dasharray: 5 5
  class MM,UART soll
```

Extern (für Tests und spätere Platine): 74HCT595 mit Logic-Level-MOSFETs und Freilaufdioden, DIP-Schalter für Adressblock und Optionen, Status-LED, UART-Stiftleiste. Auf dem DevKit übernimmt der Mikrocontroller Projektauswahl, Takt und Versorgung sowie das SPI-Konfigurationswort. An die Pads werden nur 3,3-V-Pegel angelegt (D-010). Die 74HCT595 halten ihre Ausgänge auch bei Reset, stehendem Takt oder abgewähltem Chip und sind nach dem Einschalten undefiniert. Deshalb hat jeder Aufbau, der echte Spulen schaltet, einen externen Watchdog: ein nachtriggerbares Monoflop, das auf die steigende Flanke von `sr_latch` triggert, nach dem Einschalten inaktiv ist und /OE der 595 sowie die Treiber der Direktpins nur freigibt, solange Latch-Impulse kommen; nach 5 ms ohne Impuls sind alle Spulenausgänge aus. `ShiftOut` erzeugt dafür mindestens jede Millisekunde einen Latch-Impuls (D-023, D-026). Betriebsregel: Die Spulenversorgung ist aus, solange auf dem Tiny-Tapeout-Chip ein anderes Projekt ausgewählt ist oder umgeschaltet wird, denn ein anderes Projekt treibt dieselben Pins und kann auch den Watchdog auslösen (D-026).

## 4. Globale Konventionen (gelten für alle Module)

### 4.1 Takt und Reset

- Genau eine Taktdomäne `sync`. Keine weiteren Domänen, keine abgeleiteten Takte, keine Latches.
- Taktfrequenz `F_CLK` = 2 MHz (`timing.F_CLK_HZ`, D-011). Der Takt kommt im Betrieb vom DevKit.
- Reset: `rst_n` aus der Tiny-Tapeout-Schnittstelle. Die Domäne `sync` wird asynchron zurückgesetzt, sobald `rst_n` low wird, und synchron zu `clk` freigegeben (D-008). Nach dem Reset sind alle Spulen aus, auch ohne laufenden Takt.

### 4.2 Zeitbasen

- `TickGen` liefert `tick_1us` und `tick_1ms`. Zeiten ab etwa 1 ms (Pulsdauer, Wiederholungsfenster, LED, Zeitgrenze für gedehnte DCC-Nullen) werden aus diesen Strobes abgeleitet, nicht durch eigene Taktzähler.
- Kurze Zeiten (Halbbits, MM-Pulse, Glitchfilter, UART-Bit, Schiebetakt) werden in Takten gemessen, damit die Auflösung von 0,5 µs erhalten bleibt. Die Taktzahlen stehen in `timing.py`.
- Ausnahme: Die harte Grenze `MAX_PULSE_MS` zählt `CoilSequencer` direkt in Takten (`MAX_PULSE_CYCLES`), damit ein Fehler in `TickGen` nicht normale Abschaltung und harte Grenze zugleich aushebelt (D-024).
- Alle Zeitkonstanten (Bitzeiten, Toleranzen, Impulsdauern, Baudrate) stehen zentral in `timing.py` und werden aus `F_CLK` berechnet; geht eine Umrechnung nicht ganzzahlig auf, bricht der Import mit Fehler ab. Einzige Ausnahme ist die Bitdauer der UART; sie wird gerundet, und der Import bricht ab, wenn die Baudrate um mehr als 1 % abweicht (D-025). Keine Zahlenwerte für Zeiten in den Modulen.

### 4.3 Datenübergabe

- Datenpfade zwischen Modulen sind Streams nach `amaranth.lib.stream` (`valid`, `ready`, `payload`).
- Payloads sind Layouts aus `amaranth.lib.data`, definiert ausschließlich in `interfaces.py`.
- Kein Sender wird je blockiert: Alle Streams sind `always_ready`, `ready` ist konstant 1. Jede Senke nimmt jedes Element in dem Takt an, in dem es anliegt; ein Element ist genau ein Takt mit `valid = 1`. Kann eine Senke ein Element nicht verarbeiten, verwirft sie es selbst (z. B. `DiagUart` während einer laufenden Ausgabe).
- Einstellungen (Adressblock, Optionen aus den Pins; Werte aus dem SPI-Konfigurationswort) sind keine Streams, sondern stehende Signale.

### 4.4 Module

- Jedes Modul ist eine `amaranth.lib.wiring.Component` mit einer Signatur aus `interfaces.py`.
- Das Top-Modul enthält nur Pinzuordnung und Verbindungen (`wiring.connect`), keine eigene Logik.
- Module der Soll-Stufe (`MmReceiver`, `DiagUart`) werden über einen Parameter im Top-Modul eingebunden oder weggelassen, ohne dass andere Module geändert werden müssen. Eingänge, die dann nicht verbunden sind, bleiben auf 0 (kein Element, keine Debugsignale); ohne `MmReceiver` erhält `DebugMux.select_mm` den Wert 0.

## 5. Schnittstellen (der Vertrag)

Die verbindliche Definition ist `hdl/weichendekoder/interfaces.py`. Dieser Abschnitt beschreibt Bedeutung und Verhalten. Bei Widerspruch gilt: erst klären, dann beide Stellen gemeinsam ändern.

### 5.1 Datentypen

Felder sind vom niederwertigsten Bit an aufgeführt (Reihenfolge von `amaranth.lib.data.StructLayout`).

**`Protocol`** (Enum, 1 Bit): `DCC = 0`, `MM = 1`

**`AccessoryCommand`** (15 Bit): ein auf dem Gleis empfangener Schaltbefehl

| Feld | Breite | Bedeutung |
|---|---|---|
| `proto` | 1 | Herkunftsformat |
| `turnout` | 11 | Weichennummer, wie sie die MS2 anzeigt, minus 1 (0-basiert) |
| `position` | 1 | 0 = rund/abzweigend (rote Taste), 1 = gerade (grüne Taste) |
| `activate` | 1 | 1 = Spule einschalten, 0 = Ausschaltbefehl (beendet den laufenden Puls, wenn die Weiche im eigenen Block liegt, D-014) |
| `all_off` | 1 | 1 = laufende Spule unabhängig von der Adresse abschalten (DCC-Reset-Paket, D-012); `turnout`, `position`, `activate` sind dann 0 |

Die Umrechnung von der Paketadresse auf die MS2-Weichennummer geschieht **im jeweiligen Empfänger**, beim DCC-Empfänger abhängig vom Pin für den Adressversatz. Alle Module dahinter kennen nur Weichennummern. Die Zuordnung steht in `docs/protocols.md` und ist durch Mitschnitte belegt. Ein MM-Aus-Paket meldet der `MmReceiver` als Ausschaltbefehl für die erste der vier Weichen der MM-Adresse (D-014).

**`LocalCommand`** (6 Bit): Befehl für eine Weiche dieses Dekoders

| Feld | Breite | Bedeutung |
|---|---|---|
| `index` | 3 | lokale Weiche 0–7 |
| `position` | 1 | wie oben |
| `activate` | 1 | wie oben |
| `all_off` | 1 | wie oben; `index`, `position`, `activate` sind dann 0 |

**`DiagEvent`** (21 Bit, für `DiagUart`, D-021)

| Feld | Breite | Bedeutung |
|---|---|---|
| `kind` | 4 | Enum `DiagKind`: `PACKET_OK` = 0, `CHECKSUM_ERR` = 1, `FRAMING_ERR` = 2, `TIMING_ERR` = 3, `COIL_TIMEOUT` = 4 (5–15 reserviert) |
| `proto` | 1 | Format, sofern zutreffend |
| `data` | 16 | `PACKET_OK`: Bits 10–0 Weichennummer, 11 `position`, 12 `activate`, 13 `all_off`; `COIL_TIMEOUT`: Bits 3–0 Spulennummer; sonst 0 |

**`ReceiverDebug`** (3 Bit, D-019): Strobes, je Ereignis genau einen Takt high

| Feld | Bedeutung |
|---|---|
| `bit` | ein Bit (DCC) bzw. eine Position (MM) wurde dekodiert |
| `packet_ok` | ein vollständiges, fehlerfreies Paket beliebigen Typs (Lok, Idle, Zubehör, …) |
| `error` | ein Empfangsfehler: Prüfsumme, Rahmen oder Zeit, nur in einem begonnenen Paket (DCC: nach Präambel und Startbit); ein Signal in einem anderen Format oder ohne Präambel ist kein Fehler; die Fehlerereignisse im `diag`-Strom gelten ebenso (D-033) |

**`LedMode`** (Enum, 2 Bit, D-020): `COMMAND = 0`, `COIL = 1`, `PACKET = 2`, `ERROR = 3`

**`Config`** (19 Bit, D-017): geprüfte Konfiguration aus `ConfigSpi`. Jedes Feld liegt immer im gültigen Bereich; nach Reset gelten die Standardwerte.

| Feld | Breite | Bedeutung | Gültig | Standard |
|---|---|---|---|---|
| `pulse_len` | 7 | `PULSE_MS` in 10-ms-Schritten | 5–100 (50–1000 ms) | 25 (250 ms) |
| `repeat_window` | 6 | `REPEAT_WINDOW_MS` in 10-ms-Schritten | 1–63 (10–630 ms) | 10 (100 ms) |
| `glitch_cycles` | 4 | Glitchfilter in Takten | 0–15 (0–7,5 µs) | 4 (2 µs) |
| `led_mode` | 2 | `LedMode` | 0–3 | 0 |

**SPI-Konfigurationswort** (`ConfigWord`, 24 Bit, D-017): SPI-Modus 0, MSB zuerst, `cs_n` aktiv low. Ausgewertet wird beim Loslassen von CS.

| Bits | Feld | Regel |
|---|---|---|
| 23–20 | Magic | muss `1101` sein |
| 19–13 | `pulse_len` | außerhalb 5–100 → Standard |
| 12–7 | `repeat_window` | 0 → Standard |
| 6–3 | `glitch_cycles` | immer gültig |
| 2–1 | `led_mode` | immer gültig |
| 0 | reserviert | muss 0 sein |

Das Wort wird vollständig verworfen, wenn nicht genau 24 Bit übertragen wurden, das Magic nicht stimmt oder das reservierte Bit nicht 0 ist. Ein Feld außerhalb seines Bereichs wird durch seinen Standard ersetzt, die übrigen Felder werden übernommen. `MAX_PULSE_MS` und alles andere, was S1–S5 betrifft, ist nicht konfigurierbar.

### 5.2 Module

Alle Streams sind `always_ready` (4.3). Die verbindlichen Signaturen stehen in `interfaces.py`; die Vertragstests TC-IF-06 prüfen jedes Modul gegen diese Tabelle.

| Modul | Eingänge | Ausgänge | Verhalten (Kurzform) |
|---|---|---|---|
| `TickGen` | – | `tick_1us`, `tick_1ms` (je 1 Takt breit) | teilt `F_CLK`; jeder `tick_1ms` fällt auf einen `tick_1us` |
| `ConfigSpi` | `sck`, `mosi`, `cs_n` (Pins) | `config: Config` | liest das Konfigurationswort (5.1), synchronisiert die Pins intern (`cs_n` nach Reset inaktiv); nach Reset Standardwerte |
| `InputSync` | `raw` (Pin), `glitch_cycles` | `track` | invertiert (`track` = 1, wenn der Optokoppler leitet), 2-FF-Synchronisierung; eine Änderung wird erst weitergegeben, wenn sie `glitch_cycles` Takte stabil war |
| `DccReceiver` | `track`, `tick_1us`, `dcc_offset` | `cmd`, `debug: ReceiverDebug`, `diag` | Halbbitmessung, Präambel, Prüfsumme; gibt nur Basic-Accessory-Pakete und Reset-Pakete (`all_off`) aus |
| `MmReceiver` (soll) | `track`, `tick_1us`, `mm_enable` | wie `DccReceiver` | Pulsweitenmessung, Doppelpaketvergleich; gibt nur Magnetartikelpakete aus; bei `mm_enable = 0` still |
| `ProtocolMux` | `dcc_cmd`, `mm_cmd`, `tick_1ms`, `repeat_window` | `cmd` | führt zusammen (gleichzeitig: DCC vor MM); verwirft einen Befehl, der dem zuletzt empfangenen gleicht (Weiche, Position, `activate`, `all_off`), wenn dieser höchstens `REPEAT_WINDOW_MS` zurückliegt; jede Wiederholung startet das Fenster neu (D-018); ein ungültiger Wert von `repeat_window` (0) wirkt wie der Standard (D-025) |
| `StatusLed` | `cmd_in`, `coil_active`, `debug`, `tick_1ms`, `led_mode` | `cmd_out`, `led` | reicht in jedem Modus `cmd_in` unverändert und im selben Takt an `cmd_out` weiter (liegt im Befehlspfad); Modus 0 zählt jedes Element, auch `all_off`; LED nach `led_mode`, in den Modi 0, 2, 3 je Ereignis mindestens `LED_BLINK_MS` an (D-020) |
| `AddressFilter` | `cmd`, `block` | `local` | reicht Befehle für die Weichen `block × 8` bis `block × 8 + 7` als lokale Weiche weiter, außerdem jeden Befehl mit `all_off = 1` |
| `CoilSequencer` | `local`, `tick_1ms`, `pulse_len` | `coils` (16 Bit), `active`, `diag` | `coils[2 × index + position]`; höchstens eine Spule an (S1). Einschaltbefehl: Spule an für `PULSE_MS`, übernommen beim Pulsbeginn (D-016), ungültiger Wert von `pulse_len` wirkt wie der Standard (D-025); Einschaltbefehl für die bereits laufende Spule wird ignoriert (D-013); für eine andere Spule: alte aus, neue an im selben Takt (D-015). Ausschaltbefehl oder `all_off`: laufende Spule sofort aus (D-012, D-014). Unabhängig davon harte Grenze `MAX_PULSE_MS` (S2), in Takten gezählt (D-024): Der Zähler startet, wenn eine Spule eingeschaltet wird, und wird nicht neu gestartet, solange dieselbe Spule an bleibt; danach `COIL_TIMEOUT` |
| `ShiftOut` | `coils`, `tick_1ms` | `sr_data`, `sr_clk`, `sr_latch`, `direct` (4 Bit) | eine Übertragung schiebt einen Schnappschuss von `coils`, `coils[15]` zuerst, danach Latch-Impuls; `coils[0]` landet an QA des ersten 595, `coils[15]` an QH des zweiten; der 595 übernimmt bei steigender Flanke von `sr_clk` bzw. `sr_latch`. Übertragung nach Reset, bei jedem `tick_1ms` (Auffrischung für den Watchdog) und immer dann, wenn `coils` vom zuletzt übernommenen Wort abweicht, auch nach einer Änderung während einer Übertragung. `direct` = Bits 3–0 des übernommenen Worts, wechselt im selben Takt wie die steigende Flanke von `sr_latch` (S1). Schiebetakt `SR_CLK_PHASE_CYCLES` je Phase (D-023) |
| `DebugMux` | `dcc_debug`, `mm_debug`, `select_mm` | `debug` | `select_mm = 1`: MM, sonst DCC (D-019) |
| `DiagUart` (soll) | `coil_diag`, `dcc_diag`, `mm_diag` | `tx` (Ruhepegel 1) | eine Textzeile je Ereignis, 8N1, `UART_BAUD`; Vorrang `coil_diag` vor `dcc_diag` vor `mm_diag`; Ereignisse während einer Ausgabe werden verworfen (D-021) |
| `Top` | Tiny-Tapeout-Ports | Tiny-Tapeout-Ports | nur Pinzuordnung und Verbindungen |

### 5.3 Pinbelegung Version 1

| Pin | Richtung | Funktion |
|---|---|---|
| `ui_in[0]` | In | Gleissignal (Optokoppler, aktiv low) |
| `ui_in[1]` | In | `dcc_offset`: 0 = Zählweise der MS2 laut Mitschnitt, `turnout` = (A − 4) mod 2048 aus der Paketadresse A; 1 = um 4 Weichennummern verschoben, `turnout` = A (D-033) |
| `ui_in[7:2]` | In | `block` (Adressblock 0–63; erste Weichennummer = `block × 8`) |
| `uo_out[0]` | Out | `sr_data` |
| `uo_out[1]` | Out | `sr_clk` |
| `uo_out[2]` | Out | `sr_latch` |
| `uo_out[3]` | Out | Status-LED (`StatusLed`, D-020) |
| `uo_out[7:4]` | Out | Spulen der Weichen 0 und 1 direkt, gleichzeitig mit den 595: `uo_out[4]` = `direct[0]` = Weiche 0 rund, `uo_out[5]` = `direct[1]` = Weiche 0 gerade, `uo_out[6]` = `direct[2]` = Weiche 1 rund, `uo_out[7]` = `direct[3]` = Weiche 1 gerade |
| `uio[0]` | In | `mm_enable` (nur wirksam, wenn `MmReceiver` eingebunden) |
| `uio[1]` | Out | Debug: `bit` |
| `uio[2]` | Out | Debug: `packet_ok` |
| `uio[3]` | Out | Debug: `error` |
| `uio[4]` | Out | UART TX (nur wenn `DiagUart` eingebunden, sonst 1) → RP2350 UART0.rx |
| `uio[5]` | In | Konfiguration SCK → RP2350 SPI1.sck |
| `uio[6]` | In | Konfiguration MOSI → RP2350 SPI1.tx |
| `uio[7]` | In | Konfiguration CS, aktiv low → RP2350 GPIO32 |

Quelle für die RP2350-Zuordnung: TinyTapeout/tt-demo-pcb, README, Abschnitt „RP2 Pinout“. Die RP2350-Pins an `uio[1..4]` (GPIO26–29) muss die Firmware als Eingänge lassen (D-019).

## 6. Sicherheitsanforderungen und Inbetriebnahmehilfen

### 6.1 Sicherheitsanforderungen

Diese Anforderungen haben Vorrang vor allen Funktionswünschen. Jede ist durch mindestens einen Test belegt.

- **S1** Zu keinem Zeitpunkt sind zwei Spulenausgänge gleichzeitig aktiv (gilt für Schieberegister und Direktpins).
- **S2** Kein Spulenausgang ist länger als `MAX_PULSE_MS` aktiv, unabhängig von Einstellungen, Modus und Eingangssignal. Diese Grenze ist nicht abschaltbar.
- **S3** Nach Reset sind alle Spulen aus.
- **S4** Ein fehlerhaftes oder unvollständiges Paket führt nie zu einer Schaltaktion.
- **S5** Bei ausbleibendem oder gestörtem Gleissignal wird eine laufende Spule nach regulärer Dauer abgeschaltet, neue Aktionen gibt es keine.
- ~~**S6** Im Debug-Modus sind alle Spulenausgänge aus.~~ Entfallen mit dem Debug-Modus (D-019). Die Nummern S1–S5 bleiben unverändert.

Grenzen des Chips (D-023, D-026):

- S1–S5 gelten, solange unser Design auf dem Tiny-Tapeout-Chip ausgewählt ist. Ist ein anderes Projekt ausgewählt, treibt es dieselben Pins; dagegen hilft nur die Betriebsregel aus Abschnitt 3 (Spulenversorgung aus). Für die Platine von Version 2 ist eine Verriegelung der Spulenversorgung vorzusehen.
- Bei gehaltenem Reset oder stehendem Takt kann der Chip die Ausgänge der 74HCT595 nicht abschalten, bei stehendem Takt auch die Direktpins nicht. S2 und S3 gelten für diese Fälle nur zusammen mit dem externen Watchdog an `sr_latch` (Abschnitt 3). Eine Spule kann dann höchstens `MAX_PULSE_MS` plus Watchdog-Zeit an sein, also etwa 1205 ms.

### 6.2 Inbetriebnahmehilfen

Weil kein FPGA-Test möglich ist, enthält der Chip Hilfen für den Fall, dass eine Annahme falsch war:

- Adressversatz per Pin (`dcc_offset`), MM per Pin abschaltbar (`mm_enable`)
- Spulen der Weichen 0 und 1 direkt an Pins, damit ein Fehler im Schieberegisterpfad nicht den ganzen Chip unbrauchbar macht
- Drei Debugsignale des Empfängers ständig an `uio[3:1]`, mit einem Logikanalysator mitzuschneiden; mit `mm_enable` wird zwischen DCC und MM gewählt (D-019)
- Status-LED als einfachste Lebenszeichenanzeige, vier Modi (D-020)
- SPI-Konfigurationswort vom RP2350: Pulsdauer, Wiederholungsfenster, Glitchfilter und LED-Modus lassen sich ohne neues Silizium anpassen, jeweils in festen Grenzen (D-017)

## 7. Teststrategie

Das Ergebnis muss gründlich getestet sein. Weil der Code von einer KI erzeugt wird und die Beteiligten den HDL-Code nicht selbst prüfen können, gilt:

- **Menschen prüfen das Was, nicht das Wie.** Prüfgegenstände für Menschen sind die Spezifikation, der Testfallkatalog in Klartext (`docs/test_cases.md`) und die Testergebnisse, nicht der HDL-Code.
- **Tests stützen sich auf unabhängige Quellen:** die Norm, echte Mitschnitte der MS2 und den Testfallkatalog, nicht auf das Verständnis der KI, die den Code geschrieben hat.
- **Jeder Pull Request wird von einer unabhängigen KI-Sitzung geprüft**, die nur Spezifikation, Testfallkatalog und Änderung kennt, nicht den Verlauf der Sitzung, die den Code geschrieben hat.

### 7.1 Testebenen

| Ebene | Werkzeug | Inhalt |
|---|---|---|
| Modultests | pytest + Amaranth-Simulator | jedes Modul einzeln gegen seine Schnittstelle |
| Vertragstests | pytest | jedes Modul implementiert die Signatur aus `interfaces.py` exakt |
| Protokolltests | pytest + Testsignalgenerator | Empfänger gegen normgerechte, grenzwertige und gestörte Signale |
| Mitschnitttests | pytest | Abspielen echter MS2-Mitschnitte aus `tests/captures/`, darunter mindestens ein Mitschnitt von mehreren Minuten realem Betrieb |
| Integrationstests | pytest + Amaranth-Simulator | Gesamtdesign vom Gleissignal bis zu den Pins |
| Sicherheitstests | pytest, zufallsgesteuert | S1–S5 über lange Zufallsfolgen (Pakete, Störungen, Resets, Konfigurationswörter) |
| RTL-Tests | cocotb in der Vorlage | Kernszenarien am exportierten Verilog |
| Gate-Level-Tests | cocotb in der GitHub Action | dieselben Szenarien an der Netzliste, Pflicht vor Einreichung |

### 7.2 Testfallkatalog

`docs/test_cases.md` beschreibt jeden Testfall in Klartext: Kennung, Anforderung (Funktion oder S1–S5), Eingabe, erwartetes Ergebnis, Quelle (Normabschnitt, Mitschnitt oder diese Architektur). Jeder automatische Test verweist auf seine Kennung. Die Studierenden prüfen den Katalog gegen Norm und Mitschnitte. Ein Testfall ohne Quelle gilt als offen.

Pflichtfälle je Empfänger (Auszug):

- nominale Pakete für erste, letzte und mittlere Weiche des Blocks und knapp außerhalb, beide Positionen, `activate` 0 und 1
- beide Einstellungen von `dcc_offset`
- Bitzeiten an beiden Toleranzgrenzen und knapp außerhalb
- zu kurze Präambel, falsche Prüfsumme, abgebrochenes Paket, Störimpulse
- Lok- und Idle-Pakete (müssen ignoriert werden); Reset-Pakete schalten eine laufende Spule ab und lösen nichts aus (D-012)
- Pakete in maximaler Dichte
- Wechsel zwischen DCC und MM ohne Pause (falls MM eingebunden)

### 7.3 Testsignalgenerator

- Liegt in `tools/siggen/`, reines Python, unabhängig vom HDL-Code.
- Erzeugt Flankenfolgen (Zeitstempel, Pegel) für DCC und MM, nominal, grenzwertig oder gezielt fehlerhaft.
- Wird nicht in derselben KI-Sitzung entwickelt wie die Empfänger und wird gegen die Mitschnitte abgeglichen.

### 7.4 Testregeln

- Jede Anforderung und jeder behobene Fehler hat einen Test. Ein Fehler wird erst durch einen Test nachgewiesen, der fehlschlägt, dann behoben.
- Tests werden nicht abgeschwächt, auskommentiert oder gelöscht, um CI grün zu bekommen.
- Erwartungswerte stammen aus dem Testfallkatalog, nie aus dem Simulationsergebnis.

## 8. Mitschnitte

Mitschnitte sind die wichtigste unabhängige Quelle. Sie werden an der Märklin-Anlage vor Ort mit einem Oszilloskop direkt am Gleis zwischen Mittelleiter B und Schienen 0 aufgenommen, weil kein Optokoppler verfügbar ist; der Anteil des Optokopplers (M4, M11) wird nachgeholt (D-028). Ablauf: `docs/measurement_plan.md`.

- Format: Flankenliste als CSV (Zeit in ganzen ns, Pegel 1 = B positiv), erzeugt aus dem Binärexport des Oszilloskops mit `tools/capture_to_edges.py`; Abtastrate mindestens 4 MHz (D-025). Die Rohdaten werden lokal bis zur Einreichung aufbewahrt, nicht im Repo; einzige Ausnahme ist ein kurzer Referenzexport als Testdatensatz für den Konverter (D-028)
- Je Mitschnitt eine Beschreibung in `tests/captures/README.md`: Datum, Aufbau, Einstellung der MS2, was genau geschaltet wurde (Weichennummer, Taste, Format)
- Pflichtumfang bis Di 01.12.: DCC für die Weichen 1, 2, 4, 5, 8, 9, 253–257 und 300, MM für die Weichen 1, 2, 4, 5, 8, 9, 256, 257 und 320 (die MS2 adressiert MM-Weichen 1–320, `docs/protocols.md` 3.2), jeweils beide Tasten; dazu je ein Mitschnitt von mehreren Minuten Betrieb mit fahrenden Loks und Schaltbefehlen. Vollständige Messliste M1–M14 in `docs/protocols.md`, Abschnitt 7
- Klärt offene Punkte O3 und O4 (Abschnitt 10)

## 9. Repository, Abläufe und Zeitplan

### 9.1 Struktur

```
hdl/weichendekoder/      Amaranth-Quellen
  interfaces.py          Signaturen und Layouts (Vertrag)
  timing.py              Zeitkonstanten aus F_CLK
  <modul>.py             je Modul eine Datei
  top.py                 Top-Modul (Pinzuordnung)
src/                     exportiertes Verilog für Tiny Tapeout (generiert, nie von Hand ändern)
tests/unit/              Modul- und Vertragstests
tests/integration/       Integrations- und Sicherheitstests
tests/captures/          MS2-Mitschnitte (CSV) mit README.md
test/                    cocotb-Tests der Vorlage (RTL und Gate-Level)
tools/siggen/            Testsignalgenerator
tools/export.py          Verilog-Export
docs/info.md             Datenblatt für Tiny Tapeout (Englisch)
docs/protocols.md        Protokollwissen, Adresszuordnung, Quellen
docs/test_cases.md       Testfallkatalog
docs/decisions.md        Entscheidungsprotokoll
info.yaml                Tiny-Tapeout-Projektdaten
```

### 9.2 CI (GitHub Actions)

Bei jedem Pull Request: alle pytest-Tests, Prüfung, dass `src/` dem Export aus `hdl/` entspricht, cocotb-RTL-Tests, GDS-Build mit Flächen- und Timingbericht. Ab Fr 04.12. zusätzlich Gate-Level-Tests.

### 9.3 Zusammenarbeit

Ablauf je Arbeitspaket (Einzelheiten in den Punkten unten und in `CLAUDE.md`):

```mermaid
flowchart TD
  I["Issue anlegen"] --> B["Branch #lt;issue-nr#gt;-#lt;kurzname#gt;"]
  B --> C["Kleinschrittige Commits, Tests der geänderten Module lokal"]
  C --> T["Alle Tests und Exportcheck lokal grün"]
  T --> P["Push auf Anweisung, Pull Request eröffnen"]
  P --> X{"Betrifft interfaces.py, timing.py, ARCHITECTURE.md, CLAUDE.md oder die Sicherheitsanforderungen?"}
  X -->|ja| E["eigener Pull Request ohne Implementierungscode"]
  X -->|nein| N["Pull Request"]
  E --> V
  N --> V
  subgraph V["Voraussetzungen für den Merge"]
    CI["grüne CI: pytest, Exportcheck, cocotb-RTL, GDS-Build mit Flächen- und Timingbericht; ab Fr 04.12. Gate-Level-Tests"]
    R["Prüfbericht einer unabhängigen KI-Sitzung"]
    H["Freigabe durch einen Menschen; bei Vertragsdateien durch Prof. Keil (CODEOWNERS)"]
  end
  V -.->|"bei roter CI oder Befunden, die eine Änderung erfordern"| C
  V --> G["Merge in main durch einen Menschen"]
```

- Arbeit wird in GitHub-Issues geplant, ein Issue je Modul oder Teilaufgabe; ein Branch je Issue: `<issue-nr>-<kurzname>`.
- Merge in `main` nur per Pull Request mit grüner CI, Prüfbericht einer unabhängigen KI-Sitzung und Freigabe durch einen Menschen.
- Änderungen an `interfaces.py`, `timing.py`, diesem Dokument und den Sicherheitsanforderungen gibt Prof. Keil frei (CODEOWNERS). Sie kommen in eigene Pull Requests ohne Implementierungscode.

### 9.4 Rollen

| Wer | Aufgaben |
|---|---|
| Prof. Keil | Schnittstellen und Umfang freigeben, Entscheidungspunkte, Freigabe der Einreichung |
| Studierende/r 1 | Mitschnitte an der Anlage, `docs/protocols.md`, Prüfung der Mitschnitttests; KI-Sitzungen für Eingangspfad (`InputSync`, `DccReceiver`, `MmReceiver`, `ProtocolMux`) |
| Studierende/r 2 | Testfallkatalog gegen die Norm prüfen, `docs/info.md`; KI-Sitzungen für Testsignalgenerator und Ausgangspfad (`AddressFilter`, `CoilSequencer`, `ShiftOut`, `DebugMux`) |
| gemeinsam | `TickGen`, `ConfigSpi`, `StatusLed`, `Top`, Integration, cocotb, Gate-Level-Tests |

### 9.5 Zeitplan Version 1

| Tag | Inhalt | Ergebnis |
|---|---|---|
| So 29.11. | Repo aus der GF-Vorlage, Lizenz, CI, GDS-Lauf mit Platzhalter | tatsächliche Tile-Kapazität auf GF bekannt |
| Mo 30.11. | `interfaces.py`, `timing.py`, Modulgerüste, Vertragstests; `F_CLK` festlegen; erste Mitschnitte | **Schnittstellen eingefroren** (tatsächlich: Pull Request #21 am Di 01.12., einen Tag später) |
| Di 01.12. | Testsignalgenerator, `InputSync`, `TickGen`, `DccReceiver`; restliche Mitschnitte; Testfallkatalog | DCC-Empfänger besteht Protokoll- und Mitschnitttests |
| Mi 02.12. | `AddressFilter`, `CoilSequencer`, `ShiftOut`, `DebugMux`, `StatusLed`, `ConfigSpi`, `Top` | DCC-Pfad vollständig, Integrationstest grün, Fläche gemessen |
| Do 03.12. | **Entscheidungspunkt MM und UART**; ggf. `MmReceiver`, `DiagUart` | Umfang Version 1 endgültig |
| Fr 04.12. | Sicherheitstests, cocotb-RTL- und Gate-Level-Tests, Timing | alle Tests grün auf RTL- und Gate-Ebene |
| Sa 05.12. | Lange Mitschnitttests, Fehlerbehebung, `docs/info.md` | **Feature-Freeze**: danach nur noch Fehlerbehebung |
| So 06.12. | Abschlussprüfung durch unabhängige KI-Sitzung, Durchsicht der Testergebnisse | Einreichungsfähiger Stand |
| Mo 07.12. | Einreichung bis 12 Uhr, Rest des Tages Puffer | eingereicht |

## 10. Offene Punkte

| Nr. | Frage | Klärung bis | Stand |
|---|---|---|---|
| O1 | Tile-Größe und Kapazität auf GF 26e, I/O-Spannung laut Datenblatt | So 29.11.; I/O-Spannung Mo 30.11. | Geklärt (29.11., erster GDS-Lauf, Bericht in Issue #1): 2×2 = 711,20 × 325,36 µm (`tile_sizes.yaml` der tt-support-tools); Core 223.686 µm², davon nach Abzug der Tap- und Endcap-Zellen (7.095 µm²) ≈ 216.600 µm² für Logik; Zellbibliothek `gf180mcu_fd_sc_mcu7t5v0`; die Timing-Abnahme läuft in den Corners 3,0 V / 3,3 V / 3,6 V, die Logik wird also mit 3,3 V betrieben (`metrics.json` des GDS-Laufs). Die Bewertung, ob MM und UART passen, erfolgt am Entscheidungspunkt Do 03.12. anhand des GDS-Berichts. I/O-Spannung (01.12., D-010): ohne Einfluss auf das Design; externe Beschaltung mit 3,3-V-Pegeln, bis zu einer Bestätigung der 5-V-Toleranz durch Tiny Tapeout keine 5-V-Signale an die Pads |
| O2 | Taktfrequenz `F_CLK` (Vorschlag 1 MHz) | Mo 30.11. | Geklärt (01.12., D-011): 2 MHz |
| O3 | Welche Weichennummerierung verwendet die MS2 bei DCC? | Di 01.12. (Mitschnitt) | Geklärt (03.12., D-033): linear nach RCN-213, MS2-Weiche n ergibt A = n + 3 (`docs/protocols.md` 2.4) |
| O4 | Bitreihenfolge und Pausenzeiten der MM-Magnetartikelpakete | Mi 02.12. (Mitschnitt) | Geklärt (03.12.): gemessen, `docs/protocols.md` 3.4; die Akzeptanzfenster folgen mit der MM-Entscheidung |
| O5 | Lizenzvermerke für übernommene Dateien der Tiny-Tapeout-Vorlage | So 29.11. | Geklärt (29.11.): Apache-2.0 für eigene Dateien (Abschnitt 1); übernommene Dateien behalten Lizenz und Vermerke, Änderungen werden nach Apache-2.0 §4(b) gekennzeichnet. Umsetzung in `LICENSE`, `NOTICE` und `README.md` mit Issue #1 |

## 11. Ausblick Version 2

Version 2 baut auf denselben Schnittstellen auf und ergänzt Lernmodus mit I²C-EEPROM, Befehlswarteschlange, vier Servokanäle, ggf. Lichtsignale, dazu die Platine (Gleichrichter, Optokoppler, Schieberegister mit Treibern, Servoversorgung). Die Erfahrungen aus der Inbetriebnahme von Version 1 fließen vorher in dieses Dokument ein.
