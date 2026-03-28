#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# USER   : Heiko Schäfer (TUXPLAYER)
# DATE   : 2026-03-28
# DESC   : TUX GUITAR TUNER GUI v5.0.0 - JACK/PipeWire Native Edition
# PURPOSE: Gitarrenstimmer mit eingebautem JACK-Tuner (PipeWire-nativ).
#          Erscheint in qpwgraph als "TuxGuitarTuner" — verbindbar wie Bitwig.
#          Pitch-Erkennung via numpy FFT · Analoges Zifferblatt · Rot/Grün.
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
from collections import deque

try:
    import jack
    JACK_AVAILABLE = True
except ImportError:
    JACK_AVAILABLE = False

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
BUFFER_SIZE  = 8192    # Samples für FFT (mehr = bessere Hz-Auflösung)
SILENCE_THR  = 0.00008  # RMS-Schwellwert (knapp über Grundrauschen 0.00001)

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

        # Audio state
        self._chunks      = deque(maxlen=40)   # JACK-Chunks (thread-safe append)
        self._jack        = None
        self._jack_in     = None
        self._jack_out    = None
        self._sample_rate = 48000
        self._beep_buf    = None   # Beep-Samples (float32 array)
        self._beep_pos    = 0
        self._was_in_tune = False

        # GUI state
        self._cur_tuning  = None   # aktives Tuning (Liste aller Saiten)
        self._auto_str    = None   # zuletzt erkannte Saite (num, note, hz)
        self._needle_id   = None
        self._str_btns    = []
        self._ref_wgts    = []
        self._panel_ok    = False

        self._load_images()
        self._build_footer()
        self._build_header()
        self._build_body()

        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w  = self.root.winfo_reqwidth()
        h  = self.root.winfo_reqheight()
        self.root.geometry(f"+{sw - w - 20}+{(sh - h)//2}")

        self._start_jack()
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

        # JACK-Status
        if JACK_AVAILABLE:
            jack_txt = "● JACK/PipeWire bereit"
            jack_col = "#00ff00"
        else:
            jack_txt = "● pip install JACK-Client"
            jack_col = "#ff4444"
        self._lbl_jack = tk.Label(parent, text=jack_txt, fg=jack_col,
                                   bg="#1a1a1a", font=("Arial", 8))
        self._lbl_jack.pack(pady=(0, 2))

        # Verbindungshinweis
        hint = tk.Label(parent,
                        text="qpwgraph: Studio 1824c → input  |  output → Kopfhörer",
                        fg="#555555", bg="#1a1a1a", font=("Arial", 7),
                        cursor="hand2")
        hint.pack(pady=(0, 2))
        hint.bind("<Button-1>", lambda e: self._auto_connect())

        tk.Label(parent, text="Tuning wählen → Saite spielen → fertig.",
                 fg="#446644", bg="#1a1a1a", font=("Arial", 7, "italic")).pack(pady=(0, 4))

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
        tk.Label(parent, text="Version 5.0.0  |  2026-03-28",
                 fg="#555555", bg="#1a1a1a", font=("Arial", 8)).pack(pady=(2, 10))
        info = (
            "👤  Autor      Heiko Schäfer (TUXPLAYER)\n"
            "🌐  Web        www.tuxhs.de\n"
            "✉   Kontakt   contact@tuxhs.de\n"
            "📍  Standort  Kirchentellinsfurt, DE\n\n"
            "─────────────────────────────\n\n"
            "📄  Code-Lizenz:  MIT License\n"
            "🖼   Bild-Lizenz:  CC BY-SA 4.0\n\n"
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
                 fg="#888888", bg="#0d0d0d", font=("Arial", 8)).pack(pady=(2, 0))
        tk.Button(ftr, text="✖  BEENDEN", command=self._quit,
                  bg="#440000", fg="white", font=("Arial", 10, "bold"),
                  cursor="hand2", relief="flat", pady=5).pack(fill="x", padx=12, pady=(4, 6))

    # ── Rechtes Panel: Platzhalter ────────────────────────────────────────────
    def _show_placeholder(self):
        self._panel_ok   = False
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
        self._panel_ok   = False
        self._active_str = None
        self._str_btns.clear()
        for w in self._ref_wgts:
            w.destroy()
        self._ref_wgts.clear()
        self._needle_id = None

        def reg(w):
            self._ref_wgts.append(w)
            return w

        reg(tk.Label(self._right, text=f"🎸  {name}",
                     fg="#00ff00", bg="#0d0d0d",
                     font=("Arial", 13, "bold"))).pack(pady=(10, 2))

        reg(tk.Label(self._right, text="Einfach eine Saite spielen ↓",
                     fg="#446644", bg="#0d0d0d",
                     font=("Arial", 8, "italic"))).pack(pady=(0, 4))

        bf = reg(tk.Frame(self._right, bg="#0d0d0d"))
        bf.pack(padx=8, pady=(0, 4))
        for num, note, hz in strings:
            btn = tk.Button(bf,
                            text=f"{num}\n{note}",
                            width=5, height=2,
                            bg="#1a1a1a", fg="#666666",
                            font=("Monospace", 8, "bold"),
                            relief="flat")        # nur visuelle Referenz, kein Klick nötig
            btn.pack(side="left", padx=2)
            self._str_btns.append((num, btn))
            reg(btn)

        self._cv = reg(tk.Canvas(self._right, width=390, height=198,
                                 bg="#0d0d0d", highlightthickness=0))
        self._cv.pack(pady=2)
        self._draw_dial()

        self._lbl_target = reg(tk.Label(self._right, text="Saite spielen…",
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

        # Live-Pegel-Balken
        vu_frame = reg(tk.Frame(self._right, bg="#0d0d0d"))
        vu_frame.pack(fill="x", padx=24, pady=(8, 2))
        reg(tk.Label(vu_frame, text="Signal:", fg="#444444", bg="#0d0d0d",
                     font=("Arial", 7))).pack(side="left")
        self._vu_cv = reg(tk.Canvas(vu_frame, width=260, height=10,
                                    bg="#111111", highlightthickness=0))
        self._vu_cv.pack(side="left", padx=(6, 0))
        self._vu_bar = self._vu_cv.create_rectangle(0, 0, 0, 10, fill="#333333", outline="")
        self._lbl_rms = reg(tk.Label(self._right, text="",
                                     fg="#333333", bg="#0d0d0d", font=("Arial", 7)))
        self._lbl_rms.pack()

        self._panel_ok = True

    # ── Zifferblatt ───────────────────────────────────────────────────────────
    def _draw_dial(self):
        cx, cy, r = 195, 180, 148
        zones = [
            (140, 40, "#991100", 16),
            (110, 30, "#aa6600", 14),
            ( 70, 40, "#007700", 20),
            ( 40, 30, "#aa6600", 14),
            (  0, 40, "#991100", 16),
        ]
        for start, ext, col, lw in zones:
            self._cv.create_arc(cx-r, cy-r, cx+r, cy+r,
                                start=start, extent=ext,
                                outline=col, width=lw, style="arc")
        ticks = [(-50,"♭50"), (-25,"♭25"), (0,"◉"), (25,"♯25"), (50,"♯50")]
        for val, lbl in ticks:
            ang = math.radians(90 - (val / 50) * 80)
            x1 = cx + (r - 22) * math.cos(ang)
            y1 = cy - (r - 22) * math.sin(ang)
            x2 = cx + (r +  5) * math.cos(ang)
            y2 = cy - (r +  5) * math.sin(ang)
            self._cv.create_line(x1, y1, x2, y2, fill="#666666", width=2)
            xl = cx + (r - 42) * math.cos(ang)
            yl = cy - (r - 42) * math.sin(ang)
            col = "#00cc00" if val == 0 else "#666666"
            self._cv.create_text(xl, yl, text=lbl, fill=col, font=("Arial", 8, "bold"))
        self._pivot = self._cv.create_oval(cx-8, cy-8, cx+8, cy+8,
                                           fill="#00bcd4", outline="")
        self._cx, self._cy = cx, cy

    # ── Tuning wählen ─────────────────────────────────────────────────────────
    def _select_tuning(self, name, strings):
        self._cur_tuning = strings
        self._auto_str   = None
        self._build_panel(name, strings)
        self.status.config(text=f"● {name} — Saite spielen!", fg="#00ff00")

    def _highlight_string(self, num):
        """Hebt den automatisch erkannten Saiten-Button hervor."""
        for n, btn in self._str_btns:
            btn.config(bg="#005500" if n == num else "#1a1a1a",
                       fg="#00ff00" if n == num else "#666666")

    # ── JACK Audio ────────────────────────────────────────────────────────────
    def _trigger_beep(self):
        """Kurzer Bestätigungston: 2× 880 Hz — 'in tune!'"""
        sr = self._sample_rate
        t  = np.linspace(0, 0.12, int(sr * 0.12), endpoint=False)
        wave = 0.45 * np.sin(2 * np.pi * 880 * t)
        # Hüllkurve: soft attack + decay
        env = np.ones(len(t), dtype="float32")
        a = int(0.005 * sr)
        d = int(0.04 * sr)
        env[:a]  = np.linspace(0, 1, a)
        env[-d:] = np.linspace(1, 0, d)
        self._beep_buf = (wave * env).astype("float32")
        self._beep_pos = 0

    def _start_jack(self):
        if not JACK_AVAILABLE:
            return
        try:
            self._jack     = jack.Client("TuxGuitarTuner")
            self._jack_in  = self._jack.inports.register("input")
            self._jack_out = self._jack.outports.register("output")
            self._sample_rate = self._jack.samplerate

            @self._jack.set_process_callback
            def _process(frames):
                # Eingang → Puffer für FFT
                data = self._jack_in.get_array().copy()
                self._chunks.append(data)
                # Ausgang → Beep oder Stille
                out = self._jack_out.get_array()
                out[:] = 0.0
                if self._beep_buf is not None:
                    left = len(self._beep_buf) - self._beep_pos
                    if left > 0:
                        n = min(frames, left)
                        out[:n] = self._beep_buf[self._beep_pos:self._beep_pos + n]
                        self._beep_pos += n
                    else:
                        self._beep_buf = None

            self._jack.activate()

            # Auto-Connect versuchen
            self.root.after(800, self._auto_connect)

            self._lbl_jack.config(
                text=f"● TuxGuitarTuner aktiv ({self._sample_rate} Hz)",
                fg="#00ff00"
            )
        except Exception as e:
            self._lbl_jack.config(text=f"● JACK Fehler: {e}", fg="#ff4444")

    def _auto_connect(self):
        """Versucht Studio 1824c Pro automatisch zu verbinden."""
        if not self._jack:
            return
        try:
            # Alle physischen Output-Ports (= Hardware-Eingänge)
            hw_ports = self._jack.get_ports(is_output=True, is_physical=True)
            if not hw_ports:
                return
            # PreSonus bevorzugen, sonst erstes verfügbares
            presonus = [p for p in hw_ports if "1824" in p.name or "Studio" in p.name]
            target = presonus[0] if presonus else hw_ports[0]
            self._jack.connect(target, self._jack_in)
            self._lbl_jack.config(
                text=f"● Verbunden: {target.name.split(':')[-1]}",
                fg="#00ff00"
            )
        except Exception:
            pass   # Schon verbunden oder kein physisches Gerät — kein Fehler

    # ── Pitch-Erkennung (FFT) ─────────────────────────────────────────────────
    def _detect_hz(self):
        if not self._chunks:
            return None
        # Akkumuliere genug Samples
        chunks = list(self._chunks)
        data = np.concatenate(chunks)
        if len(data) < 512:
            return None
        if len(data) > BUFFER_SIZE:
            data = data[-BUFFER_SIZE:]

        rms = math.sqrt(float(np.mean(data ** 2)))
        if rms < SILENCE_THR:
            return None

        windowed = data * np.hanning(len(data))
        n_fft  = max(len(data), BUFFER_SIZE) * 2
        mag    = np.abs(np.fft.rfft(windowed, n=n_fft))
        freqs  = np.fft.rfftfreq(n_fft, 1.0 / self._sample_rate)
        mask   = (freqs >= 65) & (freqs <= 400)
        mag_g  = np.where(mask, mag, 0.0)
        if mag_g.max() < 0.001:
            return None
        return float(freqs[np.argmax(mag_g)])

    def _update_vu(self):
        """Pegel-Balken immer aktuell halten."""
        if not self._panel_ok or not hasattr(self, '_vu_cv'):
            return
        if not self._chunks:
            return
        data = np.concatenate(list(self._chunks))
        rms  = float(np.sqrt(np.mean(data ** 2)))
        # Logarithmisch skalieren: -60 dB … 0 dB → 0 … 260 px
        if rms > 0:
            db  = max(-60.0, 20 * math.log10(rms))
            pct = (db + 60) / 60.0
        else:
            pct = 0.0
        w   = int(pct * 260)
        col = "#00ff00" if rms > SILENCE_THR else "#333333"
        self._vu_cv.coords(self._vu_bar, 0, 0, w, 10)
        self._vu_cv.itemconfig(self._vu_bar, fill=col)
        self._lbl_rms.config(text=f"RMS {rms:.5f}", fg="#444444")

    # ── Meter aktualisieren (Auto-Erkennung) ─────────────────────────────────
    def _update_meter(self):
        if self._panel_ok:
            self._update_vu()
        if self._cur_tuning is not None and self._panel_ok:
            hz = self._detect_hz()
            if hz is not None:
                # Nächste Saite automatisch finden
                closest = min(self._cur_tuning,
                              key=lambda s: abs(1200 * math.log2(hz / s[2])))
                num, note, target = closest

                # Button auto-highlighten (nur wenn geändert)
                if self._auto_str != num:
                    self._auto_str = num
                    self._highlight_string(num)
                    self._lbl_target.config(
                        text=f"Saite {num}  —  {note}  —  {target:.2f} Hz",
                        fg="#aaaaaa"
                    )

                cents = 1200.0 * math.log2(hz / target)
                diff  = hz - target
                sign  = "+" if diff >= 0 else ""
                self._lbl_hz.config(
                    text=f"Erkannt:  {hz:.1f} Hz   ({sign}{diff:.1f} Hz)",
                    fg="#cccccc"
                )
                if abs(cents) <= 8:
                    self._lbl_result.config(text="✔  IN TUNE", fg="#00ff00")
                    if not self._was_in_tune:        # Beep nur beim Einrasten
                        self._was_in_tune = True
                        self._trigger_beep()
                elif abs(cents) <= 25:
                    self._lbl_result.config(
                        text="♯  ZU HOCH" if cents > 0 else "♭  ZU TIEF",
                        fg="#ffaa00"
                    )
                else:
                    self._lbl_result.config(
                        text="♯♯  STARK ZU HOCH" if cents > 0 else "♭♭  STARK ZU TIEF",
                        fg="#ff4444"
                    )
                if abs(cents) > 8:
                    self._was_in_tune = False
                self._draw_needle(cents)
            else:
                self._was_in_tune = False
                self._lbl_hz.config(text="Saite spielen…", fg="#555555")
                self._lbl_result.config(text="", fg="#555555")
                self._draw_needle(None)
        self.root.after(80, self._update_meter)

    # ── Zeiger ────────────────────────────────────────────────────────────────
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
        col = "#00ff00" if abs(cents) <= 8 else "#ffaa00" if abs(cents) <= 25 else "#ff4444"
        self._needle_id = self._cv.create_line(
            self._cx, self._cy, nx, ny, fill=col, width=3, capstyle="round"
        )
        self._cv.tag_raise(self._pivot)

    # ── Sauber beenden ────────────────────────────────────────────────────────
    def _quit(self):
        if self._jack:
            try:
                self._jack.deactivate()
                self._jack.close()
            except Exception:
                pass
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
