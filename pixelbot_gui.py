import configparser
import os
import re
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.ini"
PRESET_DIR = BASE_DIR / "presets"
CORE_PATH = BASE_DIR / "pixelbot_core.py"

PRESET_DIR.mkdir(exist_ok=True)

DEFAULT_CONFIG = {
    "Main": {
        "debug": "0",
        "initial_delay_ms": "150",
        "reload_delay_ms": "500",
        "color": "purple",
        "similarity": "85",
        "fov": "200",
        "pause_btn": "45",
    },
    "Aimbot": {
        "autoaim": "0",
        "aimkey": "mouse5",
        "mark_color": "red",
        "smooth": "4",
    },
    "RCS": {
        "vertical": "2.0",
    },
}

AIM_KEYS = [
    "mouse4",
    "mouse5",
    "right",
    "middle",
    "left",
]

COLOR_SUGGESTIONS = [
    "purple",
    "magenta",
    "red",
    "orange",
    "yellow",
    "green",
    "lime",
    "cyan",
    "skyblue",
    "blue",
    "white",
]

BG = "#0d0f14"
PANEL = "#151922"
PANEL_2 = "#1b202b"
TEXT = "#f3f5f7"
MUTED = "#949baa"
ACCENT = "#6d7cff"
ACCENT_HOVER = "#7d8aff"
BORDER = "#2b3240"
SUCCESS = "#56c288"
DANGER = "#e06c75"


def bool_to_ini(value):
    return "1" if bool(value) else "0"


def parse_bool(value, default=False):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def safe_int(value, default=0):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return int(default)


def sanitize_filename(name):
    name = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    name = name.rstrip(". ")
    return name or "preset"


