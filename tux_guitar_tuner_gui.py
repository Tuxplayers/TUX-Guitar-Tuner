#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# USER   : Heiko Schäfer (TUXPLAYER)
# DATE   : 2026-03-28
# DESC   : TUX GUITAR TUNER GUI v7.0.2 - ALSA/PipeWire Edition
# PURPOSE: Gitarrenstimmer — Mikrofon-Tuner via sounddevice (ALSA/PipeWire).
#          HPS-Grundton-Erkennung · Analoges Zifferblatt · Beep bei IN TUNE.
# Web    : https://www.tuxhs.de
# LICENSE: MIT (Code) | CC BY-SA 4.0 (Bilder)
# -----------------------------------------------------------------------------

import tkinter as tk
from tkinter import ttk
import os
import signal
import time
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

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
BLOCK         = 2048        # Samples pro Callback-Block
HISTORY       = 16          # Blöcke akkumulieren → ~0.7 s @ 48 kHz
SILENCE_THR      = 0.001    # RMS-Schwelle für Pitch-Erkennung
BEEP_MIN_RMS     = 0.003    # Mindest-RMS beim Beep (Saite noch klingend)
BEEP_ATTACK_THR  = 0.015    # Einzelblock-Peak bei Anschlag — echter Anschlag nötig
                            # Einzelblock (42ms) = unverdünnter Anschlags-Peak
                            # Alle Saiten (auch E4): Einzelblock-Peak ~0.015–0.060
                            # Brummen/Rauschen/Klopfen: Einzelblock-Peak ~0.001–0.008
