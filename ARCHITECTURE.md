# Projektbeschreibung und Architektur – Weichendekoder auf Tiny Tapeout

Stand: 29.11.2026 · Status: Entwurf, Schnittstellen noch nicht freigegeben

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
7. Debug-Modus: interne Signale des Empfängers auf Ausgangspins

### Soll (nur wenn Entscheidungspunkt am Do 03.12. positiv)

8. Empfang von MM-Magnetartikelpaketen, abschaltbar per Pin
9. Diagnose-UART mit einer Textzeile je empfangenem Befehl bzw. Fehler

Voraussetzung für 8: Bis Mi 02.12. liegen MS2-Mitschnitte vor, die Bitreihenfolge und Pausenzeiten der MM-Magnetartikelpakete belegen. Voraussetzung für beide: Die Fläche reicht laut GDS-Bericht.

### Nicht in Version 1

Servos, Befehlswarteschlange, EEPROM, Lernmodus, Lichtsignale. Sie sind für Version 2 vorgesehen. Neue Funktionen werden in Version 1 nicht aufgenommen, auch wenn Fläche übrig bleibt. Freie Fläche ist Reserve für Timing und Fehlerbehebung.

## 3. Systemübersicht

Das Diagramm zeigt die Module aus Abschnitt 5.2 und die Pins aus Abschnitt 5.3. Durchgezogene Pfeile sind Signale zwischen Modulen; davon sind `cmd` und `local` Streams. Gestrichelte Pfeile sind stehende Einstellungen aus den Pins. Module der Soll-Stufe sind gestrichelt umrandet. Rot markiert sind Punkte, die in Abschnitt 5 noch nicht festgelegt sind; sie werden vor dem Einfrieren der Schnittstellen geklärt.

```mermaid
flowchart LR
  gleis(["Gleis B/0"]) --> opto["Optokoppler (extern)"] --> ui0["ui_in[0]"]

  subgraph top["tt_um_ferdinandkeil_weichendekoder (Top: nur Pinzuordnung und Verbindungen)"]
    direction LR
    IS["InputSync"]
    DCC["DccReceiver"]
    MM["MmReceiver (soll)"]
    PM["ProtocolMux"]
    AF["AddressFilter"]
    CS["CoilSequencer"]
    SO["ShiftOut"]
    DM["DebugMux"]
    UART["DiagUart (soll)"]
    TG["TickGen: tick_1us, tick_100us, tick_1ms an DccReceiver, MmReceiver, CoilSequencer"]
    Q_LED["offen: kein Modul erzeugt die Status-LED; Zeitbasis für das Blinken"]
    Q_DIAG["offen: Zusammenführung der diag-Ereignisse"]
    Q_TICK["offen: ProtocolMux braucht REPEAT_WINDOW_MS, hat laut 5.2 keinen Tick-Eingang"]
    Q_S6["offen: S6 – wer schaltet im Debug-Modus die Spulen am Schieberegister ab?"]
    Q_DBG["offen: welcher Empfänger liefert die Debugsignale, wenn MmReceiver eingebunden ist?"]

    IS -->|track| DCC
    IS -->|track| MM
    DCC -->|"cmd: Stream(AccessoryCommand)"| PM
    MM -->|"cmd: Stream(AccessoryCommand)"| PM
    PM -->|"cmd: Stream(AccessoryCommand)"| AF
    AF -->|"local: Stream(LocalCommand)"| CS
    CS -->|"coils (16 Bit)"| SO
    CS -->|"Spulen Weichen 0 und 1 (laut Verhalten DebugMux)"| DM
    IS -->|"track (Debug)"| DM
    DCC -->|"debug: Bitstrobe, Paket gültig, Prüfsummenfehler"| DM
    MM -->|debug| Q_DBG
    Q_DBG --> DM
    DCC -->|diag| Q_DIAG
    MM -->|diag| Q_DIAG
    CS -->|diag| Q_DIAG
    Q_DIAG --> UART
    Q_TICK --- PM
    Q_S6 --- SO
  end

  ui0 --> IS
  pin_off["ui_in[1] dcc_offset"] -.-> DCC
  pin_block["ui_in[7:2] block"] -.-> AF
  pin_mm["uio[0] mm_enable"] -.-> MM
  pin_dbg["uio[1] debug"] -.-> DM

  SO -->|"sr_data, sr_clk, sr_latch"| sr["uo_out[2:0] → 2 × 74HCT595 → 16 Spulen"]
  DM --> direct["uo_out[7:4] Direktpins / Debug"]
  Q_LED --> led["uo_out[3] Status-LED"]
  UART -->|tx| tx["uio[2] UART TX"]

  classDef soll stroke-dasharray: 5 5
  classDef offen fill:#fdd,stroke:#c00,color:#600
  class MM,UART soll
  class Q_LED,Q_DIAG,Q_TICK,Q_S6,Q_DBG offen
```

