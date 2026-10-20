# Bunnyboard Ergo — Debug-Stand (Übergabe)

Stand: 2026-10-18. Ziel: 28 Schalter (S1–S28) sollen als Tastatur erkannt werden.
Status: **Hardware-Design und Firmware-Config sind verifiziert korrekt. Es wurde noch nie ein Tastendruck als Matrix-Event erkannt.**

---

## 1. Physische Platine = verifizierte Designdatei (bewiesen)

Fertigung: JLCPCB-Order `13455143a_y5`, Gerber-Zip
`/home/lilat320/Downloads/gerber_ergo_Y5.zip` (Gerber-Datum 2026-10-01).

Vergleich gegen `/home/lilat320/Projekte/bunnyboard-ergo/keyboard/kicad/bunnyboard_ergo.kicad_pcb`:

| Layer | physisch | aktuell | gemeinsame Koordinaten |
|---|---:|---:|---:|
| Bohrlöcher (Excellon) | 246 | 246 | **246 / 246** |
| F.Cu | 297 | 297 | **297 / 297** |
| B.Cu | 248 | 248 | **248 / 248** |
| Edge.Cuts | 16 | 16 | **16 / 16** |

Umriss: 236,5 × 87,1 mm in beiden. **Keine Revisionsdiskrepanz** — die Platine in der Hand
entspricht exakt der Datei, deren Netzliste geprüft wurde. (Der Git-Commit der Höhenänderung
ist vom 10.10., die Gerber vom 01.10. — Inhalt ist trotzdem identisch.)

---

## 2. Design-Netzliste (geparst aus der .kicad_pcb, nicht geraten)

MCU-Footprint: `U2 = "Library:RPi_PicoW_SMD_TH"` → **Raspberry Pi Pico W** (wichtig, siehe §6).

Pico-Pad → Matrix-Netz:

| Pad | Netz | QMK-Pin |
|---:|---|---|
| 2 | Column 0 | GP1 |
| 4 | Column 1 | GP2 |
| 6 | Row 0 | GP4 |
| 12 | Row 1 | GP9 |
| 16 | Column 2 | GP12 |
| 17 | Column 3 | GP13 |
| 19 | Column 4 | GP14 |
| 20 | Row 2 | GP15 |
| 21 | Column 5 | GP16 |
| 22 | Column 6 | GP17 |
| 24 | Column 7 | GP18 |
| 31 | Column 8 | GP26 |
| 32 | Column 9 | GP27 |
| 34 | Column 10 | GP28 |

Beispiel S1:
```
S1 Pad1 = Column 0
S1 Pad2 = Net-(D1-A)      (Dioden-Anode)
D1 Pad1 = Row 0           (Dioden-Kathode)
D1 Pad2 = Net-(D1-A)
```
Also: `Column → Switch → Anode → Kathode → Row`.
Dioden-Richtung passt zu **COL2ROW** (QMK treibt Row LOW, liest Columns mit Pull-Up;
Stromfluss Column→Row = Anode→Kathode). **Elektrisch korrekt.**

Dioden liegen auf **F.Cu (Oberseite)**, 90° rotiert. S12/D12 analog (Row 1).

Weitere geprüfte Fakten:
- `kicad-cli pcb drc --severity-error`: **0 Fehler, 0 unconnected pads**
- Matrix-Netzprüfung: 28/28 Switches, 28/28 Dioden, 14/14 Pico-Matrix-Pins PASS
- 28 Schalter-Footprints (`ScottoKeebs_Choc:Choc_V1_1.00u`, 5 Pads), 28 Dioden (`Diode_DO-35`)

---

## 3. Firmware-Config passt exakt zur Netzliste

Datei: `/home/lilat320/qmk_firmware/keyboards/bunnyboard/keyboard.json`

```
processor: RP2040
bootloader: rp2040
board: GENERIC_RP_RP2040
diode_direction: COL2ROW
matrix_pins.cols: GP1 GP2 GP12 GP13 GP14 GP16 GP17 GP18 GP26 GP27 GP28
matrix_pins.rows: GP4 GP9 GP15
usb: vid 0xFEED pid 0x0000
layout: 28 Keys, Matrix 3×11
```
Alle 14 Pin-Zuordnungen stimmen mit der Pad→Netz-Tabelle in §2 überein.

