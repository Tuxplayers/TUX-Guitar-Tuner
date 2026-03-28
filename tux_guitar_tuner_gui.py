#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# USER   : Heiko Schäfer (TUXPLAYER)
# DATE   : 2026-03-28
# DESC   : TUX GUITAR TUNER GUI v4.0.0 - Integrierter Chromatic Tuner
# PURPOSE: Gitarrenstimmer mit eingebautem Mikrofon-Tuner (kein Lingot nötig).
#          PipeWire-kompatibel via sounddevice · Pitch-Erkennung via numpy FFT.
#          Analoges Zifferblatt (Canvas) · Rot/Grün-Anzeige · Saitenauswahl.
# Web    : https://www.tuxhs.de
# LICENSE: MIT (Code) | CC BY-SA 4.0 (Bilder)
# -----------------------------------------------------------------------------

import tkinter as tk
from tkinter import ttk
import os
import signal
import webbrowser
import math
import threading
import numpy as np

try:
    import sounddevice as sd
    SD_AVAILABLE = True
except ImportError:
    SD_AVAILABLE = False

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
BUFFER_SIZE  = 4096    # Samples pro Block
SILENCE_THR  = 0.002   # RMS-Schwellwert (Stille) — niedrig für Interface-Eingänge

# ── Tuning data ───────────────────────────────────────────────────────────────
TUNINGS = [
    ("Standard E",
     "E2  —  A2  —  D3  —  G3  —  B3  —  E4",
     "82.41 · 110.00 · 146.83 · 196.00 · 246.94 · 329.63 Hz",
     [(6,"E2",82.41),(5,"A2",110.00),(4,"D3",146.83),(3,"G3",196.00),(2,"B3",246.94),(1,"E4",329.63)]),
    ("Drop D",
     "D2  —  A2  —  D3  —  G3  —  B3  —  E4",
     "73.42 · 110.00 · 146.83 · 196.00 · 246.94 · 329.63 Hz",
     [(6,"D2",73.42),(5,"A2",110.00),(4,"D3",146.83),(3,"G3",196.00),(2,"B3",246.94),(1,"E4",329.63)]),
    ("Open G",
     "D2  —  G2  —  D3  —  G3  —  B3  —  D4",
     "73.42 · 98.00 · 146.83 · 196.00 · 246.94 · 293.66 Hz",
     [(6,"D2",73.42),(5,"G2",98.00),(4,"D3",146.83),(3,"G3",196.00),(2,"B3",246.94),(1,"D4",293.66)]),
    ("Open D",
     "D2  —  A2  —  D3  —  F#3  —  A3  —  D4",
     "73.42 · 110.00 · 146.83 · 185.00 · 220.00 · 293.66 Hz",
     [(6,"D2",73.42),(5,"A2",110.00),(4,"D3",146.83),(3,"F#3",185.00),(2,"A3",220.00),(1,"D4",293.66)]),
]


class TuxTunerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("🎸 TUXPLAYER Guitar Tuner")
        self.root.configure(bg="#1a1a1a")
        self.root.resizable(False, False)

        self._audio_buf  = np.zeros(BUFFER_SIZE, dtype="float32")
        self._lock       = threading.Lock()
        self._stream     = None
        self._sample_rate = 44100  # wird beim Stream-Start auf Gerät-Rate gesetzt
        self._n_channels  = 1
        self._active_str = None    # (num, note, hz)
        self._needle_id  = None
        self._str_btns   = []
        self._ref_wgts   = []
        self._panel_ok   = False   # True wenn Tuner-Panel aufgebaut
        self._device_idx = None    # None = PipeWire-Default

        self._load_images()
        self._build_footer()       # footer zuerst → side=bottom sichert Position
        self._build_header()
        self._build_body()

        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w  = self.root.winfo_reqwidth()
        h  = self.root.winfo_reqheight()
        self.root.geometry(f"+{sw - w - 20}+{(sh - h)//2}")

        self._start_audio()
        self.root.after(80, self._update_meter)
        signal.signal(signal.SIGINT, lambda *a: self._quit())
        self.root.after(200, self._poll_signals)

    # ── Images ────────────────────────────────────────────────────────────────
    def _load_images(self):
        self._logo_img   = self._load_img("LOGObranding_logo_Program.png",   (280, 82))
        self._mascot_img = self._load_img("TUXPLAYER_MASCOT_RED_SILUET.png", (90, 82))

    def _load_img(self, filename, size):
        if not PIL_AVAILABLE:
            return None
        path = os.path.join(BASE_DIR, filename)
        if not os.path.exists(path):
            return None
        try:
            img = Image.open(path).resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    # ── Header ────────────────────────────────────────────────────────────────
    def _build_header(self):
        hdr = tk.Frame(self.root, bg="#1a1a1a")
        hdr.pack(fill="x", pady=(10, 0))
        if self._logo_img:
            tk.Label(hdr, image=self._logo_img, bg="#1a1a1a").pack(side="left", padx=(16, 8))
        else:
            tk.Label(hdr, text="TUXPLAYER", fg="#00d4ff", bg="#1a1a1a",
                     font=("Arial", 18, "bold")).pack(side="left", padx=16)
        if self._mascot_img:
            tk.Label(hdr, image=self._mascot_img, bg="#1a1a1a").pack(side="right", padx=(8, 16))

    # ── Body ──────────────────────────────────────────────────────────────────
    def _build_body(self):
        body = tk.Frame(self.root, bg="#1a1a1a")
        body.pack(fill="both", expand=True, padx=8, pady=6)
        self._build_notebook(body)
        tk.Frame(body, bg="#333333", width=1).pack(side="left", fill="y", padx=4)
        self._right = tk.Frame(body, bg="#0d0d0d", width=420)
        self._right.pack(side="left", fill="both", expand=True)
        self._right.pack_propagate(False)
        self._show_placeholder()

    # ── Notebook ──────────────────────────────────────────────────────────────
    def _build_notebook(self, parent):
        sty = ttk.Style()
        sty.theme_use("default")
        sty.configure("TNotebook", background="#1a1a1a", borderwidth=0)
        sty.configure("TNotebook.Tab", background="#2a2a2a", foreground="white", padding=[14, 5])
        sty.map("TNotebook.Tab",
                background=[("selected", "#00aa00")],
                foreground=[("selected", "black")])
        nb = ttk.Notebook(parent, width=420)
        nb.pack(side="left", fill="both")
        t1 = tk.Frame(nb, bg="#1a1a1a")
        t2 = tk.Frame(nb, bg="#1a1a1a")
        nb.add(t1, text=" 🎸 Tuning Guide ")
        nb.add(t2, text=" ℹ  Info & Lizenz ")
        self._build_tuner_tab(t1)
        self._build_info_tab(t2)

    # ── Tab 1: Tuner ──────────────────────────────────────────────────────────
    def _build_tuner_tab(self, parent):
        tk.Label(parent, text="🎸 TUX GUITAR TUNER",
                 font=("Arial", 13, "bold"), fg="#00ff00",
                 bg="#1a1a1a", pady=6).pack()

        mic_txt = "● Mikrofon bereit (PipeWire)" if SD_AVAILABLE else "● sounddevice fehlt — pip install sounddevice"
        mic_col = "#00ff00" if SD_AVAILABLE else "#ff4444"
        tk.Label(parent, text=mic_txt, fg=mic_col, bg="#1a1a1a",
                 font=("Arial", 8)).pack(pady=(0, 4))

        # Geräte-Auswahl Dropdown
        if SD_AVAILABLE:
            self._input_devs = self._get_input_devices()
            dev_names = [d[1] for d in self._input_devs]
            self._dev_var = tk.StringVar(value=dev_names[0] if dev_names else "—")

            dev_frame = tk.Frame(parent, bg="#1a1a1a")
            dev_frame.pack(fill="x", padx=16, pady=(0, 6))
            tk.Label(dev_frame, text="🎙", bg="#1a1a1a", fg="#aaaaaa",
                     font=("Arial", 9)).pack(side="left")
            dev_menu = ttk.Combobox(dev_frame, textvariable=self._dev_var,
                                    values=dev_names, state="readonly", width=28,
                                    font=("Arial", 8))
            dev_menu.pack(side="left", padx=(4, 0))
            dev_menu.bind("<<ComboboxSelected>>", self._on_device_change)
            # PreSonus automatisch vorwählen wenn vorhanden
            for i, (idx, name) in enumerate(self._input_devs):
                if "1824" in name or "Studio" in name:
                    self._dev_var.set(name)
                    self._device_idx = idx
                    break

        tk.Label(parent, text="Tuning wählen — dann Saite antippen:",
                 fg="#aaaaaa", bg="#1a1a1a", font=("Arial", 8)).pack(pady=(0, 6))

        for name, notes, freqs, strings in TUNINGS:
            fr = tk.Frame(parent, bg="#1a1a1a", pady=2)
            fr.pack(fill="x", padx=16)
            tk.Button(fr,
                      text=f"{name}\n{notes}\n{freqs}",
                      command=lambda n=name, s=strings: self._select_tuning(n, s),
                      bg="#2a2a2a", fg="white",
                      font=("Arial", 8, "bold"),
                      activebackground="#00aa00", activeforeground="black",
                      cursor="hand2", relief="flat",
                      justify="center", height=3).pack(fill="x")

        self.status = tk.Label(parent, text="● Bereit",
                               fg="#555555", bg="#1a1a1a", font=("Arial", 8))
        self.status.pack(pady=8)

    # ── Tab 2: Info ───────────────────────────────────────────────────────────
    def _build_info_tab(self, parent):
        if self._mascot_img:
            tk.Label(parent, image=self._mascot_img, bg="#1a1a1a").pack(pady=(12, 4))
        tk.Label(parent, text="TUXPLAYER Guitar Tuning Guide",
                 fg="#00ff00", bg="#1a1a1a", font=("Arial", 11, "bold")).pack()
        tk.Label(parent, text="Version 4.0.0  |  2026-03-28",
                 fg="#555555", bg="#1a1a1a", font=("Arial", 8)).pack(pady=(2, 10))
        info = (
            "👤  Autor      Heiko Schäfer (TUXPLAYER)\n"
            "🌐  Web        www.tuxhs.de\n"
            "✉   Kontakt   contact@tuxhs.de\n"
            "📍  Standort  Kirchentellinsfurt, DE\n\n"
            "─────────────────────────────\n\n"
            "📄  Code-Lizenz:  MIT License\n"
            "    Nutzung, Änderung, Weitergabe\n"
            "    erlaubt — mit Namensnennung.\n\n"
            "🖼   Bild-Lizenz:  CC BY-SA 4.0\n"
            "    Logo & Maskottchen: Urheber\n"
            "    muss genannt werden.\n\n"
            "─────────────────────────────\n\n"
            "🎸  BORN TO LOSE — LIVE TO WIN  🤘"
        )
        tk.Label(parent, text=info, fg="#cccccc", bg="#1a1a1a",
                 font=("Monospace", 8), justify="left").pack(padx=16, pady=2)
        lnk = tk.Label(parent, text="🌐 www.tuxhs.de",
                       fg="#00bcd4", bg="#1a1a1a",
                       font=("Arial", 9, "underline"), cursor="hand2")
        lnk.pack(pady=(6, 4))
        lnk.bind("<Button-1>", lambda e: webbrowser.open("https://www.tuxhs.de"))

    # ── Footer ────────────────────────────────────────────────────────────────
    def _build_footer(self):
        ftr = tk.Frame(self.root, bg="#0d0d0d")
        ftr.pack(side="bottom", fill="x")
        tk.Frame(ftr, bg="#00bcd4", height=1).pack(fill="x")
        tk.Label(ftr, text="© 2026 Heiko Schäfer (TUXPLAYER) | www.tuxhs.de",
                 fg="#333333", bg="#0d0d0d", font=("Arial", 8)).pack(pady=(2, 0))
        tk.Button(ftr, text="✖  BEENDEN", command=self._quit,
                  bg="#440000", fg="white", font=("Arial", 10, "bold"),
                  cursor="hand2", relief="flat", pady=5).pack(fill="x", padx=12, pady=(4, 6))

    # ── Rechtes Panel: Platzhalter ────────────────────────────────────────────
    def _show_placeholder(self):
        self._panel_ok  = False
        self._active_str = None
        self._str_btns.clear()
        for w in self._ref_wgts:
            w.destroy()
        self._ref_wgts.clear()
        lbl = tk.Label(self._right,
                       text="← Tuning wählen\n\nDann Saite antippen\nund Gitarre spielen.",
                       fg="#444444", bg="#0d0d0d",
                       font=("Arial", 12), justify="center")
        lbl.place(relx=0.5, rely=0.5, anchor="center")
        self._ref_wgts.append(lbl)

    # ── Rechtes Panel: Tuner aufbauen ─────────────────────────────────────────
    def _build_panel(self, name, strings):
        self._panel_ok  = False
        self._active_str = None
        self._str_btns.clear()
        for w in self._ref_wgts:
            w.destroy()
        self._ref_wgts.clear()
        self._needle_id = None

        def reg(w):
            self._ref_wgts.append(w)
            return w

        # Tuning-Name
        reg(tk.Label(self._right, text=f"🎸  {name}",
                     fg="#00ff00", bg="#0d0d0d",
                     font=("Arial", 13, "bold"))).pack(pady=(10, 4))

        # Saitenauswahl (6 Buttons)
        bf = reg(tk.Frame(self._right, bg="#0d0d0d"))
        bf.pack(padx=8, pady=(0, 4))
        for num, note, hz in strings:
            btn = tk.Button(bf,
                            text=f"{num}\n{note}",
                            width=5, height=2,
                            bg="#1a1a1a", fg="#666666",
                            font=("Monospace", 8, "bold"),
                            relief="flat", cursor="hand2",
                            activebackground="#005500", activeforeground="white",
                            command=lambda n=num, nt=note, h=hz: self._select_string(n, nt, h))
            btn.pack(side="left", padx=2)
            self._str_btns.append((num, btn))
            reg(btn)

        # Canvas Zifferblatt
        self._cv = reg(tk.Canvas(self._right, width=390, height=198,
                                 bg="#0d0d0d", highlightthickness=0))
        self._cv.pack(pady=2)
        self._draw_dial()

        # Info-Labels
        self._lbl_target = reg(tk.Label(self._right, text="↑ Saite auswählen",
                                        fg="#555555", bg="#0d0d0d",
                                        font=("Monospace", 10)))
        self._lbl_target.pack()

        self._lbl_hz = reg(tk.Label(self._right, text="",
                                    fg="#888888", bg="#0d0d0d",
                                    font=("Monospace", 9)))
        self._lbl_hz.pack()

        self._lbl_result = reg(tk.Label(self._right, text="",
                                        fg="#555555", bg="#0d0d0d",
                                        font=("Arial", 14, "bold")))
        self._lbl_result.pack(pady=(4, 0))

        self._panel_ok = True

    # ── Zifferblatt zeichnen (statischer Hintergrund) ─────────────────────────
    def _draw_dial(self):
        """Zeichnet Bögen, Skala und Beschriftung mit tkinter Canvas."""
        cx, cy, r = 195, 180, 148

        # Farbzonen als Bogensegmente
        # tkinter: start=0 → Ost, positiv → Gegenuhrzeigersinn
        # Unser Meter: 180°=links(♭) … 90°=oben(0ct) … 0°=rechts(♯)
        zones = [
            (140, 40, "#991100", 16),   # links  rot    (♭50…♭30)
            (110, 30, "#aa6600", 14),   # links  gelb   (♭30…♭10)
            ( 70, 40, "#007700", 20),   # mitte  grün   (±10 cents)
            ( 40, 30, "#aa6600", 14),   # rechts gelb   (♯10…♯30)
            (  0, 40, "#991100", 16),   # rechts rot    (♯30…♯50)
        ]
        for start, ext, col, lw in zones:
            self._cv.create_arc(cx-r, cy-r, cx+r, cy+r,
                                start=start, extent=ext,
                                outline=col, width=lw, style="arc")

        # Skala-Striche & Beschriftungen
        ticks = [(-50,"♭50"), (-25,"♭25"), (0,"◉"), (25,"♯25"), (50,"♯50")]
        for val, lbl in ticks:
            ang = math.radians(90 - (val / 50) * 80)   # links=♭, rechts=♯
            # Tick-Strich
            x1 = cx + (r - 22) * math.cos(ang)
            y1 = cy - (r - 22) * math.sin(ang)
            x2 = cx + (r +  5) * math.cos(ang)
            y2 = cy - (r +  5) * math.sin(ang)
            self._cv.create_line(x1, y1, x2, y2, fill="#666666", width=2)
            # Label
            xl = cx + (r - 42) * math.cos(ang)
            yl = cy - (r - 42) * math.sin(ang)
            col = "#00cc00" if val == 0 else "#666666"
            self._cv.create_text(xl, yl, text=lbl, fill=col, font=("Arial", 8, "bold"))

        # Pivot-Punkt (Zeigerdrehpunkt)
        self._pivot = self._cv.create_oval(cx-8, cy-8, cx+8, cy+8,
                                           fill="#00bcd4", outline="")
        self._cx, self._cy = cx, cy

    # ── Tuning wählen ─────────────────────────────────────────────────────────
    def _select_tuning(self, name, strings):
        self._build_panel(name, strings)
        self.status.config(text=f"● {name} — Saite wählen", fg="#00ff00")

    # ── Saite wählen ──────────────────────────────────────────────────────────
    def _select_string(self, num, note, hz):
        self._active_str = (num, note, hz)
        for n, btn in self._str_btns:
            btn.config(bg="#005500" if n == num else "#1a1a1a",
                       fg="#00ff00" if n == num else "#666666")
        self._lbl_target.config(
            text=f"Ziel:     Saite {num}  {note}  {hz:.2f} Hz",
            fg="#aaaaaa"
        )
        self._lbl_hz.config(text="Spiele die Saite…", fg="#555555")
        self._lbl_result.config(text="", fg="#555555")

    # ── Geräte-Auswahl ────────────────────────────────────────────────────────
    def _get_input_devices(self):
        """Gibt Liste von (index, name) für alle Eingabegeräte zurück."""
        devs = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                devs.append((i, d["name"]))
        return devs

    def _on_device_change(self, event=None):
        name = self._dev_var.get()
        for idx, n in self._input_devs:
            if n == name:
                self._device_idx = idx
                break
        # Stream neu starten mit neuem Gerät
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
        self._start_audio()

    # ── Audio: PipeWire via sounddevice ───────────────────────────────────────
    def _start_audio(self):
        if not SD_AVAILABLE:
            return
        try:
            # Native Sample-Rate und Kanalanzahl des Geräts abfragen
            dev_info = sd.query_devices(self._device_idx)
            self._sample_rate = int(dev_info["default_samplerate"])
            n_ch = min(int(dev_info["max_input_channels"]), 36)
            self._n_channels = n_ch
            self._stream = sd.InputStream(
                device=self._device_idx,
                samplerate=self._sample_rate,
                channels=n_ch, dtype="float32",
                blocksize=BUFFER_SIZE, callback=self._audio_cb
            )
            self._stream.start()
            self.status.config(
                text=f"● {dev_info['name'][:22]}  ({self._sample_rate} Hz, {n_ch}ch)",
                fg="#00ff00"
            )
        except Exception as e:
            self.status.config(text=f"● Fehler: {e}", fg="#ff4444")

    def _audio_cb(self, indata, frames, time, status):
        with self._lock:
            # Kanal mit der höchsten Energie automatisch wählen
            rms_per_ch = np.sqrt(np.mean(indata ** 2, axis=0))
            best = int(np.argmax(rms_per_ch))
            self._audio_buf = indata[:, best].copy()

    # ── Pitch-Erkennung (FFT) ─────────────────────────────────────────────────
    def _detect_hz(self):
        with self._lock:
            data = self._audio_buf.copy()
        rms = math.sqrt(float(np.mean(data ** 2)))
        if rms < SILENCE_THR:
            return None
        # Hann-Fenster + Zero-Padding → feine Hz-Auflösung
        windowed = data * np.hanning(len(data))
        n_fft  = BUFFER_SIZE * 4
        mag    = np.abs(np.fft.rfft(windowed, n=n_fft))
        freqs  = np.fft.rfftfreq(n_fft, 1.0 / self._sample_rate)
        # Nur Gitarren-Bereich: E2 (82 Hz) bis E4+ (350 Hz)
        mask   = (freqs >= 65) & (freqs <= 400)
        mag_g  = np.where(mask, mag, 0.0)
        if mag_g.max() < 0.4:
            return None
        return float(freqs[np.argmax(mag_g)])

    # ── Meter aktualisieren (alle 80 ms) ──────────────────────────────────────
    def _update_meter(self):
        if self._active_str is not None and self._panel_ok:
            hz = self._detect_hz()
            _, note, target = self._active_str

            if hz is not None:
                cents = 1200.0 * math.log2(hz / target)
                diff  = hz - target
                sign  = "+" if diff >= 0 else ""
                self._lbl_hz.config(
                    text=f"Erkannt:  {hz:.1f} Hz   ({sign}{diff:.1f} Hz)",
                    fg="#cccccc"
                )
                if abs(cents) <= 8:
                    self._lbl_result.config(text="✔  IN TUNE", fg="#00ff00")
                elif abs(cents) <= 25:
                    txt = "♯  ZU HOCH" if cents > 0 else "♭  ZU TIEF"
                    self._lbl_result.config(text=txt, fg="#ffaa00")
                else:
                    txt = "♯♯  STARK ZU HOCH" if cents > 0 else "♭♭  STARK ZU TIEF"
                    self._lbl_result.config(text=txt, fg="#ff4444")
                self._draw_needle(cents)
            else:
                self._lbl_hz.config(text="Spiele die Saite…", fg="#555555")
                self._lbl_result.config(text="", fg="#555555")
                self._draw_needle(None)

        self.root.after(80, self._update_meter)

    # ── Zeiger zeichnen ───────────────────────────────────────────────────────
    def _draw_needle(self, cents):
        if not self._panel_ok:
            return
        if self._needle_id:
            self._cv.delete(self._needle_id)
            self._needle_id = None
        if cents is None:
            self._cv.tag_raise(self._pivot)
            return

        clamped = max(-55.0, min(55.0, cents))
        ang = math.radians(90 - (clamped / 50) * 80)
        nx = self._cx + 128 * math.cos(ang)
        ny = self._cy - 128 * math.sin(ang)

        if abs(cents) <= 8:
            col = "#00ff00"
        elif abs(cents) <= 25:
            col = "#ffaa00"
        else:
            col = "#ff4444"

        self._needle_id = self._cv.create_line(
            self._cx, self._cy, nx, ny,
            fill=col, width=3, capstyle="round"
        )
        self._cv.tag_raise(self._pivot)

    # ── Sauber beenden ────────────────────────────────────────────────────────
    def _quit(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
        self.root.destroy()

    def _poll_signals(self):
        self.root.after(200, self._poll_signals)


if __name__ == "__main__":
    root = tk.Tk()
    try:
        TuxTunerGUI(root)
        root.mainloop()
    except KeyboardInterrupt:
        root.destroy()
