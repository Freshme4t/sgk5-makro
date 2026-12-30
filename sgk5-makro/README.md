# sgk5-makro

Belegt die Makrotasten M1 bis M5 der Sharkoon SKILLER SGK5 (USB-ID `1017:a002`) unter Linux.
Die Belegung wird in der Tastatur gespeichert.

> **Stand 30.12.2026:** Kombinationen, Makros, Medien- und Maustasten sind an einer echten SGK5 unter
> CachyOS getestet. Profilwechsel, F13 bis F24 und „Programm starten“ sind noch ungetestet.

## Installieren

    cd sgk5-makro
    ./install.sh
    sgk5-makro status

`status` schreibt nichts. Es sollte eine Schnittstelle mit `Zugriff: ja` und den Feature-Reports
0x04, 0x05, 0x06, 0x08 und 0x09 erscheinen. Steht dort
`Zugriff: NEIN`, die Tastatur aus- und wieder einstecken. Die zweite Schnittstelle liefert die normalen Tastendrücke.
Sie bleibt absichtlich gesperrt: `Zugriff: NEIN (wird nicht gebraucht)`.

## Benutzen

`sgk5-makro` öffnet die Oberfläche im Browser (nur lokal erreichbar). Taste wählen, Funktion einstellen,
„In die Tastatur schreiben“ anklicken.

| Funktion | Hinweis |
|---|---|
| Taste oder Kombination | bis zu 4 Tasten gleichzeitig |
| Makro oder Text | bis zu 50 Ereignisse, ein Tastendruck zählt als 2 |
| Medien, Maus, Profilwechsel | läuft in der Tastatur |
| Programm starten | braucht den Hintergrunddienst, er richtet sich selbst ein |

Für Helldivers 2 gibt es Vorlagen: „Makro oder Text“ wählen, dann unter „Helldivers-2-Stratagem“ aussuchen.

Kommandozeile: `sgk5-makro --help`

## Vorher wissen

- Beim Schreiben eines Profils wird die ganze Tastenmatrix dieses Profils gesetzt. Unter Windows
  umbelegte **andere** Tasten stehen danach wieder auf Standard. Die Beleuchtung wird nicht verändert.
- F13 bis F24 sind auswählbar, aber die Tastatur sendet sie möglicherweise nicht.
- Makros und Befehle liegen unverschlüsselt in `~/.config/sgk5-makro/config.json`.

## Wenn etwas nicht stimmt

- Zurück zum Standard (M1 bis M5 = Strg+1 bis Strg+5): `sgk5-makro standard`
- Werksreset ohne PC, laut Handbuch: SKILLER-Taste + Esc einige Sekunden halten.
- „Programm starten“ reagiert nicht: `sgk5-makro ereignisse` starten und die Taste drücken. Erwartet wird
  `Code/Parameter: 0x4000/0x0001` für M1.
- Entfernen: `./install.sh --entfernen`