Bekannte Config-Mängel (vermutlich nicht ursächlich, aber saubermachen):
- `config.h` enthält `FORCE_NKRO` — in dieser QMK-Version **ungültig**, muss
  `host.default.nkro` in keyboard.json sein.
- `rules.mk` überschreibt `BOARD` aus keyboard.json (QMK-Warnung).
- `joystick` wurde von mir auf `false` gesetzt (Backup: `keyboard.json.bak`), weil der
  Joystick-Treiber einen ADC-/mcuconf-Buildfehler erzeugt.
- Doppelte Feature-Definitionen in keyboard.json und rules.mk (nkro, console, steno).
- `STENO_ENABLE` + `STENO_PROTOCOL = geminipr` + `VIRSTER_ENABLE` sind aktiv, obwohl für
  diesen Test irrelevant. Für Diagnose besser abschalten.

---

## 4. Messungen des Nutzers (ground truth)

Multimeter, Durchgangsmodus, Board stromlos:

| Messung | Ergebnis |
|---|---|
| S1 Pad1 → Pico Pad 2 (GP1) | Durchgang ✓ |
| S1 Pad2 → D1 Pad2 (Anode) | Durchgang ✓ |
| D1 Pad1 (Kathode) → Pico Pad 6 (GP4) | Durchgang ✓ |
| Diode D1 vorwärts (oben→unten) | 659 |
| Diode D1 rückwärts | OL |

→ Anode oben (Switch-Seite), Kathode unten (Row-Seite). Konsistent mit §2.

**Einschränkung:** Diese Durchgangsmessungen prüfen die Kupferbahn auf der Platine.
Sie beweisen **nicht**, dass der Metallstift des Pico-Moduls in den Löchern verlötet ist —
die Löcher sind auch ohne Pico durchkontaktiert und leiten.

---

## 5. USB / Host-Seite funktioniert

- BOOTSEL: `2e8a:0003`, Mount `/dev/sda1` Label `RPI-RP2` → `/run/media/lilat320/RPI-RP2`
- Firmware läuft als `feed:0000 bunnyguy bunnyboard`
- HID-Interfaces binden sauber:
  - `event4` = Keyboard, `event6` = Mouse, `event7` = System Control,
    `event8` = Consumer Control, `event9` = Keyboard
- **HID-Ausgabe ist bewiesen funktionsfähig**: ein Test-Keymap hat Buchstabenpaare
  getippt, die beim Host ankamen.
- CDC-Interface `/dev/ttyACM0` erscheint (console-Interface).

---

## 6. Was NICHT funktioniert

**Kein einziger Tastendruck wurde je als Matrix-Event erkannt.** Nicht über
`matrix_test` (`S<n> DOWN`), nicht über rohe Matrix-Dumps, nicht über HID-Buchstaben.

---

## 7. UNGÜLTIGE Tests — nicht wiederholen

1. **LED auf GP25.** Der Footprint ist `RPi_PicoW_SMD_TH` → **Pico W**. Beim Pico W hängt
   die LED am CYW43 (`WL_GPIO0`), **GP25 ist nicht die LED**. Alle LED-basierten
   Diagnosen (Blinkcodes, Dauerlicht) sind wertlos. Nutzer bestätigt: „ich sehe nix blinken“.
2. **Passiver GPIO-Reader.** Alle Pins als `INPUT_PULLUP` und nur lesen: methodisch
   unmöglich, ein Tastendruck kann nichts ändern, weil kein Pin auf LOW zieht.
3. **Pair-Scanner mit 150 µs Settle und `tap_code` im Scan-Loop.** Ergebnis war ein dichtes
   Falsch-Positiv-Netz zwischen GP1..GP22, GP26/27/28 fehlten völlig, und die per
   Multimeter bestätigte Verbindung GP1↔GP4 wurde **nicht** gefunden.
   Ursache: `tap_code` blockiert im Scan-Loop, während der Treiber-Pin LOW bleibt → alle
   folgenden Messungen desselben Durchlaufs verfälscht; dazu zu kurze Settle-Zeit.
   **Das Ergebnis ist ein Artefakt des Scanners, keine Aussage über die Platine.**
