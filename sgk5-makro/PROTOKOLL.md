# USB-Protokoll der Sharkoon SKILLER SGK5

Beschreibt nur die Schnittstelle der Tastatur, ermittelt, um sie unter Linux nutzen zu können. Enthält keinen Code des Herstellers.
An der Tastatur bestätigt (30.12.2026, `bcdDevice` 010b): die Größen der Reports 0x04 bis 0x0B, 0x10 und
Input 3 sowie der Statusreport `04 01 00`. Schreiben von 0x05, 0x06, 0x08 und
0x09, Medien- und Mauscodes in der Matrix, Slot-Typ 2 und 3 (Modus 0) sowie das Rücklesen von 0x08 und 0x09 funktionieren. Die übrigen Slot-Typen und die
Meldungen sind noch nicht bestätigt.

Der Deskriptor nennt außerdem die Feature-Reports 0x0C (8 Byte) und 0xBC (8 Byte), Zweck unbekannt. 0x11 fehlt darin.

- VID `1017`, PID `a002`. Konfiguration über HID-Feature-Reports (Usage-Page `0x0B`),
  Meldungen über Input-Report 3 (Usage-Page `0x0A`).
- Byte 0 = Report-ID, Byte 1 = Gesamtlänge (außer Report 4), Byte 2 = Profil 0 bis 2.

## Feature-Reports

| ID | Länge | Inhalt |
|---|---|---|
| 0x04 | 3 | Lesen: Status in Byte 1 (1 = in Ordnung, 3 = beschäftigt). Schreiben `04 PP 60`: Slots anfordern, `04 PP NN`: Makro NN anfordern |
| 0x05 | 3 | Aktives Profil setzen |
| 0x06 | 0xE0 | Tastenmatrix: 160 Byte ab 0x40 |
| 0x07 | 4 | Bitmaske für Sonderoptionen (nicht benutzt) |
| 0x08 | 0x9A | 30 Slots zu 5 Byte ab Byte 4 |
| 0x09 | 0x82 | Makro eines Slots |
| 0x0A | 0xCC | Beleuchtung (nicht benutzt) |
| 0x0B | 8 | Abtastrate, vermutlich Antwortzeit (nicht benutzt) |
| 0x10 | 3 | Zweck nicht geklärt (nicht benutzt) |
| 0x11 | 0x12 | Zeitstempel (nicht benutzt) |

Reihenfolge: 0x06, 0x08, 0x09. Nach jedem Schreiben 100 bis 200 ms warten und Report 4 abfragen.

## Tastenmatrix (0x06)

Jedes Feld enthält einen HID-Tastencode oder einen Sondercode:
`00` aus, `98` bis `B5` Slot 0 bis 29, `F1` bis `F7` Maus (links, rechts, Mitte, zurück, vorwärts, Doppelklick, Dauerfeuer),
Medien: `68` lauter, `69` leiser, `6A` stumm, `70` Stopp, `71` nächster, `72` Wiedergabe/Pause, `73` vorheriger.
M1 bis M5 liegen auf den Feldern 0x74, 0x69, 0x6A, 0x6B, 0x73.

## Slots (0x08)

| Byte 0 | Bedeutung | Folgebytes |
|---|---|---|
| 0 | leer | |
| 2 | Kombination | bis zu 4 HID-Codes, Zusatztasten als E0 bis E7 |
| 3 | Makro | Modus: 0 = Anzahl, 1 = bis zu einer Taste, 2 = solange gehalten |
| 4 | Profilwechsel | Profil 1 bis 3 |
| 9 | vermutlich Kombination ab Werk (gelesen, nicht benutzt) | Modifikator-Bits, HID-Code |
| 0x0B | Programm starten | meldet sich über Input-Report 3 |

## Makro (0x09)

Byte 3 = Slot, Byte 4 = Wiederholungen, Byte 5 bis 0x1C = Name, Byte 0x1D = Anzahl der Einträge,
ab 0x1E höchstens 50 Paare (Pause, Code). Pause: Bits 0 bis 6 in 5-ms-Schritten, wirkt vor dem Ereignis.
Bit 7 gesetzt = loslassen. Code `02` ist eine reine Pause in 100-ms-Schritten.

## Meldungen (Input-Report 3)

`03 CL CH PL PH`: Code 0x1000 = Profil gewechselt (Parameter 1 bis 3),
0x4000 = Programmtaste (Low-Byte Slot + 1, High-Byte 0 = gedrückt).
