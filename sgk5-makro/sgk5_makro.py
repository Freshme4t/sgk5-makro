#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""sgk5-makro: Makrotasten M1-M5 der Sharkoon SKILLER SGK5 unter Linux belegen.

Die Belegung wird im internen Speicher der Tastatur abgelegt. Nur die Aktion
"Programm starten" braucht den mitlaufenden Hintergrunddienst.
Benoetigt nur Python 3.9+ (keine Zusatzpakete). Protokoll: siehe PROTOKOLL.md
"""
import argparse
import copy
import fcntl
import http.server
import json
import os
import pathlib
import random
import secrets
import select
import signal
import subprocess
import sys
import threading
import time
import urllib.parse

VERSION = "1.0"
VID, PID = 0x1017, 0xA002
MTASTEN = ["M1", "M2", "M3", "M4", "M5"]
MAX_EREIGNISSE = 50

HOME = pathlib.Path.home()
KONFIG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "sgk5-makro" / "config.json"
ZUSTAND = pathlib.Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "sgk5-makro"


class Fehler(Exception):
    """Fehler mit verstaendlicher Meldung fuer den Benutzer."""


# ---------------------------------------------------------------- Tasten ----
# USB-HID-Tastencodes (Usage Page 7): Code -> (Browser-Name, Beschriftung)
def _tasten():
    t = {4 + i: ("Key" + c, c) for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}
    # deutsche Beschriftung: Y und Z sind gegenueber der US-Position vertauscht
    t[0x1C], t[0x1D] = ("KeyY", "Z"), ("KeyZ", "Y")
    t.update({0x1E + i: ("Digit" + c, c) for i, c in enumerate("1234567890")})
    t.update({0x3A + i: (f"F{i+1}", f"F{i+1}") for i in range(12)})
    t.update({0x68 + i: (f"F{i+13}", f"F{i+13}") for i in range(12)})
    t.update({
        0x28: ("Enter", "Enter"), 0x29: ("Escape", "Esc"), 0x2A: ("Backspace", "Rücktaste"),
        0x2B: ("Tab", "Tab"), 0x2C: ("Space", "Leertaste"), 0x2D: ("Minus", "ß"), 0x2E: ("Equal", "´"),
        0x2F: ("BracketLeft", "Ü"), 0x30: ("BracketRight", "+"), 0x31: ("Backslash", "#"),
        0x33: ("Semicolon", "Ö"), 0x34: ("Quote", "Ä"), 0x35: ("Backquote", "^"), 0x36: ("Comma", ","),
        0x37: ("Period", "."), 0x38: ("Slash", "-"), 0x39: ("CapsLock", "Feststelltaste"),
        0x46: ("PrintScreen", "Druck"), 0x47: ("ScrollLock", "Rollen"), 0x48: ("Pause", "Pause"),
        0x49: ("Insert", "Einfg"), 0x4A: ("Home", "Pos1"), 0x4B: ("PageUp", "Bild auf"),
        0x4C: ("Delete", "Entf"), 0x4D: ("End", "Ende"), 0x4E: ("PageDown", "Bild ab"),
        0x4F: ("ArrowRight", "Pfeil rechts"), 0x50: ("ArrowLeft", "Pfeil links"),
        0x51: ("ArrowDown", "Pfeil runter"), 0x52: ("ArrowUp", "Pfeil hoch"),
        0x53: ("NumLock", "Num"), 0x54: ("NumpadDivide", "Num /"), 0x55: ("NumpadMultiply", "Num *"),
        0x56: ("NumpadSubtract", "Num -"), 0x57: ("NumpadAdd", "Num +"), 0x58: ("NumpadEnter", "Num Enter"),
        0x62: ("Numpad0", "Num 0"), 0x63: ("NumpadDecimal", "Num ,"), 0x64: ("IntlBackslash", "<"),
        0x65: ("ContextMenu", "Menü"),
        0xE0: ("ControlLeft", "Strg"), 0xE1: ("ShiftLeft", "Umschalt"), 0xE2: ("AltLeft", "Alt"),
        0xE3: ("MetaLeft", "Super"), 0xE4: ("ControlRight", "Strg rechts"),
        0xE5: ("ShiftRight", "Umschalt rechts"), 0xE6: ("AltRight", "AltGr"), 0xE7: ("MetaRight", "Super rechts"),
    })
    t.update({0x59 + i: (f"Numpad{i+1}", f"Num {i+1}") for i in range(9)})
    return t


TASTEN = _tasten()
MEDIEN = {0x72: "Wiedergabe / Pause", 0x71: "Nächster Titel", 0x73: "Vorheriger Titel",
          0x70: "Stopp", 0x6A: "Stumm", 0x68: "Lauter", 0x69: "Leiser"}
MAUS = {0xF1: "Linksklick", 0xF2: "Rechtsklick", 0xF3: "Mittelklick", 0xF4: "Zurück",
        0xF5: "Vorwärts", 0xF6: "Doppelklick links", 0xF7: "Dauerfeuer links"}
MODI = {0: "Feste Anzahl", 1: "Wiederholen, bis eine Taste gedrückt wird", 2: "Wiederholen, solange gehalten"}


def _zeichen(layout):
    """Zeichen -> (Tastencode, Modifikatoren)."""
    S, G = 0xE1, 0xE6
    z = {" ": (0x2C, ()), "\n": (0x28, ()), "\t": (0x2B, ())}
    for i in range(26):
        c, code = chr(97 + i), 4 + i
        if layout == "de":
            code = {"y": 0x1D, "z": 0x1C}.get(c, code)
        z[c], z[c.upper()] = (code, ()), (code, (S,))
    for i, c in enumerate("1234567890"):
        z[c] = (0x1E + i, ())
    if layout == "de":
        for i, c in enumerate('!"§$%&/()='):
            z[c] = (0x1E + i, (S,))
        for code, a, b in ((0x2D, "ß", "?"), (0x2F, "ü", "Ü"), (0x30, "+", "*"), (0x31, "#", "'"),
                           (0x33, "ö", "Ö"), (0x34, "ä", "Ä"), (0x36, ",", ";"), (0x37, ".", ":"),
                           (0x38, "-", "_"), (0x64, "<", ">")):
            z[a], z[b] = (code, ()), (code, (S,))
        z["°"] = (0x35, (S,))
        for c, code in {"@": 0x14, "€": 0x08, "{": 0x24, "[": 0x25, "]": 0x26, "}": 0x27, "\\": 0x2D,
                        "~": 0x30, "|": 0x64, "µ": 0x10, "²": 0x1F, "³": 0x20}.items():
            z[c] = (code, (G,))
    else:
        for i, c in enumerate("!@#$%^&*()"):
            z[c] = (0x1E + i, (S,))
        for code, a, b in ((0x2D, "-", "_"), (0x2E, "=", "+"), (0x2F, "[", "{"), (0x30, "]", "}"),
                           (0x31, "\\", "|"), (0x33, ";", ":"), (0x34, "'", '"'), (0x35, "`", "~"),
                           (0x36, ",", "<"), (0x37, ".", ">"), (0x38, "/", "?")):
            z[a], z[b] = (code, ()), (code, (S,))
    return z


def text_zu_schritten(text, layout="de", pause=10):
    tab, out = _zeichen(layout), []
    for c in text.replace("\r\n", "\n"):
        if c not in tab:
            raise Fehler(f"Das Zeichen {c!r} lässt sich mit diesem Layout nicht als einfache Taste tippen.")
        code, mods = tab[c]
        out += [{"taste": m, "ab": True, "pause": pause} for m in mods]
        out += [{"taste": code, "ab": True, "pause": pause}, {"taste": code, "ab": False, "pause": pause}]
        out += [{"taste": m, "ab": False, "pause": pause} for m in mods]
    return out


# --------------------------------------------------------- Vorlagen ----
# Helldivers-2-Stratagems, Stand 30.12.2026, Quelle: helldivers.wiki.gg/wiki/Stratagems. Kurzname=Code
# (U hoch, D runter, L links, R rechts).
STRATAGEMS = {g: dict(e.strip().split("=") for e in z.split(",")) for g, z in {
    "Auftrag": """Verstaerkung=UDRLU, Nachschub=DDUR, SOS=UDRU, Eagle Nachladen=UULUR, Buzzard Nachladen=ULDRUU,
        Hoellenbombe=DULDURDU, SEAF Artillerie=RUUD, Leuchtrakete=RRLL, SE Flagge=DUDU, Daten hochladen=LRUUU,
        SSSD A=DDDDDUU, SSSD B=DDDUU, Seismiksonde=UULRDD, Super-Zerstoerer=UUDDLRLR, Videokamera=RDDULLU,
        Frachtcontainer=UUDDRD, Funkrelais=UUDDLLD, Dunkle Fluessigkeit=ULRDUU, Bohrer E-711=DDLLDD,
        Bohrer Tektonik=UDUDUD, Bohrer Prospektion=DDLRDD, Bohrer Hive Breaker=LUDRDD, Bohrer Aquifer=LLLUDRDD""",
    "Orbital": """Orb Precision=RRU, Orb Gas=RRDR, Orb Gatling=RDLUU, Orb Airburst=RRR, Orb 120mm=RRDLRD,
        Orb 380mm=RDUULDD, Orb Walking=RDRDRD, Orb Laser=RDURD, Orb Napalm=RRDLRU, Orb Railcannon=RUDDR,
        Orb Smoke=RRDU, Orb EMS=RRLD, Orb Confetti=RDDUUDDUU""",
    "Eagle und Buzzard": """Eagle 500kg=URDDD, Eagle Airstrike=URDR, Eagle Cluster=URDDR, Eagle Napalm=URDU,
        Eagle Gas=URLR, Eagle Strafing=URR, Eagle 110mm=URUL, Eagle Smoke=URUD, Eagle Fly By=UDDUUDDUU,
        Buzzard Mini-Nuke=ULDDUU, Buzzard Napalm=ULLRDD""",
    "Waffen": """MG-43=DLDUR, Stalwart=DLDUUL, HMG=DLUDD, Bullet Storm=DLDRUL, Maxigun=DLRDUU, AMR=DLRUD,
        Railgun=DRDULR, Autocannon=DLDUUR, Recoilless=DLRRL, EAT-17=DDLUR, EAT Leveller=DDLUD, EAT Napalm=DDLUL,
        Commando=DLUDR, Quasar=DDULR, Spear=DDUDD, WASP=DDUDR, Airburst RL=DUULR, Laser Cannon=DLDUL,
        Nova=DLRDD, Epoch=DLULR, Meltagun=DLULLD, Arc Thrower=DRDULL, Flamethrower=DLUDU, Cremator=DDRDUU,
        Sterilizer=DLUDL, Speargun=DRDLUR, Shield Piercer=DULRDU, Apex=DLLUDL, Granatwerfer=DLULD,
        Belt-Fed GL=DLULUU, De-Escalator=DRULR, Defoliation Tool=DLRRD, Breaching Hammer=DLRLU, One True Flag=DLRRU""",
    "Rucksack": """Supply Pack=DLDUUD, Jump Pack=DUUDU, Hover Pack=DUUDLR, Warp Pack=DLRDLR, Shield Pack=DULRLR,
        Ballistic Shield=DLDDUL, Direct. Shield=DULRUU, Guard Dog=DULURD, Rover=DULURR, Dog Breath=DULURU,
        Hot Dog=DULULL, K-9=DULURL, Port. Hellbomb=DRUUU, C4 Pack=DRUURU, Solo Silo=DURDD, Stone Burner=DRUDD""",
    "Fahrzeug": """Patriot Exo=LDRULDD, Emancipator Exo=LDRULDU, Lumberer Exo=LDRURLU, Breakthrough Exo=LDRLRDU,
        FRV Gunner=LDRDRDU, FRV Supply=LDLLDUR, FRV Incinerator=LDRLDUU, Bastion=LDRDLDUDU, Maelstrom=LDRDLDULR""",
    "Geschuetz": """Sentry MG=DURRU, Sentry Gatling=DURL, Sentry Autocannon=DURULU, Sentry Rocket=DURRL,
        Sentry Mortar=DURRD, Sentry EMS Mortar=DURDR, Sentry Gas Mortar=DURDL, Sentry Laser=DURDUR,
        Sentry Flame=DURDUU, Tesla Tower=DURULR""",
    "Stellung und Minen": """HMG Stellung=DULRRL, AT Stellung=DULRRR, Grenadier Stellung=DRDLR,
        Schildrelais=DDLRLR, Minen AP=DLUR, Minen Brand=DLLD, Minen AT=DLUU, Minen Gas=DLLR""",
}.items()}


def stratagem(name):
    """Vorlage -> Makro: Strg antippen, dann die Pfeile. Pausen wechseln zufaellig zwischen 20 und 25 ms:
    Die Tastatur speichert nur 5-ms-Schritte, mehr Werte gibt es zwischen 20 und 29 ms nicht."""
    code = next((g[name] for g in STRATAGEMS.values() if name in g), None)
    if code is None:
        raise Fehler("Unbekannte Vorlage.")
    folge = [0xE0] + [{"U": 0x52, "D": 0x51, "L": 0x50, "R": 0x4F}[c] for c in code]
    return {"typ": "makro", "name": name, "modus": 0, "anzahl": 1,
            "schritte": [{"taste": c, "ab": ab, "pause": random.choice((20, 25))} for c in folge for ab in (True, False)]}


# ------------------------------------------------------------- Protokoll ----
# Tastenmatrix im Auslieferungszustand (160 Felder). M1-M5 = 0x98-0x9C.
MATRIX = bytes.fromhex(
    "56db4755545348 6a4d5d5c4adc61605f 59d74c49c7575e46d8da5863d3625b5a"
    "e53028d2892a31d92f2e343 8be6587e4 0f132d88e63733d12c27120e10d08a36"
    "cf260c0d06190511 1c180b0a0907161b 1404d608251517ce23222120 1fcd241d"
    "e28be164cc1e2b39c8999a9bd4dde0d5 c2c1c09c98cacbc9c3c4c5c673717072"
    "00000000000085000000000000000000 00000000000000000000000000000000".replace(" ", ""))
assert len(MATRIX) == 160


def makro_paare(schritte):
    """Schritte -> [(Verzoegerungsbyte, Code)]. Die Pause gilt jeweils VOR dem Ereignis."""
    paare, lange = [], 0
    for i, s in enumerate(schritte):
        ms = schritte[i - 1]["pause"]        # i == 0: Pause des letzten Schritts (Schleife)
        if ms > 635:
            if lange == 10:
                raise Fehler("Ein Makro kann höchstens 10 Pausen über 635 ms enthalten.")
            paare.append((ms // 100, 2))     # Zusatzpause in 100-ms-Einheiten
            ms %= 100
            lange += 1
        einheiten = min(127, max(1, ms // 5 + (ms % 5 >= 2)))
        paare.append((einheiten | (0 if s["ab"] else 0x80), s["taste"]))
    return paare


def makro_report(profil, slot, aktion):
    paare = makro_paare(aktion["schritte"])
    if len(paare) > MAX_EREIGNISSE:
        raise Fehler(f"Das Makro braucht {len(paare)} Ereignisse, die Tastatur speichert höchstens {MAX_EREIGNISSE} "
                     "(jeder Tastendruck zählt als 2, Pausen über 635 ms zählen zusätzlich).")
    r = bytearray(0x82)
    r[0:5] = bytes((0x09, 0x82, profil, slot, max(1, aktion.get("anzahl", 1))))
    name = aktion.get("name", "").encode("ascii", "replace")[:23]
    r[5:5 + len(name)] = name
    r[0x1D] = len(paare)
    for i, (d, c) in enumerate(paare):
        r[0x1E + 2 * i], r[0x1F + 2 * i] = d, c
    return bytes(r)


def profil_reports(nr, belegung):
    """Alle Reports fuer ein Profil: Tastenmatrix, Slots, Makros."""
    matrix, slots, makros = bytearray(MATRIX), bytearray(150), []
    for i, m in enumerate(MTASTEN):
        a = belegung[m]
        feld, daten = 0x98 + i, (0,)
        if a["typ"] == "aus":
            feld = 0
        elif a["typ"] in ("medien", "maus"):
            feld = a["code"]
        elif a["typ"] == "kombi":
            daten = (2, *a["tasten"])
        elif a["typ"] == "makro":
            daten = (3, a["modus"])
            makros.append(makro_report(nr, i, a))
        elif a["typ"] == "profil":
            daten = (4, a["ziel"] + 1)
        elif a["typ"] == "programm":
            daten = (0x0B,)
        matrix[MATRIX.index(0x98 + i)] = feld
        slots[5 * i:5 * i + len(daten)] = bytes(daten)
    return [bytes((0x06, 0xE0, nr, 0)) + bytes(60) + bytes(matrix),
            bytes((0x08, 0x9A, nr, 0)) + bytes(slots)] + makros


# --------------------------------------------------------- Konfiguration ----
def standard():
    prof = {m: {"typ": "kombi", "tasten": [0xE0, 0x1E + i]} for i, m in enumerate(MTASTEN)}
    return {"version": 1, "layout": "de", "aktiv": 0, "profile": [copy.deepcopy(prof) for _ in range(3)]}


def _ganz(x, lo, hi, was):
    if isinstance(x, bool) or not isinstance(x, int) or not lo <= x <= hi:
        raise Fehler(f"{was}: Zahl von {lo} bis {hi} erwartet.")
    return x


def _taste(x):
    if isinstance(x, bool) or not isinstance(x, int) or x not in TASTEN:
        raise Fehler(f"Unbekannter Tastencode: {x!r}")
    return x


def pruefe_aktion(a, wo):
    if not isinstance(a, dict):
        raise Fehler(f"{wo}: Ungültige Belegung.")
    typ = a.get("typ")
    if typ == "aus":
        return {"typ": "aus"}
    if typ == "kombi":
        t = a.get("tasten")
        if not isinstance(t, list) or not 1 <= len(t) <= 4:
            raise Fehler(f"{wo}: Eine Kombination besteht aus 1 bis 4 Tasten.")
        t = list(dict.fromkeys(_taste(x) for x in t))
        return {"typ": typ, "tasten": sorted(t, key=lambda x: x < 0xE0)}   # Strg/Alt/... zuerst
    if typ in ("medien", "maus"):
        if a.get("code") not in (MEDIEN if typ == "medien" else MAUS):
            raise Fehler(f"{wo}: Unbekannte Funktion.")
        return {"typ": typ, "code": a["code"]}
    if typ == "profil":
        return {"typ": typ, "ziel": _ganz(a.get("ziel"), 0, 2, f"{wo}, Profil")}
    if typ == "programm":
        b = a.get("befehl")
        if not isinstance(b, str) or not b.strip() or "\0" in b:
            raise Fehler(f"{wo}: Bitte einen Befehl angeben.")
        return {"typ": typ, "befehl": b.strip()}
    if typ == "makro":
        roh = a.get("schritte")
        if not isinstance(roh, list) or not roh:
            raise Fehler(f"{wo}: Das Makro ist leer.")
        if len(roh) > MAX_EREIGNISSE:
            raise Fehler(f"{wo}: Das Makro hat {len(roh)} Ereignisse, möglich sind {MAX_EREIGNISSE} "
                         "(jeder Tastendruck zählt als 2).")
        schritte, unten = [], []
        for s in roh:
            if not isinstance(s, dict) or not isinstance(s.get("ab"), bool):
                raise Fehler(f"{wo}: Ungültiger Makroschritt.")
            s = {"taste": _taste(s.get("taste")), "ab": s["ab"],
                 "pause": _ganz(s.get("pause"), 0, 25000, f"{wo}, Pause in ms")}
            if s["ab"] == (s["taste"] in unten):
                continue                      # doppeltes Druecken / Loslassen ohne Druecken
            unten.append(s["taste"]) if s["ab"] else unten.remove(s["taste"])
            schritte.append(s)
        # Nichts darf haengen bleiben: noch gedrueckte Tasten loslassen
        schritte += [{"taste": t, "ab": False, "pause": 10} for t in reversed(unten)]
        if not schritte:
            raise Fehler(f"{wo}: Das Makro enthält keinen Tastendruck.")
        out = {"typ": typ, "name": str(a.get("name", ""))[:23], "modus": _ganz(a.get("modus", 0), 0, 2, f"{wo}, Modus"),
               "anzahl": _ganz(a.get("anzahl", 1), 1, 255, f"{wo}, Wiederholungen"), "schritte": schritte}
        makro_report(0, 0, out)               # prueft die Laenge
        return out
    raise Fehler(f"{wo}: Unbekannte Aktion {typ!r}.")


def pruefe(k):
    if not isinstance(k, dict) or not isinstance(k.get("profile"), list) or len(k["profile"]) != 3:
        raise Fehler("Die Konfiguration ist ungültig.")
    prof = []
    for n, p in enumerate(k["profile"]):
        if not isinstance(p, dict):
            raise Fehler("Die Konfiguration ist ungültig.")
        prof.append({m: pruefe_aktion(p.get(m), f"P{n+1}/{m}") for m in MTASTEN})
    return {"version": 1, "layout": "us" if k.get("layout") == "us" else "de",
            "aktiv": _ganz(k.get("aktiv", 0), 0, 2, "Aktives Profil"), "profile": prof}


def laden():
    try:
        return pruefe(json.loads(KONFIG.read_text("utf-8")))
    except FileNotFoundError:
        return standard()
    except ValueError as e:
        raise Fehler(f"{KONFIG} ist beschädigt: {e}")


def schreibe_datei(pfad, text):
    pfad.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = pfad.with_name(pfad.name + ".neu")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, pfad)


def speichern(k):
    schreibe_datei(KONFIG, json.dumps(k, ensure_ascii=False, indent=1) + "\n")


def merke_profil(n):
    schreibe_datei(ZUSTAND / "profil", str(n))


def aktuelles_profil():
    try:
        return int((ZUSTAND / "profil").read_text()) % 3
    except (OSError, ValueError):
        return 0


# ----------------------------------------------------------------- Geraet ----
def report_groessen(desc):
    """HID-Report-Deskriptor -> {'feature': {id: Bytes inkl. ID}, 'input': {...}}"""
    bits = {"feature": {}, "input": {}}
    g, stapel, i = {"size": 0, "count": 0, "id": 0}, [], 0
    while i < len(desc):
        p = desc[i]
        if p == 0xFE:
            i += 3 + (desc[i + 1] if i + 1 < len(desc) else 0)
            continue
        n = (0, 1, 2, 4)[p & 3]
        wert, tag = int.from_bytes(desc[i + 1:i + 1 + n], "little"), p & 0xFC
        i += 1 + n
        if tag == 0x74:
            g["size"] = wert
        elif tag == 0x94:
            g["count"] = wert
        elif tag == 0x84:
            g["id"] = wert
        elif tag == 0xA4:
            stapel.append(dict(g))
        elif tag == 0xB4 and stapel:
            g = stapel.pop()
        elif tag in (0xB0, 0x80):
            d = bits["feature" if tag == 0xB0 else "input"]
            d[g["id"]] = d.get(g["id"], 0) + g["size"] * g["count"]
    return {a: {k: 1 + (v + 7) // 8 for k, v in d.items()} for a, d in bits.items()}


def finde_schnittstellen(sysfs="/sys/class/hidraw"):
    out = []
    for p in sorted(pathlib.Path(sysfs).glob("hidraw*")):
        try:
            ue = dict(z.split("=", 1) for z in (p / "device/uevent").read_text().splitlines() if "=" in z)
            _, v, d = (int(x, 16) for x in ue["HID_ID"].split(":"))
            if (v, d) == (VID, PID):
                out.append((f"/dev/{p.name}", report_groessen((p / "device/report_descriptor").read_bytes())))
        except (OSError, KeyError, ValueError):
            continue
    return out


def finde_konfig_schnittstelle():
    alle = finde_schnittstellen()
    if not alle:
        raise Fehler("Keine SKILLER SGK5 (USB-ID 1017:a002) gefunden. Ist sie eingesteckt?")
    for pfad, gr in alle:
        if {4, 5, 6, 8, 9} <= gr["feature"].keys():
            return pfad, gr
    raise Fehler("Tastatur gefunden, aber keine passende Konfigurations-Schnittstelle. Es wurde nichts "
                 "geschrieben. Bitte die Ausgabe von 'sgk5-makro status' weitergeben.")


class Tastatur:
    def __init__(self):
        self.pfad, gr = finde_konfig_schnittstelle()
        self.groessen = gr["feature"]
        try:
            self.fd = os.open(self.pfad, os.O_RDWR | os.O_CLOEXEC)
        except PermissionError:
            raise Fehler(f"Kein Zugriff auf {self.pfad}. Bitte install.sh ausführen und die Tastatur "
                         "danach einmal aus- und wieder einstecken.")
        except OSError as e:
            raise Fehler(f"{self.pfad} lässt sich nicht öffnen: {e.strerror}")
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self.fd)
            raise Fehler("Die Tastatur wird gerade schon beschrieben.")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        os.close(self.fd)

    @staticmethod
    def _ioctl(nr, n):
        return (3 << 30) | (n << 16) | (ord("H") << 8) | nr

    def passend(self, daten):
        """Auf die vom Geraet angegebene Groesse bringen (wie Windows es tut)."""
        soll = self.groessen.get(daten[0])
        if soll is None or soll > len(daten) or any(daten[soll:]):
            raise Fehler(f"Report 0x{daten[0]:02x} hat eine unerwartete Größe (Gerät: {soll}, Programm: "
                         f"{len(daten)}). Es wurde abgebrochen.")
        return daten[:soll]

    def setzen(self, daten):
        try:
            fcntl.ioctl(self.fd, self._ioctl(6, len(daten)), bytearray(daten))
        except OSError as e:
            raise Fehler(f"Die Tastatur hat Report 0x{daten[0]:02x} abgelehnt: {e.strerror}")

    def lesen(self, rid, n):
        b = bytearray(n)
        b[0] = rid
        try:
            m = fcntl.ioctl(self.fd, self._ioctl(7, n), b, True)
        except OSError as e:
            raise Fehler(f"Report 0x{rid:02x} lässt sich nicht lesen: {e.strerror}")
        return bytes(b[:m])

    def warten(self, erste=0.2):
        """Status-Report 4: 3 = beschaeftigt, 1 = in Ordnung."""
        time.sleep(erste)
        st = None
        for i in range(10):
            b = self.lesen(4, 3)
            st = b[1] if len(b) > 1 else None
            if st != 3:
                break
            time.sleep(0.5 if i < 3 else 1.5)
        return st

    def schreiben(self, reports):
        reports, hinweise = [self.passend(r) for r in reports], []   # erst alles pruefen, dann senden
        for r in reports:
            self.setzen(r)
            st = self.warten()
            if st == 3:
                raise Fehler(f"Die Tastatur ist nach Report 0x{r[0]:02x} dauerhaft beschäftigt. Bitte neu einstecken. "
                             "Hilft das nicht: SKILLER-Taste + Esc einige Sekunden halten (Werksreset).")
            if st != 1:                      # weitermachen, aber melden
                hinweise.append(f"0x{r[0]:02x}: Status {st}")
            time.sleep(0.2)
        return hinweise


_schreibsperre = threading.Lock()


def anwenden(k, profile, meldung=lambda s: None):
    reports = []
    for n in profile:
        reports += profil_reports(n, k["profile"][n])
    reports.append(bytes((0x05, 0x03, k["aktiv"])))
    with _schreibsperre, Tastatur() as t:
        meldung(f"Schreibe {len(reports)} Reports nach {t.pfad} ...")
        hinweise = t.schreiben(reports)
    merke_profil(k["aktiv"])
    if hinweise:
        return ("Geschrieben, aber die Tastatur hat nicht alles bestätigt (" + ", ".join(hinweise) +
                "). Bitte die Tasten ausprobieren.")
    return None


# ----------------------------------------------------------------- Dienst ----
def ereignis(b):
    """Input-Report 3 -> (Code, Parameter)"""
    return (b[1] | b[2] << 8, b[3] | b[4] << 8) if len(b) >= 5 and b[0] == 3 else None


def sperre_dienst():
    ZUSTAND.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = open(ZUSTAND / "dienst.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def befehl_fuer(code, par):
    """Setzt bei Profilwechsel das Profil; liefert bei Programmtaste den Befehl."""
    if code == 0x1000 and 1 <= par <= 3:
        merke_profil(par - 1)
    elif code == 0x4000 and 1 <= par <= 5:            # High-Byte 0 = gedrueckt
        a = laden()["profile"][aktuelles_profil()][MTASTEN[par - 1]]
        if a["typ"] == "programm":
            return a["befehl"]
    return None


def lausche(rueckruf):
    """Liest Ereignisse und verbindet sich nach Aus-/Einstecken neu."""
    gemeldet = None
    while True:
        fd = None
        try:
            pfad, _ = finde_konfig_schnittstelle()
            fd = os.open(pfad, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            print(f"Lausche auf {pfad}", flush=True)
            gemeldet = None
            po = select.poll()
            po.register(fd, select.POLLIN)
            while True:
                for _, ev in po.poll():
                    if ev & (select.POLLHUP | select.POLLERR):
                        raise OSError("getrennt")
                    rueckruf(os.read(fd, 64))
        except (Fehler, OSError) as e:
            if str(e) != gemeldet:
                gemeldet = str(e)
                print(f"Warte auf Tastatur: {e}", file=sys.stderr, flush=True)
            time.sleep(2)
        finally:
            if fd is not None:
                os.close(fd)


def dienst():
    sperre = sperre_dienst()
    if not sperre:
        print("Der Dienst läuft bereits.")
        return
    kinder = []

    def bei(b):
        kinder[:] = [p for p in kinder if p.poll() is None]
        e = ereignis(b)
        try:
            cmd = e and befehl_fuer(*e)
        except Fehler as f:
            print(f, file=sys.stderr, flush=True)
            return
        if cmd:
            print("Starte:", cmd, flush=True)
            kinder.append(subprocess.Popen(cmd, shell=True, cwd=HOME, start_new_session=True,
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL))
    lausche(bei)


def dienst_sicherstellen(k):
    """Startet den Dienst samt Autostart, falls eine Taste ein Programm startet."""
    auto = KONFIG.parent.parent / "autostart" / "sgk5-makro-dienst.desktop"
    braucht = any(a["typ"] == "programm" for p in k["profile"] for a in p.values())
    if not braucht:
        auto.unlink(missing_ok=True)
    else:
        schreibe_datei(auto, "[Desktop Entry]\nType=Application\nName=SGK5 Makrotasten (Dienst)\n"
                             f'Exec="{sys.executable}" "{os.path.abspath(__file__)}" dienst\nNoDisplay=true\n')
        f = sperre_dienst()
        if f:
            f.close()
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "dienst"], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ------------------------------------------------------------ Oberflaeche ----
def seite():
    daten = {"tasten": {str(c): list(v) for c, v in TASTEN.items()}, "medien": MEDIEN, "maus": MAUS,
             "modi": MODI, "vorlagen": {g: list(v) for g, v in STRATAGEMS.items()}, "max": MAX_EREIGNISSE, "version": VERSION}
    js = json.dumps(daten, ensure_ascii=False).replace("<", "\\u003c")
    return HTML.replace("__DATEN__", js).encode()


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


class Handler(http.server.BaseHTTPRequestHandler):
    einmal = sitzung = ""
    puls = 0.0
    server_version, sys_version = "sgk5-makro", ""

    def log_message(self, *_):
        pass

    def antwort(self, code, inhalt, typ="application/json; charset=utf-8", kopf=()):
        if not isinstance(inhalt, bytes):
            inhalt = json.dumps(inhalt, ensure_ascii=False).encode()
        self.send_response(code)
        for a, b in (("Content-Type", typ), ("Content-Length", str(len(inhalt))), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                      "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"), *kopf):
            self.send_header(a, b)
        self.end_headers()
        self.wfile.write(inhalt)

    def erlaubt(self):
        """Nur die eigene Seite darf zugreifen, keine fremde Webseite."""
        eigen = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != eigen or self.headers.get("Origin") not in (None, f"http://{eigen}"):
            return False
        for c in (self.headers.get("Cookie") or "").split(";"):
            n, _, w = c.strip().partition("=")
            if n == f"sgk5_{self.server.server_port}" and secrets.compare_digest(w.encode(), self.sitzung.encode()):
                Handler.puls = time.monotonic()
                return True
        return False

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        start = urllib.parse.parse_qs(u.query).get("start", [""])[0]
        if u.path == "/" and start and self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}":
            if self.einmal and secrets.compare_digest(start.encode(), self.einmal.encode()):
                Handler.einmal, Handler.puls = "", time.monotonic()
                cookie = f"sgk5_{self.server.server_port}={self.sitzung}; HttpOnly; SameSite=Strict; Path=/"
                return self.antwort(303, b"", kopf=(("Set-Cookie", cookie), ("Location", "/")))
        if not self.erlaubt():
            return self.antwort(403, "Kein Zugriff. Bitte sgk5-makro neu starten.".encode(), "text/plain; charset=utf-8")
        if u.path == "/":
            return self.antwort(200, seite(), "text/html; charset=utf-8")
        if u.path == "/api/konfig":
            try:
                return self.antwort(200, {"konfig": laden()})
            except Fehler as e:
                return self.antwort(200, {"konfig": standard(), "fehler": str(e)})
        if u.path == "/api/geraet":
            try:
                pfad, _ = finde_konfig_schnittstelle()
                if not os.access(pfad, os.R_OK | os.W_OK):
                    raise Fehler("Tastatur gefunden, aber ohne Zugriffsrecht. Bitte install.sh ausführen und neu einstecken.")
                return self.antwort(200, {"ok": True, "text": f"SGK5 verbunden ({pfad})"})
            except Fehler as e:
                return self.antwort(200, {"ok": False, "text": str(e)})
        self.antwort(404, {"fehler": "Nicht gefunden"})

    def do_POST(self):
        if not self.erlaubt() or self.headers.get("Content-Type") != "application/json":
            return self.antwort(403, {"fehler": "Kein Zugriff"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n < 1_000_000:
                raise Fehler("Ungültige Anfrage.")
            d = json.loads(self.rfile.read(n))
            if not isinstance(d, dict):
                raise Fehler("Ungültige Anfrage.")
            if self.path == "/api/text":
                s = text_zu_schritten(str(d.get("text", "")), d.get("layout"), _ganz(d.get("pause", 10), 0, 25000, "Pause"))
                return self.antwort(200, {"schritte": s})
            if self.path == "/api/vorlage":
                return self.antwort(200, {"makro": stratagem(str(d.get("name", "")))})
            if self.path in ("/api/speichern", "/api/anwenden"):
                k = pruefe(d.get("konfig"))
                speichern(k)
                hinweis = None
                if self.path == "/api/anwenden":
                    hinweis = anwenden(k, range(3) if d.get("alle") else [k["aktiv"]])
                    dienst_sicherstellen(k)
                return self.antwort(200, {"konfig": k, "hinweis": hinweis})
            if self.path == "/api/beenden":
                self.antwort(200, {})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self.antwort(404, {"fehler": "Nicht gefunden"})
        except Fehler as e:
            self.antwort(400, {"fehler": str(e)})
        except (ValueError, OSError) as e:
            self.antwort(400, {"fehler": f"Fehler: {e}"})


def gui(browser=True):
    srv = Server(("127.0.0.1", 0), Handler)
    Handler.einmal, Handler.sitzung, Handler.puls = secrets.token_urlsafe(24), secrets.token_urlsafe(32), time.monotonic()
    url = f"http://127.0.0.1:{srv.server_port}/?start={Handler.einmal}"
    print(f"Oberfläche: {url}\nBeenden mit Strg+C oder über die Schaltfläche.", flush=True)
    if browser:
        try:
            subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            print("Bitte die Adresse oben im Browser öffnen.")

    def aufpasser():                       # beendet sich, wenn das Fenster 5 Minuten zu ist
        while time.monotonic() - Handler.puls < 300:
            time.sleep(5)
        srv.shutdown()
    threading.Thread(target=aufpasser, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


HTML = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SGK5 Makrotasten</title>
<style>
:root{color-scheme:light dark;--bg:#eceef0;--fl:#fff;--fl2:#f4f5f7;--tx:#1b1f24;--tx2:#5a636e;--li:#cfd4da;--ak:#0b6b5d;--akt:#fff;--cap:#2b3037;--capt:#f2f4f6;--rot:#b3261e;--gr:#17713a}
@media(prefers-color-scheme:dark){:root{--bg:#15181b;--fl:#1f2327;--fl2:#282d32;--tx:#e9ecef;--tx2:#a3acb6;--li:#3b424a;--ak:#4cc7b0;--akt:#06231e;--cap:#30363d;--capt:#f2f4f6;--rot:#ff8a80;--gr:#6fd08f}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,"Noto Sans",sans-serif}
main{max-width:940px;margin:0 auto;padding:24px 20px 120px}
header{display:flex;flex-wrap:wrap;gap:8px 20px;align-items:baseline;justify-content:space-between}
h1{font-size:1.5rem;margin:0}h2{font-size:1.15rem;margin:0 0 14px}
#geraet{color:var(--tx2)}#geraet.ok{color:var(--gr)}#geraet.nein{color:var(--rot)}
button,select,input,textarea{font:inherit;color:inherit}
button{cursor:pointer;border:1px solid var(--li);background:var(--fl);border-radius:7px;padding:8px 14px}
button:hover{border-color:var(--tx2)}button:disabled{opacity:.5;cursor:default}
:focus-visible{outline:3px solid var(--ak);outline-offset:2px}
.haupt{background:var(--ak);border-color:var(--ak);color:var(--akt);font-weight:600}
.profile{display:flex;gap:6px;margin:22px 0 14px}
.profile button[aria-pressed=true]{background:var(--tx);color:var(--bg);border-color:var(--tx)}
.tasten{display:grid;grid-template-columns:repeat(5,1fr);gap:10px}
.tasten button{background:var(--cap);color:var(--capt);border:2px solid transparent;border-bottom:5px solid #0006;border-radius:9px;min-height:104px;text-align:left;padding:10px 12px;display:flex;flex-direction:column;justify-content:space-between;gap:8px;min-width:0}
.tasten b{font-size:1.2rem}.tasten span{font-size:.875rem;line-height:1.3;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.tasten button[aria-pressed=true]{border-color:var(--ak);box-shadow:0 0 0 2px var(--ak)}
section{background:var(--fl);border:1px solid var(--li);border-radius:10px;padding:20px;margin-top:18px}
label{display:block;font-weight:600;margin-bottom:5px}label.w{font-weight:400;display:flex;gap:8px;align-items:center;margin:0}
select,input[type=text],input[type=number],textarea{width:100%;background:var(--fl2);border:1px solid var(--li);border-radius:7px;padding:8px 10px}
input[type=checkbox]{width:18px;height:18px;accent-color:var(--ak)}
input[type=number]{width:7em}
.feld{margin-top:16px;max-width:560px}.reihe{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center}
.hin{color:var(--tx2);font-size:.9375rem;margin:8px 0 0;max-width:65ch}
.zwei{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:18px}
ol{list-style:none;margin:8px 0 0;padding:0;border:1px solid var(--li);border-radius:7px;max-height:330px;overflow:auto;background:var(--fl2)}
ol li{display:grid;grid-template-columns:1.6em 1fr auto auto;gap:8px;align-items:center;padding:5px 10px;border-bottom:1px solid var(--li)}
ol li:last-child{border:0}ol input[type=number]{width:5.4em;padding:3px 6px;background:var(--fl)}
ol button{padding:2px 9px}ol .leer{display:block;color:var(--tx2);padding:12px}
.aufn{background:var(--rot);border-color:var(--rot);color:var(--fl)}
footer{position:fixed;inset:auto 0 0 0;background:var(--fl);border-top:1px solid var(--li)}
footer>div{max-width:940px;margin:0 auto;padding:12px 20px;display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center}
#meld{flex:1 1 220px;min-width:0}#meld.f{color:var(--rot)}#meld.o{color:var(--gr)}
@media(max-width:680px){.tasten{grid-template-columns:repeat(2,1fr)}.tasten button{min-height:84px}.zwei{grid-template-columns:1fr}main{padding-bottom:230px}}
</style></head><body><main>
<header><h1>SGK5 Makrotasten</h1><span id="geraet" role="status">Suche Tastatur …</span></header>
<div class="profile" id="profile" role="group" aria-label="Profil"></div>
<div class="tasten" id="tasten" role="group" aria-label="Makrotasten"></div>
<section><h2 id="titel"></h2>
<div class="feld" style="margin-top:0"><label for="typ">Was soll die Taste tun?</label><select id="typ">
<option value="kombi">Taste oder Tastenkombination</option><option value="makro">Makro oder Text</option><option value="medien">Medienfunktion</option><option value="maus">Maustaste</option><option value="programm">Programm starten</option><option value="profil">Profil wechseln</option><option value="aus">Nichts</option></select></div>
<div id="ed"></div></section>
</main><footer><div><span id="meld" role="status" aria-live="polite"></span>
<label class="w"><input type="checkbox" id="alle">Alle 3 Profile</label>
<button id="sp">Nur speichern</button><button id="an" class="haupt">In die Tastatur schreiben</button>
<button id="ende">Beenden</button></div></footer>
<script>
"use strict";
const D=__DATEN__,$=i=>document.getElementById(i),MT=["M1","M2","M3","M4","M5"];
const CODE={};for(const[c,[b]]of Object.entries(D.tasten))CODE[b]=+c;
const MODS=[[0xE0,"Strg"],[0xE1,"Umschalt"],[0xE2,"Alt"],[0xE3,"Super"],[0xE6,"AltGr"]];
let K=null,p=0,m="M1",neu=false,rec=null,lz=0,mitPausen=false,fix=10;
const lab=c=>D.tasten[c][1],akt=()=>K.profile[p][m];
function el(t,a={},...k){const e=document.createElement(t);for(const[x,y]of Object.entries(a))x.startsWith("on")?e.addEventListener(x.slice(2),y):x in e&&x!=="list"?e[x]=y:e.setAttribute(x,y);e.append(...k);return e}
function meld(t,k=""){$("meld").textContent=t;$("meld").className=k}
async function api(w,d){let r;try{r=await fetch("/api/"+w,d?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(d)}:{})}catch{throw Error("Das Programm läuft nicht mehr. Bitte sgk5-makro neu starten.")}
const j=await r.json().catch(()=>({fehler:"Kein Zugriff. Bitte sgk5-makro neu starten."}));if(!r.ok)throw Error(j.fehler);return j}
function kurz(a){switch(a.typ){case"kombi":return a.tasten.map(lab).join(" + ")||"Keine Taste gewählt";case"makro":return"Makro"+(a.name?": "+a.name:"");case"medien":return D.medien[a.code];case"maus":return D.maus[a.code];case"programm":return a.befehl?"Startet: "+a.befehl:"Kein Befehl";case"profil":return"Profil P"+(a.ziel+1);default:return"Nichts"}}
function geaendert(){neu=true;meld("Änderungen noch nicht gespeichert.");kopf()}
function kopf(){
 $("profile").replaceChildren(...[0,1,2].map(i=>el("button",{textContent:"Profil P"+(i+1),"aria-pressed":i===p,onclick(){stopp();p=K.aktiv=i;zeig();$("profile").children[i].focus()}})));
 $("tasten").replaceChildren(...MT.map((t,i)=>el("button",{"aria-pressed":t===m,onclick(){stopp();m=t;zeig();$("tasten").children[i].focus()}},el("b",{textContent:t}),el("span",{textContent:kurz(K.profile[p][t])}))));
 $("titel").textContent=`${m} in Profil P${p+1}`}
function feld(t,e,h){e.id=e.id||"f"+Math.random().toString(36).slice(2);const d=el("div",{className:"feld"},el("label",{htmlFor:e.id,textContent:t}),e);if(h)d.append(el("p",{className:"hin",textContent:h}));return d}
function wahl(o,w,f){const s=el("select",{onchange(){f(+s.value);geaendert()}},...Object.entries(o).map(([v,t])=>el("option",{value:v,textContent:t})));s.value=w;return s}
function haken(t,w,f){return el("label",{className:"w"},el("input",{type:"checkbox",checked:w,onchange(e){f(e.target.checked)}}),t)}
function tastenwahl(w,f){const G=[["Buchstaben",c=>c<=0x1D],["Ziffern",c=>c<=0x27],["Funktionstasten",c=>c>=0x3A&&c<=0x45],["Zeichen und Steuerung",c=>c<0x53||c==0x64||c==0x65],["Ziffernblock",c=>c<0x64],["F13 bis F24 (nicht getestet)",c=>c<0x80]],rest=new Set(Object.keys(D.tasten).map(Number).filter(c=>c<0xE0));
 const s=el("select",{onchange(){f(+s.value)}},el("option",{value:0,textContent:"Keine"}));
 for(const[n,t]of G){const g=el("optgroup",{label:n});for(const c of[...rest].filter(t)){rest.delete(c);g.append(el("option",{value:c,textContent:lab(c)}))}s.append(g)}s.value=w||0;return s}
const E={
kombi(a,z){const mod=a.tasten.filter(c=>c>=0xE0),nor=a.tasten.filter(c=>c<0xE0);
 const set=(M,N)=>{if(M.length+N.length>4){meld("Höchstens vier Tasten gleichzeitig.","f");zeig(1);return}a.tasten=[...M,...N];geaendert();zeig(1)};
 z.append(el("div",{className:"feld"},el("div",{className:"reihe",role:"group","aria-label":"Zusatztasten"},...MODS.map(([c,t])=>haken(t,mod.includes(c),j=>set(j?[...mod,c]:mod.filter(x=>x!==c),nor))))),
 feld("Taste",tastenwahl(nor[0],c=>set(mod,c?[c,...nor.slice(1).filter(x=>x!==c)]:nor.slice(1)))));
 const b=el("button",{textContent:"Kombination drücken",onclick(){if(rec){stopp();zeig(1);return}const h=new Set,al=new Set;b.textContent="Jetzt drücken …";b.className="aufn";
  rec={taste(c,ab){if(ab){h.add(c);al.add(c)}else{h.delete(c);if(!h.size&&al.size){stopp();const l=[...al].slice(0,4);set(l.filter(x=>x>=0xE0),l.filter(x=>x<0xE0))}}}}}});
 z.append(el("div",{className:"feld"},b,el("p",{className:"hin",textContent:"Manche Kombinationen fängt der Desktop selbst ab (zum Beispiel mit Super). Diese oben von Hand auswählen."})))},
medien(a,z){z.append(feld("Funktion",wahl(D.medien,a.code,v=>a.code=v)))},
maus(a,z){z.append(feld("Funktion",wahl(D.maus,a.code,v=>a.code=v)))},
profil(a,z){z.append(feld("Wechseln zu",wahl({0:"Profil P1",1:"Profil P2",2:"Profil P3"},a.ziel,v=>a.ziel=v)))},
aus(a,z){z.append(el("p",{className:"hin",textContent:"Die Taste bleibt ohne Funktion."}))},
programm(a,z){z.append(feld("Befehl",el("input",{type:"text",value:a.befehl,placeholder:"zum Beispiel: konsole",spellcheck:false,oninput(e){a.befehl=e.target.value;geaendert()}}),"Dafür läuft ein kleiner Dienst im Hintergrund. Er startet beim Schreiben und danach bei jeder Anmeldung. Alle anderen Funktionen arbeiten ohne ihn."))},
makro(a,z){
 const L=el("ol",{"aria-label":"Tastenfolge"}),N=el("strong"),liste=()=>{N.textContent=`Tastenfolge (${a.schritte.length} von höchstens ${D.max})`;
  L.replaceChildren(...(a.schritte.length?a.schritte.map((s,i)=>el("li",{},el("span",{textContent:s.ab?"↓":"↑",title:s.ab?"drücken":"loslassen"}),el("span",{textContent:lab(s.taste)+(s.ab?" drücken":" loslassen")}),el("label",{className:"w"},el("input",{type:"number",min:0,max:25000,value:s.pause,"aria-label":"Pause danach in Millisekunden",onchange(e){s.pause=Math.min(25000,Math.max(0,Math.round(+e.target.value)||0));e.target.value=s.pause;geaendert()}}),"ms"),el("button",{textContent:"×","aria-label":`Schritt ${i+1} entfernen`,onclick(){a.schritte.splice(i,1);liste();geaendert()}}))):[el("li",{className:"leer",textContent:"Noch leer. Nimm eine Tastenfolge auf oder füge Text ein."})]));L.scrollTop=L.scrollHeight};
 const b=el("button",{textContent:"Aufnahme starten",onclick(){if(rec){stopp();b.textContent="Aufnahme starten";b.className="";return}
  const h=new Set;lz=0;b.textContent="Aufnahme beenden";b.className="aufn";meld("Aufnahme läuft. Zum Beenden die Schaltfläche anklicken.");
  rec={ende(){for(const c of h)if(a.schritte.length<D.max)a.schritte.push({taste:c,ab:false,pause:fix});liste()},taste(c,ab,t){if(ab===h.has(c))return;if(ab&&a.schritte.length+h.size+2>D.max){meld("Der Speicher für dieses Makro ist voll.","f");return}
   ab?h.add(c):h.delete(c);const v=a.schritte.at(-1);if(v&&lz)v.pause=mitPausen?Math.min(25000,Math.round(t-lz)):fix;lz=t;a.schritte.push({taste:c,ab,pause:fix});liste();geaendert()}}}});
 const T=el("textarea",{id:"mtext",rows:2,maxLength:40}),Y=el("select",{id:"lay",onchange(){K.layout=Y.value}},el("option",{value:"de",textContent:"Deutsch"}),el("option",{value:"us",textContent:"US-Englisch"}));Y.value=K.layout;Y.style.width="auto";
 const links=el("div",{},el("div",{className:"reihe"},b,haken("Pausen mit aufnehmen",mitPausen,v=>mitPausen=v)),
  feld("Text einfügen",T),el("div",{className:"reihe",style:"margin-top:8px"},el("button",{textContent:"An Tastenfolge anhängen",async onclick(){try{const r=await api("text",{text:T.value,layout:Y.value,pause:fix});if(a.schritte.length+r.schritte.length>D.max)throw Error(`Der Text ist zu lang: Es passen noch ${D.max-a.schritte.length} Ereignisse, nötig sind ${r.schritte.length}.`);a.schritte.push(...r.schritte);if(r.schritte.length&&!a.name){a.name=T.value.slice(0,20);nm.value=a.name}T.value="";liste();geaendert()}catch(e){meld(e.message,"f")}}}),el("label",{className:"w"},"Tastaturlayout",Y)),
  el("p",{className:"hin",textContent:"Etwa 25 Kleinbuchstaben passen hinein. Großbuchstaben und Sonderzeichen brauchen doppelt so viel Platz. Keine Passwörter eintragen, sie wären unverschlüsselt gespeichert."}));
 const nm=el("input",{type:"text",maxLength:23,value:a.name,oninput(){a.name=nm.value;geaendert()}});
 const anz=el("input",{type:"number",min:1,max:255,value:a.anzahl,onchange(){a.anzahl=Math.min(255,Math.max(1,Math.round(+anz.value)||1));anz.value=a.anzahl;geaendert()}}),AF=feld("Wie oft abspielen",anz);AF.hidden=a.modus!==0;
 const rechts=el("div",{},el("div",{className:"reihe",style:"justify-content:space-between"},N,el("button",{textContent:"Leeren",onclick(){stopp();a.schritte=[];zeig(1);geaendert()}})),L);
 const vl=el("select",{async onchange(){const n=vl.value;if(!n)return;stopp();try{Object.assign(a,(await api("vorlage",{name:n})).makro);geaendert();zeig(1)}catch(e){meld(e.message,"f")}}},el("option",{value:"",textContent:"Vorlage wählen …"}),...Object.entries(D.vorlagen).map(([g,l])=>el("optgroup",{label:g},...l.map(n=>el("option",{value:n,textContent:n})))));
 z.append(feld("Helldivers-2-Stratagem",vl,"Ersetzt Name, Tastenfolge und Wiederholung dieses Makros."),feld("Name",nm),el("div",{className:"zwei"},links,rechts),feld("Wiederholung",wahl(D.modi,a.modus,v=>{a.modus=v;AF.hidden=v!==0})),AF);liste()}};
const VOR={kombi:()=>({typ:"kombi",tasten:[]}),makro:()=>({typ:"makro",name:"",modus:0,anzahl:1,schritte:[]}),medien:()=>({typ:"medien",code:0x72}),maus:()=>({typ:"maus",code:0xF3}),programm:()=>({typ:"programm",befehl:""}),profil:()=>({typ:"profil",ziel:0}),aus:()=>({typ:"aus"})};
function zeig(nurEd){if(!nurEd)kopf();const a=akt(),z=$("ed");$("typ").value=a.typ;z.replaceChildren();E[a.typ](a,z)}
function stopp(){if(!rec)return;const r=rec;rec=null;r.ende&&r.ende();if($("meld").textContent.startsWith("Aufnahme"))meld("")}
function taste(e,ab){if(!rec)return;e.preventDefault();e.stopPropagation();if(e.repeat)return;const c=CODE[e.code];if(c)rec.taste(c,ab,e.timeStamp);else if(ab)meld("Diese Taste wird nicht unterstützt.","f")}
addEventListener("keydown",e=>taste(e,true),true);addEventListener("keyup",e=>taste(e,false),true);
addEventListener("blur",()=>{if(rec){stopp();zeig(1);meld("Aufnahme beendet, weil das Fenster den Fokus verloren hat.")}});
addEventListener("beforeunload",e=>{if(neu)e.preventDefault()});
$("typ").onchange=e=>{stopp();K.profile[p][m]=VOR[e.target.value]();geaendert();zeig(1)};
async function sende(w,t){stopp();$("an").disabled=$("sp").disabled=true;meld(w==="anwenden"?"Schreibe in die Tastatur … Bitte nicht ausstecken.":"Speichere …");
 try{const r=await api(w,{konfig:K,alle:$("alle").checked});K=r.konfig;neu=false;zeig();meld(r.hinweis||t,r.hinweis?"f":"o")}catch(e){meld(e.message,"f")}finally{$("an").disabled=$("sp").disabled=false}}
$("an").onclick=()=>sende("anwenden","In die Tastatur geschrieben. Du kannst die Taste jetzt ausprobieren.");
$("sp").onclick=()=>sende("speichern","Auf dem PC gespeichert, noch nicht in der Tastatur.");
$("ende").onclick=async()=>{if(neu&&!confirm("Änderungen verwerfen und beenden?"))return;neu=false;try{await api("beenden",{x:1})}catch{}document.body.replaceChildren(el("main",{},el("h1",{textContent:"Beendet"}),el("p",{textContent:"Du kannst diesen Tab schließen."})))};
async function geraet(){try{const g=await api("geraet");$("geraet").textContent=g.text;$("geraet").className=g.ok?"ok":"nein"}catch(e){$("geraet").textContent=e.message;$("geraet").className="nein"}}
(async()=>{try{const r=await api("konfig");K=r.konfig;p=K.aktiv;zeig();if(r.fehler)meld(r.fehler,"f")}catch(e){meld(e.message,"f")}geraet();setInterval(geraet,20000)})();
</script></body></html>
"""