Extern (für Tests und spätere Platine): 74HCT595 mit Logic-Level-MOSFETs und Freilaufdioden, DIP-Schalter für Adressblock und Optionen, Status-LED, UART-Stiftleiste. Auf dem DevKit übernimmt der Mikrocontroller Projektauswahl, Takt und Versorgung.

## 4. Globale Konventionen (gelten für alle Module)

### 4.1 Takt und Reset

- Genau eine Taktdomäne `sync`. Keine weiteren Domänen, keine abgeleiteten Takte, keine Latches.
- Taktfrequenz `F_CLK` ist ein Parameter in `timing.py`. Festlegung bis Mo 30.11. (Vorschlag: 1 MHz). Der Takt kommt im Betrieb vom DevKit.
- Reset: `rst_n` aus der Tiny-Tapeout-Schnittstelle. Nach dem Reset sind alle Spulen aus.

### 4.2 Zeitbasen

- Längere Zeiten werden aus den Strobes von `TickGen` abgeleitet, nicht durch eigene Taktzähler.
- Alle Zeitkonstanten (Bitzeiten, Toleranzen, Impulsdauern, Baudrate) stehen zentral in `timing.py` und werden aus `F_CLK` berechnet. Keine Zahlenwerte für Zeiten in den Modulen.

### 4.3 Datenübergabe

- Datenpfade zwischen Modulen sind Streams nach `amaranth.lib.stream` (`valid`, `ready`, `payload`).
- Payloads sind Layouts aus `amaranth.lib.data`, definiert ausschließlich in `interfaces.py`.
- Ein Empfänger von Gleissignalen blockiert nie. Ist der Folgeblock nicht bereit (`ready = 0`), wird das Element verworfen und, falls vorhanden, ein Diagnoseereignis `OVERFLOW` gemeldet.
- Einstellungen (Adressblock, Optionen) sind keine Streams, sondern stehende Signale aus den Eingangspins.

### 4.4 Module

- Jedes Modul ist eine `amaranth.lib.wiring.Component` mit einer Signatur aus `interfaces.py`.
- Das Top-Modul enthält nur Pinzuordnung und Verbindungen (`wiring.connect`), keine eigene Logik.
- Module der Soll-Stufe (`MmReceiver`, `DiagUart`) werden über einen Parameter im Top-Modul eingebunden oder weggelassen, ohne dass andere Module geändert werden müssen.

## 5. Schnittstellen (der Vertrag)

Die verbindliche Definition ist `hdl/weichendekoder/interfaces.py`. Dieser Abschnitt beschreibt Bedeutung und Verhalten. Bei Widerspruch gilt: erst klären, dann beide Stellen gemeinsam ändern.

### 5.1 Datentypen

**`Protocol`** (Enum, 1 Bit): `DCC = 0`, `MM = 1`

**`AccessoryCommand`** (StructLayout): ein auf dem Gleis empfangener Schaltbefehl

| Feld | Breite | Bedeutung |
|---|---|---|
| `proto` | 1 | Herkunftsformat |
| `turnout` | 11 | Weichennummer, wie sie die MS2 anzeigt, minus 1 (0-basiert) |
| `position` | 1 | 0 = rund/abzweigend (rote Taste), 1 = gerade (grüne Taste) |
| `activate` | 1 | 1 = Spule einschalten, 0 = Spule ausschalten |

Die Umrechnung von der Paketadresse auf die MS2-Weichennummer geschieht **im jeweiligen Empfänger**, beim DCC-Empfänger abhängig vom Pin für den Adressversatz. Alle Module dahinter kennen nur Weichennummern. Die Zuordnung steht in `docs/protocols.md` und ist durch Mitschnitte belegt.

**`LocalCommand`** (StructLayout): Befehl für eine Weiche dieses Dekoders

