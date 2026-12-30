# sgk5-makro: Makrotasten der Sharkoon SKILLER SGK5 unter Linux

Stand: 30.12.2026, Version 1.0. **An der echten Tastatur sind Kombinationen, Makros, Medien- und Maustasten getestet.**

## Ziel

Die Makrotasten M1 bis M5 unter CachyOS frei belegen, ohne Windows. Sharkoon bietet nur einen
Windows-Treiber an. Ein fertiges Linux-Programm wurde bei der Suche am 24.12.2026 nicht gefunden
(`skiller-ctl` unterstützt nur die Skiller Pro Plus und kann keine Makrotasten belegen).

## Hardware und System

- Sharkoon SKILLER SGK5, USB `1017:a002`, 5 Makrotasten, 3 Profile im Tastaturspeicher
- CachyOS (Arch-basiert), KDE Plasma unter Wayland, Shell fish
- Werksreset laut Handbuch: SKILLER-Taste + Esc einige Sekunden halten

## Dateien

| Pfad | Inhalt |
|---|---|
| `sgk5-makro/sgk5_makro.py` | Das ganze Programm: Protokoll, Gerätezugriff, Dienst, Oberfläche (HTML in `HTML`), Kommandozeile |
| `sgk5-makro/install.sh` | Installiert nach `/usr/local`, richtet die udev-Regel ein, `--entfernen` macht es rückgängig |
| `sgk5-makro/70-sgk5-makro.rules` | Zugriff auf hidraw für den angemeldeten Benutzer (`uaccess`), nur USB-Interface 1 |
| `README.md` | Startseite auf GitHub (github.com/Freshme4t/sgk5-makro), **auf Englisch** |
| `sgk5-makro/README.md` | Anleitung für Benutzer |
| `sgk5-makro/PROTOKOLL.md` | USB-Protokoll im Detail, **vor Änderungen am Protokollteil lesen** |
| `tests/test_kern.py` | Kerntests ohne Tastatur |
| `tests/test_oberflaeche.py` | Oberflächentest, braucht Playwright und Chrome/Chromium |

Zur Laufzeit: `~/.config/sgk5-makro/config.json` (Belegung), `~/.local/state/sgk5-makro/` (aktives Profil,
Sperre), `~/.config/autostart/sgk5-makro-dienst.desktop` (nur wenn eine Taste ein Programm startet).

## Befehle

    python3 tests/test_kern.py
    python3 sgk5-makro/sgk5_makro.py anwenden --probe        # zeigt Daten, sendet nichts

`tests/test_oberflaeche.py` klickt auf „In die Tastatur schreiben“. **SGK5 vorher ausstecken**, sonst wird sie beschrieben.

## Erkenntnisse

### Protokoll

- Konfiguration über HID-Feature-Reports: `0x06` Tastenmatrix, `0x08` 30 Slots, `0x09` Makro, `0x05` aktives
  Profil, `0x04` Status (1 = in Ordnung, 3 = beschäftigt).
- M1 bis M5 zeigen in der Matrix auf Slot 0 bis 4 (Codes `0x98` bis `0x9C`). Kombinationen, Makros, Profilwechsel
  und Programmstart stehen im Slot. Medien- und Mauscodes stehen dagegen **direkt in der Matrix**.
- Ein Makro fasst 50 Einträge. Pausen gelten vor dem Ereignis, in 5-ms-Schritten. Über 635 ms kommt ein
  Zusatzeintrag dazu. Bit 7 bedeutet Loslassen.
- Die Raute-Taste hat in dieser Tastatur den Code `0x31`, nicht `0x32`.
- Standard: M1 bis M5 = Strg+1 bis Strg+5.

### Geprüft (ohne Tastatur)

- Oberfläche, Eingabeprüfung und Zugriffsschutz funktionieren im Browser-Test.

### An der Tastatur bestätigt (30.12.2026)

- Firmware-Stand laut USB (`bcdDevice`): `010b`. Zwei Schnittstellen, die Konfiguration liegt auf der zweiten (USB-Interface 1).
- Die Größen der Reports `0x04`, `0x05`, `0x06`, `0x08`, `0x09` und des Input-Reports `0x03` stimmen mit dem Programm überein.
- `status` liefert `Zugriff: ja` und den Statusreport `04 01 00` (in Ordnung).
- `install.sh` und die udev-Regel funktionieren auf CachyOS. `--entfernen` ist noch nicht ausprobiert.

- Schreiben von Profil 1 (`0x06`, `0x08`, `0x05`) wird jeweils mit Status 1 bestätigt. Kombinationen auf M1 bis M5
  funktionieren (Umschalt + A bis E), normale Tasten ebenso. M1 blieb nach dem Aus- und Einstecken erhalten.
- `auslesen` liefert Slots (5 Byte je Slot) und Makros im selben Format wie beim Schreiben. Die Matrix liest es nicht mit.
- Das Schreiben der Slots löscht den Makrospeicher nicht.
- Unbeschriebene Profile haben in Slot 0 bis 4 den Typ `09` (`09 01 1E` bis `09 01 22`), vermutlich Strg+1 bis Strg+5.
- Makros (`0x09`) funktionieren laut Benutzer (30.12.2026, Stratagem-Vorlagen auf M1 bis M5, Modus „Feste Anzahl“).
- Medien- und Maustasten funktionieren laut Benutzer (30.12.2026).
- Die auf Interface 1 beschränkte udev-Regel ist installiert und geprüft: `hidraw0` gesperrt, `hidraw1` zugänglich.