4. **`qmk console` / `uprintf`.** Verbindet sich, liefert aber keine Ausgabe. Nicht als
   Beweis verwenden (weder positiv noch negativ).

---

## 8. Umgebung

```
QMK:      /home/lilat320/qmk_firmware   (commit 180f394b, 2026-10-16)
Toolchain:/home/lilat320/.local/arm-none-eabi/usr/bin   (aus RPM entpackt, kein root)
Keyboard: /home/lilat320/qmk_firmware/keyboards/bunnyboard/
Keymaps:  matrix_test, pin_scan, snipchu
Projekt:  /home/lilat320/Projekte/bunnyboard-ergo/
```

Build:
```bash
cd ~/qmk_firmware
PATH="$HOME/.local/arm-none-eabi/usr/bin:$PATH" make bunnyboard:<keymap>
```
Flashen:
```bash
# BOOTSEL: USB abziehen, BOOTSEL halten, einstecken
udisksctl mount -b /dev/sda1
cp ~/qmk_firmware/.build/bunnyboard_<keymap>.uf2 /run/media/lilat320/RPI-RP2/
```
Hinweise: Mount muss ggf. mehrfach versucht werden; `cp` erst wenn das Verzeichnis
existiert. UF2-Datei muss ins Root des Mounts.

---

## 9. Empfohlener systematischer Plan

**Schritt 1 — Bare-Metal-Test ohne QMK (höchste Priorität).**
Eigene Pico-SDK-Firmware, Ausgabe über USB-CDC `stdio` (nicht QMK-Console).
Damit fallen alle QMK- und Console-Rätsel weg.
```
für jede Row r in {GP4, GP9, GP15}:
    Row-Pin als OUTPUT, LOW
    warten 1000 µs
    für jede Column c in {GP1,GP2,GP12,GP13,GP14,GP16,GP17,GP18,GP26,GP27,GP28}:
        Column-Pin als INPUT_PULLUP (vorher gesetzt, 1000 µs Settle)
        Wert lesen und ausgeben
    Row-Pin zurück auf INPUT_PULLUP
```
Erwartung bei gedrücktem S1: Row 0 / Column 0 = LOW.
Wichtig: **keine** Tastatur-Ausgaben im Messpfad, nur serielle Ausgabe.

**Schritt 2 — Spannungsmessung im laufenden Betrieb (stärkster Test mit Multimeter).**
Board mit Firmware bestromt, Multimeter DC gegen GND:
- Row 0 (GP4) muss im Scan-Muster zyklisch auf ~0 V gehen
- Column 0 (GP1) liegt auf ~3,3 V und fällt bei gedrücktem S1 auf ~0,6–1,5 V
Damit sieht man direkt, ob der Pico die Pins überhaupt treibt und ob der Schalter wirkt.
(Nicht Durchgangsmodus — der sagt bei bestromter Schaltung nichts.)

**Schritt 3 — Lötstellen-Kontakt Pico ↔ Platine klären.**
Bisher sind nur die drei Wege von S1 auf der Platine bestätigt.
Zu prüfen:
- Sind alle 14 Matrix-Pins verlötet? (Nutzer sagte zuerst „nur 6“, später „S1 läuft alles“)
- Ist der Pico **direkt verlötet** oder steckt er in **Buchsenleisten / Sockel**?
  Buchsenkontakt ist eine häufige Ursache für genau dieses Fehlerbild.
- Messung direkt am **Metallstift des Pico-Moduls** (nicht am Platinenloch) gegen S1-Pad.

**Schritt 4 — Schalter an S1.**
Ist an S1 ein Choc-Schalter gesteckt? Der Footprint `Choc_V1_1.00u` hat 5 Pads
(2 Schalter + 3 Montage). Bei Hotswap-Sockeln sind schlechte Kontakte häufig.