| Feld | Breite | Bedeutung |
|---|---|---|
| `index` | 3 | lokale Weiche 0–7 |
| `position` | 1 | wie oben |
| `activate` | 1 | wie oben |

**`DiagEvent`** (StructLayout, nur wenn `DiagUart` eingebunden)

| Feld | Breite | Bedeutung |
|---|---|---|
| `kind` | 4 | Enum `DiagKind`: `PACKET_OK`, `CHECKSUM_ERR`, `FRAMING_ERR`, `TIMING_ERR`, `OVERFLOW`, `COIL_TIMEOUT` (Rest reserviert) |
| `proto` | 1 | Format, sofern zutreffend |
| `data` | 16 | ereignisabhängig, z. B. Weichennummer und Position |

**`Settings`** (StructLayout): stehende Einstellungen aus den Pins

| Feld | Breite | Bedeutung |
|---|---|---|
| `block` | 6 | Adressblock; erste Weichennummer = `block × 8` |
| `dcc_offset` | 1 | DCC-Adressversatz: 0 = Zählweise laut Mitschnitt, 1 = um 4 Weichennummern verschoben |
| `mm_enable` | 1 | MM-Empfang ein (nur wirksam, wenn `MmReceiver` eingebunden) |
| `debug` | 1 | Debug-Modus |

### 5.2 Module

| Modul | Eingänge | Ausgänge | Verhalten (Kurzform) |
|---|---|---|---|
| `TickGen` | – | `tick_1us`, `tick_100us`, `tick_1ms` (je 1 Takt breit) | teilt `F_CLK` |
| `InputSync` | `raw` (Pin) | `track` | 2-FF-Synchronisierung, Glitchfilter laut `timing.py` |
| `DccReceiver` | `track`, Ticks, `Settings.dcc_offset` | `cmd: Out(Stream(AccessoryCommand))`, `debug` (Bitstrobe, Paket gültig, Prüfsummenfehler), `diag` | Halbbitmessung, Präambel, Prüfsumme; gibt nur Basic-Accessory-Pakete aus |
| `MmReceiver` (soll) | `track`, Ticks, `Settings.mm_enable` | wie `DccReceiver` | Pulsweitenmessung, Doppelpaketvergleich; gibt nur Magnetartikelpakete aus |
| `ProtocolMux` | 1–2 × `cmd` | `cmd` | führt zusammen, unterdrückt Wiederholungen desselben Befehls innerhalb `REPEAT_WINDOW_MS` |
| `AddressFilter` | `cmd`, `Settings.block` | `local: Out(Stream(LocalCommand))` | reicht nur Befehle im eigenen Block weiter, rechnet auf lokale Weiche um |
| `CoilSequencer` | `local`, Ticks | `coils` (16 Bit), `diag` | genau eine Spule gleichzeitig, feste Einschaltdauer `PULSE_MS`, harte Grenze `MAX_PULSE_MS` |
| `ShiftOut` | `coils` | `sr_data`, `sr_clk`, `sr_latch` | überträgt bei jeder Änderung, Latch erst nach vollständigem Schieben |
| `DebugMux` | `Settings.debug`, Debugsignale | 4 Bit für `uo_out[7:4]` | Normalbetrieb: Spulen der Weichen 0 und 1; Debug: interne Signale |
| `DiagUart` (soll) | `diag` | `tx` | eine Textzeile je Ereignis, 8N1, Baudrate aus `timing.py` |
| `Top` | Tiny-Tapeout-Ports | Tiny-Tapeout-Ports | nur Pinzuordnung und Verbindungen |

### 5.3 Pinbelegung Version 1 (Vorschlag)

| Pin | Richtung | Funktion |
|---|---|---|
| `ui_in[0]` | In | Gleissignal (Optokoppler, aktiv low) |
| `ui_in[1]` | In | `dcc_offset` |
| `ui_in[7:2]` | In | `block` (Adressblock 0–63) |
| `uo_out[0]` | Out | `sr_data` |
| `uo_out[1]` | Out | `sr_clk` |
| `uo_out[2]` | Out | `sr_latch` |
| `uo_out[3]` | Out | Status-LED (blinkt kurz bei jedem gültigen Paket für diesen Dekoder) |
| `uo_out[7:4]` | Out | Normal: Spulen der Weichen 0 und 1 direkt (0 rund, 0 gerade, 1 rund, 1 gerade). Debug: `track` synchronisiert, Bitstrobe, Paket gültig, Prüfsummenfehler |
| `uio[0]` | In | `mm_enable` |
| `uio[1]` | In | `debug` |
| `uio[2]` | Out | UART TX (nur wenn `DiagUart` eingebunden, sonst 0) |
| `uio[7:3]` | In | reserviert |

