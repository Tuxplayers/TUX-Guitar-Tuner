#!/usr/bin/env python3
# ─────────────────────────────────────────────────────────────────────────────
# Name       : Heiko Schäfer (TUXPLAYER)
# Datum      : 2026-03-28
# Zeit       : Aktuell beim Start
# Beschreibung: Multi-Plattform Guitar Tuning Guide mit Support für Open Tunings.
# Zweck      : Präzises Stimmen der Gitarre für Menschen weltweit durch Frequenzanzeige.
# Version    : 2.0.0 (Python CLI Edition — Linux, Windows, macOS)
# Basis      : tun.sh v1.0.3 (Heiko Schäfer / TUXPLAYER)
# Web        : https://www.tuxhs.de
# ─────────────────────────────────────────────────────────────────────────────

import sys
import os

# ── Colour setup (colorama für Windows-Kompatibilität) ───────────────────────
try:
    from colorama import init, Fore, Style
    init(autoreset=True)
    GREEN  = Fore.GREEN  + Style.BRIGHT
    YELLOW = Fore.YELLOW + Style.BRIGHT
    RED    = Fore.RED    + Style.BRIGHT
    CYAN   = Fore.CYAN   + Style.BRIGHT
    MAGENTA= Fore.MAGENTA+ Style.BRIGHT
    WHITE  = Fore.WHITE  + Style.BRIGHT
    DIM    = Style.DIM
    RESET  = Style.RESET_ALL
except ImportError:
    # Fallback: ANSI-Codes direkt (funktioniert auf Linux/macOS ohne colorama)
    GREEN   = "\033[1;32m"
    YELLOW  = "\033[1;33m"
    RED     = "\033[1;31m"
    CYAN    = "\033[1;36m"
    MAGENTA = "\033[1;35m"
    WHITE   = "\033[1;37m"
    DIM     = "\033[2m"
    RESET   = "\033[0m"

# ── Tuning data ───────────────────────────────────────────────────────────────
# Format: (Saite_Nr, Note, Frequenz_Hz)
TUNINGS = {
    "1": {
        "name":   "Standard E",
        "colour": YELLOW,
        "icon":   "🎸",
        "desc":   "Die Universalstimmung — für alle Stile.",
        "strings": [
            (6, "E2",  82.41),
            (5, "A2", 110.00),
            (4, "D3", 146.83),
            (3, "G3", 196.00),
            (2, "B3", 246.94),
            (1, "E4", 329.63),
        ],
    },
    "2": {
        "name":   "Drop D",
        "colour": RED,
        "icon":   "🤘",
        "desc":   "Tiefe 6. Saite auf D — ideal für Rock und Metal.",
        "strings": [
            (6, "D2",  73.42),
            (5, "A2", 110.00),
            (4, "D3", 146.83),
            (3, "G3", 196.00),
            (2, "B3", 246.94),
            (1, "E4", 329.63),
        ],
    },
    "3": {
        "name":   "Open G",
        "colour": GREEN,
        "icon":   "🎵",
        "desc":   "G-Dur-Akkord offen — Keith Richards / Blues-Klassiker.",
        "strings": [
            (6, "D2",  73.42),
            (5, "G2",  98.00),
            (4, "D3", 146.83),
            (3, "G3", 196.00),
            (2, "B3", 246.94),
            (1, "D4", 293.66),
        ],
    },
    "4": {
        "name":   "Open D",
        "colour": CYAN,
        "icon":   "🎶",
        "desc":   "D-Dur-Akkord offen — Slide Guitar, Folk.",
        "strings": [
            (6, "D2",  73.42),
            (5, "A2", 110.00),
            (4, "D3", 146.83),
            (3, "F#3", 185.00),
            (2, "A3", 220.00),
            (1, "D4", 293.66),
        ],
    },
}

# ── Layout constants ──────────────────────────────────────────────────────────
LINE  = "─" * 62
DLINE = "═" * 62

# ── Display functions ─────────────────────────────────────────────────────────
def clear():
    os.system("cls" if os.name == "nt" else "clear")

def header():
    print(CYAN + DLINE)
    print(CYAN + "  🎸  TUXPLAYER GUITAR TUNING GUIDE  v2.0.0")
    print(CYAN + f"  {'Linux · Windows · macOS':^56}")
    print(CYAN + "  © 2026 Heiko Schäfer (TUXPLAYER) | www.tuxhs.de")
    print(CYAN + DLINE + RESET)

def menu():
    print()
    print(WHITE + "  Wähle deine Stimmung / Select your tuning:")
    print()
    for key, t in TUNINGS.items():
        print(f"  {t['colour']}[{key}]  {t['icon']}  {t['name']:<14}{RESET}  {DIM}{t['desc']}{RESET}")
    print()
    print(f"  {DIM}[0]  Beenden / Exit{RESET}")
    print()

def show_tuning(t: dict):
    col = t["colour"]
    print()
    print(col + DLINE)
    print(col + f"  {t['icon']}  {t['name'].upper()}  —  Stimmung / Tuning")
    print(col + LINE)
    print(col + f"  {'SAITE':>6}   {'NOTE':<8}   {'FREQUENZ':>12}   {'VISUALISIERUNG'}")
    print(col + LINE + RESET)

    max_hz = max(hz for _, _, hz in t["strings"])
    for num, note, hz in t["strings"]:
        bar_len = int((hz / max_hz) * 28)
        bar     = "█" * bar_len + "░" * (28 - bar_len)
        marker  = "  ◄ TIEF" if hz < 100 else ""
        print(col + f"  {num:>4}.   {note:<8}   {hz:>8.2f} Hz   {bar}{marker}" + RESET)

    print(col + LINE)
    print(DIM + f"  Tipp: Stimme von der tiefsten (6.) zur höchsten (1.) Saite." + RESET)
    print()

def run():
    clear()
    header()
    while True:
        menu()
        try:
            choice = input(WHITE + "  Eingabe: " + RESET).strip()
        except (KeyboardInterrupt, EOFError):
            choice = "0"

        if choice == "0":
            clear()
            print(CYAN + "\n  🤘  BORN TO LOSE — LIVE TO WIN  |  TUXPLAYER\n" + RESET)
            sys.exit(0)

        if choice not in TUNINGS:
            print(RED + "  Ungültige Eingabe. Bitte 1–4 oder 0 eingeben.\n" + RESET)
            continue

        clear()
        header()
        show_tuning(TUNINGS[choice])
        input(DIM + "  [ ENTER ] zurück zum Menü / back to menu  " + RESET)
        clear()
        header()

# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    run()
