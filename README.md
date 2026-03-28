# 🎸 TUXPLAYER Guitar Tuner

**Linux-nativer Gitarrenstimmer** von Heiko Schäfer (TUXPLAYER)
Automatische Saiten-Erkennung · Analoges Zifferblatt · Beep bei IN TUNE · kein Knopf drücken nötig

---

## Features

- **Automatische Saiten-Erkennung** — einfach spielen, der Tuner erkennt welche Saite gestimmt wird
- **HPS-Pitch-Analyse** (Harmonic Product Spectrum) — erkennt den Grundton, nicht die Obertöne
- **Analoges Zifferblatt** — Zeiger mit Rot/Gelb/Grün-Zonen (±50 Cent)
- **Beep bei IN TUNE** — akustisches Signal wenn die Saite perfekt gestimmt ist
- **VU-Meter** — zeigt den Signalpegel in Echtzeit
- **Mehrkanalig** — erkennt automatisch den lautstärksten Eingangskanal
- **Native PipeWire/ALSA-Integration** — funktioniert mit PreSonus Studio 1824c und anderen Interfaces
- **Spenden-Buttons** im Info-Tab (Buy Me a Coffee / PayPal)

## Unterstützte Stimmungen

| Stimmung   | Saiten                          | Frequenzen (Hz)                              |
|------------|---------------------------------|----------------------------------------------|
| Standard E | E2 – A2 – D3 – G3 – B3 – E4    | 82.41 · 110.00 · 146.83 · 196.00 · 246.94 · 329.63 |
| Drop D     | D2 – A2 – D3 – G3 – B3 – E4    | 73.42 · 110.00 · 146.83 · 196.00 · 246.94 · 329.63 |
| Open G     | D2 – G2 – D3 – G3 – B3 – D4    | 73.42 · 98.00 · 146.83 · 196.00 · 246.94 · 293.66  |
| Open D     | D2 – A2 – D3 – F#3 – A3 – D4   | 73.42 · 110.00 · 146.83 · 185.00 · 220.00 · 293.66 |

---

## Voraussetzungen

- Linux (getestet auf Arch Linux / CachyOS mit KDE6 + PipeWire)
- Python 3.10+
- PipeWire oder ALSA

## Installation

```bash
# 1. Repository klonen
git clone <repo-url>
cd tux_guitar_tuning

# 2. Abhängigkeiten installieren
pip install -r requirements.txt

# 3. Starten
python3 tux_guitar_tuner_gui.py
```

### Arch Linux / pacman

```bash
sudo pacman -S python-numpy python-sounddevice python-pillow
```

---

## Benutzung

1. Programm starten
2. Audio-Interface auswählen (z. B. PreSonus Studio 1824c Pro)
3. Stimmung wählen (Standard E, Drop D, Open G, Open D)
4. Gitarre anschließen und Saite anschlagen
5. Zeiger zeigt die Abweichung in Cent — **grün = IN TUNE**
6. Nach ~2 Sekunden IN TUNE ertönt ein Beep

---

## Technische Details

| Parameter         | Wert                        |
|-------------------|-----------------------------|
| FFT-Methode       | HPS (Harmonic Product Spectrum) |
| Blockgröße        | 2048 Samples                |
| Puffer            | 16 Blöcke (~0.7 s @ 48 kHz) |
| Kanäle            | 2 (auto max-energy)         |
| Beep-Schwelle     | Peak-RMS ≥ 0.015 (Einzelblock) |
| Beep-Wartezeit    | 25 Frames (~2 Sekunden IN TUNE) |
| Beep-Cooldown     | 3 Sekunden                  |

---

## Getestete Hardware

- **PreSonus Studio 1824c Pro** (48000 Hz, 36 Kanäle)
- **Ibanez SRT320**
- **Gibson Explorer TUXEO (1984)**

---

## Autor

**Heiko Schäfer (TUXPLAYER)**
🌐 [www.tuxhs.de](https://www.tuxhs.de)
✉ contact@tuxhs.de
📍 Kirchentellinsfurt, DE

---

## Support / Spende

Wenn dir der Tuner gefällt, freue ich mich über einen Kaffee:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-☕-yellow)](https://buymeacoffee.com/schaefer.heiko)
[![PayPal](https://img.shields.io/badge/PayPal-Spende-blue)](https://paypal.me/tuxplayer)

---

## Lizenz

- **Code:** MIT License
- **Bilder/Logos:** CC BY-SA 4.0 — Heiko Schäfer (TUXPLAYER)