### Nur angenommen

- „Programm starten“ meldet sich mit `0x4000` und Slot + 1.
- F13 bis F24 funktionieren im Slot. In der Matrix sind `0x68` bis `0x6A` und `0x70` bis `0x73` Mediencodes.

## Entscheidungen

| Entscheidung | Grund |
|---|---|
| Belegung in der Tastatur speichern | Funktioniert ohne Hintergrundprogramm |
| hidraw im Benutzerbereich, kein Kernelmodul | Übersteht Kernel-Updates, kein Bauen nötig |
| Eine Python-Datei, nur Standardbibliothek | Keine Zusatzpakete auf CachyOS nötig |
| Oberfläche im Browser | Ohne GUI-Paket nutzbar und automatisch testbar |
| Dienst nur für „Programm starten“, per Autostart-Datei | Erbt die Umgebung der Desktop-Sitzung |
| Reportgrößen vor dem ersten Senden prüfen | Bei unerwarteter Hardware wird nichts geschrieben |
| Anderer Status als 1: weitermachen und melden, bei 3 abbrechen | Bricht nur ab, wenn die Tastatur nicht mehr reagiert |
| Mehr als 10 lange Pausen ablehnen | Sonst würde das Makro stillschweigend gekürzt |
| udev-Regel nur für USB-Interface 1 | Interface 0 liefert die normalen Tastendrücke, sonst könnte jedes Programm des Benutzers mitlesen |
| Beleuchtung, Abtastrate und Report `0x10` nicht anfassen | Für die Makrotasten nicht nötig |

## Vorlagen (Helldivers 2)

`STRATAGEMS` in `sgk5_makro.py` enthält 124 Stratagem-Codes, in der Oberfläche unter „Makro oder Text“ auswählbar.
Quelle: helldivers.wiki.gg/wiki/Stratagems, abgerufen am 30.12.2026. 93 Codes nennt mindestens eine weitere Liste gleich
(keymap.io, powerupgaming.co.uk), die übrigen stehen nur im Wiki, darunter alle Auftrags-Stratagems. Verstärkung, Nachschub, 500kg, Napalm und
Railcannon stimmen auch mit den früheren Makros des Benutzers überein. Strg wird vor den Pfeilen nur angetippt, wie dort.
Gewünscht sind 20 bis 29 ms zwischen den Tasten. Wegen des 5-ms-Rasters wechselt `stratagem()` zufällig zwischen 20 und 25 ms.

## Regeln für Änderungen

- Zugriffsschutz der Oberfläche nicht lockern (nur `127.0.0.1`, Einmal-Link, Cookie, Prüfung von Host und Origin).
  Die Konfiguration enthält Befehle, die der Dienst ausführt.
- Alle Eingaben laufen durch `pruefe()` und `pruefe_aktion()`. Makros müssen jede gedrückte Taste wieder loslassen.
- Nach Änderungen am Protokollteil `test_kern.py` ausführen.
- Keine unbekannten Reports an die Tastatur senden, ohne vorher zu fragen.
- Texte für den Benutzer auf Deutsch, nur die `README.md` im Hauptordner auf Englisch.
- Keine Dateien des Herstellers ins Repository aufnehmen.

## Bekannte Einschränkungen

- Das Schreiben setzt die ganze Matrix und alle 30 Slots des Profils. Unter Windows umbelegte andere Tasten
  gehen in diesem Profil auf Standard zurück.
- Das in der Oberfläche gewählte Profil wird beim Schreiben auch auf der Tastatur aktiv.
- Interface 1 hat selbst einen Tastatur-Report (`0x13`). Ob dort normale Tastendrücke ankommen, ist ungeprüft.
- Makros enthalten nur Tasten, keine Mausklicks. Text geht nur mit deutschem oder US-Layout.
- Belegungen liegen unverschlüsselt auf der Platte, also keine Passwörter als Makro.

## Offene Punkte

1. Erledigt am 30.12.2026: `sgk5-makro status`, Ergebnis siehe „An der Tastatur bestätigt“.
2. Kombinationen, Makros, Medien und Maus sind geprüft. **Als Nächstes:** Profilwechsel.
3. Erledigt am 30.12.2026: Die Belegung bleibt nach dem Aus- und Einstecken erhalten.
4. „Programm starten“ prüfen: `sgk5-makro ereignisse`, Taste drücken (erwartet für M1: `0x4000/0x0001`).
5. F13 bis F24 prüfen, zum Beispiel mit `sudo evtest`. Falls sie nicht ankommen, aus der Auswahl nehmen.
6. `install.sh --entfernen` prüfen. Installation und udev-Regel sind geprüft.
7. Ergebnisse in `PROTOKOLL.md` und hier nachtragen.

Ideen, nicht beschlossen: AUR-Paket (PKGBUILD), Mausklicks in Makros, weitere Tasten umbelegen, Beleuchtung.