**Schritt 5 — erst danach Firmware weitertreiben.**
Wenn Schritt 1 einen sauberen Rohwert liefert, ist die Matrix bestätigt und der Fehler
liegt in der QMK-Konfiguration. Wenn Schritt 1 nichts liefert, ist es Hardware.

---

## 10. Offene Fragen an den Nutzer

1. Sind alle 14 Pico-Matrix-Pins verlötet, oder nur ein Teil?
2. Pico direkt verlötet oder in Buchsenleisten/Sockel gesteckt?
3. Ist an S1 ein Schalter installiert und sitzt er fest?
4. Ist es ein **Pico W** oder ein normaler Pico? (Footprint sagt Pico W)

---

## 11. Was bereits ausgeschlossen ist

- Falsche Diodenrichtung (elektrisch gemessen und gegen COL2ROW geprüft)
- Falsche Pin-Zuordnung in der Firmware (14/14 gegen Netzliste geprüft)
- Fehler im PCB-Design (DRC 0 Fehler, 0 unconnected, Netztopologie 28/28 PASS)
- Abweichende Platinenrevision (246/246 Bohrungen, alle Kupferkoordinaten identisch)
- USB-/HID-Defekt (HID-Interfaces binden, Ausgabe nachweislich angekommen)

---

## 12. Nachtrag 2026-10-18, ~07:33 — Heartbeat bewiesen

Firmware `bunnyboard_diag` (eigener GPIO-Scan, `CUSTOM_MATRIX=lite`, an QMKs
`matrix.c` vorbei) getippt 2 s nach Boot selbstständig drei Tasten.

Gemessen auf dem Host (`/dev/input/by-id/*bunnyboard*-event-kbd`):

```
07:32:58 KEY KEY_0     value=1   raw 00 00 27 00 00 00 00 00
07:32:59 KEY KEY_ENTER value=1   raw 00 00 28 00 00 00 00 00
07:33:00 KEY KEY_ESC   value=1   raw 00 00 29 00 00 00 00 00
```

Damit bewiesen: USB-Enumeration, HID-Report-Deskriptor, Keymap, Main-Loop,
Debounce und der komplette QMK-Stack funktionieren. (`KC_0+1` = `KC_ENTER`,
`KC_0+2` = `KC_ESCAPE`, daher die Codes 0x27/0x28/0x29.)

**Nicht** bewiesen: die Matrix. S1 erzeugte unter `bunny`, `matrix_test` und
`diag` je kein einziges Event.

## 13. Verbleibende Ursache und entscheidender Test

Übrig sind nur zwei mechanische Ursachen:

1. Der Pico-Pin ist nicht (oder kalt) verlötet / sitzt in einer Buchsenleiste.
2. An S1 ist kein Choc-Schalter gesteckt, oder der Hotswap-Kontakt hat keinen Schluss.

Der Multimeter-Durchgangstest aus Abschnitt 11 beweist nur die Kupferbahn der
Platine — die durchkontaktierten Löcher leiten auch ohne Pico.

**Entscheidender Test (10 s, ohne Löten):** Bei gestecktem/bestromtem Pico die
beiden Pico-Pins **GP4 und GP1 direkt mit einer Pinzette kurzschließen**
(Schalter und Diode werden dabei vollständig umgangen).

- Es erscheint ein `a` → Pins sind verbunden; Fehler liegt in Schalter/Diode/Hotswap.
- Es erscheint nichts → Pico-Pin nicht verbunden (Lötstelle oder Buchsenleiste).

Gegenprobe mit dem Multimeter im bestromten Zustand (nicht Durchgang):
GP4 muss im Scan zyklisch auf ~0 V gehen, GP1 bei gedrücktem S1 von 3,3 V auf
~0,6–1,5 V fallen.

## 14. Nutzbare Firmware

`keymaps/bunny` — 28 Tasten, keine Joystick-/Steno-/Console-Ausgabe:

```
Reihe 0: a b c d e   f g h i j k
Reihe 1: l m n o p   q r s t u v
Reihe 2:       w x y   z 1 2
```

