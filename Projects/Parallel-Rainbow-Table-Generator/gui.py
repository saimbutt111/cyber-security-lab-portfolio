#!/usr/bin/env python3
"""
gui.py — Professional dashboard front-end for the Parallel Rainbow Table project.

Setup (one time, on your laptop):
    pip install customtkinter matplotlib --break-system-packages

Run (after `make` has built the C programs):
    python3 gui.py

This does not reimplement any project logic — it only calls the already
compiled C programs (serial_gen, parallel_gen, crack, salt_demo) and
displays their output. All long-running calls happen on a background
thread; every widget update from that thread is routed back to the main
thread via `self.ui(...)`, which is required for Tkinter/CTk to stay
responsive and crash-free.
"""

import os
import re
import time
import hashlib
import subprocess
import threading

try:
    import customtkinter as ctk
except ImportError:
    print("CustomTkinter is not installed. Run:\n  pip install customtkinter --break-system-packages")
    raise SystemExit(1)

from tkinter import messagebox

try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False

# ---------------------------------------------------------------------
# Theme — restrained, single-accent, enterprise dashboard style
# ---------------------------------------------------------------------
BG = "#0E1116"          # app background
SIDEBAR = "#0A0D12"     # sidebar, slightly darker than body
CARD = "#161A22"        # card / panel surface
CARD_BORDER = "#242933"
INPUT_BG = "#1B2029"
INPUT_BORDER = "#2B313D"
DIVIDER = "#1E232C"

TEXT_PRIMARY = "#E6E9EE"
TEXT_SECONDARY = "#8B93A1"
TEXT_DISABLED = "#525966"

ACCENT = "#C9A227"          # single restrained accent (muted gold)
ACCENT_HOVER = "#DDB63C"
ACCENT_TEXT_ON = "#15130A"  # text color when sitting on the accent fill

SUCCESS = "#4CAF6D"
DANGER = "#D9594C"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

HERE = os.path.dirname(os.path.abspath(__file__))


def run_cmd(args, cwd=HERE):
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=900)
        return result.stdout + result.stderr, result.returncode
    except FileNotFoundError:
        return f"ERROR: could not find {args[0]} — did you run 'make' first?", 1
    except subprocess.TimeoutExpired:
        return "ERROR: operation timed out (try a smaller number of chains).", 1


class BusyBar:
    """A slim indeterminate-style progress bar + status label, used while a
    background command is running. CTkProgressBar has no built-in
    indeterminate mode, so this bounces the value back and forth smoothly."""

    def __init__(self, bar_widget, label_widget):
        self.bar = bar_widget
        self.label = label_widget
        self.running = False
        self._value = 0.0
        self._direction = 1

    def start(self, text="Processing"):
        self.running = True
        self.bar.configure(progress_color=ACCENT)
        self.label.configure(text=text, text_color=TEXT_SECONDARY)
        self._value, self._direction = 0.0, 1
        self._tick()

    def _tick(self):
        if not self.running:
            return
        self._value += 0.03 * self._direction
        if self._value >= 1.0:
            self._value, self._direction = 1.0, -1
        elif self._value <= 0.0:
            self._value, self._direction = 0.0, 1
        self.bar.set(self._value)
        self.bar.after(16, self._tick)

    def stop(self, success=True, text="Done"):
        self.running = False
        self.bar.set(1.0 if success else 0.0)
        self.bar.configure(progress_color=SUCCESS if success else DANGER)
        self.label.configure(text=text, text_color=SUCCESS if success else DANGER)


class ElapsedTimer:
    """Ticks up a real wall-clock elapsed time while a background command
    runs — unlike an indeterminate bar, this gives the user an honest,
    live number instead of just motion."""

    def __init__(self, label_widget):
        self.label = label_widget
        self.running = False
        self.t0 = None

    def start(self):
        self.running = True
        self.t0 = time.monotonic()
        self._tick()

    def _tick(self):
        if not self.running:
            return
        elapsed = time.monotonic() - self.t0
        self.label.configure(text=f"{elapsed:0.1f}s elapsed")
        self.label.after(100, self._tick)

    def stop(self):
        self.running = False
        if self.t0 is not None:
            elapsed = time.monotonic() - self.t0
            self.label.configure(text=f"finished in {elapsed:0.2f}s")


