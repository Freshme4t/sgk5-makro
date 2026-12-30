# sgk5-makro

Unofficial Linux tool for the macro keys (M1 to M5) of the **Sharkoon SKILLER SGK5** keyboard (USB ID `1017:a002`).
Sharkoon only provides a Windows driver. Assignments are stored in the keyboard itself, so nothing has to run in the
background (except for the "launch a program" action).

> **This project is vibe-coded.** The code, the protocol analysis and the documentation were written with an AI
> assistant (Claude). It has been tried on a single keyboard under CachyOS and has not had an independent
> code or security review. Read the code before you trust it, and use it at your own risk.

## Features

| Action | Tested on a real keyboard |
|---|---|
| Key or key combination (up to 4 keys) | yes |
| Macro or text (up to 50 events, a key press counts as 2) | yes |
| Media and mouse keys | yes |
| Switch profile | no |
| Launch a program (needs a small background service) | no |
| F13 to F24 | no |

The interface opens in your browser, is only reachable locally and is currently **in German**.
It includes templates for 124 Helldivers 2 stratagems.

## Install

Requires Python 3.9 or newer (no extra packages), udev and systemd-logind.

    git clone https://github.com/Freshme4t/sgk5-makro.git
    cd sgk5-makro/sgk5-makro
    ./install.sh

The script asks for your sudo password. Unplug the keyboard and plug it back in, then run:

    sgk5-makro status    # writes no assignments
    sgk5-makro           # opens the interface

In `status`, one interface should show `Zugriff: ja` (access: yes). The other one, `Zugriff: NEIN (wird nicht gebraucht)`
(not needed), is locked on purpose. Pick a key, choose a function and click "In die Tastatur schreiben" (write to keyboard).

## Security: what the udev rule allows

`install.sh` installs `/etc/udev/rules.d/70-sgk5-makro.rules`. It gives the logged-in user read and write access to the
keyboard's configuration interface, so the tool does not need root. This applies to **every program running as that user**,
not just to this tool. Such a program could:

- **Reassign keys or store macros in the keyboard.** They stay there after a reboot and type on any computer
  the keyboard is plugged into.
- **Send arbitrary reports to the keyboard**, including undocumented ones. The effects are unknown and could include
  a malfunctioning keyboard.
- **Possibly read keystrokes.** The rule excludes the interface for normal typing (USB interface 0). However, the
  configuration interface also declares a keyboard report, and it has not been checked whether keystrokes appear there.

You only need the rule while changing assignments or using "launch a program". To revoke access afterwards, remove
the rule and replug the keyboard. Your assignments stay in the keyboard:

    sudo rm /etc/udev/rules.d/70-sgk5-makro.rules
    sudo udevadm control --reload

## Before you write

- Writing replaces the **entire key matrix and all macro slots** of the selected profile. Other keys you remapped under
  Windows go back to their defaults. There is no full backup function. Lighting is not changed.
- Macros and commands are stored unencrypted in `~/.config/sgk5-makro/config.json`. Do not use them for passwords.
- Anyone who can edit that file can choose the commands started by "launch a program".
- Games may have rules about macros. Check them yourself.

## If something goes wrong

- Write the default (M1 to M5 = Ctrl+1 to Ctrl+5) to all three profiles: `sgk5-makro standard`
- Factory reset according to the manual: hold the SKILLER key + Esc for a few seconds.
- Uninstall: `./install.sh --entfernen` (not tested yet)

## Repository

| Path | Content |
|---|---|
| `sgk5-makro/` | The program, installer, [German guide](sgk5-makro/README.md) and [USB protocol](sgk5-makro/PROTOKOLL.md) (German) |
| `tests/` | `test_kern.py` runs without a keyboard. **Unplug the SGK5 before running `test_oberflaeche.py`, it triggers a write.** |
| `CLAUDE.md` | Project notes for the AI assistant (German) |

## Legal

[MIT License](LICENSE). Not affiliated with or endorsed by Sharkoon or Arrowhead. No vendor files are included.
Stratagem codes come from the [Helldivers Wiki](https://helldivers.wiki.gg/wiki/Stratagems).
