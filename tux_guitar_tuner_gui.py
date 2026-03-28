#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# USER   : Heiko Schäfer (TUXPLAYER)
# DATE   : 2026-03-28
# DESC   : TUX GUITAR TUNER GUI v2.4.0 - Mascot & License Tab Edition
# PURPOSE: Grafische Oberfläche zur Wahl des Tunings und Autostart von Lingot.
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
# Format: (Name, Saiten-Kurzanzeige, Hz-Kurzanzeige, String-Details [(nr, note, hz), ...])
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
        self.root.geometry("520x640")
        self.root.configure(bg="#1a1a1a")
        self.root.resizable(False, False)

        self._lingot_proc = None   # Lingot-Prozess merken
        self._load_images()
        # Footer zuerst packen (side=bottom), damit Notebook ihn nicht verdrängt
        self._build_footer()
        self._build_header()
        self._build_notebook()

        # Fensterpositionierung: Hauptfenster ganz rechts, Referenz daneben links davon.
        # Linke Bildschirmhälfte bleibt frei für Lingot.
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self._sw, self._sh = sw, sh
        win_w, win_h = 520, 640
        win_y = (sh - win_h) // 2
        # Hauptfenster: ganz rechts
        self.root.geometry(f"{win_w}x{win_h}+{sw - win_w - 10}+{win_y}")

        # Ctrl+C im Terminal sauber abfangen
        signal.signal(signal.SIGINT, lambda *a: self._quit())
        self.root.after(200, self._poll_signals)

    # ── Images ────────────────────────────────────────────────────────────────
    def _load_images(self):
        self._logo_img   = self._load_img("LOGObranding_logo_Program.png",   (300, 88))
        self._mascot_img = self._load_img("TUXPLAYER_MASCOT_RED_SILUET.png", (96, 88))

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

    # ── Header (Logo + Mascot nebeneinander) ──────────────────────────────────
    def _build_header(self):
        header = tk.Frame(self.root, bg="#1a1a1a")
        header.pack(fill="x", pady=(12, 0))

        if self._logo_img:
            tk.Label(header, image=self._logo_img,
                     bg="#1a1a1a").pack(side="left", padx=(20, 10))
        else:
            tk.Label(header, text="TUXPLAYER", fg="#00d4ff", bg="#1a1a1a",
                     font=("Arial", 18, "bold")).pack(side="left", padx=20)

        if self._mascot_img:
            tk.Label(header, image=self._mascot_img,
                     bg="#1a1a1a").pack(side="right", padx=(10, 20))

    # ── Notebook (Tabs) ───────────────────────────────────────────────────────
    def _build_notebook(self):
        style = ttk.Style()
        style.theme_use("default")
        style.configure("TNotebook",
                        background="#1a1a1a", borderwidth=0)
        style.configure("TNotebook.Tab",
                        background="#2a2a2a", foreground="white",
                        padding=[18, 6])
        style.map("TNotebook.Tab",
                  background=[("selected", "#00aa00")],
                  foreground=[("selected", "black")])

        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=12, pady=10)

        tab_tuner = tk.Frame(nb, bg="#1a1a1a")
        tab_info  = tk.Frame(nb, bg="#1a1a1a")
        nb.add(tab_tuner, text=" 🎸 Tuning Guide ")
        nb.add(tab_info,  text=" ℹ  Info & Lizenz ")

        self._build_tuner_tab(tab_tuner)
        self._build_info_tab(tab_info)

    # ── Tab 1: Tuner ──────────────────────────────────────────────────────────
    def _build_tuner_tab(self, parent):
        tk.Label(parent, text="🎸 TUX GUITAR TUNER",
                 font=("Arial", 15, "bold"), fg="#00ff00",
                 bg="#1a1a1a", pady=8).pack()

        tk.Label(parent,
                 text="Wähle ein Tuning — Lingot startet automatisch:",
                 fg="#aaaaaa", bg="#1a1a1a", font=("Arial", 9)).pack(pady=(0, 8))

        for name, notes, freqs, strings in TUNINGS:
            frame = tk.Frame(parent, bg="#1a1a1a", pady=3)
            frame.pack(fill="x", padx=30)
            tk.Button(frame,
                      text=f"{name}\n{notes}\n{freqs}",
                      command=lambda n=name, s=strings: self._select_tuning(n, s),
                      bg="#2a2a2a", fg="white",
                      font=("Arial", 9, "bold"),
                      activebackground="#00aa00", activeforeground="black",
                      cursor="hand2", relief="flat",
                      justify="center", height=3).pack(fill="x")

        self.status = tk.Label(parent, text="● Bereit",
                               fg="#555555", bg="#1a1a1a", font=("Arial", 9))
        self.status.pack(pady=10)

    # ── Tab 2: Info & Lizenz ──────────────────────────────────────────────────
    def _build_info_tab(self, parent):
        # Mascot zentriert oben
        if self._mascot_img:
            tk.Label(parent, image=self._mascot_img,
                     bg="#1a1a1a").pack(pady=(16, 4))

        tk.Label(parent, text="TUXPLAYER Guitar Tuning Guide",
                 fg="#00ff00", bg="#1a1a1a",
                 font=("Arial", 12, "bold")).pack()

        tk.Label(parent, text="Version 2.4.0  |  2026-03-28",
                 fg="#555555", bg="#1a1a1a", font=("Arial", 8)).pack(pady=(2, 12))

        # Info-Text
        info = (
            "👤  Autor      Heiko Schäfer (TUXPLAYER)\n"
            "🌐  Web        www.tuxhs.de\n"
            "✉   Kontakt   contact@tuxhs.de\n"
            "📍  Standort  Kirchentellinsfurt, Deutschland\n\n"
            "─────────────────────────────────────\n\n"
            "📄  Code-Lizenz:  MIT License\n"
            "    Nutzung, Veränderung und Weitergabe\n"
            "    erlaubt — mit Namensnennung.\n\n"
            "🖼   Bild-Lizenz:  CC BY-SA 4.0\n"
            "    Logo & Maskottchen dürfen genutzt\n"
            "    werden — Urheber muss genannt werden.\n\n"
            "─────────────────────────────────────\n\n"
            "🎸  BORN TO LOSE — LIVE TO WIN  🤘"
        )
        txt = tk.Label(parent, text=info,
                       fg="#cccccc", bg="#1a1a1a",
                       font=("Monospace", 8),
                       justify="left")
        txt.pack(padx=24, pady=4)

        # Klickbarer Web-Link
        link = tk.Label(parent, text="🌐 www.tuxhs.de",
                        fg="#00bcd4", bg="#1a1a1a",
                        font=("Arial", 9, "underline"),
                        cursor="hand2")
        link.pack(pady=(8, 4))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://www.tuxhs.de"))

    # ── Footer ────────────────────────────────────────────────────────────────
    def _build_footer(self):
        # Alles in einem Frame mit side="bottom" — bleibt unten, egal was Notebook macht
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

    def _quit(self):
        self.root.destroy()

    def _poll_signals(self):
        """Damit Ctrl+C im Terminal tkinter erreicht."""
        self.root.after(200, self._poll_signals)

    # ── Referenzfenster ───────────────────────────────────────────────────────
    def _show_reference(self, name, strings):
        """Referenzfenster — gleiche Größe wie Hauptfenster, direkt links daneben."""
        ref = tk.Toplevel(self.root)
        ref.title(f"🎸 {name} — Referenz")
        ref.configure(bg="#0d0d0d")
        ref.resizable(False, False)
        ref.attributes("-topmost", True)

        # Referenz: links neben dem Hauptfenster (beide zusammen rechts auf dem Screen)
        self.root.update_idletasks()
        main_x = self.root.winfo_x()
        main_y = self.root.winfo_y()
        w, h   = 520, 640
        ref.geometry(f"{w}x{h}+{main_x - w - 8}+{main_y}")

        tk.Label(ref, text=f"🎸  {name}",
                 fg="#00ff00", bg="#0d0d0d",
                 font=("Arial", 22, "bold")).pack(pady=(24, 4))

        tk.Label(ref, text="Zielfrequenzen zum Stimmen",
                 fg="#555", bg="#0d0d0d",
                 font=("Arial", 11)).pack(pady=(0, 8))

        tk.Frame(ref, bg="#333", height=2).pack(fill="x", padx=24, pady=4)

        for num, note, hz in strings:
            row = tk.Frame(ref, bg="#111", pady=6)
            row.pack(fill="x", padx=24, pady=4)

            tk.Label(row, text=f" Saite {num} ",
                     fg="#888", bg="#111",
                     font=("Monospace", 14), width=9, anchor="w").pack(side="left", padx=(10,0))

            tk.Label(row, text=f"{note:<4}",
                     fg="#00d4ff", bg="#111",
                     font=("Monospace", 18, "bold"), width=5).pack(side="left")

            tk.Label(row, text=f"{hz:.2f} Hz",
                     fg="#00ff00", bg="#111",
                     font=("Monospace", 18, "bold")).pack(side="left", padx=(8, 10))

        tk.Frame(ref, bg="#333", height=2).pack(fill="x", padx=24, pady=12)

        tk.Label(ref, text="von Saite 6 (tief) → nach Saite 1 (hoch)",
                 fg="#555", bg="#0d0d0d",
                 font=("Arial", 11), justify="center").pack()

        tk.Button(ref, text="✖  Schließen", command=ref.destroy,
                  bg="#440000", fg="white", relief="flat",
                  cursor="hand2", font=("Arial", 12, "bold"),
                  pady=8).pack(fill="x", padx=24, pady=16)

    # ── Lingot starten ────────────────────────────────────────────────────────
    def _select_tuning(self, name, strings):
        self.status.config(text="● Lingot wird gestartet…", fg="#ffaa00")
        self.root.update()
        try:
            # Lingot nur starten wenn noch nicht offen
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
            self._show_reference(name, strings)
        except FileNotFoundError:
            self.status.config(text="● Lingot nicht gefunden", fg="#ff4444")
            messagebox.showerror(
                "Lingot nicht gefunden",
                "Bitte installieren:\n\n"
                "  Arch:          sudo pacman -S lingot\n"
                "  Ubuntu/Debian: sudo apt install lingot\n"
                "  Fedora:        sudo dnf install lingot"
            )


if __name__ == "__main__":
    root = tk.Tk()
    try:
        TuxTunerGUI(root)
        root.mainloop()
    except KeyboardInterrupt:
        root.destroy()