# ----------------------------------------------------------- Kommandozeile ----
def beschreibe(a):
    n = lambda c: TASTEN[c][1]
    t = a["typ"]
    if t == "kombi":
        return " + ".join(map(n, a["tasten"]))
    if t == "makro":
        return f"Makro {a['name'] or '(ohne Name)'}: {len(a['schritte'])} Ereignisse, {MODI[a['modus']]}"
    if t in ("medien", "maus"):
        return (MEDIEN if t == "medien" else MAUS)[a["code"]]
    return {"profil": lambda: f"Profil P{a['ziel']+1}", "programm": lambda: f"Startet: {a['befehl']}",
            "aus": lambda: "Ohne Funktion"}[t]()


def status():
    alle = finde_schnittstellen()
    print(f"sgk5-makro {VERSION}\nGefundene Schnittstellen (1017:a002): {len(alle)}")
    for pfad, gr in alle:
        zugriff = "ja" if os.access(pfad, os.R_OK | os.W_OK) else "NEIN"
        if not {4, 5, 6, 8, 9} <= gr["feature"].keys():
            zugriff += " (wird nicht gebraucht)"
        print(f"  {pfad}  Zugriff: {zugriff}")
        for art in ("feature", "input"):
            print(f"    {art}: " + (", ".join(f"0x{i:02x}={n}B" for i, n in sorted(gr[art].items())) or "-"))
    if alle:
        with Tastatur() as t:
            print("Statusreport:", t.lesen(4, 3).hex(" "))
    k = laden()
    for i, p in enumerate(k["profile"]):
        print(f"\nProfil P{i+1} (gespeicherte Konfiguration)")
        for m in MTASTEN:
            print(f"  {m}: {beschreibe(p[m])}")