## 6. Sicherheitsanforderungen und Inbetriebnahmehilfen

### 6.1 Sicherheitsanforderungen

Diese Anforderungen haben Vorrang vor allen Funktionswünschen. Jede ist durch mindestens einen Test belegt.

- **S1** Zu keinem Zeitpunkt sind zwei Spulenausgänge gleichzeitig aktiv (gilt für Schieberegister und Direktpins).
- **S2** Kein Spulenausgang ist länger als `MAX_PULSE_MS` aktiv, unabhängig von Einstellungen, Modus und Eingangssignal. Diese Grenze ist nicht abschaltbar.
- **S3** Nach Reset sind alle Spulen aus.
- **S4** Ein fehlerhaftes oder unvollständiges Paket führt nie zu einer Schaltaktion.
- **S5** Bei ausbleibendem oder gestörtem Gleissignal wird eine laufende Spule nach regulärer Dauer abgeschaltet, neue Aktionen gibt es keine.
- **S6** Im Debug-Modus sind alle Spulenausgänge aus.

### 6.2 Inbetriebnahmehilfen

Weil kein FPGA-Test möglich ist, enthält der Chip Hilfen für den Fall, dass eine Annahme falsch war:

- Adressversatz per Pin (`dcc_offset`), MM per Pin abschaltbar (`mm_enable`)
- Spulen der Weichen 0 und 1 direkt an Pins, damit ein Fehler im Schieberegisterpfad nicht den ganzen Chip unbrauchbar macht
- Debug-Modus mit internen Empfängersignalen, mit einem Logikanalysator mitzuschneiden
- Status-LED als einfachste Lebenszeichenanzeige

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
| Sicherheitstests | pytest, zufallsgesteuert | S1–S6 über lange Zufallsfolgen (Pakete, Störungen, Resets, Moduswechsel) |
| RTL-Tests | cocotb in der Vorlage | Kernszenarien am exportierten Verilog |
| Gate-Level-Tests | cocotb in der GitHub Action | dieselben Szenarien an der Netzliste, Pflicht vor Einreichung |

### 7.2 Testfallkatalog

`docs/test_cases.md` beschreibt jeden Testfall in Klartext: Kennung, Anforderung (Funktion oder S1–S6), Eingabe, erwartetes Ergebnis, Quelle (Normabschnitt, Mitschnitt oder diese Architektur). Jeder automatische Test verweist auf seine Kennung. Die Studierenden prüfen den Katalog gegen Norm und Mitschnitte. Ein Testfall ohne Quelle gilt als offen.

Pflichtfälle je Empfänger (Auszug):

- nominale Pakete für erste, letzte und mittlere Weiche des Blocks und knapp außerhalb, beide Positionen, `activate` 0 und 1
- beide Einstellungen von `dcc_offset`
- Bitzeiten an beiden Toleranzgrenzen und knapp außerhalb
- zu kurze Präambel, falsche Prüfsumme, abgebrochenes Paket, Störimpulse
- Lok-, Idle- und Reset-Pakete (müssen ignoriert werden)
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

Mitschnitte sind die wichtigste unabhängige Quelle und werden an der Märklin-Anlage vor Ort mit einem Logikanalysator hinter dem Optokoppler aufgenommen.

- Format: CSV mit Zeitstempel und Pegel, Abtastrate mindestens 1 MHz
- Je Mitschnitt eine Beschreibung in `tests/captures/README.md`: Datum, Aufbau, Einstellung der MS2, was genau geschaltet wurde (Weichennummer, Taste, Format)
- Pflichtumfang bis Di 01.12.: DCC und MM je für die Weichen 1, 2, 4, 5, 8, 9 und eine hohe Nummer (z. B. 300), beide Tasten; dazu je ein Mitschnitt von mehreren Minuten Betrieb mit fahrenden Loks und Schaltbefehlen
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
| gemeinsam | `TickGen`, `Top`, Integration, cocotb, Gate-Level-Tests |