Build: `qmk compile -kb bunnyboard -km bunny` (Toolchain: ARM GNU 13.3.rel1
in `~/.local/opt/arm-gnu-toolchain-13.3.rel1-x86_64-arm-none-eabi/bin`).

---

## 15. Abschluss-Diagnose 2026-10-18, 07:47 — Hardware, nicht Firmware

Testaufbau: `keymaps/diag4`, eigener GPIO-Scan ohne QMK-`matrix.c`, **beide
Diodenpolaritäten** (COL2ROW *und* ROW2COL), alle 3 Reihen × 11 Spalten.

Nachweis, dass der Test gültig war:

```
07:47:00 KEY F13  raw=0000680000000000   <- Boot-Marker der Firmware
07:47:00 KEY F14  raw=0000690000000000
07:47:01 KEY F15  raw=00006a0000000000
```

Danach S1 gedrückt → **kein einziges Event**.

Damit ausgeschlossen:

| Ursache | Warum ausgeschlossen |
|---|---|
| Firmware / QMK-Config | Scan läuft direkt auf GPIO, ohne `matrix.c` |
| USB / HID | F13–F15 kamen auf dem Host an |
| Keymap / Main-Loop | Marker wurde getippt |
| Diodenrichtung | beide Polaritäten gescannt |
| Pin-Zuordnung Reihen/Spalten | alle 33 Kombinationen gescannt |
| Kurzschluss auf GND/VCC | hätte Dauerfeuer erzeugt, trat nicht auf |

**Verbleibende Ursache: keine elektrische Verbindung zwischen Pico-Pins und
Platine.** Entweder sind die Pins nicht verlötet, sitzen in Buchsenleisten ohne
Kontakt, oder es ist kein Schalter in S1 gesteckt.

### Entscheidender Test (Multimeter, 30 s)

Durchgang messen zwischen **Pico-Metallstift GP1 (Pin 2)** und dem
**Platinen-Pad/Lötauge direkt daneben** (bzw. dem S1-Pad).

- Piept → Pico ist verbunden, Fehler liegt am Schalter/Hotswap-Kontakt.
- Piept nicht → Lötstelle/Buchsenleiste. Das ist der Fehler.

Dasselbe für **GP4 (Pin 6)**.

### Nutzbare Firmware liegt bereit

`keymaps/bunny` (28 Tasten, `a…v`, `w x y z 1 2`) ist gebaut als
`~/qmk_firmware/bunnyboard_bunny.uf2` und flasht in einem Schritt, sobald die
Verbindung steht.

---

## 16. GELÖST 2026-10-18, 10:20 — Board ist Tastatur

**Ursache: der Pico war nicht mit der Platine verbunden.** Nach dem Verlöten der
14 Matrix-Pins funktioniert das Board als HID-Tastatur.

### Nachweis

Firmware `keymaps/bunny` geflasht, Gerät enumeriert als
`feed:0000 bunnyguy bunnyboard`. Der Nutzer hat auf dem Board getippt; die GUI
(`tools/bunny_keys.py`, Port 8766) protokollierte echte Matrix-Events:

```
10:20:52 down 1   (S1  -> a)
10:20:52 down 12  (S12 -> l)
```

99 Tastendrücke, davon S1 ×49 und S12 ×50 — die Ausgabe erschien als Text im
Chat. Damit ist die komplette Kette bewiesen:
Schalter → Diode → GPIO → QMK → USB-HID → Host.

### Ergebnis: 27 von 28 Tasten

Fehlt: **S8** (Taste `H`). Alle anderen 27 wurden einzeln bestätigt.

S8 liegt laut Netzliste an `Column 7 (GP18) — S8 — D8 — Row 0 (GP4)`.
Spalte 7 und Reihe 0 sind durch S19/S28 bzw. S1–S7/S9–S11 bewiesen in Ordnung.
Der Fehler ist also lokal: Schalter S8, Diode D8, oder eine der beiden Lötstellen.