BEEP_COOLDOWN    = 3.0      # Sekunden zwischen zwei Beeps
BEEP_MIN_FRAMES  = 25       # Frames konstant IN TUNE (25×80ms=2s Haltedauer)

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

        # Audio
        self._lock        = threading.Lock()
        self._ring        = np.zeros(BLOCK * HISTORY, dtype="float32")
        self._stream_in   = None
        self._stream_out  = None
        self._sample_rate = 48000
        self._n_ch        = 1
        self._beep_buf    = None
        self._beep_pos    = 0

        # GUI
        self._cur_tuning      = None
        self._auto_str        = None
        self._was_in_tune     = False
        self._intune_frames   = 0
        self._last_beep_time  = 0.0
        self._note_peak_rms   = 0.0   # Peak-RMS seit Notenbeginn
        self._blocks_recv     = 0     # Empfangene Blöcke seit Stream-Start
        self._needle_id       = None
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

        self._lbl_mic = tk.Label(parent, text="● Initialisiere…",
                                  fg="#ffaa00", bg="#1a1a1a", font=("Arial", 8))
        self._lbl_mic.pack(pady=(0, 2))

        # Gerät-Auswahl
        if SD_AVAILABLE:
            self._input_devs = [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                                if d["max_input_channels"] > 0]
            dev_names = [n for _, n in self._input_devs]
            self._dev_var = tk.StringVar()
            dev_frame = tk.Frame(parent, bg="#1a1a1a")
            dev_frame.pack(fill="x", padx=16, pady=(0, 4))
            tk.Label(dev_frame, text="🎙", bg="#1a1a1a", fg="#aaaaaa",
                     font=("Arial", 9)).pack(side="left")
            dev_menu = ttk.Combobox(dev_frame, textvariable=self._dev_var,
                                    values=dev_names, state="readonly", width=28,
                                    font=("Arial", 8))
            dev_menu.pack(side="left", padx=(4, 0))
            dev_menu.bind("<<ComboboxSelected>>", lambda e: self._restart_audio())
            # Studio 1824c Pro vorauswählen
            default_idx = 0
            for i, (idx, name) in enumerate(self._input_devs):
                if "1824" in name or "Studio" in name:
                    default_idx = i
                    break
            dev_menu.current(default_idx)

        tk.Label(parent, text="Tuning wählen — dann Saite spielen:",
                 fg="#aaaaaa", bg="#1a1a1a", font=("Arial", 8)).pack(pady=(4, 6))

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
        self.status.pack(pady=6)

    # ── Tab 2: Info ───────────────────────────────────────────────────────────
    def _build_info_tab(self, parent):
        # Scrollbarer Inhalt mit Scrollbar + Mausrad
        wrap = tk.Frame(parent, bg="#1a1a1a")
        wrap.pack(fill="both", expand=True)
        canvas = tk.Canvas(wrap, bg="#1a1a1a", highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg="#1a1a1a")
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _on_inner(e):
            canvas.configure(scrollregion=canvas.bbox("all"))
        def _on_canvas(e):
            canvas.itemconfig(win_id, width=e.width)
        def _scroll(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        inner.bind("<Configure>", _on_inner)
        canvas.bind("<Configure>", _on_canvas)
        canvas.bind("<MouseWheel>", _scroll)
        # Linux: Button-4/5
        for w in (canvas, inner):
            w.bind("<Button-4>", lambda e: canvas.yview_scroll(-1, "units"))
            w.bind("<Button-5>", lambda e: canvas.yview_scroll( 1, "units"))

        def row(txt, fg="#cccccc", font=("Arial", 10), pady=1):
            tk.Label(inner, text=txt, fg=fg, bg="#1a1a1a",
                     font=font, justify="left").pack(anchor="w", padx=18, pady=pady)

        # ── Kopf ─────────────────────────────────────────────────────────────
        if self._mascot_img:
            tk.Label(inner, image=self._mascot_img, bg="#1a1a1a").pack(pady=(10, 4))
        tk.Label(inner, text="TUXPLAYER  Guitar  Tuner",
                 fg="#00ff00", bg="#1a1a1a",
                 font=("Arial", 14, "bold")).pack(pady=(0, 2))
        tk.Label(inner, text="Version 7.0.0  ·  2026-03-28  ·  MIT License",
                 fg="#555555", bg="#1a1a1a", font=("Arial", 9)).pack()

        tk.Frame(inner, bg="#333333", height=1).pack(fill="x", padx=18, pady=10)

        # ── Autor-Info ────────────────────────────────────────────────────────
        row("👤  Heiko Schäfer  (TUXPLAYER)",  fg="#ffffff", font=("Arial", 11, "bold"), pady=3)
        row("🌐  www.tuxhs.de",                fg="#00bcd4", font=("Arial", 10))
        row("✉   contact@tuxhs.de",            fg="#aaaaaa", font=("Arial", 10))
        row("📍  Kirchentellinsfurt, DE",       fg="#aaaaaa", font=("Arial", 10))

        lnk = tk.Label(inner, text="🌐  www.tuxhs.de  — klicken zum Öffnen",
                       fg="#00bcd4", bg="#1a1a1a",
                       font=("Arial", 10, "underline"), cursor="hand2")
        lnk.pack(anchor="w", padx=18, pady=(6, 2))
        lnk.bind("<Button-1>", lambda e: webbrowser.open("https://www.tuxhs.de"))

        tk.Frame(inner, bg="#333333", height=1).pack(fill="x", padx=18, pady=10)

        # ── Über Heiko ───────────────────────────────────────────────────────
        row("Über Heiko Schäfer", fg="#00ff00", font=("Arial", 11, "bold"), pady=(2,6))

        bio = (
            "Ich bin Heiko Schäfer – leidenschaftlicher Linux-Nutzer,\n"
            "Open-Source-Enthusiast und jemand, der gerne anpackt,\n"
            "wo andere nur fragen.\n\n"
            "Was mich antreibt? Freiheit. Kontrolle. Transparenz.\n"
            "Linux gibt mir die Werkzeuge, meine digitale Umgebung\n"
            "selbst zu gestalten – statt mich bevormunden zu lassen.\n\n"
            "Mein Wissen teile ich offen: in Foren, auf Blogs und\n"
            "direkt im Code. Denn Wissen vermehrt sich, wenn man es teilt.\n\n"
            "Wer mit mir arbeitet, bekommt jemanden, der tief reingeht,\n"
            "mitdenkt und dranbleibt."
        )
        tk.Label(inner, text=bio, fg="#cccccc", bg="#1a1a1a",
                 font=("Arial", 10), justify="left",
                 wraplength=370).pack(anchor="w", padx=18, pady=(0, 8))

        row('🎸  "BORN TO LOSE — LIVE TO WIN"  🤘',
            fg="#ff6600", font=("Arial", 11, "bold"), pady=6)

        tk.Frame(inner, bg="#333333", height=1).pack(fill="x", padx=18, pady=10)

        # ── Spenden ───────────────────────────────────────────────────────────
        tk.Label(inner, text="Gefällt dir der Tuner?",
                 fg="#ffffff", bg="#1a1a1a",
                 font=("Arial", 12, "bold")).pack(pady=(0, 2))
        tk.Label(inner,
                 text="Spendiere einen Kaffee oder schick eine kleine\n"
                      "PayPal-Zahlung — das hilft mir sehr! Danke! ❤️",
                 fg="#aaaaaa", bg="#1a1a1a",
                 font=("Arial", 10), justify="center").pack(pady=(0, 10))

        # Buy Me a Coffee
        tk.Button(inner,
                  text="  ☕   Buy Me a Coffee",
                  bg="#FFDD00", fg="#000000",
                  font=("Arial", 12, "bold"),
                  relief="flat", cursor="hand2",
                  padx=20, pady=10,
                  command=lambda: webbrowser.open(
                      "https://buymeacoffee.com/schaefer.heiko")
                  ).pack(fill="x", padx=24, pady=(0, 8))

        # PayPal
        tk.Button(inner,
                  text="  💳   PayPal · paypal.me/tuxplayer",
                  bg="#009CDE", fg="#ffffff",
                  font=("Arial", 12, "bold"),
                  relief="flat", cursor="hand2",
                  padx=20, pady=10,
                  command=lambda: webbrowser.open(
                      "https://paypal.me/tuxplayer")
                  ).pack(fill="x", padx=24, pady=(0, 16))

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
        self._auto_str   = None
        self._str_btns.clear()
        for w in self._ref_wgts:
            w.destroy()
        self._ref_wgts.clear()
        lbl = tk.Label(self._right,
                       text="← Tuning wählen\n\nDann Saite spielen\n— kein Knopf nötig.",
                       fg="#444444", bg="#0d0d0d",
                       font=("Arial", 12), justify="center")
        lbl.place(relx=0.5, rely=0.5, anchor="center")
        self._ref_wgts.append(lbl)

    # ── Rechtes Panel: Tuner ──────────────────────────────────────────────────
    def _build_panel(self, name, strings):
        self._panel_ok  = False
        self._auto_str  = None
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
        reg(tk.Label(self._right, text="Saite spielen — Erkennung automatisch",
                     fg="#446644", bg="#0d0d0d",
                     font=("Arial", 8, "italic"))).pack(pady=(0, 4))

        bf = reg(tk.Frame(self._right, bg="#0d0d0d"))
        bf.pack(padx=8, pady=(0, 4))
        for num, note, hz in strings:
            btn = tk.Button(bf, text=f"{num}\n{note}", width=5, height=2,
                            bg="#1a1a1a", fg="#666666",
                            font=("Monospace", 8, "bold"), relief="flat")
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

        # VU-Meter
        vu_f = reg(tk.Frame(self._right, bg="#0d0d0d"))
        vu_f.pack(fill="x", padx=24, pady=(8, 2))
        reg(tk.Label(vu_f, text="Signal:", fg="#444444", bg="#0d0d0d",
                     font=("Arial", 7))).pack(side="left")
        self._vu_cv = reg(tk.Canvas(vu_f, width=260, height=10,
                                    bg="#111111", highlightthickness=0))
        self._vu_cv.pack(side="left", padx=(6, 0))
        self._vu_bar = self._vu_cv.create_rectangle(0, 0, 0, 10,
                                                    fill="#333333", outline="")
        self._lbl_rms = reg(tk.Label(self._right, text="",
                                     fg="#333333", bg="#0d0d0d", font=("Arial", 7)))
        self._lbl_rms.pack()

        self._panel_ok = True

    # ── Zifferblatt ───────────────────────────────────────────────────────────
    def _draw_dial(self):
        cx, cy, r = 195, 180, 148
        zones = [
            (140, 40, "#991100", 16), (110, 30, "#aa6600", 14),
            ( 70, 40, "#007700", 20), ( 40, 30, "#aa6600", 14),
            (  0, 40, "#991100", 16),
        ]
        for start, ext, col, lw in zones:
            self._cv.create_arc(cx-r, cy-r, cx+r, cy+r,
                                start=start, extent=ext, outline=col, width=lw, style="arc")
        for val, lbl in [(-50,"♭50"),(-25,"♭25"),(0,"◉"),(25,"♯25"),(50,"♯50")]:
            ang = math.radians(90 - (val / 50) * 80)
            x1 = cx + (r-22)*math.cos(ang); y1 = cy - (r-22)*math.sin(ang)
            x2 = cx + (r+ 5)*math.cos(ang); y2 = cy - (r+ 5)*math.sin(ang)
            self._cv.create_line(x1, y1, x2, y2, fill="#666666", width=2)
            xl = cx + (r-42)*math.cos(ang); yl = cy - (r-42)*math.sin(ang)
            self._cv.create_text(xl, yl, text=lbl, fill="#00cc00" if val==0 else "#666666",
                                 font=("Arial", 8, "bold"))
        self._pivot = self._cv.create_oval(cx-8, cy-8, cx+8, cy+8,
                                           fill="#00bcd4", outline="")
        self._cx, self._cy = cx, cy

    # ── Tuning wählen ─────────────────────────────────────────────────────────
    def _select_tuning(self, name, strings):
        self._cur_tuning    = strings
        self._auto_str      = None
        self._was_in_tune   = False
        self._intune_frames = 0
        self._build_panel(name, strings)
        self.status.config(text=f"● {name} — Saite spielen!", fg="#00ff00")

    def _highlight_string(self, num):
        for n, btn in self._str_btns:
            btn.config(bg="#005500" if n == num else "#1a1a1a",
                       fg="#00ff00" if n == num else "#666666")

    # ── Audio: sounddevice (ALSA/PipeWire) ───────────────────────────────────
    def _get_device_idx(self):
        if not SD_AVAILABLE or not hasattr(self, "_dev_var"):
            return None
        name = self._dev_var.get()
        for idx, n in self._input_devs:
            if n == name:
                return idx
        return None

    def _start_audio(self):
        if not SD_AVAILABLE:
            self._lbl_mic.config(text="● pip install sounddevice", fg="#ff4444")
            return
        dev_idx = self._get_device_idx()
        try:
            dev_info = sd.query_devices(dev_idx)
            self._sample_rate = int(dev_info["default_samplerate"])
            # Nur 2 Kanäle öffnen: sauber im PipeWire-Graph, kein Kabelwald
            self._n_ch = min(int(dev_info["max_input_channels"]), 2)
            self._ring        = np.zeros(BLOCK * HISTORY, dtype="float32")
            self._blocks_recv = 0
            self._stream_in = sd.InputStream(
                device=dev_idx,
                samplerate=self._sample_rate,
                channels=self._n_ch,
                dtype="float32",
                blocksize=BLOCK,
                callback=self._audio_cb
            )
            self._stream_in.start()
            self._lbl_mic.config(
                text=f"● {dev_info['name'][:24]}  ({self._sample_rate} Hz, {self._n_ch}ch / AUX0-1)",
                fg="#00ff00"
            )
        except Exception as e:
            self._lbl_mic.config(text=f"● Fehler: {e}", fg="#ff4444")

    def _restart_audio(self):
        if self._stream_in:
            try:
                self._stream_in.stop(); self._stream_in.close()
            except Exception:
                pass
        self._start_audio()

    def _audio_cb(self, indata, frames, time, status):
        # Kanal mit höchster Energie wählen
        rms_ch = np.sqrt(np.mean(indata ** 2, axis=0))
        ch = int(np.argmax(rms_ch))
        mono = indata[:, ch]
        with self._lock:
            self._ring = np.roll(self._ring, -len(mono))
            self._ring[-len(mono):] = mono
            self._blocks_recv += 1

    # ── Pitch-Erkennung (HPS — Harmonic Product Spectrum) ────────────────────
    def _detect_hz(self):
        with self._lock:
            # Dynamisches Fenster: nur bereits empfangene Samples analysieren.
            # Ab Block 2 (~85 ms) reagiert der Tuner — kein 0.7s Warmup mehr.
            n_samples = max(min(self._blocks_recv, HISTORY) * BLOCK, BLOCK * 2)
            data       = self._ring[-n_samples:].copy()
            last_block = self._ring[-BLOCK:].copy()   # nur letzter Block (42ms)
        rms       = float(np.sqrt(np.mean(data ** 2)))
        short_rms = float(np.sqrt(np.mean(last_block ** 2)))  # unverdünnter Momentan-RMS
        if rms < SILENCE_THR:
            return None, rms, short_rms
        windowed = data * np.hanning(len(data))
        n_fft = len(data) * 4          # Zero-Padding → bessere Auflösung
        mag   = np.abs(np.fft.rfft(windowed, n=n_fft))
        freqs = np.fft.rfftfreq(n_fft, 1.0 / self._sample_rate)

        # HPS: Produkt des Spektrums mit seinen Downsamplings.
        # Obertöne werden unterdrückt, Grundton verstärkt.
        hps = mag.copy()
        for h in range(2, 6):
            ds = mag[::h]
            n  = min(len(hps), len(ds))
            hps[:n] *= ds[:n]
            hps[n:]  = 0.0

        # Gitarrenbereich E2=82 Hz … E4=330 Hz
        mask  = (freqs >= 70) & (freqs <= 350)
        hps_g = np.where(mask, hps, 0.0)
        if hps_g.max() < 1e-20:
            return None, rms, short_rms
        return float(freqs[np.argmax(hps_g)]), rms, short_rms

    # ── Beep ──────────────────────────────────────────────────────────────────
    def _trigger_beep(self):
        sr  = self._sample_rate
        t   = np.linspace(0, 0.12, int(sr * 0.12), endpoint=False)
        wav = 0.45 * np.sin(2 * np.pi * 880 * t)
        env = np.ones(len(t), dtype="float32")
        a, d = int(0.005*sr), int(0.04*sr)
        env[:a]  = np.linspace(0, 1, a)
        env[-d:] = np.linspace(1, 0, d)
        beep = (wav * env).astype("float32")
        try:
            sd.play(beep, samplerate=sr, device=self._get_device_idx())
        except Exception:
            pass

    # ── Meter / VU aktualisieren ──────────────────────────────────────────────
    def _update_meter(self):
        if self._cur_tuning is not None and self._panel_ok:
            hz, rms, short_rms = self._detect_hz()

            # VU-Balken
            if rms > 0:
                db  = max(-80.0, 20 * math.log10(rms + 1e-12))
                pct = (db + 80) / 80.0
            else:
                pct = 0.0
            w   = int(pct * 260)
            col = "#00ff00" if rms > SILENCE_THR else "#333333"
            self._vu_cv.coords(self._vu_bar, 0, 0, w, 10)
            self._vu_cv.itemconfig(self._vu_bar, fill=col)
            self._lbl_rms.config(text=f"RMS {rms:.5f}", fg="#444444")

            if hz is not None:
                # Einzelblock-Peak tracken (unverdünnt, kein Buffer-Averaging).
                # Echter Anschlag: short_rms 0.015–0.060 → über BEEP_ATTACK_THR
                # Brummen/Klopfen: short_rms 0.001–0.008 → darunter
                self._note_peak_rms = max(self._note_peak_rms, short_rms)

                closest = min(self._cur_tuning,
                              key=lambda s: abs(1200 * math.log2(hz / s[2])))
                num, note, target = closest
                if self._auto_str != num:
                    self._auto_str = num
                    self._highlight_string(num)
                    self._lbl_target.config(
                        text=f"Saite {num}  —  {note}  —  {target:.2f} Hz",
                        fg="#aaaaaa"
                    )
                cents = 1200.0 * math.log2(hz / target)
                diff  = hz - target
                self._lbl_hz.config(
                    text=f"Erkannt:  {hz:.1f} Hz   ({'+' if diff>=0 else ''}{diff:.1f} Hz)",
                    fg="#cccccc"
                )
                if abs(cents) <= 8:
                    self._lbl_result.config(text="✔  IN TUNE", fg="#00ff00")
                    self._intune_frames += 1
                    if not self._was_in_tune and self._intune_frames >= BEEP_MIN_FRAMES:
                        now = time.time()
                        if (rms >= BEEP_MIN_RMS and
                                self._note_peak_rms >= BEEP_ATTACK_THR and
                                now - self._last_beep_time >= BEEP_COOLDOWN):
                            self._last_beep_time = now
                            self._trigger_beep()
                        self._was_in_tune = True
                elif abs(cents) <= 25:
                    self._lbl_result.config(
                        text="♯  ZU HOCH" if cents > 0 else "♭  ZU TIEF", fg="#ffaa00")
                else:
                    self._lbl_result.config(
                        text="♯♯  STARK ZU HOCH" if cents > 0 else "♭♭  STARK ZU TIEF",
                        fg="#ff4444")
                if abs(cents) > 8:
                    self._was_in_tune   = False
                    self._intune_frames = 0
                self._draw_needle(cents)
            else:
                self._was_in_tune   = False
                self._intune_frames = 0
                self._note_peak_rms = 0.0   # Note vorbei → Peak zurücksetzen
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
            self._cx, self._cy, nx, ny, fill=col, width=3, capstyle="round")
        self._cv.tag_raise(self._pivot)

    # ── Sauber beenden ────────────────────────────────────────────────────────
    def _quit(self):
        if self._stream_in:
            try:
                self._stream_in.stop(); self._stream_in.close()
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