class ResultBanner(ctk.CTkFrame):
    """A prominent pass/fail result strip shown above the raw console —
    the console still has the full detail, this is the at-a-glance verdict."""

    def __init__(self, parent):
        super().__init__(parent, fg_color=CARD, corner_radius=8,
                          border_width=1, border_color=CARD_BORDER, height=46)
        self.pack_propagate(False)
        self._bar = ctk.CTkFrame(self, fg_color=TEXT_DISABLED, width=4, corner_radius=0)
        self._bar.pack(side="left", fill="y")
        self._label = ctk.CTkLabel(self, text="No result yet", anchor="w",
                                    font=ctk.CTkFont(size=13, weight="bold"),
                                    text_color=TEXT_SECONDARY)
        self._label.pack(side="left", padx=14, fill="x", expand=True)

    def set(self, text, success):
        self._bar.configure(fg_color=SUCCESS if success else DANGER)
        self._label.configure(text=text, text_color=SUCCESS if success else DANGER)

    def reset(self, text="No result yet"):
        self._bar.configure(fg_color=TEXT_DISABLED)
        self._label.configure(text=text, text_color=TEXT_SECONDARY)


class ConsoleBox(ctk.CTkTextbox):
    """Output console with simple keyword-based color highlighting —
    the same convention as a CI log: green for pass, red for fail.

    Color tagging depends on CTkTextbox forwarding tag_config()/insert(tag)
    to its internal Text widget, which varies slightly by CustomTkinter
    version. This degrades gracefully to plain (uncolored) output instead
    of crashing if that's not supported in whatever version is installed."""

    def __init__(self, parent, height=220):
        super().__init__(parent, height=height, fg_color="#0A0D12", text_color=TEXT_SECONDARY,
                          corner_radius=8, border_width=1, border_color=CARD_BORDER,
                          font=ctk.CTkFont(family="Courier", size=12))
        self._tags_ok = True
        try:
            self.tag_config("good", foreground=SUCCESS)
            self.tag_config("bad", foreground=DANGER)
            self.tag_config("info", foreground=ACCENT)
        except Exception:
            self._tags_ok = False

    def write(self, text):
        for line in text.splitlines(keepends=True):
            tag = None
            if re.search(r"\b(PASS|CRACKED|Self-test PASSED)\b", line):
                tag = "good"
            elif re.search(r"\b(FAIL|NOT FOUND|ERROR|mismatch)\b", line):
                tag = "bad"
            elif line.startswith("[") or "====" in line:
                tag = "info"

            if tag and self._tags_ok:
                try:
                    self.insert("end", line, tag)
                    continue
                except Exception:
                    self._tags_ok = False  # stop trying on every future line
            self.insert("end", line)
        self.see("end")


class RainbowApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Rainbow Table — Parallel Computing Console")
        self.geometry("1080x730")
        self.minsize(940, 660)
        self.configure(fg_color=BG)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.build_sidebar()
        self.build_pages()
        self.select_page("home")

    def ui(self, fn):
        """Schedule a UI-touching callable on the main thread. Required
        because Tkinter/CTk widgets are not thread-safe."""
        self.after(0, fn)

    def read_project_constants(self):
        """Parses rainbow.h for the real PW_LEN / CHARSET_SIZE / KEYSPACE_SIZE /
        CHAIN_LEN values, so the dashboard reflects the actual compiled
        settings instead of a hardcoded copy that could drift out of sync."""
        defaults = {"PW_LEN": "?", "CHARSET_SIZE": "?", "KEYSPACE_SIZE": "?", "CHAIN_LEN": "?"}
        path = os.path.join(HERE, "rainbow.h")
        try:
            with open(path) as f:
                text = f.read()
            for key in defaults:
                m = re.search(rf"#define\s+{key}\s+([0-9]+)", text)
                if m:
                    defaults[key] = m.group(1)
        except FileNotFoundError:
            pass
        return defaults

    # =========================================================
    # Sidebar
    # =========================================================
    def build_sidebar(self):
        sidebar = ctk.CTkFrame(self, fg_color=SIDEBAR, width=232, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.grid_propagate(False)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(pady=(30, 26), padx=24, fill="x")
        ctk.CTkLabel(brand, text="RAINBOW TABLE", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TEXT_PRIMARY, anchor="w").pack(fill="x")
        ctk.CTkLabel(brand, text="Parallel Computing Console", font=ctk.CTkFont(size=11),
                     text_color=TEXT_SECONDARY, anchor="w").pack(fill="x", pady=(2, 0))

        ctk.CTkFrame(sidebar, fg_color=DIVIDER, height=1).pack(fill="x", padx=24, pady=(0, 14))

        self.nav_rows = {}
        nav_items = [
            ("home", "Overview"),
            ("generate", "Generate Table"),
            ("crack", "Crack"),
            ("salt", "Salting Demo"),
            ("bench", "Benchmark"),
        ]
        for key, label in nav_items:
            row = ctk.CTkFrame(sidebar, fg_color="transparent", height=38, corner_radius=8)
            row.pack(fill="x", padx=12, pady=2)
            row.pack_propagate(False)

            indicator = ctk.CTkFrame(row, fg_color="transparent", width=3, height=30, corner_radius=0)
            indicator.place(x=0, y=4)

            lbl = ctk.CTkLabel(row, text=label, anchor="w", text_color=TEXT_SECONDARY,
                                font=ctk.CTkFont(size=13))
            lbl.place(x=16, rely=0.5, anchor="w")

            for widget in (row, lbl):
                widget.bind("<Button-1>", lambda e, k=key: self.select_page(k))
                widget.bind("<Enter>", lambda e, k=key, r=row: self._hover_nav(k, r, True))
                widget.bind("<Leave>", lambda e, k=key, r=row: self._hover_nav(k, r, False))

            self.nav_rows[key] = {"row": row, "label": lbl, "indicator": indicator}

        ctk.CTkFrame(sidebar, fg_color=DIVIDER, height=1).pack(fill="x", padx=24, pady=14, side="bottom")
        ctk.CTkLabel(sidebar, text="C  ·  OpenMP  ·  MD5", font=ctk.CTkFont(size=10),
                     text_color=TEXT_DISABLED).pack(side="bottom", pady=(0, 4))

        self.active_page = None

    def _hover_nav(self, key, row, entering):
        if key == self.active_page:
            return
        row.configure(fg_color=(CARD if entering else "transparent"))

    def select_page(self, key):
        self.active_page = key
        for k, parts in self.nav_rows.items():
            active = (k == key)
            parts["row"].configure(fg_color=(CARD if active else "transparent"))
            parts["label"].configure(text_color=(TEXT_PRIMARY if active else TEXT_SECONDARY),
                                      font=ctk.CTkFont(size=13, weight="bold" if active else "normal"))
            parts["indicator"].configure(fg_color=(ACCENT if active else "transparent"))
        for k, frame in self.pages.items():
            frame.grid_remove() if k != key else frame.grid()

    # =========================================================
    # Pages container
    # =========================================================
    def build_pages(self):
        container = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        container.grid(row=0, column=1, sticky="nsew")
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(0, weight=1)

        self.pages = {}
        for key in ("home", "generate", "crack", "salt", "bench"):
            frame = ctk.CTkFrame(container, fg_color=BG, corner_radius=0)
            frame.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = frame

        self.build_home_page(self.pages["home"])
        self.build_generate_page(self.pages["generate"])
        self.build_crack_page(self.pages["crack"])
        self.build_salt_page(self.pages["salt"])
        self.build_bench_page(self.pages["bench"])

    # ---------------- shared helpers ----------------
    def page_header(self, parent, title, subtitle):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", padx=36, pady=(30, 18))
        ctk.CTkLabel(head, text=title, font=ctk.CTkFont(size=21, weight="bold"),
                     text_color=TEXT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(head, text=subtitle, font=ctk.CTkFont(size=12),
                     text_color=TEXT_SECONDARY).pack(anchor="w", pady=(3, 14))
        ctk.CTkFrame(head, fg_color=DIVIDER, height=1).pack(fill="x")

    def card(self, parent, **kwargs):
        defaults = dict(fg_color=CARD, corner_radius=10, border_width=1, border_color=CARD_BORDER)
        defaults.update(kwargs)
        return ctk.CTkFrame(parent, **defaults)

    def labeled_entry(self, parent, label, default="", width=240):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=8)
        ctk.CTkLabel(row, text=label, width=190, anchor="w",
                     text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=13)).pack(side="left")
        entry = ctk.CTkEntry(row, width=width, fg_color=INPUT_BG,
                              border_color=INPUT_BORDER, border_width=1,
                              text_color=TEXT_PRIMARY, corner_radius=6)
        entry.insert(0, default)
        entry.pack(side="left", padx=8)
        return entry

    def primary_button(self, parent, text, command):
        return ctk.CTkButton(
            parent, text=text, command=command, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=ACCENT_TEXT_ON, font=ctk.CTkFont(size=13, weight="bold"),
            height=38, corner_radius=7
        )

    def busy_row(self, parent):
        """A progress bar + status label pair, used under a primary action button."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(2, 16))
        bar = ctk.CTkProgressBar(row, height=4, corner_radius=2, fg_color=DIVIDER,
                                  progress_color=ACCENT)
        bar.set(0)
        bar.pack(fill="x", pady=(0, 6))
        label = ctk.CTkLabel(row, text="Idle", font=ctk.CTkFont(size=12),
                              text_color=TEXT_DISABLED)
        label.pack(anchor="w")
        return BusyBar(bar, label)

    # =========================================================
    # Home / Overview
    # =========================================================
    def build_home_page(self, page):
        self.page_header(page, "Project Overview",
                          "Parallel Rainbow Table Generator and Cracker — OpenMP demonstration console")

        consts = self.read_project_constants()
        cores = os.cpu_count() or "?"
        stats = [
            ("CPU cores detected", str(cores)),
            ("Password length", consts["PW_LEN"]),
            ("Keyspace size", consts["KEYSPACE_SIZE"]),
            ("Chain length", consts["CHAIN_LEN"]),
        ]
        stats_row = ctk.CTkFrame(page, fg_color="transparent")
        stats_row.pack(fill="x", padx=36, pady=(0, 18))
        for label, value in stats:
            cell = self.card(stats_row)
            cell.pack(side="left", expand=True, fill="x", padx=6)
            ctk.CTkLabel(cell, text=value, font=ctk.CTkFont(size=20, weight="bold"),
                         text_color=ACCENT).pack(pady=(14, 0))
            ctk.CTkLabel(cell, text=label, font=ctk.CTkFont(size=11),
                         text_color=TEXT_SECONDARY).pack(pady=(2, 14))

        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=36, pady=4)
        grid.grid_columnconfigure(0, weight=1, uniform="a")
        grid.grid_columnconfigure(1, weight=1, uniform="a")

        cards = [
            ("01", "Generate Table", "Build the rainbow table serially or in parallel with OpenMP, "
                                       "and compare execution time.", "generate"),
            ("02", "Crack", "Recover a password from its MD5 hash using the generated table.", "crack"),
            ("03", "Salting Demo", "Demonstrate that salting the password defeats the rainbow "
                                     "table attack entirely.", "salt"),
            ("04", "Benchmark", "Run serial vs. parallel across thread counts and measure "
                                  "speedup and efficiency.", "bench"),
        ]
        for i, (num, title, desc, target) in enumerate(cards):
            c = self.card(grid)
            c.grid(row=i // 2, column=i % 2, padx=8, pady=8, sticky="nsew")

            top = ctk.CTkFrame(c, fg_color=ACCENT, height=3, corner_radius=0)
            top.pack(fill="x", side="top")

            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="both", expand=True, padx=20, pady=18)

            ctk.CTkLabel(inner, text=num, font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=TEXT_DISABLED).pack(anchor="w")
            ctk.CTkLabel(inner, text=title, font=ctk.CTkFont(size=16, weight="bold"),
                         text_color=TEXT_PRIMARY).pack(anchor="w", pady=(4, 6))
            ctk.CTkLabel(inner, text=desc, font=ctk.CTkFont(size=12), text_color=TEXT_SECONDARY,
                         wraplength=300, justify="left").pack(anchor="w")

            link = ctk.CTkLabel(inner, text="View  →", font=ctk.CTkFont(size=13, weight="bold"),
                                 text_color=ACCENT, cursor="hand2")
            link.pack(anchor="w", pady=(14, 0))
            link.bind("<Button-1>", lambda e, t=target: self.select_page(t))

            def on_enter(e, card=c):
                card.configure(border_color=ACCENT)

            def on_leave(e, card=c):
                card.configure(border_color=CARD_BORDER)

            c.bind("<Enter>", on_enter)
            c.bind("<Leave>", on_leave)

    # =========================================================
    # Generate page
    # =========================================================
    def build_generate_page(self, page):
        self.page_header(page, "Generate Table",
                          "Build the rainbow table — serial baseline or OpenMP parallel")

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=36, pady=4)

        form_card = self.card(body)
        form_card.pack(fill="x", pady=(0, 14))

        self.gen_chains = self.labeled_entry(form_card, "Number of chains", "50000")

        mode_row = ctk.CTkFrame(form_card, fg_color="transparent")
        mode_row.pack(fill="x", padx=20, pady=8)
        ctk.CTkLabel(mode_row, text="Mode", width=190, anchor="w",
                     text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=13)).pack(side="left")
        self.gen_mode = ctk.StringVar(value="parallel")
        ctk.CTkRadioButton(mode_row, text="Serial (1 thread)", variable=self.gen_mode,
                            value="serial", fg_color=ACCENT, text_color=TEXT_PRIMARY).pack(side="left", padx=6)
        ctk.CTkRadioButton(mode_row, text="Parallel (OpenMP)", variable=self.gen_mode,
                            value="parallel", fg_color=ACCENT, text_color=TEXT_PRIMARY).pack(side="left", padx=6)

        self.gen_threads = self.labeled_entry(form_card, "Threads (parallel only)", "4")
        self.gen_outfile = self.labeled_entry(form_card, "Output file", "parallel_table.bin")

        btn_row = ctk.CTkFrame(form_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(8, 4))
        self.gen_button = self.primary_button(btn_row, "Generate Table", self.on_generate)
        self.gen_button.pack(side="left")
        self.gen_timer_label = ctk.CTkLabel(btn_row, text="", font=ctk.CTkFont(size=12),
                                             text_color=TEXT_DISABLED)
        self.gen_timer_label.pack(side="left", padx=14)
        self.gen_timer = ElapsedTimer(self.gen_timer_label)

        self.gen_busy = self.busy_row(form_card)
        self.gen_output = ConsoleBox(body)
        self.gen_output.pack(fill="both", expand=True)

        for entry in (self.gen_chains, self.gen_threads, self.gen_outfile):
            entry.bind("<Return>", lambda e: self.on_generate())

    def on_generate(self):
        chains = self.gen_chains.get().strip()
        mode = self.gen_mode.get()
        threads = self.gen_threads.get().strip()
        outfile = self.gen_outfile.get().strip() or "table.bin"

        if not chains.isdigit():
            messagebox.showerror("Input error", "Number of chains must be a positive integer.")
            return

        self.gen_button.configure(state="disabled")
        self.gen_output.delete("1.0", "end")
        self.gen_busy.start("Generating table...")
        self.gen_timer.start()

        def task():
            args = (["./serial_gen", chains, outfile] if mode == "serial"
                     else ["./parallel_gen", chains, outfile, threads or "4"])
            output, code = run_cmd(args)

            def finish():
                self.gen_output.write(output)
                self.gen_timer.stop()
                self.gen_busy.stop(success=(code == 0),
                                    text="Completed successfully" if code == 0 else "Failed — see log")
                self.gen_button.configure(state="normal")
            self.ui(finish)

        threading.Thread(target=task, daemon=True).start()

    # =========================================================
    # Crack page
    # =========================================================
    def build_crack_page(self, page):
        self.page_header(page, "Crack",
                          "Recover a password from its MD5 hash using the generated table")

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=36, pady=4)

        form_card = self.card(body)
        form_card.pack(fill="x", pady=(0, 14))

        self.crack_table = self.labeled_entry(form_card, "Table file", "parallel_table.bin")
        self.crack_word = self.labeled_entry(form_card, "Password to crack", "kali")
        self.crack_word.bind("<KeyRelease>", lambda e: self.update_crack_preview())
        self.crack_word.bind("<Return>", lambda e: self.on_crack())

        preview_row = ctk.CTkFrame(form_card, fg_color="transparent")
        preview_row.pack(fill="x", padx=20, pady=(0, 6))
        ctk.CTkLabel(preview_row, text="MD5 preview", width=190, anchor="w",
                     text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=13)).pack(side="left")
        self.crack_preview = ctk.CTkLabel(preview_row, text="", anchor="w",
                                           font=ctk.CTkFont(family="Courier", size=12),
                                           text_color=ACCENT)
        self.crack_preview.pack(side="left", padx=8)
        ctk.CTkButton(preview_row, text="Copy", width=56, height=24, corner_radius=5,
                      fg_color=INPUT_BG, hover_color=INPUT_BORDER, text_color=TEXT_SECONDARY,
                      font=ctk.CTkFont(size=11),
                      command=self.copy_crack_hash).pack(side="left", padx=6)

        btn_row = ctk.CTkFrame(form_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(8, 4))
        self.crack_button = self.primary_button(btn_row, "Crack", self.on_crack)
        self.crack_button.pack(side="left")

        self.crack_busy = self.busy_row(form_card)
        self.crack_banner = ResultBanner(body)
        self.crack_banner.pack(fill="x", pady=(0, 10))
        self.crack_output = ConsoleBox(body)
        self.crack_output.pack(fill="both", expand=True)

        self.update_crack_preview()

    def update_crack_preview(self):
        word = self.crack_word.get().strip()
        if word:
            self._crack_preview_hash = hashlib.md5(word.encode()).hexdigest()
            self.crack_preview.configure(text=self._crack_preview_hash)
        else:
            self._crack_preview_hash = None
            self.crack_preview.configure(text="(type a password above)")

    def copy_crack_hash(self):
        if self._crack_preview_hash:
            self.clipboard_clear()
            self.clipboard_append(self._crack_preview_hash)

    def on_crack(self):
        table = self.crack_table.get().strip()
        word = self.crack_word.get().strip()
        if not word:
            messagebox.showerror("Input error", "Enter a password to hash and crack.")
            return

        self.crack_button.configure(state="disabled")
        self.crack_output.delete("1.0", "end")
        self.crack_banner.reset("Searching table...")
        self.crack_busy.start("Searching table...")

        def task():
            output, code = run_cmd(["./crack", table, "--word", word])
            m = re.search(r'CRACKED: password = "(.*?)"', output)

            def finish():
                self.crack_output.write(output)
                if code == 0 and m:
                    self.crack_banner.set(f'Recovered password: "{m.group(1)}"', True)
                else:
                    self.crack_banner.set("No match in this table (try a larger table or a shorter word)",
                                           False)
                self.crack_busy.stop(success=(code == 0),
                                      text="Password recovered" if code == 0 else "Not found")
                self.crack_button.configure(state="normal")
            self.ui(finish)

        threading.Thread(target=task, daemon=True).start()

    # =========================================================
    # Salting demo page
    # =========================================================
    def build_salt_page(self, page):
        self.page_header(page, "Salting Demo",
                          "Shows that salting the password defeats the rainbow table attack")

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=36, pady=4)

        form_card = self.card(body)
        form_card.pack(fill="x", pady=(0, 14))

        self.salt_table = self.labeled_entry(form_card, "Table file", "parallel_table.bin")
        self.salt_word = self.labeled_entry(form_card, "Password", "kali")
        self.salt_value = self.labeled_entry(form_card, "Salt", "x7Q9")
        for entry in (self.salt_word, self.salt_value):
            entry.bind("<KeyRelease>", lambda e: self.update_salt_preview())
            entry.bind("<Return>", lambda e: self.on_salt())

        preview_row = ctk.CTkFrame(form_card, fg_color="transparent")
        preview_row.pack(fill="x", padx=20, pady=(0, 6))
        self.salt_preview_plain = ctk.CTkLabel(preview_row, text="", anchor="w", justify="left",
                                                font=ctk.CTkFont(family="Courier", size=12),
                                                text_color=TEXT_SECONDARY)
        self.salt_preview_plain.pack(anchor="w", padx=20)
        self.salt_preview_salted = ctk.CTkLabel(preview_row, text="", anchor="w", justify="left",
                                                 font=ctk.CTkFont(family="Courier", size=12),
                                                 text_color=ACCENT)
        self.salt_preview_salted.pack(anchor="w", padx=20, pady=(2, 0))

        btn_row = ctk.CTkFrame(form_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(8, 4))
        self.salt_button = self.primary_button(btn_row, "Run Salting Demo", self.on_salt)
        self.salt_button.pack(side="left")

        self.salt_busy = self.busy_row(form_card)

        chip_row = ctk.CTkFrame(body, fg_color="transparent")
        chip_row.pack(fill="x", pady=(0, 10))
        self.salt_chip_plain = ResultBanner(chip_row)
        self.salt_chip_plain.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.salt_chip_salted = ResultBanner(chip_row)
        self.salt_chip_salted.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.salt_output = ConsoleBox(body)
        self.salt_output.pack(fill="both", expand=True)

        self.update_salt_preview()

    def update_salt_preview(self):
        word = self.salt_word.get().strip()
        salt = self.salt_value.get().strip()
        if word:
            h1 = hashlib.md5(word.encode()).hexdigest()
            self.salt_preview_plain.configure(text=f"without salt:  MD5(\"{word}\") = {h1}")
        else:
            self.salt_preview_plain.configure(text="without salt:  (type a password above)")
        if word and salt:
            h2 = hashlib.md5((word + salt).encode()).hexdigest()
            self.salt_preview_salted.configure(text=f"with salt:     MD5(\"{word}{salt}\") = {h2}")
        else:
            self.salt_preview_salted.configure(text="with salt:     (type a password and salt above)")

    def on_salt(self):
        table = self.salt_table.get().strip()
        word = self.salt_word.get().strip()
        salt = self.salt_value.get().strip()
        if not word or not salt:
            messagebox.showerror("Input error", "Enter both a password and a salt.")
            return

        self.salt_button.configure(state="disabled")
        self.salt_output.delete("1.0", "end")
        self.salt_chip_plain.reset("Without salt — running...")
        self.salt_chip_salted.reset("With salt — running...")
        self.salt_busy.start("Running comparison...")

        def task():
            output, code = run_cmd(["./salt_demo", table, word, salt])
            # Split the output at the "[2] WITH salt" marker so each half is
            # checked independently — far more robust than counting lines.
            split_idx = output.find("[2] WITH salt")
            if split_idx == -1:
                first_half, second_half = output, ""
            else:
                first_half, second_half = output[:split_idx], output[split_idx:]
            plain_cracked = "CRACKED" in first_half
            salted_cracked = "CRACKED" in second_half

            def finish():
                self.salt_output.write(output)
                self.salt_chip_plain.set(
                    "Without salt: CRACKED" if plain_cracked else "Without salt: not found",
                    plain_cracked)
                self.salt_chip_salted.set(
                    "With salt: blocked the attack" if not salted_cracked else "With salt: unexpectedly cracked",
                    not salted_cracked)
                self.salt_busy.stop(success=True, text="Comparison complete")
                self.salt_button.configure(state="normal")
            self.ui(finish)

        threading.Thread(target=task, daemon=True).start()

    # =========================================================
    # Benchmark page
    # =========================================================
    def build_bench_page(self, page):
        self.page_header(page, "Benchmark",
                          "Serial baseline vs. parallel — speedup and efficiency across thread counts")

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=36, pady=4)

        form_card = self.card(body)
        form_card.pack(fill="x", pady=(0, 14))
        self.bench_chains = self.labeled_entry(form_card, "Number of chains", "100000")

        self.bench_chains.bind("<Return>", lambda e: self.on_benchmark())

        btn_row = ctk.CTkFrame(form_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(8, 4))
        self.bench_button = self.primary_button(btn_row, "Run Full Benchmark (1 / 2 / 4 / 8 threads)",
                                                 self.on_benchmark)
        self.bench_button.pack(side="left")
        self.bench_timer_label = ctk.CTkLabel(btn_row, text="", font=ctk.CTkFont(size=12),
                                               text_color=TEXT_DISABLED)
        self.bench_timer_label.pack(side="left", padx=14)
        self.bench_timer = ElapsedTimer(self.bench_timer_label)

        self.bench_busy = self.busy_row(form_card)

        self.bench_chart_holder = self.card(body, height=260)
        self.bench_chart_holder.pack(fill="x", pady=(0, 14))
        self.bench_chart_holder.pack_propagate(False)
        self._bench_chart_placeholder()

        self.bench_log = ConsoleBox(body, height=150)
        self.bench_log.pack(fill="both", expand=True)

    def _bench_chart_placeholder(self):
        for w in self.bench_chart_holder.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.bench_chart_holder, text="Results will appear here after running the benchmark",
                     text_color=TEXT_DISABLED, font=ctk.CTkFont(size=13)).pack(expand=True)

    def _render_bench_chart(self, results):
        """results: list of (threads, time, speedup, efficiency) — called on the main thread only."""
        for w in self.bench_chart_holder.winfo_children():
            w.destroy()

        if not HAVE_MPL:
            row = ctk.CTkFrame(self.bench_chart_holder, fg_color="transparent")
            row.pack(fill="both", expand=True, padx=16, pady=12)
            headers = ["Threads", "Time (s)", "Speedup", "Efficiency"]
            for i, h in enumerate(headers):
                ctk.CTkLabel(row, text=h, font=ctk.CTkFont(size=12, weight="bold"),
                             text_color=ACCENT, width=150).grid(row=0, column=i, padx=4, pady=4)
            for r, (threads, t, sp, eff) in enumerate(results, start=1):
                for i, v in enumerate([threads, f"{t:.4f}", f"{sp:.4f}", f"{eff:.4f}"]):
                    ctk.CTkLabel(row, text=str(v), text_color=TEXT_PRIMARY,
                                 width=150).grid(row=r, column=i, padx=4, pady=3)
            return

        threads = [r[0] for r in results]
        speedups = [r[2] for r in results]

        fig, ax = plt.subplots(figsize=(8.0, 2.9), dpi=100)
        fig.patch.set_facecolor(CARD)
        ax.set_facecolor(CARD)
        bars = ax.bar([str(t) for t in threads], speedups, color=ACCENT, width=0.45)
        ax.plot([str(t) for t in threads], threads, color=TEXT_SECONDARY, marker="o",
                linewidth=1.2, linestyle="--", label="Ideal speedup", markersize=4)
        for b, s in zip(bars, speedups):
            ax.text(b.get_x() + b.get_width()/2, b.get_height() + 0.08, f"{s:.2f}x",
                    ha="center", color=TEXT_PRIMARY, fontsize=9)
        ax.set_xlabel("Threads", color=TEXT_SECONDARY, fontsize=9)
        ax.set_ylabel("Speedup", color=TEXT_SECONDARY, fontsize=9)
        ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)
        for spine in ax.spines.values():
            spine.set_color(CARD_BORDER)
        legend = ax.legend(facecolor=CARD, edgecolor=CARD_BORDER, fontsize=8)
        for text in legend.get_texts():
            text.set_color(TEXT_SECONDARY)
        fig.tight_layout()

        canvas = FigureCanvasTkAgg(fig, master=self.bench_chart_holder)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=10)
        plt.close(fig)

    def on_benchmark(self):
        chains = self.bench_chains.get().strip()
        if not chains.isdigit():
            messagebox.showerror("Input error", "Number of chains must be a positive integer.")
            return

        self.bench_button.configure(state="disabled")
        self.bench_log.delete("1.0", "end")
        self._bench_chart_placeholder()
        self.bench_busy.start("Running serial baseline...")
        self.bench_timer.start()

        def task():
            results = []
            self.ui(lambda: self.bench_log.write("Running serial baseline...\n"))
            out, _ = run_cmd(["./serial_gen", chains, "gui_serial.bin"])
            self.ui(lambda o=out: self.bench_log.write(o + "\n"))
            try:
                t1 = float(out.strip().splitlines()[-1])
            except Exception:
                t1 = None

            if t1 is None:
                def fail():
                    self.bench_log.write("Could not read serial baseline time.\n")
                    self.bench_timer.stop()
                    self.bench_busy.stop(success=False, text="Benchmark failed")
                    self.bench_button.configure(state="normal")
                self.ui(fail)
                return

            results.append((1, t1, 1.0, 1.0))

            for threads in (2, 4, 8):
                self.ui(lambda n=threads: self.bench_busy.label.configure(
                    text=f"Running parallel with {n} threads..."))
                self.ui(lambda n=threads: self.bench_log.write(f"\nRunning parallel with {n} threads...\n"))
                out, _ = run_cmd(["./parallel_gen", chains, f"gui_parallel_{threads}.bin", str(threads)])
                self.ui(lambda o=out: self.bench_log.write(o + "\n"))
                try:
                    tp = float(out.strip().splitlines()[-1])
                    speedup = t1 / tp
                    efficiency = speedup / threads
                    results.append((threads, tp, speedup, efficiency))
                except Exception:
                    self.ui(lambda n=threads: self.bench_log.write(f"Could not parse time for {n} threads.\n"))

            def finish():
                self._render_bench_chart(results)
                self.bench_timer.stop()
                self.bench_busy.stop(success=True, text="Benchmark complete")
                self.bench_button.configure(state="normal")
            self.ui(finish)

        threading.Thread(target=task, daemon=True).start()


if __name__ == "__main__":
    app = RainbowApp()
    app.mainloop()
