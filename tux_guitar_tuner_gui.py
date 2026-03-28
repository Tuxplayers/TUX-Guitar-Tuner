#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# USER   : Heiko Schäfer (TUXPLAYER)
# DATE   : 2026-03-28
# DESC   : TUX GUITAR TUNER GUI v3.0.0 - Single Window Edition
# PURPOSE: Grafische Oberfläche zur Wahl des Tunings und Autostart von Lingot.
#          Referenz-Panel direkt integriert — kein zweites Fenster (Wayland-sicher).
# Web    : https://www.tuxhs.de
# LICENSE: MIT (Code) | CC BY-SA 4.0 (Bilder) — siehe Tab "Info & Lizenz"
# -----------------------------------------------------------------------------

import tkinter as tk
from tkinter import ttk, messagebox
import subprocess
import os
import signal
import webbrowser

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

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
        self.root.title("🎸 TUXPLAYER Guitar Tuning Guide")
        self.root.configure(bg="#1a1a1a")
        self.root.resizable(False, False)

        self._lingot_proc = None
        self._ref_widgets = []   # aktuelle Referenz-Labels zum Leeren

        self._load_images()
        self._build_footer()    # footer zuerst (side=bottom)
        self._build_header()
        self._build_body()

        # Fenster rechts auf dem Bildschirm positionieren
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w  = self.root.winfo_reqwidth()
        h  = self.root.winfo_reqheight()
        x  = sw - w - 20
        y  = (sh - h) // 2
        self.root.geometry(f"+{x}+{y}")

        # Ctrl+C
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
        header = tk.Frame(self.root, bg="#1a1a1a")
        header.pack(fill="x", pady=(10, 0))

        if self._logo_img:
            tk.Label(header, image=self._logo_img,
                     bg="#1a1a1a").pack(side="left", padx=(16, 8))
        else:
            tk.Label(header, text="TUXPLAYER", fg="#00d4ff", bg="#1a1a1a",
                     font=("Arial", 18, "bold")).pack(side="left", padx=16)

        if self._mascot_img:
            tk.Label(header, image=self._mascot_img,
                     bg="#1a1a1a").pack(side="right", padx=(8, 16))

    # ── Body: linkes Notebook + rechtes Referenz-Panel ────────────────────────
    def _build_body(self):
        body = tk.Frame(self.root, bg="#1a1a1a")
        body.pack(fill="both", expand=True, padx=8, pady=6)

        # ── Linke Seite: Notebook ──
        self._build_notebook(body)

        # ── Trennlinie ──
        tk.Frame(body, bg="#333333", width=1).pack(side="left", fill="y", padx=4)

        # ── Rechte Seite: Referenz-Panel ──
        self._ref_frame = tk.Frame(body, bg="#0d0d0d", width=400)
        self._ref_frame.pack(side="left", fill="both", expand=True)
        self._ref_frame.pack_propagate(False)
        self._show_ref_placeholder()

    # ── Notebook (Tabs) ───────────────────────────────────────────────────────
    def _build_notebook(self, parent):
        style = ttk.Style()
        style.theme_use("default")
        style.configure("TNotebook",
                        background="#1a1a1a", borderwidth=0)
        style.configure("TNotebook.Tab",
                        background="#2a2a2a", foreground="white",
                        padding=[14, 5])
        style.map("TNotebook.Tab",
                  background=[("selected", "#00aa00")],
                  foreground=[("selected", "black")])

        nb = ttk.Notebook(parent, width=420)
        nb.pack(side="left", fill="both")

        tab_tuner = tk.Frame(nb, bg="#1a1a1a")
        tab_info  = tk.Frame(nb, bg="#1a1a1a")
        nb.add(tab_tuner, text=" 🎸 Tuning Guide ")
        nb.add(tab_info,  text=" ℹ  Info & Lizenz ")

        self._build_tuner_tab(tab_tuner)
        self._build_info_tab(tab_info)

    # ── Tab 1: Tuner ──────────────────────────────────────────────────────────
    def _build_tuner_tab(self, parent):
        tk.Label(parent, text="🎸 TUX GUITAR TUNER",
                 font=("Arial", 13, "bold"), fg="#00ff00",
                 bg="#1a1a1a", pady=6).pack()

        tk.Label(parent,
                 text="Tuning wählen — Lingot startet automatisch:",
                 fg="#aaaaaa", bg="#1a1a1a", font=("Arial", 8)).pack(pady=(0, 6))

        for name, notes, freqs, strings in TUNINGS:
            frame = tk.Frame(parent, bg="#1a1a1a", pady=2)
            frame.pack(fill="x", padx=16)
            tk.Button(frame,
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

    # ── Tab 2: Info & Lizenz ──────────────────────────────────────────────────
    def _build_info_tab(self, parent):
        if self._mascot_img:
            tk.Label(parent, image=self._mascot_img,
                     bg="#1a1a1a").pack(pady=(12, 4))

        tk.Label(parent, text="TUXPLAYER Guitar Tuning Guide",
                 fg="#00ff00", bg="#1a1a1a",
                 font=("Arial", 11, "bold")).pack()

        tk.Label(parent, text="Version 3.0.0  |  2026-03-28",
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
        tk.Label(parent, text=info,
                 fg="#cccccc", bg="#1a1a1a",
                 font=("Monospace", 8),
                 justify="left").pack(padx=16, pady=2)

        link = tk.Label(parent, text="🌐 www.tuxhs.de",
                        fg="#00bcd4", bg="#1a1a1a",
                        font=("Arial", 9, "underline"),
                        cursor="hand2")
        link.pack(pady=(6, 4))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://www.tuxhs.de"))

    # ── Footer ────────────────────────────────────────────────────────────────
    def _build_footer(self):
        footer = tk.Frame(self.root, bg="#0d0d0d")
        footer.pack(side="bottom", fill="x")

        tk.Frame(footer, bg="#00bcd4", height=1).pack(fill="x")

        tk.Label(footer,
                 text="© 2026 Heiko Schäfer (TUXPLAYER) | www.tuxhs.de",
                 fg="#333333", bg="#0d0d0d", font=("Arial", 8)).pack(pady=(2, 0))

        tk.Button(footer, text="✖  BEENDEN",
                  command=self._quit,
                  bg="#440000", fg="white",
                  font=("Arial", 10, "bold"),
                  cursor="hand2", relief="flat",
                  pady=5).pack(fill="x", padx=12, pady=(4, 6))

    # ── Referenz-Panel ────────────────────────────────────────────────────────
    def _show_ref_placeholder(self):
        """Platzhalter wenn noch kein Tuning gewählt."""
        for w in self._ref_widgets:
            w.destroy()
        self._ref_widgets.clear()

        lbl = tk.Label(self._ref_frame,
                       text="← Tuning wählen\n\nDie Zielfrequenzen\nerscheinen hier.",
                       fg="#444444", bg="#0d0d0d",
                       font=("Arial", 12), justify="center")
        lbl.place(relx=0.5, rely=0.5, anchor="center")
        self._ref_widgets.append(lbl)

    def _update_ref_panel(self, name, strings):
        """Referenz-Daten direkt im Panel anzeigen."""
        for w in self._ref_widgets:
            w.destroy()
        self._ref_widgets.clear()

        def _lbl(parent, **kw):
            w = tk.Label(parent, **kw)
            self._ref_widgets.append(w)
            return w

        _lbl(self._ref_frame,
             text=f"🎸  {name}",
             fg="#00ff00", bg="#0d0d0d",
             font=("Arial", 16, "bold")).pack(pady=(18, 2))

        _lbl(self._ref_frame,
             text="Zielfrequenzen zum Stimmen",
             fg="#555555", bg="#0d0d0d",
             font=("Arial", 9)).pack(pady=(0, 6))

        sep = tk.Frame(self._ref_frame, bg="#333333", height=1)
        sep.pack(fill="x", padx=16, pady=2)
        self._ref_widgets.append(sep)

        for num, note, hz in strings:
            row = tk.Frame(self._ref_frame, bg="#111111", pady=5)
            row.pack(fill="x", padx=16, pady=3)
            self._ref_widgets.append(row)

            _lbl(row, text=f" Saite {num} ",
                 fg="#888888", bg="#111111",
                 font=("Monospace", 12), width=8, anchor="w").pack(side="left", padx=(8, 0))

            _lbl(row, text=f"{note:<4}",
                 fg="#00d4ff", bg="#111111",
                 font=("Monospace", 16, "bold"), width=5).pack(side="left")

            _lbl(row, text=f"{hz:.2f} Hz",
                 fg="#00ff00", bg="#111111",
                 font=("Monospace", 16, "bold")).pack(side="left", padx=(6, 8))

        sep2 = tk.Frame(self._ref_frame, bg="#333333", height=1)
        sep2.pack(fill="x", padx=16, pady=8)
        self._ref_widgets.append(sep2)

        _lbl(self._ref_frame,
             text="Saite 6 (tief) → Saite 1 (hoch)",
             fg="#555555", bg="#0d0d0d",
             font=("Arial", 9), justify="center").pack()

    # ── Lingot starten ────────────────────────────────────────────────────────
    def _select_tuning(self, name, strings):
        self.status.config(text="● Lingot wird gestartet…", fg="#ffaa00")
        self.root.update()
        try:
            lingot_läuft = (
                self._lingot_proc is not None and
                self._lingot_proc.poll() is None
            )
            if not lingot_läuft:
                self._lingot_proc = subprocess.Popen(
                    ["lingot"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
            self.status.config(text=f"● Lingot aktiv — {name}", fg="#00ff00")
            self._update_ref_panel(name, strings)
            # Unser Fenster nach Lingot-Start nach vorne holen
            self.root.after(600, self.root.lift)
            self.root.after(600, self.root.focus_force)
        except FileNotFoundError:
            self.status.config(text="● Lingot nicht gefunden", fg="#ff4444")
            self._update_ref_panel(name, strings)   # Referenz trotzdem zeigen
            messagebox.showerror(
                "Lingot nicht gefunden",
                "Bitte installieren:\n\n"
                "  Arch:          sudo pacman -S lingot\n"
                "  Ubuntu/Debian: sudo apt install lingot\n"
                "  Fedora:        sudo dnf install lingot"
            )

    def _quit(self):
        self.root.destroy()

    def _poll_signals(self):
        """Damit Ctrl+C im Terminal tkinter erreicht."""
        self.root.after(200, self._poll_signals)


if __name__ == "__main__":
    root = tk.Tk()
    try:
        TuxTunerGUI(root)
        root.mainloop()
    except KeyboardInterrupt:
        root.destroy()
