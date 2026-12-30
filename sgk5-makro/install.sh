#!/bin/sh
# Installiert sgk5-makro. Entfernen: ./install.sh --entfernen
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" -ne 0 ] || { echo "Bitte ohne sudo starten, das Skript fragt selbst nach."; exit 1; }
BIN=/usr/local/bin/sgk5-makro
REGEL=/etc/udev/rules.d/70-sgk5-makro.rules
APP=/usr/local/share/applications/sgk5-makro.desktop
if [ "${1:-}" = "--entfernen" ]; then
    sudo rm -f "$BIN" "$REGEL" "$APP"
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/sgk5-makro-dienst.desktop"
    sudo udevadm control --reload
    echo "Entfernt. Deine Belegungen liegen noch in ${XDG_CONFIG_HOME:-$HOME/.config}/sgk5-makro"
    exit 0
fi
command -v python3 >/dev/null || { echo "Python fehlt: sudo pacman -S python"; exit 1; }
sudo install -Dm755 sgk5_makro.py "$BIN"
sudo install -Dm644 70-sgk5-makro.rules "$REGEL"
sudo install -Dm644 sgk5-makro.desktop "$APP"
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=hidraw --action=add
echo
echo "Bitte die Tastatur einmal aus- und wieder einstecken."
echo "Fertig. Pruefen mit:  sgk5-makro status"
echo "Starten mit:          sgk5-makro   (oder im Startmenue: SGK5 Makrotasten)"