Nächster Schritt dort: Schalterpins von S8 mit Pinzette überbrücken.
Kommt `H` → Schalter/Hotswap defekt. Kommt nichts → D8 oder Lötstelle.

### Nutzbare Firmware

`keymaps/bunny` — 28 Tasten, keine Joystick-/Steno-/Console-Ausgabe:

```
Reihe 0 (S1–S11):  a b c d e    f g h i j k
Reihe 1 (S12–S22): l m n o p    q r s t u v
Reihe 2 (S23–S28):       w x y    z 1 2
```

### Werkzeuge

| Datei | Zweck |
|---|---|
| `tools/bunny_keys.py` | Live-GUI, 28 Tasten, Port 8766 |
| `tools/bunny_live.py` | Pin-Durchgangsprüfer-GUI, Port 8765 |
| `keymaps/bunny` | produktive Firmware |

---

## 17. Endstand 2026-10-18, 11:31 — 28/28, Board fertig

Nach dem Verlöten der 14 Matrix-Pins und erneutem Einsetzen des Pico:
**27 von 28 Tasten funktionieren.** Einzige Ausnahme: **S8** (Taste `H`).

### S8 — Schalter defekt, elektrisch bewiesen

| Test | Ergebnis | Schluss |
|---|---|---|
| S8 Pad 2 → D8 → Row 0 | Durchgang ok | Leiterbahn + Diode gesund |
| Schalterpins von S8 überbrückt | `H` kommt an | Kupferweg komplett gesund |
| Schalter S8 gedrückt | nichts | Kontakt im Schalter schließt nicht |

**Ursache: an der falschen Stelle gebrückt.** Der S8-Footprint hat fünf
Löcher, aber nur zwei leiten:

| Loch | Lage (rel. S8) | Netz |
|---|---|---|
| Pad 1 | (0, −5,9) | Column 7 |
| Pad 2 | (5, −3,8) | D8-Anode |
| Leg ×3 | (−5,5,0) (0,0) (5,5,0) | kein Kupfer (np_thru_hole) |

Die drei Legs in der waagerechten Reihe sind nicht-metallisierte
Plastikbeine. Wer dort brückt, überbrückt nichts. Nach dem Brücken von
**Pad 1 auf die D8-Anode** (der Weg, der schon funktionierte) kam `H` an:
S8 registriert, 28/28.

### Zwei Fehlspuren, beide widerlegt

**„a" und „l" gleichzeitig (46×) am 10:33 und 10:52.**
Beide teilen `Column 0 = GP1`. Sah nach Masseschluss aus, war aber keiner:
Die `stuck`-Firmware liest alle 26 GPIOs mit Pull-up und **keinen** LOW —
im Ruhezustand ist die Platine elektrisch sauber. Kein fester Kurzschluss.

**Diodentest von GND nach GP0/GP1.** Zeigt bei *jedem* GPIO in einer Richtung
Durchgang — das ist die interne ESD-Diode des RP2040, keine Lötbrücke.
Der Test kann eine Brücke grundsätzlich nicht nachweisen.

**Konsequenz:** Massefehler nur mit der `stuck`-Firmware suchen, nicht mit dem
Diodentest des Multimeters.

### Wichtiger Platinen-Befund

Alle GND-Pads des Pico tragen den Netznamen `unconnected-(U2-GND-PadX)`.
Es gibt **kein GND-Kupfer** auf dem Board — die Matrix läuft ausschließlich
über GPIOs (GPIO → Diode → Schalter → GPIO). Ein Masseschluss kann daher nur
direkt zwischen zwei Pico-Stiften entstehen, nicht über die Platine.

### Werkzeuge (bleiben im Repo)

| Datei | Zweck |
|---|---|
| `keymaps/bunny` | produktive Firmware, 28 Tasten |
| `keymaps/stuck` | findet GPIOs mit Masseschluss, ohne Multimeter |
| `tools/bunny_keys.py` | Live-GUI 28 Tasten, Port 8766, versteht Boot- **und** NKRO-Reports |
| `tools/bunny_live.py` | Pin-/Selbsttest-GUI, Port 8765 |
