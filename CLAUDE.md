# CLAUDE.md – Weichendekoder auf Tiny Tapeout

Maßgebliches Projektdokument: `ARCHITECTURE.md` (Ziel, Umfang Version 1, Schnittstellen, Sicherheitsanforderungen, Teststrategie, Zeitplan)

Weitere Grundlagen: `docs/protocols.md` (DCC- und MM-Protokoll, Adresszuordnung der MS2, Quellen), `docs/test_cases.md` (Testfallkatalog in Klartext), `docs/decisions.md` (getroffene Entscheidungen mit Begründung), `tests/captures/README.md` (Beschreibung der MS2-Mitschnitte)

An diesem Projekt arbeiten mehrere Personen mit jeweils eigenen KI-Sitzungen. Diese Datei gilt für alle Sitzungen gleichermaßen. Sie wird nur per Pull Request mit Freigabe durch Prof. Keil geändert.

## Lage

- Version 1 wird auf **Tiny Tapeout GF 26e** eingereicht. Einreichungsschluss ist **Mo 07.12.2026, ca. 21 Uhr**; geplant ist die Einreichung bis 12 Uhr. Was nach der Einreichung gefunden wird, ist im Silizium nicht mehr zu beheben.
- Der Umfang von Version 1 ist in `ARCHITECTURE.md`, Abschnitt 2, eingefroren. Keine zusätzlichen Funktionen, auch nicht, wenn Fläche frei ist oder eine Erweiterung naheliegt. Funktionen für Version 2 werden nicht vorbereitet.
- Einen FPGA-Prototyp gibt es nicht. Das Design läuft vor der Einreichung nie auf Hardware. Tests sind deshalb die einzige Absicherung.
- Die Beteiligten können Amaranth-Code nicht selbst prüfen. Sie prüfen Spezifikation, Testfallkatalog und Testergebnisse. Alles, was ein Mensch freigeben soll, muss ohne HDL-Kenntnisse verständlich sein.

## Grundregeln für die Zusammenarbeit

1. **Fragen statt Annahmen treffen.** Wenn etwas in den Dokumenten unklar, widersprüchlich oder nicht spezifiziert ist, wird nachgefragt, bevor implementiert wird. Das gilt besonders bei Problemen (z. B. technische Hindernisse, Inkompatibilitäten, fehlgeschlagene Tests, Flächen- oder Timingprobleme, blockierte Aktionen): erst das Problem schildern und Optionen nennen, nicht eigenmächtig umgehen.
2. **Sauberes Design statt schneller Lösungen.** Keine Workarounds, Hacks oder Abkürzungen, die der Architektur widersprechen. Der Zeitdruck ist kein Grund für Ausnahmen; wird es knapp, wird der Umfang gekürzt, nicht die Qualität.
3. **Vorschläge des Nutzers: erst Feedback, dann Umsetzung.** Macht der Nutzer einen Vorschlag, wird dieser zunächst bewertet (Vor- und Nachteile, Bedenken, Alternativen). Implementiert wird erst nach ausdrücklicher Bestätigung.
4. **Interaktive Abfragen im Chat.** Wenn möglich Fragen an den Nutzer interaktiv im Chat stellen.
5. **Protokollwissen belegen.** Aussagen über DCC, MM oder das Verhalten der MS2 werden mit Quelle (Norm und Abschnitt) oder Mitschnitt belegt und in `docs/protocols.md` festgehalten. Was nicht belegt ist, wird als offen markiert und nicht stillschweigend angenommen.
6. **Für Nicht-HDL-Leser erklären.** Jede Änderung wird im Pull Request so beschrieben, dass sie ohne Amaranth-Kenntnisse nachvollziehbar ist: welche Anforderung, welches Verhalten, welche Testfälle, welche Annahmen.

## Schnittstellen sind ein Vertrag

- Die Schnittstellen in `hdl/weichendekoder/interfaces.py` und die Zeitkonstanten in `hdl/weichendekoder/timing.py` sind verbindlich. Sie werden **nie nebenbei** geändert, auch nicht, wenn es die eigene Implementierung vereinfachen würde.
- Passt eine Schnittstelle nicht, wird das Problem geschildert und eine Änderung vorgeschlagen. Die Änderung kommt in einen eigenen Pull Request ohne Implementierungscode und braucht die Freigabe durch Prof. Keil.
- Ein Modul spricht nur über seine Signatur mit anderen Modulen. Kein Zugriff auf interne Signale anderer Module, auch nicht in Tests (Ausnahme: ausdrücklich dokumentierte Debugsignale).
- Jede Sitzung bearbeitet nur die Module ihres Issues. Fehler in fremden Modulen werden als Issue gemeldet, nicht selbst behoben.