def auslesen(n):
    """Rohdaten der Belegung anzeigen (Diagnose)."""
    with Tastatur() as t:
        t.setzen(t.passend(bytes((0x04, n, 0x60))))
        time.sleep(0.3)
        print("Slots :", t.lesen(8, 0x9A).hex(" "))
        for i in range(5):
            t.setzen(t.passend(bytes((0x04, n, i))))
            time.sleep(0.4)
            print(f"M{i+1}    :", t.lesen(9, 0x82).hex(" "))


def main():
    p = argparse.ArgumentParser(prog="sgk5-makro", description="Makrotasten der Sharkoon SKILLER SGK5 belegen")
    p.add_argument("--version", action="version", version=VERSION)
    s = p.add_subparsers(dest="cmd", metavar="BEFEHL")
    g = s.add_parser("gui", help="Oberfläche im Browser öffnen (Standard)")
    g.add_argument("--kein-browser", action="store_true", help="nur die Adresse ausgeben")
    s.add_parser("status", help="Tastatur und Belegung anzeigen, schreibt nichts")
    a = s.add_parser("anwenden", help="gespeicherte Konfiguration in die Tastatur schreiben")
    a.add_argument("--profil", choices=["1", "2", "3", "alle"], help="Standard: aktives Profil")
    a.add_argument("--probe", action="store_true", help="Daten nur anzeigen, nichts senden")
    w = s.add_parser("standard", help="Standard schreiben (M1-M5 = Strg+1 bis Strg+5)")
    w.add_argument("--ja", action="store_true", help="nicht nachfragen")
    s.add_parser("ereignisse", help="Sondermeldungen der Tastatur anzeigen (Diagnose)")
    l = s.add_parser("auslesen", help="Belegung roh aus der Tastatur lesen (Diagnose)")
    l.add_argument("--profil", type=int, choices=[1, 2, 3], default=1)
    s.add_parser("dienst", help="Hintergrunddienst für 'Programm starten'")
    o = p.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        if o.cmd in (None, "gui"):
            gui(not getattr(o, "kein_browser", False))
        elif o.cmd == "status":
            status()
        elif o.cmd == "anwenden":
            k = laden()
            prof = [k["aktiv"]] if not o.profil else list(range(3)) if o.profil == "alle" else [int(o.profil) - 1]
            if o.probe:
                for n in prof:
                    for r in profil_reports(n, k["profile"][n]):
                        print(r.hex(" "))
                return
            if o.profil in ("1", "2", "3"):
                k["aktiv"] = prof[0]
            hinweis = anwenden(k, prof, print)
            dienst_sicherstellen(k)
            print(hinweis or "Fertig.")
        elif o.cmd == "standard":
            if not o.ja and input("Alle 3 Profile auf der Tastatur zurücksetzen? [j/N] ").strip().lower() != "j":
                return
            print(anwenden(standard(), range(3), print) or "Fertig.")
            print("Die gespeicherte Konfiguration auf dem PC ist unverändert.")
        elif o.cmd == "ereignisse":
            print("Bitte Tasten drücken, Ende mit Strg+C.")

            def zeige(b):
                if b and b[0] == 3:           # nur Sondermeldungen, keine normalen Tastendruecke
                    print(b.hex(" "), " Code/Parameter: %#06x/%#06x" % ereignis(b) if ereignis(b) else "", flush=True)
            lausche(zeige)
        elif o.cmd == "auslesen":
            auslesen(o.profil - 1)
        elif o.cmd == "dienst":
            dienst()
    except Fehler as e:
        sys.exit(f"Fehler: {e}")
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