### 9.5 Zeitplan Version 1

| Tag | Inhalt | Ergebnis |
|---|---|---|
| So 29.11. | Repo aus der GF-Vorlage, Lizenz, CI, GDS-Lauf mit Platzhalter | tatsächliche Tile-Kapazität auf GF bekannt |
| Mo 30.11. | `interfaces.py`, `timing.py`, Modulgerüste, Vertragstests; `F_CLK` festlegen; erste Mitschnitte | **Schnittstellen eingefroren** |
| Di 01.12. | Testsignalgenerator, `InputSync`, `TickGen`, `DccReceiver`; restliche Mitschnitte; Testfallkatalog | DCC-Empfänger besteht Protokoll- und Mitschnitttests |
| Mi 02.12. | `AddressFilter`, `CoilSequencer`, `ShiftOut`, `DebugMux`, `Top` | DCC-Pfad vollständig, Integrationstest grün, Fläche gemessen |
| Do 03.12. | **Entscheidungspunkt MM und UART**; ggf. `MmReceiver`, `DiagUart` | Umfang Version 1 endgültig |
| Fr 04.12. | Sicherheitstests, cocotb-RTL- und Gate-Level-Tests, Timing | alle Tests grün auf RTL- und Gate-Ebene |
| Sa 05.12. | Lange Mitschnitttests, Fehlerbehebung, `docs/info.md` | **Feature-Freeze**: danach nur noch Fehlerbehebung |
| So 06.12. | Abschlussprüfung durch unabhängige KI-Sitzung, Durchsicht der Testergebnisse | Einreichungsfähiger Stand |
| Mo 07.12. | Einreichung bis 12 Uhr, Rest des Tages Puffer | eingereicht |

## 10. Offene Punkte

| Nr. | Frage | Klärung bis | Stand |
|---|---|---|---|
| O1 | Tile-Größe und Kapazität auf GF 26e, I/O-Spannung laut Datenblatt | So 29.11.; I/O-Spannung Mo 30.11. | Geklärt (29.11., erster GDS-Lauf, Bericht in Issue #1): 2×2 = 711,20 × 325,36 µm (`tile_sizes.yaml` der tt-support-tools); Core 223.686 µm², davon nach Abzug der Tap- und Endcap-Zellen (7.095 µm²) ≈ 216.600 µm² für Logik; Zellbibliothek `gf180mcu_fd_sc_mcu7t5v0`; die Timing-Abnahme läuft in den Corners 3,0 V / 3,3 V / 3,6 V, die Logik wird also mit 3,3 V betrieben (`metrics.json` des GDS-Laufs). Die Bewertung, ob MM und UART passen, erfolgt am Entscheidungspunkt Do 03.12. anhand des GDS-Berichts. I/O-Spannung (01.12., D-010): ohne Einfluss auf das Design; externe Beschaltung mit 3,3-V-Pegeln, bis zu einer Bestätigung der 5-V-Toleranz durch Tiny Tapeout keine 5-V-Signale an die Pads |
| O2 | Taktfrequenz `F_CLK` (Vorschlag 1 MHz) | Mo 30.11. | offen |
| O3 | Welche Weichennummerierung verwendet die MS2 bei DCC? | Di 01.12. (Mitschnitt) | offen |
| O4 | Bitreihenfolge und Pausenzeiten der MM-Magnetartikelpakete | Mi 02.12. (Mitschnitt) | offen |
| O5 | Lizenzvermerke für übernommene Dateien der Tiny-Tapeout-Vorlage | So 29.11. | Geklärt (29.11.): Apache-2.0 für eigene Dateien (Abschnitt 1); übernommene Dateien behalten Lizenz und Vermerke, Änderungen werden nach Apache-2.0 §4(b) gekennzeichnet. Umsetzung in `LICENSE`, `NOTICE` und `README.md` mit Issue #1 |

## 11. Ausblick Version 2

Version 2 baut auf denselben Schnittstellen auf und ergänzt Lernmodus mit I²C-EEPROM, Befehlswarteschlange, vier Servokanäle, ggf. Lichtsignale, dazu die Platine (Gleichrichter, Optokoppler, Schieberegister mit Treibern, Servoversorgung). Die Erfahrungen aus der Inbetriebnahme von Version 1 fließen vorher in dieses Dokument ein.