## HDL-Regeln

- Amaranth 0.5.x (Version laut `requirements.txt`), Komponenten als `amaranth.lib.wiring.Component`, Datenpfade als `amaranth.lib.stream`, Payloads als `amaranth.lib.data`. Keine veralteten APIs (`Record`, `reset=` statt `init=`, `amaranth.lib.coding`).
- Eine Taktdomäne `sync`. Keine weiteren Domänen, keine abgeleiteten Takte, keine Latches, keine asynchronen Schleifen. Erlaubt ist nur der Reset von `sync`: asynchron gesetzt, synchron freigegeben (D-008).
- Keine Zeitwerte als Zahlen in Modulen. Alle Zeiten kommen aus `timing.py`, aus den Strobes von `TickGen` oder aus den Feldern der SPI-Konfiguration (`Config`, deren Grenzen und Standardwerte wiederum in `timing.py` stehen).
- Jedes Modul hat einen definierten sicheren Zustand nach Reset.
- Fläche ist knapp (4 Tiles auf gf180mcu). Register sparsam einsetzen, Zählerbreiten aus den Konstanten berechnen. Jeder Pull Request nennt den Flächenbedarf laut CI-Bericht und die Veränderung gegenüber `main`.
- Das Verilog in `src/` wird ausschließlich mit `tools/export.py` erzeugt und nie von Hand bearbeitet.

## Sicherheitsanforderungen

Die Anforderungen S1–S5 aus `ARCHITECTURE.md`, Abschnitt 6, haben Vorrang vor jedem Funktionswunsch (S6 ist mit dem Debug-Modus entfallen, D-019).

- Die harte Obergrenze der Spuleneinschaltdauer wird nie abschaltbar, umgehbar oder konfigurierbar gemacht.
- Fast der ganze Pfad vom Gleis bis zur Spule trägt S1–S5. Deshalb gelten alle Module außer `DebugMux` und `DiagUart` sowie `Top` und das Reset-Verhalten als sicherheitsrelevant (D-027). Sie werden nur zusammen mit den zugehörigen Tests geändert.

## Tests

- **Kein Code ohne Test.** Jede Funktion eines Moduls ist durch Modultests abgedeckt, bevor der Pull Request eröffnet wird.
- **Testfallkatalog zuerst.** Neue Testfälle werden zuerst in `docs/test_cases.md` in Klartext beschrieben (Kennung, Anforderung, Eingabe, erwartetes Ergebnis, Quelle). Jeder automatische Test nennt seine Kennung. Ein Testfall ohne Quelle wird als offen markiert.
- **Erwartungswerte nie aus der Simulation.** Erwartete Ergebnisse stammen aus dem Testfallkatalog, der Norm oder den Mitschnitten, nie aus dem, was die Implementierung gerade liefert.
- **Fehler zuerst reproduzieren.** Jeder Fehler wird erst durch einen Test nachgewiesen, der fehlschlägt, dann behoben.
- **Tests nie abschwächen.** Tests werden nicht gelöscht, auskommentiert, gelockert oder mit `skip`/`xfail` versehen, um CI grün zu bekommen. Ist ein Test falsch, wird das geschildert und abgestimmt.
- **Generator und Empfänger getrennt.** Der Testsignalgenerator und die Empfänger werden nie in derselben Sitzung entwickelt oder angepasst.
- **Mitschnitte sind Referenz.** Weicht der Generator von einem Mitschnitt ab, gilt der Mitschnitt. Mitschnitte werden nie verändert, nur ergänzt.
- Vor jedem Commit laufen lokal mindestens die Tests der geänderten Module, vor jedem Pull Request alle Tests (`pytest`) und der Exportcheck.

## Unabhängige Prüfung

Jeder Pull Request wird vor der Freigabe durch einen Menschen von einer **eigenen KI-Sitzung** geprüft, die den Verlauf der entwickelnden Sitzung nicht kennt. Diese Sitzung:

- liest nur `ARCHITECTURE.md`, `docs/protocols.md`, `docs/test_cases.md`, `docs/decisions.md`, die Mitschnittbeschreibung und die Änderung,
- prüft, ob die Implementierung Schnittstelle, Anforderungen und S1–S5 erfüllt, ob die Tests die zugehörigen Testfälle wirklich abdecken und ob Erwartungswerte unabhängig begründet sind,
- schreibt einen Prüfbericht auf Englisch als Kommentar in den Pull Request, mit Befunden nach Schwere sortiert,
- ändert selbst keinen Code.

## Arbeitsweise laut Zeitplan

- Gearbeitet wird nach dem Zeitplan in `ARCHITECTURE.md`, Abschnitt 9.5. Gerät ein Tagesziel in Gefahr, wird das sofort gemeldet, nicht am Abend.
- Ab Feature-Freeze (Sa 05.12.) nur noch Fehlerbehebungen mit reproduzierendem Test.
- Neuentwicklung: Kein Code aus fremden Projekten übernehmen. Andere Dekoder-Projekte dürfen als Referenz für Verhalten gelesen werden; Übernahmen nur nach Rückfrage und mit geprüfter Lizenz.
- Entscheidungen, die von `ARCHITECTURE.md` abweichen oder dort offen sind, werden nach Abstimmung in `docs/decisions.md` festgehalten (Datum, Entscheidung, Begründung, Beteiligte).

## Sprache

- **Englisch:** alles, was im Projekt neu entsteht: Code, Kommentare, Docstrings, Bezeichner, Protokollmeldungen, Texte der Diagnose-UART, Commit-Nachrichten, Issues, Pull-Request-Beschreibungen, PR-Kommentare, Prüfberichte und alle Dokumente in `docs/` sowie `tests/captures/README.md` und `README.md`.
- **Deutsch:** nur `ARCHITECTURE.md` und `CLAUDE.md`. Sie werden nicht übersetzt.
- Im Chat mit dem jeweiligen Bearbeiter wird in dessen Sprache geantwortet.

## Umgebung

- Entwickelt und getestet wird ausschließlich im Devcontainer des Repos (`.devcontainer/`), lokal in Docker, in GitHub Codespaces oder auf einer VM. Werkzeuge werden nie außerhalb des Containers auf dem Host installiert.
- Der Devcontainer enthält: Python, Amaranth, pytest, cocotb, Icarus Verilog, Yosys (als `yowasp-yosys`, ohne PDK; Flipflops und Zellen je Modul mit `tools/area_estimate.py`, Fläche in µm² nur über den GDS-Lauf der CI), jeweils mit festen Versionen. Abhängigkeiten werden nur über `requirements.txt` und die Devcontainer-Konfiguration geändert und im Pull Request begründet.
- Die CI verwendet dieselben Versionen wie der Devcontainer.

## Git und GitHub

- **Repository:** `ferdinandkeil/<repo>` (öffentlich, Zugriff per SSH). Deshalb nie Zugangsdaten, Tokens oder personenbezogene Daten committen. Lokale Testartefakte (Simulationsdumps, `sim_build/`, Berichte) stehen in `.gitignore`.
- **Issues:** Jede Arbeit beginnt mit einem Issue. Die Sitzung arbeitet nur am Umfang dieses Issues.
- **Branches:** ein Branch je Issue nach dem Schema `<issue-nr>-<kurzname>`. Nie direkt auf `main` arbeiten.
- **Commits:** selbstständig und kleinschrittig, nach jedem sinnvollen, in sich abgeschlossenen Schritt. Commit-Nachrichten auf Englisch, kurz und aussagekräftig (was und warum), mit Verweis auf das Issue (`#<nr>`).
- **Push:** nur auf ausdrückliche Anweisung des Bearbeiters. Keine History-Umschreibungen (force-push, rebase veröffentlichter Commits) ohne Rückfrage.
- **Pull Requests:** werden erst nach grüner lokaler Testsuite eröffnet. Die Beschreibung enthält: Bezug zum Issue, Änderung in Klartext, neue Testfälle mit Kennung, Flächenbedarf laut CI, Annahmen und offene Fragen. Merge in `main` nur nach grüner CI, Prüfbericht der unabhängigen Sitzung und Freigabe durch einen Menschen; die KI merged nie selbst.
- **Lizenz:** Apache-2.0 für eigene Dateien. Aus der Tiny-Tapeout-Vorlage übernommene Dateien behalten ihre ursprüngliche Lizenz und ihren Lizenzvermerk; Änderungen an ihnen werden nach Apache-2.0 §4(b) in der Datei kenntlich gemacht.