class NumericControl(ttk.Frame):
    """High-contrast slider with a clean editable value field."""

    TRACK_BG = "#3b4355"
    TRACK_FILL = "#7686ff"
    THUMB_FILL = "#ffffff"
    THUMB_OUTLINE = "#9aa5ff"

    def __init__(
        self,
        parent,
        label,
        variable,
        minimum,
        maximum,
        resolution=1.0,
        suffix="",
        integer=False,
        width=9,
    ):
        super().__init__(parent, style="Card.TFrame")
        self.variable = variable
        self.minimum = float(minimum)
        self.maximum = float(maximum)
        self.resolution = float(resolution)
        self.integer = bool(integer)
        self._syncing = False

        self.columnconfigure(1, weight=1)

        ttk.Label(self, text=label, style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 12)
        )

        self.canvas = tk.Canvas(
            self,
            height=30,
            bg=PANEL,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.grid(row=0, column=1, sticky="ew")
        self.canvas.bind("<Configure>", self._redraw)
        self.canvas.bind("<Button-1>", self._pointer)
        self.canvas.bind("<B1-Motion>", self._pointer)

        value_frame = ttk.Frame(self, style="Card.TFrame")
        value_frame.grid(row=0, column=2, sticky="e", padx=(12, 0))

        self.entry_var = tk.StringVar(value=self._format(self.variable.get()))
        self.entry = ttk.Entry(
            value_frame,
            textvariable=self.entry_var,
            width=width,
            justify="right",
            style="Dark.TEntry",
        )
        self.entry.pack(side="left")

        self.entry.bind("<FocusIn>", self._select_all)
        self.entry.bind("<Button-1>", self._select_all_after_click)
        self.entry.bind("<Return>", self._commit)
        self.entry.bind("<KP_Enter>", self._commit)
        self.entry.bind("<FocusOut>", self._commit)
        self.entry.bind("<Escape>", self._restore)

        if suffix:
            ttk.Label(value_frame, text=suffix, style="Muted.TLabel").pack(
                side="left", padx=(5, 0)
            )

        self.variable.trace_add("write", self._variable_changed)
        self.after_idle(self._redraw)

    def _format(self, value):
        value = float(value)
        if self.integer:
            return str(int(round(value)))
        return f"{value:.3f}".rstrip("0").rstrip(".")

    def _snap(self, value):
        value = min(self.maximum, max(self.minimum, float(value)))
        steps = round((value - self.minimum) / self.resolution)
        value = self.minimum + steps * self.resolution
        value = min(self.maximum, max(self.minimum, value))
        return int(round(value)) if self.integer else float(value)

    def _value_to_x(self, value):
        width = max(40, self.canvas.winfo_width())
        left, right = 12, width - 12
        ratio = (float(value) - self.minimum) / (self.maximum - self.minimum)
        return left + ratio * (right - left)

    def _x_to_value(self, x):
        width = max(40, self.canvas.winfo_width())
        left, right = 12, width - 12
        x = min(right, max(left, x))
        ratio = (x - left) / max(1, right - left)
        return self._snap(self.minimum + ratio * (self.maximum - self.minimum))

    def _redraw(self, _event=None):
        if not self.canvas.winfo_exists():
            return

        width = max(40, self.canvas.winfo_width())
        y = 15
        left, right = 12, width - 12
        x = self._value_to_x(self.variable.get())

        self.canvas.delete("all")
        self.canvas.create_line(
            left, y, right, y,
            fill=self.TRACK_BG,
            width=8,
            capstyle="round",
        )
        self.canvas.create_line(
            left, y, x, y,
            fill=self.TRACK_FILL,
            width=8,
            capstyle="round",
        )
        self.canvas.create_oval(
            x - 8, y - 8, x + 8, y + 8,
            fill=self.THUMB_FILL,
            outline=self.THUMB_OUTLINE,
            width=2,
        )

    def _pointer(self, event):
        self.variable.set(self._x_to_value(event.x))

    def _variable_changed(self, *_args):
        if self._syncing:
            return

        try:
            value = self._snap(self.variable.get())
        except (tk.TclError, ValueError):
            return

        if self.entry.focus_get() is not self.entry:
            self.entry_var.set(self._format(value))

        self._redraw()

    def _select_all(self, _event=None):
        self.entry.after_idle(self._do_select_all)

    def _select_all_after_click(self, _event=None):
        self.entry.after_idle(self._do_select_all)

    def _do_select_all(self):
        self.entry.selection_range(0, "end")
        self.entry.icursor("end")

    def _commit(self, _event=None):
        raw = self.entry_var.get().strip().replace(",", ".")
        try:
            value = self._snap(float(raw))
        except ValueError:
            self._restore()
            return "break"

        self._syncing = True
        try:
            self.variable.set(value)
        finally:
            self._syncing = False

        self.entry_var.set(self._format(value))
        self._redraw()
        return "break"

    def _restore(self, _event=None):
        self.entry_var.set(self._format(self.variable.get()))
        self.entry.selection_clear()
        return "break"


class PixelBotGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("PixelBot Control")
        self.root.geometry("930x720")
        self.root.minsize(860, 650)
        self.root.configure(bg=BG)

        self.process = None
        self._updating_ui = False
        self._write_job = None
        self._last_config_mtime = None
        self._current_preset_path = None

        self._configure_styles()
        self._ensure_config_exists()
        self._build_variables()
        self._build_ui()
        self._bind_live_writes()

        self.load_config_into_ui(show_errors=True)
        self.refresh_presets()
        self.poll_config_file()
        self.poll_process()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Root.TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("Card2.TFrame", background=PANEL_2)

        style.configure(
            "Title.TLabel",
            background=BG,
            foreground=TEXT,
            font=("Segoe UI Semibold", 20),
        )
        style.configure(
            "Subtitle.TLabel",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Section.TLabel",
            background=PANEL,
            foreground=TEXT,
            font=("Segoe UI Semibold", 11),
        )
        style.configure("Card.TLabel", background=PANEL, foreground=TEXT)
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("Status.TLabel", background=BG, foreground=MUTED)

        style.configure(
            "Dark.TEntry",
            fieldbackground=PANEL_2,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            insertcolor=TEXT,
            padding=6,
        )

        style.configure(
            "Dark.TCombobox",
            fieldbackground=PANEL_2,
            background=PANEL_2,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=5,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", PANEL_2)],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", PANEL_2)],
            selectforeground=[("readonly", TEXT)],
        )

        style.configure(
            "Dark.TCheckbutton",
            background=PANEL,
            foreground=TEXT,
            indicatorbackground=PANEL_2,
            indicatorforeground=ACCENT,
            focuscolor=PANEL,
            padding=2,
        )
        style.map(
            "Dark.TCheckbutton",
            background=[("active", PANEL)],
            foreground=[("active", TEXT)],
        )

        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="white",
            borderwidth=0,
            focusthickness=0,
            padding=(14, 8),
            font=("Segoe UI Semibold", 9),
        )
        style.map(
            "Primary.TButton",
            background=[("active", ACCENT_HOVER), ("pressed", ACCENT_HOVER)],
        )

        style.configure(
            "Secondary.TButton",
            background=PANEL_2,
            foreground=TEXT,
            bordercolor=BORDER,
            padding=(12, 8),
        )
        style.map(
            "Secondary.TButton",
            background=[("active", BORDER)],
            foreground=[("active", TEXT)],
        )

        style.configure(
            "Danger.TButton",
            background="#412329",
            foreground="#ffb4bc",
            borderwidth=0,
            padding=(12, 8),
        )
        style.map("Danger.TButton", background=[("active", "#543038")])

        self.root.option_add("*TCombobox*Listbox.background", PANEL_2)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "white")

    def _ensure_config_exists(self):
        if CONFIG_PATH.exists():
            return

        cfg = configparser.ConfigParser()
        for section, values in DEFAULT_CONFIG.items():
            cfg[section] = values
        self._atomic_write_config(cfg)

    def _build_variables(self):
        self.debug_var = tk.BooleanVar(value=False)
        self.initial_delay_var = tk.DoubleVar(value=150)
        self.reload_delay_var = tk.DoubleVar(value=500)
        self.color_var = tk.StringVar(value="purple")
        self.similarity_var = tk.DoubleVar(value=85)
        self.fov_var = tk.DoubleVar(value=200)
        self.pause_btn_var = tk.StringVar(value="45")

        self.autoaim_var = tk.BooleanVar(value=False)
        self.aimkey_var = tk.StringVar(value="mouse5")
        self.mark_color_var = tk.StringVar(value="red")
        self.smooth_var = tk.DoubleVar(value=4)

        self.rcs_var = tk.DoubleVar(value=2.0)

        self.preset_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Ready")

    def _build_ui(self):
        outer = ttk.Frame(self.root, style="Root.TFrame", padding=20)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer, style="Root.TFrame")
        header.pack(fill="x", pady=(0, 14))

        title_box = ttk.Frame(header, style="Root.TFrame")
        title_box.pack(side="left")
        ttk.Label(title_box, text="PixelBot Control", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="Live configuration, presets and core process control",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        process_box = ttk.Frame(header, style="Root.TFrame")
        process_box.pack(side="right")
        ttk.Button(
            process_box, text="Start", command=self.start_core, style="Primary.TButton"
        ).pack(side="left", padx=4)
        ttk.Button(
            process_box, text="Restart", command=self.restart_core, style="Secondary.TButton"
        ).pack(side="left", padx=4)
        ttk.Button(
            process_box, text="Stop", command=self.stop_core, style="Danger.TButton"
        ).pack(side="left", padx=4)

        content = ttk.Frame(outer, style="Root.TFrame")
        content.pack(fill="both", expand=True)
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=1)
        content.rowconfigure(0, weight=1)

        left = ttk.Frame(content, style="Root.TFrame")
        right = ttk.Frame(content, style="Root.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        self._build_main_card(left)
        self._build_config_card(left)
        self._build_aim_card(right)
        self._build_preset_card(right)

        footer = ttk.Frame(outer, style="Root.TFrame")
        footer.pack(fill="x", pady=(14, 0))

        ttk.Label(footer, textvariable=self.status_var, style="Status.TLabel").pack(
            side="left"
        )
        ttk.Label(
            footer,
            text="Config changes are written automatically",
            style="Subtitle.TLabel",
        ).pack(side="right")

    def _card(self, parent, title):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="x", pady=(0, 14))
        ttk.Label(card, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 12))
        return card

    def _build_main_card(self, parent):
        card = self._card(parent, "Detection & Timing")

        NumericControl(
            card, "FOV", self.fov_var, 20, 1000, resolution=1, suffix="px", integer=True
        ).pack(fill="x", pady=5)

        NumericControl(
            card,
            "Similarity",
            self.similarity_var,
            0,
            100,
            resolution=1,
            suffix="%",
            integer=True,
        ).pack(fill="x", pady=5)

        NumericControl(
            card,
            "Initial delay",
            self.initial_delay_var,
            0,
            5000,
            resolution=5,
            suffix="ms",
            integer=True,
        ).pack(fill="x", pady=5)

        NumericControl(
            card,
            "Reload delay",
            self.reload_delay_var,
            0,
            5000,
            resolution=5,
            suffix="ms",
            integer=True,
        ).pack(fill="x", pady=5)

        ttk.Label(
            card,
            text=(
                "Initial delay = 0: legacy click-spam mode.  "
                "Initial delay > 0: target-locked single-shot mode."
            ),
            style="Muted.TLabel",
            wraplength=390,
        ).pack(anchor="w", pady=(4, 8))

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Target color / hex", style="Card.TLabel").pack(side="left")

        color_box = ttk.Frame(row, style="Card.TFrame")
        color_box.pack(side="right")

        self.target_color_preview = tk.Canvas(
            color_box,
            width=22,
            height=22,
            bg=PANEL_2,
            highlightthickness=1,
            highlightbackground=BORDER,
            bd=0,
        )
        self.target_color_preview.pack(side="left", padx=(0, 8))

        self.target_color_combo = ttk.Combobox(
            color_box,
            textvariable=self.color_var,
            values=COLOR_SUGGESTIONS,
            state="normal",
            style="Dark.TCombobox",
            width=16,
        )
        self.target_color_combo.pack(side="left")
        self.target_color_combo.bind(
            "<Return>", lambda _event: self._update_target_color_preview()
        )
        self.target_color_combo.bind(
            "<FocusOut>", lambda _event: self._update_target_color_preview()
        )

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Pause key code", style="Card.TLabel").pack(side="left")
        ttk.Entry(
            row,
            textvariable=self.pause_btn_var,
            width=12,
            justify="right",
            style="Dark.TEntry",
        ).pack(side="right")

        checks = ttk.Frame(card, style="Card.TFrame")
        checks.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(
            checks,
            text="Debug mode",
            variable=self.debug_var,
            style="Dark.TCheckbutton",
        ).pack(side="left", padx=(20, 0))

    def _build_config_card(self, parent):
        card = self._card(parent, "Active Config")

        ttk.Label(
            card,
            text="Values are auto-saved and reloaded live. Manual controls are available below.",
            style="Muted.TLabel",
            wraplength=380,
        ).pack(anchor="w", pady=(0, 10))

        buttons = ttk.Frame(card, style="Card.TFrame")
        buttons.pack(fill="x")
        ttk.Button(
            buttons,
            text="Save Config",
            command=self.save_live_config,
            style="Primary.TButton",
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(
            buttons,
            text="Reload Config",
            command=lambda: self.load_config_into_ui(show_errors=True),
            style="Secondary.TButton",
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))

    def _build_aim_card(self, parent):
        card = self._card(parent, "Aim & RCS")

        NumericControl(
            card,
            "Smooth",
            self.smooth_var,
            1,
            50,
            resolution=1,
            integer=True,
        ).pack(fill="x", pady=5)

        NumericControl(
            card,
            "Vertical RCS",
            self.rcs_var,
            -100,
            100,
            resolution=0.1,
            suffix="px/click",
        ).pack(fill="x", pady=5)

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Aim key", style="Card.TLabel").pack(side="left")
        ttk.Combobox(
            row,
            textvariable=self.aimkey_var,
            values=AIM_KEYS,
            state="readonly",
            style="Dark.TCombobox",
            width=18,
        ).pack(side="right")

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Mark color", style="Card.TLabel").pack(side="left")
        ttk.Combobox(
            row,
            textvariable=self.mark_color_var,
            values=COLOR_SUGGESTIONS,
            state="normal",
            style="Dark.TCombobox",
            width=18,
        ).pack(side="right")

        ttk.Checkbutton(
            card,
            text="Auto aim",
            variable=self.autoaim_var,
            style="Dark.TCheckbutton",
        ).pack(anchor="w", pady=(10, 0))

    def _build_preset_card(self, parent):
        card = self._card(parent, "Presets")

        ttk.Label(
            card,
            text="Preset files are stored in ./presets",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 8))

        self.preset_combo = ttk.Combobox(
            card,
            textvariable=self.preset_var,
            state="readonly",
            style="Dark.TCombobox",
        )
        self.preset_combo.pack(fill="x", pady=(0, 10))
        self.preset_combo.bind("<<ComboboxSelected>>", lambda _e: self.load_selected_preset())

        buttons1 = ttk.Frame(card, style="Card.TFrame")
        buttons1.pack(fill="x")
        ttk.Button(
            buttons1, text="New", command=self.new_preset, style="Secondary.TButton"
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(
            buttons1, text="Load", command=self.load_selected_preset, style="Secondary.TButton"
        ).pack(side="left", expand=True, fill="x", padx=4)
        ttk.Button(
            buttons1, text="Save", command=self.save_preset, style="Primary.TButton"
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))

        buttons2 = ttk.Frame(card, style="Card.TFrame")
        buttons2.pack(fill="x", pady=(8, 0))
        ttk.Button(
            buttons2,
            text="Save As...",
            command=self.save_preset_as,
            style="Secondary.TButton",
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(
            buttons2,
            text="Refresh",
            command=self.refresh_presets,
            style="Secondary.TButton",
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))

    def _target_color_to_tk(self, value):
        value = value.strip()

        if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return value

        named_colors = {
            "black": "#000000",
            "white": "#ffffff",
            "red": "#ff0000",
            "green": "#00ff00",
            "lime": "#00ff00",
            "blue": "#0000ff",
            "skyblue": "#87ceeb",
            "cyan": "#00ffff",
            "yellow": "#ffff00",
            "orange": "#ffa500",
            "purple": "#800080",
            "magenta": "#ff00ff",
            "grey": "#808080",
            "gray": "#808080",
        }
        return named_colors.get(value.lower(), PANEL_2)

    def _update_target_color_preview(self):
        if hasattr(self, "target_color_preview"):
            self.target_color_preview.configure(
                bg=self._target_color_to_tk(self.color_var.get())
            )

    def _bind_live_writes(self):
        variables = [
            self.debug_var,
            self.initial_delay_var,
            self.reload_delay_var,
            self.color_var,
            self.similarity_var,
            self.fov_var,
            self.pause_btn_var,
            self.autoaim_var,
            self.aimkey_var,
            self.mark_color_var,
            self.smooth_var,
            self.rcs_var,
        ]

        for variable in variables:
            variable.trace_add("write", self._on_ui_value_changed)

    def _on_ui_value_changed(self, *_args):
        self._update_target_color_preview()

        if self._updating_ui:
            return

        if self._write_job is not None:
            self.root.after_cancel(self._write_job)

        self._write_job = self.root.after(180, self.save_live_config)

    def _read_config(self):
        cfg = configparser.ConfigParser()
        cfg.read(CONFIG_PATH, encoding="utf-8")

        for section, defaults in DEFAULT_CONFIG.items():
            if not cfg.has_section(section):
                cfg.add_section(section)
            for key, value in defaults.items():
                if not cfg.has_option(section, key):
                    cfg.set(section, key, value)

        return cfg

    def _atomic_write_config(self, cfg):
        temp_path = CONFIG_PATH.with_suffix(".ini.tmp")
        with temp_path.open("w", encoding="utf-8", newline="\n") as handle:
            cfg.write(handle)
        os.replace(temp_path, CONFIG_PATH)
        self._last_config_mtime = CONFIG_PATH.stat().st_mtime_ns

    def save_live_config(self):
        self._write_job = None

        try:
            cfg = self._read_config()

            cfg.remove_option("Main", "fps")
            cfg.remove_option("Main", "draw_fps")

            cfg.set("Main", "debug", bool_to_ini(self.debug_var.get()))
            cfg.remove_option("Main", "click_delay_ms")
            cfg.set(
                "Main",
                "initial_delay_ms",
                str(max(0, safe_int(self.initial_delay_var.get(), 0))),
            )
            cfg.set(
                "Main",
                "reload_delay_ms",
                str(max(0, safe_int(self.reload_delay_var.get(), 0))),
            )
            cfg.set("Main", "color", self.color_var.get().strip() or "purple")
            cfg.set(
                "Main",
                "similarity",
                str(min(100, max(0, safe_int(self.similarity_var.get(), 85)))),
            )
            cfg.set("Main", "fov", str(max(1, safe_int(self.fov_var.get(), 200))))
            cfg.set(
                "Main",
                "pause_btn",
                str(max(0, safe_int(self.pause_btn_var.get(), 45))),
            )

            cfg.set("Aimbot", "autoaim", bool_to_ini(self.autoaim_var.get()))
            cfg.set("Aimbot", "aimkey", self.aimkey_var.get().strip() or "mouse5")
            cfg.set(
                "Aimbot",
                "mark_color",
                self.mark_color_var.get().strip() or "red",
            )
            cfg.set(
                "Aimbot",
                "smooth",
                str(max(1, safe_int(self.smooth_var.get(), 4))),
            )

            cfg.set("RCS", "vertical", f"{safe_float(self.rcs_var.get(), 0.0):g}")

            self._atomic_write_config(cfg)
            self.status_var.set("Live config updated")

        except Exception as exc:
            self.status_var.set(f"Config write failed: {exc}")

    def load_config_into_ui(self, show_errors=False):
        try:
            cfg = self._read_config()

            self._updating_ui = True
            try:
                self.debug_var.set(parse_bool(cfg.get("Main", "debug")))
                if cfg.has_option("Main", "initial_delay_ms"):
                    self.initial_delay_var.set(
                        cfg.getfloat("Main", "initial_delay_ms")
                    )
                else:
                    self.initial_delay_var.set(
                        cfg.getfloat("Main", "click_delay_ms", fallback=0.0)
                    )

                self.reload_delay_var.set(
                    cfg.getfloat("Main", "reload_delay_ms", fallback=500.0)
                )
                self.color_var.set(cfg.get("Main", "color"))
                self.similarity_var.set(cfg.getfloat("Main", "similarity"))
                self.fov_var.set(cfg.getfloat("Main", "fov"))
                self.pause_btn_var.set(cfg.get("Main", "pause_btn"))

                self.autoaim_var.set(parse_bool(cfg.get("Aimbot", "autoaim")))
                self.aimkey_var.set(cfg.get("Aimbot", "aimkey"))
                self.mark_color_var.set(cfg.get("Aimbot", "mark_color"))
                self.smooth_var.set(cfg.getfloat("Aimbot", "smooth"))

                self.rcs_var.set(cfg.getfloat("RCS", "vertical"))
            finally:
                self._updating_ui = False

            self._last_config_mtime = CONFIG_PATH.stat().st_mtime_ns
            self._update_target_color_preview()
            self.status_var.set("Config loaded")

        except Exception as exc:
            if show_errors:
                messagebox.showerror("Config error", str(exc))
            self.status_var.set(f"Config read failed: {exc}")

    def poll_config_file(self):
        try:
            if CONFIG_PATH.exists():
                mtime = CONFIG_PATH.stat().st_mtime_ns
                if (
                    self._last_config_mtime is not None
                    and mtime != self._last_config_mtime
                    and self._write_job is None
                ):
                    self.load_config_into_ui()
                elif self._last_config_mtime is None:
                    self._last_config_mtime = mtime
        finally:
            self.root.after(500, self.poll_config_file)

    def _preset_data_from_ui(self, name):
        return {
            "name": name,
            "fov": str(max(1, safe_int(self.fov_var.get(), 200))),
            "aimkey": self.aimkey_var.get().strip() or "mouse5",
            "RCS": f"{safe_float(self.rcs_var.get(), 0.0):g}",
            "smooth": str(max(1, safe_int(self.smooth_var.get(), 4))),
            "initial_delay_ms": str(
                max(0, safe_int(self.initial_delay_var.get(), 0))
            ),
            "reload_delay_ms": str(
                max(0, safe_int(self.reload_delay_var.get(), 0))
            ),
            "color": self.color_var.get().strip() or "purple",
            "similarity": str(
                min(100, max(0, safe_int(self.similarity_var.get(), 85)))
            ),
            "debug": bool_to_ini(self.debug_var.get()),
        }

    def _write_preset(self, path, name):
        preset = configparser.ConfigParser()
        preset.optionxform = str
        preset["Preset"] = self._preset_data_from_ui(name)

        temp_path = path.with_suffix(".ini.tmp")
        with temp_path.open("w", encoding="utf-8", newline="\n") as handle:
            preset.write(handle)
        os.replace(temp_path, path)

        self._current_preset_path = path
        self.refresh_presets(select_path=path)
        self.status_var.set(f"Preset saved: {name}")

    def refresh_presets(self, select_path=None):
        files = sorted(PRESET_DIR.glob("*.ini"), key=lambda p: p.name.lower())
        names = [p.stem for p in files]
        self.preset_combo["values"] = names

        target = select_path or self._current_preset_path
        if target and Path(target).exists():
            self.preset_var.set(Path(target).stem)
            self._current_preset_path = Path(target)
        elif self.preset_var.get() not in names:
            self.preset_var.set("")
            self._current_preset_path = None

    def new_preset(self):
        name = simpledialog.askstring(
            "New preset",
            "Preset name:",
            parent=self.root,
        )
        if not name:
            return

        filename = sanitize_filename(name) + ".ini"
        path = PRESET_DIR / filename

        if path.exists():
            if not messagebox.askyesno(
                "Preset exists",
                f"'{filename}' already exists. Overwrite it?",
                parent=self.root,
            ):
                return

        self._write_preset(path, name)

    def save_preset(self):
        if self._current_preset_path is None:
            selected = self.preset_var.get().strip()
            if selected:
                candidate = PRESET_DIR / f"{selected}.ini"
                if candidate.exists():
                    self._current_preset_path = candidate

        if self._current_preset_path is None:
            self.save_preset_as()
            return

        name = self._read_preset_name(self._current_preset_path)
        self._write_preset(self._current_preset_path, name)

    def save_preset_as(self):
        default_name = self.preset_var.get().strip() or "My Preset"
        name = simpledialog.askstring(
            "Save preset as",
            "Preset name:",
            initialvalue=default_name,
            parent=self.root,
        )
        if not name:
            return

        path = PRESET_DIR / (sanitize_filename(name) + ".ini")
        if path.exists():
            if not messagebox.askyesno(
                "Preset exists",
                f"'{path.name}' already exists. Overwrite it?",
                parent=self.root,
            ):
                return

        self._write_preset(path, name)

    def _read_preset_name(self, path):
        try:
            preset = configparser.ConfigParser()
            preset.optionxform = str
            preset.read(path, encoding="utf-8")
            return preset.get("Preset", "name", fallback=path.stem)
        except Exception:
            return path.stem

    def load_selected_preset(self):
        selected = self.preset_var.get().strip()
        if not selected:
            return

        path = PRESET_DIR / f"{selected}.ini"
        if not path.exists():
            self.refresh_presets()
            return

        try:
            preset = configparser.ConfigParser()
            preset.optionxform = str
            preset.read(path, encoding="utf-8")

            if not preset.has_section("Preset"):
                raise ValueError("Preset file has no [Preset] section.")

            section = preset["Preset"]

            self._updating_ui = True
            try:
                if "fov" in section:
                    self.fov_var.set(safe_float(section["fov"], self.fov_var.get()))
                if "aimkey" in section:
                    self.aimkey_var.set(section["aimkey"])
                if "RCS" in section:
                    self.rcs_var.set(safe_float(section["RCS"], self.rcs_var.get()))
                elif "rcs" in section:
                    self.rcs_var.set(safe_float(section["rcs"], self.rcs_var.get()))
                if "smooth" in section:
                    self.smooth_var.set(
                        safe_float(section["smooth"], self.smooth_var.get())
                    )
                if "initial_delay_ms" in section:
                    self.initial_delay_var.set(
                        safe_float(
                            section["initial_delay_ms"],
                            self.initial_delay_var.get(),
                        )
                    )
                elif "click_delay_ms" in section:
                    # Backward compatibility for older presets.
                    self.initial_delay_var.set(
                        safe_float(
                            section["click_delay_ms"],
                            self.initial_delay_var.get(),
                        )
                    )

                if "reload_delay_ms" in section:
                    self.reload_delay_var.set(
                        safe_float(
                            section["reload_delay_ms"],
                            self.reload_delay_var.get(),
                        )
                    )
                if "color" in section:
                    self.color_var.set(section["color"])
                if "similarity" in section:
                    self.similarity_var.set(
                        safe_float(section["similarity"], self.similarity_var.get())
                    )
                if "debug" in section:
                    self.debug_var.set(parse_bool(section["debug"]))
            finally:
                self._updating_ui = False

            self._current_preset_path = path
            self.save_live_config()
            self.status_var.set(f"Preset loaded: {self._read_preset_name(path)}")

        except Exception as exc:
            messagebox.showerror("Preset error", str(exc), parent=self.root)

    def start_core(self):
        if self.process is not None and self.process.poll() is None:
            self.status_var.set("Core is already running")
            return

        if not CORE_PATH.exists():
            messagebox.showerror(
                "Core missing",
                f"Core file not found:\n{CORE_PATH}",
                parent=self.root,
            )
            return

        self.save_live_config()

        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)

        try:
            self.process = subprocess.Popen(
                [sys.executable, str(CORE_PATH)],
                cwd=str(BASE_DIR),
                creationflags=creationflags,
            )
            self.status_var.set("Core running")
        except Exception as exc:
            messagebox.showerror("Start failed", str(exc), parent=self.root)
            self.status_var.set("Core failed to start")

    def stop_core(self):
        if self.process is None or self.process.poll() is not None:
            self.process = None
            self.status_var.set("Core is not running")
            return

        try:
            self.process.terminate()
            self.status_var.set("Core stopped")
        except Exception as exc:
            self.status_var.set(f"Stop failed: {exc}")

    def restart_core(self):
        self.stop_core()
        self.root.after(250, self.start_core)

    def poll_process(self):
        if self.process is not None:
            code = self.process.poll()
            if code is not None:
                self.process = None
                self.status_var.set(f"Core exited with code {code}")

        self.root.after(700, self.poll_process)

    def on_close(self):
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.terminate()
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    PixelBotGUI(root)
    root.mainloop()
