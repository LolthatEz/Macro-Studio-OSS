import json
import os
import queue
import shutil
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import pyautogui
from pynput import keyboard, mouse
from macro_studio.checks import resolve_tesseract_cmd, run_startup_checks
from macro_studio.engine import StepRegistry, run_scheduler_tick
from macro_studio.input_utils import hotkey_to_keys as parsed_hotkey_to_keys
from macro_studio.input_utils import normalize_hotkey_string as normalize_hotkey_text
from macro_studio.schema import sanitize_macro, sanitize_macro_id, validate_macro
from macro_studio.storage import load_json as storage_load_json
from macro_studio.storage import save_json as storage_save_json

try:
    import pygetwindow as gw
except ImportError:
    gw = None

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None

pyautogui.FAILSAFE = True  # Move mouse to top-left corner to abort playback.
pyautogui.PAUSE = 0

PYAUTOGUI_IMAGE_ERRORS = (OSError, RuntimeError, ValueError)
if hasattr(pyautogui, "ImageNotFoundException"):
    PYAUTOGUI_IMAGE_ERRORS = PYAUTOGUI_IMAGE_ERRORS + (pyautogui.ImageNotFoundException,)

APP_NAME = "Macro Studio"
APP_VERSION = "0.7.0"
DATA_DIR = os.path.join(os.getcwd(), "macro_data")
PROFILES_DIR = os.path.join(DATA_DIR, "profiles")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
DEFAULT_PROFILE = "default"
DEFAULT_THEME = "light"
THEME_CHOICES = [
    ("light", "Light Productivity"),
    ("dark", "Dark Pro"),
]
THEME_LABEL_BY_KEY = {key: label for key, label in THEME_CHOICES}
THEME_KEY_BY_LABEL = {label: key for key, label in THEME_CHOICES}

DEFAULT_SETTINGS = {
    "last_profile": DEFAULT_PROFILE,
    "last_macro_id": "",
    "auto_save_macro": True,
    "use_normalized_coords": True,
    "record_mode": "replace",
    "theme": DEFAULT_THEME,
    "startup_checks_shown_version": "",
    "app_hotkeys": {
        "record": "<f8>",
        "stop": "<f9>",
        "play": "<f10>",
        "stop_playback": "<f12>",
    },
}

PYNPUT_TO_PYAUTOGUI = {
    keyboard.Key.alt: "alt",
    keyboard.Key.alt_l: "alt",
    keyboard.Key.alt_r: "alt",
    keyboard.Key.ctrl: "ctrl",
    keyboard.Key.ctrl_l: "ctrl",
    keyboard.Key.ctrl_r: "ctrl",
    keyboard.Key.shift: "shift",
    keyboard.Key.shift_l: "shift",
    keyboard.Key.shift_r: "shift",
    keyboard.Key.cmd: "win",
    keyboard.Key.cmd_l: "win",
    keyboard.Key.cmd_r: "win",
    keyboard.Key.enter: "enter",
    keyboard.Key.tab: "tab",
    keyboard.Key.space: "space",
    keyboard.Key.backspace: "backspace",
    keyboard.Key.delete: "delete",
    keyboard.Key.esc: "esc",
    keyboard.Key.up: "up",
    keyboard.Key.down: "down",
    keyboard.Key.left: "left",
    keyboard.Key.right: "right",
    keyboard.Key.page_up: "pageup",
    keyboard.Key.page_down: "pagedown",
    keyboard.Key.home: "home",
    keyboard.Key.end: "end",
    keyboard.Key.insert: "insert",
    keyboard.Key.caps_lock: "capslock",
    keyboard.Key.num_lock: "numlock",
    keyboard.Key.print_screen: "printscreen",
    keyboard.Key.scroll_lock: "scrolllock",
    keyboard.Key.pause: "pause",
}

for i in range(1, 25):
    key_name = f"f{i}"
    key_attr = getattr(keyboard.Key, key_name, None)
    if key_attr is not None:
        PYNPUT_TO_PYAUTOGUI[key_attr] = key_name


STEP_DEFS = {
    "delay": {
        "label": "Delay",
        "fields": [("seconds", "Seconds", "float", 0.2)],
    },
    "move": {
        "label": "Move",
        "fields": [
            ("x", "X", "int", 0),
            ("y", "Y", "int", 0),
            ("anchor_mode", "Anchor", "choice", "screen", ["screen", "window"]),
            ("window_title", "Window title", "str", ""),
            ("offset_x", "Window offset X", "int", 0),
            ("offset_y", "Window offset Y", "int", 0),
        ],
    },
    "click": {
        "label": "Click",
        "fields": [
            ("x", "X", "int", 0),
            ("y", "Y", "int", 0),
            ("button", "Button", "choice", "left", ["left", "right", "middle"]),
            ("action", "Action", "choice", "click", ["click", "down", "up"]),
            ("clicks", "Clicks", "int", 1),
            ("interval", "Interval", "float", 0.0),
            ("anchor_mode", "Anchor", "choice", "screen", ["screen", "window"]),
            ("window_title", "Window title", "str", ""),
            ("offset_x", "Window offset X", "int", 0),
            ("offset_y", "Window offset Y", "int", 0),
        ],
    },
    "scroll": {
        "label": "Scroll",
        "fields": [
            ("x", "X", "int", 0),
            ("y", "Y", "int", 0),
            ("dx", "Horizontal", "int", 0),
            ("dy", "Vertical", "int", -120),
            ("anchor_mode", "Anchor", "choice", "screen", ["screen", "window"]),
            ("window_title", "Window title", "str", ""),
            ("offset_x", "Window offset X", "int", 0),
            ("offset_y", "Window offset Y", "int", 0),
        ],
    },
    "key": {
        "label": "Key",
        "fields": [
            ("key", "Key (e.g. a, enter)", "str", ""),
            ("action", "Action", "choice", "press", ["press", "down", "up"]),
        ],
    },
    "text": {
        "label": "Type Text",
        "fields": [
            ("text", "Text", "text", ""),
            ("interval", "Interval", "float", 0.0),
        ],
    },
    "hotkey": {
        "label": "Hotkey",
        "fields": [("keys", "Keys (e.g. ctrl+shift+s)", "hotkey", "")],
    },
    "image_click": {
        "label": "Image Click",
        "fields": [
            ("image", "Image path", "image", ""),
            ("confidence", "Confidence", "float", 0.9),
            ("timeout", "Timeout (s)", "float", 5.0),
            ("grayscale", "Grayscale", "bool", False),
            ("button", "Button", "choice", "left", ["left", "right", "middle"]),
            ("action", "Action", "choice", "click", ["click", "down", "up"]),
            ("clicks", "Clicks", "int", 1),
            ("offset_x", "Offset X", "int", 0),
            ("offset_y", "Offset Y", "int", 0),
            ("on_fail", "On fail", "choice", "stop", ["stop", "continue", "skip"]),
            ("skip", "Skip steps", "int", 1),
        ],
    },
    "image_wait": {
        "label": "Image Wait",
        "fields": [
            ("image", "Image path", "image", ""),
            ("confidence", "Confidence", "float", 0.9),
            ("timeout", "Timeout (s)", "float", 5.0),
            ("grayscale", "Grayscale", "bool", False),
            ("on_timeout", "On timeout", "choice", "stop", ["stop", "continue", "skip"]),
            ("skip", "Skip steps", "int", 1),
        ],
    },
    "text_click": {
        "label": "Text Click (OCR)",
        "fields": [
            ("text", "Text", "str", ""),
            ("timeout", "Timeout (s)", "float", 5.0),
            ("min_conf", "Min confidence", "int", 60),
            ("button", "Button", "choice", "left", ["left", "right", "middle"]),
            ("offset_x", "Offset X", "int", 0),
            ("offset_y", "Offset Y", "int", 0),
            ("on_fail", "On fail", "choice", "stop", ["stop", "continue", "skip"]),
            ("skip", "Skip steps", "int", 1),
        ],
    },
    "window_focus": {
        "label": "Window Focus",
        "fields": [
            ("title", "Window title contains", "str", ""),
            ("timeout", "Timeout (s)", "float", 5.0),
            ("on_fail", "On fail", "choice", "stop", ["stop", "continue", "skip"]),
            ("skip", "Skip steps", "int", 1),
        ],
    },
    "loop_begin": {
        "label": "Loop Begin",
        "fields": [("count", "Repeat count", "int", 2)],
    },
    "loop_end": {
        "label": "Loop End",
        "fields": [],
    },
}

STEP_ORDER = [
    "delay",
    "move",
    "click",
    "scroll",
    "key",
    "text",
    "hotkey",
    "image_click",
    "image_wait",
    "text_click",
    "window_focus",
    "loop_begin",
    "loop_end",
]


def now():
    return time.perf_counter()


def merge_settings(base, overrides):
    merged = dict(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_settings(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_json(path, default):
    return storage_load_json(path, default)


def save_json(path, payload):
    storage_save_json(path, payload)


def safe_filename(name):
    cleaned = []
    for char in name.strip():
        if char.isalnum() or char in ("-", "_", " "):
            cleaned.append(char)
        else:
            cleaned.append("_")
    slug = "".join(cleaned).strip().replace(" ", "_")
    return slug or "macro"


def ensure_profile_dirs(profile_name):
    base = os.path.join(PROFILES_DIR, profile_name)
    macros_dir = os.path.join(base, "macros")
    assets_dir = os.path.join(base, "assets")
    os.makedirs(macros_dir, exist_ok=True)
    os.makedirs(assets_dir, exist_ok=True)
    return {"base": base, "macros": macros_dir, "assets": assets_dir}


def list_profiles():
    if not os.path.isdir(PROFILES_DIR):
        return []
    profiles = []
    for entry in os.listdir(PROFILES_DIR):
        path = os.path.join(PROFILES_DIR, entry)
        if os.path.isdir(path):
            profiles.append(entry)
    return sorted(profiles)


def macro_path(profile_paths, macro_id):
    safe_id = sanitize_macro_id(macro_id, fallback="macro")
    base_dir = os.path.abspath(profile_paths["macros"])
    candidate = os.path.abspath(os.path.join(base_dir, f"{safe_id}.json"))
    if os.path.commonpath([base_dir, candidate]) != base_dir:
        raise ValueError("Resolved macro path escapes macros directory")
    return candidate


def normalize_hotkey_string(text):
    return normalize_hotkey_text(text)


def hotkey_to_keys(text):
    return parsed_hotkey_to_keys(text)


def list_window_titles():
    if gw is None:
        return []
    titles = []
    for window in gw.getAllWindows():
        if window.title:
            titles.append(window.title)
    return sorted(set(titles))


def find_window_by_title(title):
    if gw is None or not title:
        return None
    title_lower = title.lower()
    for window in gw.getAllWindows():
        if window.title and title_lower in window.title.lower():
            return window
    return None


def activate_window(window):
    if window is None:
        return False
    try:
        window.activate()
        return True
    except (AttributeError, OSError, RuntimeError):
        return False


def format_step_summary(step):
    step_type = step.get("type", "")
    if step_type == "delay":
        return f'{step.get("seconds", 0):.2f}s'
    if step_type == "move":
        return f'({step.get("x")}, {step.get("y")}) {step.get("anchor_mode", "screen")}'
    if step_type == "click":
        return f'{step.get("button", "left")} {step.get("action", "click")} ({step.get("x")}, {step.get("y")})'
    if step_type == "scroll":
        return f'dx {step.get("dx", 0)} dy {step.get("dy", 0)}'
    if step_type == "key":
        return f'{step.get("action", "press")} {step.get("key", "")}'
    if step_type == "text":
        text = step.get("text", "").replace("\n", " ")
        return f'type "{text[:30]}"'
    if step_type == "hotkey":
        return step.get("keys", "")
    if step_type == "image_click":
        return f'click image {os.path.basename(step.get("image", ""))}'
    if step_type == "image_wait":
        return f'wait image {os.path.basename(step.get("image", ""))}'
    if step_type == "text_click":
        return f'click text "{step.get("text", "")}"'
    if step_type == "window_focus":
        return f'focus "{step.get("title", "")}"'
    if step_type == "loop_begin":
        return f'repeat {step.get("count", 1)}x'
    if step_type == "loop_end":
        return "end loop"
    return ""


def build_new_macro(name, macro_id):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    screen = pyautogui.size()
    return {
        "version": 2,
        "id": macro_id,
        "name": name,
        "created_at": timestamp,
        "updated_at": timestamp,
        "hotkey": "",
        "schedule": {"type": "none"},
        "recording": {
            "screen": {"width": screen.width, "height": screen.height},
            "anchor_mode": "screen",
            "window_title": "",
        },
        "steps": [],
    }


def events_to_steps(events, screen):
    steps = []
    last_t = 0.0
    width = getattr(screen, "width", None)
    height = getattr(screen, "height", None)
    if width is None and isinstance(screen, dict):
        width = screen.get("width")
        height = screen.get("height")
    for event in events:
        t = float(event.get("t", last_t))
        dt = max(0.0, t - last_t)
        if dt > 0:
            steps.append({"type": "delay", "seconds": dt})
        last_t = t
        event_type = event.get("type")
        if event_type in ("move", "click", "scroll"):
            x = event.get("x")
            y = event.get("y")
            x_norm = None
            y_norm = None
            if width and height and isinstance(x, (int, float)) and isinstance(y, (int, float)):
                x_norm = x / width
                y_norm = y / height
        if event_type == "move":
            steps.append(
                {
                    "type": "move",
                    "x": event.get("x"),
                    "y": event.get("y"),
                    "x_norm": x_norm,
                    "y_norm": y_norm,
                    "anchor_mode": "screen",
                    "window_title": "",
                    "offset_x": 0,
                    "offset_y": 0,
                }
            )
        elif event_type == "click":
            action = "down" if event.get("pressed") else "up"
            steps.append(
                {
                    "type": "click",
                    "x": event.get("x"),
                    "y": event.get("y"),
                    "x_norm": x_norm,
                    "y_norm": y_norm,
                    "button": event.get("button", "left"),
                    "action": action,
                    "clicks": 1,
                    "interval": 0.0,
                    "anchor_mode": "screen",
                    "window_title": "",
                    "offset_x": 0,
                    "offset_y": 0,
                }
            )
        elif event_type == "scroll":
            steps.append(
                {
                    "type": "scroll",
                    "x": event.get("x"),
                    "y": event.get("y"),
                    "x_norm": x_norm,
                    "y_norm": y_norm,
                    "dx": event.get("dx", 0),
                    "dy": event.get("dy", 0),
                    "anchor_mode": "screen",
                    "window_title": "",
                    "offset_x": 0,
                    "offset_y": 0,
                }
            )
        elif event_type == "key":
            steps.append(
                {
                    "type": "key",
                    "key": event.get("key", ""),
                    "action": "down" if event.get("pressed") else "up",
                }
            )
    return steps


class StepDialog(tk.Toplevel):
    def __init__(self, parent, step_type, initial, app):
        super().__init__(parent)
        self.app = app
        self.step_type = step_type
        self.result = None

        label = STEP_DEFS[step_type]["label"]
        self.title(f"{label} Step")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        if hasattr(self.app, "colors"):
            self.configure(bg=self.app.colors["bg"])

        self.vars = {}
        self.text_widgets = {}

        container = ttk.Frame(self, padding=12, style="Card.TFrame")
        container.grid(row=0, column=0, sticky="nsew")

        row = 0
        for field in STEP_DEFS[step_type]["fields"]:
            key, caption, field_type, default, *rest = field
            options = rest[0] if rest else None
            ttk.Label(container, text=caption).grid(row=row, column=0, sticky="w", pady=4)
            if field_type == "choice":
                var = tk.StringVar(value=initial.get(key, default))
                widget = ttk.Combobox(container, textvariable=var, values=options, state="readonly")
                widget.grid(row=row, column=1, sticky="ew", padx=6)
                self.vars[key] = ("choice", var)
            elif field_type == "bool":
                var = tk.BooleanVar(value=bool(initial.get(key, default)))
                widget = ttk.Checkbutton(container, variable=var)
                widget.grid(row=row, column=1, sticky="w", padx=6)
                self.vars[key] = ("bool", var)
            elif field_type == "text":
                widget = tk.Text(
                    container,
                    width=40,
                    height=4,
                    relief="flat",
                    borderwidth=0,
                    highlightthickness=1,
                    highlightbackground=self.app.colors["border"],
                    highlightcolor=self.app.colors["accent"],
                    bg=self.app.colors["panel_alt"],
                    fg=self.app.colors["text"],
                    insertbackground=self.app.colors["text"],
                    padx=6,
                    pady=6,
                    font=self.app.font_body,
                )
                widget.grid(row=row, column=1, sticky="ew", padx=6)
                widget.insert("1.0", initial.get(key, default))
                self.text_widgets[key] = widget
            elif field_type in ("image", "file"):
                var = tk.StringVar(value=initial.get(key, default))
                entry = ttk.Entry(container, textvariable=var, width=40)
                entry.grid(row=row, column=1, sticky="ew", padx=6)
                browse = ttk.Button(
                    container,
                    text="Browse",
                    style="Ghost.TButton",
                    command=lambda v=var, k=key, t=field_type: self._browse_path(v, t),
                )
                browse.grid(row=row, column=2, padx=4)
                if field_type == "image":
                    capture = ttk.Button(
                        container,
                        text="Capture",
                        style="Ghost.TButton",
                        command=lambda v=var: self._capture_image(v),
                    )
                    capture.grid(row=row, column=3, padx=4)
                self.vars[key] = ("str", var)
            else:
                var = tk.StringVar(value=str(initial.get(key, default)))
                widget = ttk.Entry(container, textvariable=var)
                widget.grid(row=row, column=1, sticky="ew", padx=6)
                self.vars[key] = (field_type, var)
            row += 1

        buttons = ttk.Frame(container)
        buttons.grid(row=row, column=0, columnspan=4, pady=(10, 0))
        ttk.Button(buttons, text="OK", style="Primary.TButton", command=self._on_ok).grid(row=0, column=0, padx=6)
        ttk.Button(buttons, text="Cancel", style="Ghost.TButton", command=self._on_cancel).grid(
            row=0, column=1, padx=6
        )

        container.columnconfigure(1, weight=1)
        self.wait_window(self)

    def _browse_path(self, var, field_type):
        filetypes = [("All files", "*.*")]
        if field_type == "image":
            filetypes = [("Image files", "*.png;*.jpg;*.jpeg;*.bmp"), ("All files", "*.*")]
        path = filedialog.askopenfilename(title="Select file", filetypes=filetypes)
        if not path:
            return
        if field_type == "image":
            path = self.app.import_asset(path)
        var.set(path)

    def _capture_image(self, var):
        path = self.app.capture_image()
        if path:
            var.set(path)

    def _on_ok(self):
        result = {"type": self.step_type}
        for key, widget in self.text_widgets.items():
            result[key] = widget.get("1.0", "end").rstrip()

        for key, (field_type, var) in self.vars.items():
            value = var.get()
            if field_type == "int":
                try:
                    result[key] = int(value)
                except ValueError:
                    messagebox.showerror("Invalid value", f"{key} must be an integer.")
                    return
            elif field_type == "float":
                try:
                    result[key] = float(value)
                except ValueError:
                    messagebox.showerror("Invalid value", f"{key} must be a number.")
                    return
            elif field_type == "bool":
                result[key] = bool(value)
            else:
                result[key] = value

        if self.step_type in ("image_click", "image_wait") and not result.get("image"):
            messagebox.showerror("Missing value", "Image path is required.")
            return
        if self.step_type == "text_click" and not result.get("text"):
            messagebox.showerror("Missing value", "Text is required.")
            return
        if self.step_type == "window_focus" and not result.get("title"):
            messagebox.showerror("Missing value", "Window title is required.")
            return

        self.result = result
        self.destroy()

    def _on_cancel(self):
        self.result = None
        self.destroy()


class MacroStudioApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1200x760")
        self.root.minsize(980, 640)

        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(PROFILES_DIR, exist_ok=True)

        self.settings = merge_settings(DEFAULT_SETTINGS, load_json(SETTINGS_PATH, {}))

        profiles = list_profiles()
        if not profiles:
            ensure_profile_dirs(DEFAULT_PROFILE)
            profiles = [DEFAULT_PROFILE]
        if self.settings["last_profile"] not in profiles:
            self.settings["last_profile"] = profiles[0]

        self.profile_var = tk.StringVar(value=self.settings["last_profile"])
        self.profile_paths = ensure_profile_dirs(self.profile_var.get())

        self.auto_save_var = tk.BooleanVar(value=self.settings["auto_save_macro"])
        self.use_normalized_var = tk.BooleanVar(value=self.settings["use_normalized_coords"])
        self.record_mode_var = tk.StringVar(value=self.settings["record_mode"])
        theme_key = self.settings.get("theme", DEFAULT_THEME)
        if theme_key not in THEME_LABEL_BY_KEY:
            theme_key = DEFAULT_THEME
        self.theme_var = tk.StringVar(value=THEME_LABEL_BY_KEY[theme_key])

        self.app_hotkeys_vars = {
            "record": tk.StringVar(value=self.settings["app_hotkeys"]["record"]),
            "stop": tk.StringVar(value=self.settings["app_hotkeys"]["stop"]),
            "play": tk.StringVar(value=self.settings["app_hotkeys"]["play"]),
            "stop_playback": tk.StringVar(value=self.settings["app_hotkeys"]["stop_playback"]),
        }
        self.ignored_keys = set()

        self.capture_moves_var = tk.BooleanVar(value=True)
        self.capture_clicks_var = tk.BooleanVar(value=True)
        self.capture_scroll_var = tk.BooleanVar(value=True)
        self.capture_keys_var = tk.BooleanVar(value=True)
        self.move_min_dist_var = tk.IntVar(value=3)
        self.move_min_interval_var = tk.IntVar(value=20)

        self.anchor_mode_var = tk.StringVar(value="screen")
        self.window_title_var = tk.StringVar(value="")

        self.playback_speed_var = tk.DoubleVar(value=1.0)
        self.playback_loops_var = tk.IntVar(value=1)

        self.macro_name_var = tk.StringVar(value="")
        self.macro_hotkey_var = tk.StringVar(value="")
        self.schedule_type_var = tk.StringVar(value="none")
        self.schedule_interval_var = tk.IntVar(value=15)
        self.schedule_time_var = tk.StringVar(value="09:00")

        self.state_var = tk.StringVar(value="Idle")
        self.count_var = tk.StringVar(value="0 steps")

        self.ui_queue = queue.Queue()

        self.macros = {}
        self.macro_order = []
        self.current_macro_id = ""
        self.current_macro = None
        self.dirty = False

        self.recording = False
        self.recorded_events = []
        self.recording_start = None
        self.last_move = None

        self.playing = False
        self.playback_index = 0
        self.stop_playback_event = threading.Event()

        self.mouse_listener = None
        self.keyboard_listener = None
        self.app_hotkeys_handle = None
        self.macro_hotkeys_handle = None

        self.schedule_state = {}
        self.scheduler_stop_event = threading.Event()
        self.step_registry = StepRegistry()
        self.dependency_issues = []

        self._init_theme()
        self._register_step_handlers()
        self._build_ui()
        self._load_macros()
        self._restore_last_macro()
        self._refresh_steps()
        self._refresh_status()
        self._drain_ui_queue()
        self._apply_app_hotkeys()
        self._update_ignored_keys()
        self._apply_macro_hotkeys()
        self._start_scheduler()
        self._run_startup_checks()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def log(self, message):
        timestamp = time.strftime("%H:%M:%S")
        self.ui_queue.put(("log", f"[{timestamp}] {message}"))

    def _drain_ui_queue(self):
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "log":
                    self.log_text.configure(state="normal")
                    self.log_text.insert("end", payload + "\n")
                    self.log_text.configure(state="disabled")
                    self.log_text.see("end")
                elif kind == "highlight":
                    self._highlight_step(payload)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_ui_queue)

    def _run_startup_checks(self):
        tesseract_cmd = resolve_tesseract_cmd()
        if pytesseract is not None and tesseract_cmd:
            try:
                pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
            except AttributeError:
                pass
        issues = run_startup_checks(gw, pytesseract, tesseract_cmd=tesseract_cmd)
        self.dependency_issues = list(issues)
        for issue in issues:
            self.log(issue)
        if tesseract_cmd:
            self.log(f"Tesseract detected at: {tesseract_cmd}")
        self._update_dependency_hint()
        if issues:
            shown_version = self.settings.get("startup_checks_shown_version", "")
            if shown_version != APP_VERSION:
                self.log("Startup checks found optional dependency gaps. See App tab for details.")
                self.settings["startup_checks_shown_version"] = APP_VERSION

    def _update_dependency_hint(self):
        if not hasattr(self, "dependency_hint_var"):
            return
        if not self.dependency_issues:
            self.dependency_hint_var.set("All optional dependencies detected.")
            return
        lines = ["Optional components missing:"]
        for issue in self.dependency_issues:
            lines.append(f"- {issue}")
        self.dependency_hint_var.set("\n".join(lines))

    def _register_step_handlers(self):
        self.step_registry.register("delay", self._step_delay)
        self.step_registry.register("loop_begin", self._step_loop_begin)
        self.step_registry.register("loop_end", self._step_loop_end)
        self.step_registry.register("move", self._step_move)
        self.step_registry.register("click", self._step_click)
        self.step_registry.register("scroll", self._step_scroll)
        self.step_registry.register("key", self._step_key)
        self.step_registry.register("text", self._step_text)
        self.step_registry.register("hotkey", self._step_hotkey)
        self.step_registry.register("window_focus", self._step_window_focus)
        self.step_registry.register("image_wait", self._step_image_wait)
        self.step_registry.register("image_click", self._step_image_click)
        self.step_registry.register("text_click", self._step_text_click)

    def _theme_palette(self, theme_key):
        palettes = {
            "light": {
                "bg": "#f3f7fb",
                "panel": "#ffffff",
                "panel_alt": "#f8fbff",
                "header": "#10253f",
                "header_text": "#f0f6ff",
                "header_sub": "#bcd4f2",
                "text": "#152033",
                "muted": "#5a6b85",
                "border": "#d4dfed",
                "accent": "#0b78d1",
                "accent_hover": "#0a6aba",
                "accent_pressed": "#085ea6",
                "danger": "#c93f46",
                "danger_hover": "#b4363d",
                "danger_pressed": "#9b2f34",
                "highlight": "#e8f3ff",
                "button_bg": "#eef4fb",
                "button_bg_active": "#e4edf8",
                "button_bg_pressed": "#d9e7f6",
                "ghost_active": "#f2f7fd",
                "ghost_pressed": "#e8f1fb",
                "notebook_tab_bg": "#eaf1fa",
                "scrollbar_bg": "#dce7f4",
            },
            "dark": {
                "bg": "#0e1624",
                "panel": "#142033",
                "panel_alt": "#1a2a41",
                "header": "#08121f",
                "header_text": "#e9f2ff",
                "header_sub": "#9bb4d5",
                "text": "#e5edf8",
                "muted": "#9bb0cc",
                "border": "#2d405b",
                "accent": "#2d9bf0",
                "accent_hover": "#1d89db",
                "accent_pressed": "#1678c1",
                "danger": "#d2575d",
                "danger_hover": "#bf4a51",
                "danger_pressed": "#a63f45",
                "highlight": "#253d5a",
                "button_bg": "#22344d",
                "button_bg_active": "#2a3f5d",
                "button_bg_pressed": "#314a6d",
                "ghost_active": "#1d3049",
                "ghost_pressed": "#233852",
                "notebook_tab_bg": "#1b2b42",
                "scrollbar_bg": "#22344f",
            },
        }
        return palettes.get(theme_key, palettes[DEFAULT_THEME])

    def _current_theme_key(self):
        if hasattr(self, "theme_var"):
            label = self.theme_var.get().strip()
            return THEME_KEY_BY_LABEL.get(label, self.settings.get("theme", DEFAULT_THEME))
        return self.settings.get("theme", DEFAULT_THEME)

    def _init_theme(self):
        theme_key = self._current_theme_key()
        self.settings["theme"] = theme_key
        self.colors = self._theme_palette(theme_key)
        self.font_title = tkfont.Font(family="Segoe UI Semibold", size=17)
        self.font_subtitle = tkfont.Font(family="Segoe UI", size=10)
        self.font_body = tkfont.Font(family="Segoe UI", size=10)
        self.font_small = tkfont.Font(family="Segoe UI", size=9)

        self.root.configure(bg=self.colors["bg"])
        self.style = ttk.Style(self.root)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")

        self.style.configure(
            ".",
            background=self.colors["bg"],
            foreground=self.colors["text"],
            font=self.font_body,
        )
        self.style.configure("TFrame", background=self.colors["bg"])
        self.style.configure("TLabel", background=self.colors["panel"], foreground=self.colors["text"])
        self.style.configure("Card.TFrame", background=self.colors["panel"])
        self.style.configure("Topbar.TFrame", background=self.colors["header"])
        self.style.configure(
            "TopbarTitle.TLabel",
            background=self.colors["header"],
            foreground=self.colors["header_text"],
            font=self.font_title,
        )
        self.style.configure(
            "TopbarSub.TLabel",
            background=self.colors["header"],
            foreground=self.colors["header_sub"],
            font=self.font_subtitle,
        )
        self.style.configure(
            "Muted.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["muted"],
        )
        self.style.configure(
            "Stat.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["muted"],
            font=self.font_small,
        )
        self.style.configure(
            "Section.TLabelframe",
            background=self.colors["panel"],
            bordercolor=self.colors["border"],
            relief="solid",
            borderwidth=1,
            padding=10,
        )
        self.style.configure(
            "Section.TLabelframe.Label",
            background=self.colors["panel"],
            foreground=self.colors["text"],
            font=("Segoe UI Semibold", 10),
        )
        self.style.configure(
            "TButton",
            padding=(10, 6),
            background=self.colors["button_bg"],
            foreground=self.colors["text"],
            borderwidth=1,
            relief="flat",
        )
        self.style.map(
            "TButton",
            background=[
                ("active", self.colors["button_bg_active"]),
                ("pressed", self.colors["button_bg_pressed"]),
            ],
            bordercolor=[("focus", self.colors["accent"])],
        )
        self.style.configure(
            "Primary.TButton",
            background=self.colors["accent"],
            foreground="#ffffff",
            bordercolor=self.colors["accent"],
        )
        self.style.map(
            "Primary.TButton",
            background=[
                ("active", self.colors["accent_hover"]),
                ("pressed", self.colors["accent_pressed"]),
            ],
            foreground=[("disabled", "#dcecf9")],
        )
        self.style.configure(
            "Danger.TButton",
            background=self.colors["danger"],
            foreground="#ffffff",
            bordercolor=self.colors["danger"],
        )
        self.style.map(
            "Danger.TButton",
            background=[
                ("active", self.colors["danger_hover"]),
                ("pressed", self.colors["danger_pressed"]),
            ],
        )
        self.style.configure(
            "Ghost.TButton",
            background=self.colors["panel"],
            foreground=self.colors["text"],
            bordercolor=self.colors["border"],
        )
        self.style.map(
            "Ghost.TButton",
            background=[
                ("active", self.colors["ghost_active"]),
                ("pressed", self.colors["ghost_pressed"]),
            ],
        )
        self.style.configure(
            "TEntry",
            fieldbackground=self.colors["panel"],
            foreground=self.colors["text"],
            bordercolor=self.colors["border"],
            insertcolor=self.colors["text"],
            padding=6,
        )
        self.style.map(
            "TEntry",
            bordercolor=[("focus", self.colors["accent"])],
            lightcolor=[("focus", self.colors["accent"])],
        )
        self.style.configure(
            "TCombobox",
            fieldbackground=self.colors["panel"],
            background=self.colors["panel"],
            foreground=self.colors["text"],
            bordercolor=self.colors["border"],
            arrowsize=14,
            padding=5,
        )
        self.style.map(
            "TCombobox",
            bordercolor=[("focus", self.colors["accent"])],
            lightcolor=[("focus", self.colors["accent"])],
        )
        self.style.configure(
            "TSpinbox",
            fieldbackground=self.colors["panel"],
            foreground=self.colors["text"],
            bordercolor=self.colors["border"],
            padding=5,
        )
        self.style.map("TSpinbox", bordercolor=[("focus", self.colors["accent"])])
        self.style.configure(
            "TCheckbutton",
            background=self.colors["panel"],
            foreground=self.colors["text"],
        )
        self.style.configure(
            "Topbar.TCheckbutton",
            background=self.colors["header"],
            foreground=self.colors["header_text"],
        )
        self.style.map(
            "Topbar.TCheckbutton",
            foreground=[("active", self.colors["header_text"])],
            background=[("active", self.colors["header"])],
        )
        self.style.configure(
            "TRadiobutton",
            background=self.colors["panel"],
            foreground=self.colors["text"],
        )
        self.style.configure(
            "TNotebook",
            background=self.colors["bg"],
            borderwidth=0,
            tabmargins=(0, 0, 0, 0),
        )
        self.style.configure(
            "TNotebook.Tab",
            padding=(12, 8),
            background=self.colors["notebook_tab_bg"],
            foreground=self.colors["muted"],
            font=("Segoe UI Semibold", 9),
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", self.colors["panel"])],
            foreground=[("selected", self.colors["text"])],
        )
        self.style.configure(
            "Treeview",
            background=self.colors["panel"],
            fieldbackground=self.colors["panel"],
            foreground=self.colors["text"],
            bordercolor=self.colors["border"],
            rowheight=26,
        )
        self.style.map(
            "Treeview",
            background=[("selected", self.colors["highlight"])],
            foreground=[("selected", self.colors["text"])],
        )
        self.style.configure(
            "Treeview.Heading",
            background=self.colors["button_bg"],
            foreground=self.colors["text"],
            font=("Segoe UI Semibold", 10),
            relief="flat",
        )
        self.style.configure(
            "Vertical.TScrollbar",
            background=self.colors["scrollbar_bg"],
            troughcolor=self.colors["panel_alt"],
            bordercolor=self.colors["border"],
            arrowcolor=self.colors["muted"],
        )
        self.style.configure("TPanedwindow", background=self.colors["bg"], sashwidth=6)
        self._apply_theme_to_classic_widgets()

    def _apply_theme_to_classic_widgets(self):
        self.root.configure(bg=self.colors["bg"])
        if hasattr(self, "macro_list"):
            self.macro_list.configure(
                bg=self.colors["panel_alt"],
                fg=self.colors["text"],
                selectbackground=self.colors["accent"],
                selectforeground="#ffffff",
                highlightbackground=self.colors["border"],
                highlightcolor=self.colors["accent"],
                font=self.font_body,
            )
        if hasattr(self, "log_text"):
            self.log_text.configure(
                bg=self.colors["panel_alt"],
                fg=self.colors["text"],
                insertbackground=self.colors["text"],
                highlightbackground=self.colors["border"],
                highlightcolor=self.colors["accent"],
                font=self.font_body,
            )

    def apply_theme(self):
        selected = self.theme_var.get().strip()
        theme_key = THEME_KEY_BY_LABEL.get(selected, DEFAULT_THEME)
        self.theme_var.set(THEME_LABEL_BY_KEY[theme_key])
        self.settings["theme"] = theme_key
        self._init_theme()
        self.log(f'Theme switched to "{THEME_LABEL_BY_KEY[theme_key]}".')

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=10, style="TFrame")
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)

        topbar = ttk.Frame(main, style="Topbar.TFrame", padding=(14, 12))
        topbar.grid(row=0, column=0, sticky="ew")
        topbar.columnconfigure(0, weight=1)
        topbar.columnconfigure(1, weight=3)

        title_wrap = ttk.Frame(topbar, style="Topbar.TFrame")
        title_wrap.grid(row=0, column=0, sticky="w")
        ttk.Label(title_wrap, text=APP_NAME, style="TopbarTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            title_wrap,
            text="Desktop automation with profiles, image matching, OCR, and scheduling",
            style="TopbarSub.TLabel",
        ).grid(row=1, column=0, sticky="w")

        top = ttk.Frame(topbar, style="Topbar.TFrame")
        top.grid(row=0, column=1, sticky="e")
        top.columnconfigure(4, weight=1)
        ttk.Label(top, text="Profile:", style="TopbarSub.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.profile_combo = ttk.Combobox(
            top, textvariable=self.profile_var, values=list_profiles(), state="readonly", width=20
        )
        self.profile_combo.grid(row=0, column=1, padx=6, sticky="w")
        self.profile_combo.bind("<<ComboboxSelected>>", lambda _event: self._switch_profile())
        ttk.Button(top, text="New Profile", style="Ghost.TButton", command=self._create_profile).grid(
            row=0, column=2, padx=4, pady=2
        )
        ttk.Button(top, text="Delete Profile", style="Danger.TButton", command=self._delete_profile).grid(
            row=0, column=3, padx=4, pady=2
        )
        ttk.Checkbutton(
            top, text="Auto-save macros", variable=self.auto_save_var, style="Topbar.TCheckbutton"
        ).grid(row=0, column=4, sticky="e", padx=(12, 0))

        self.main_paned = ttk.PanedWindow(main, orient="horizontal")
        self.main_paned.grid(row=1, column=0, sticky="nsew", pady=(10, 8))
        main.rowconfigure(1, weight=1)

        library = ttk.Frame(self.main_paned, padding=8, style="Card.TFrame", width=320)
        editor = ttk.Frame(self.main_paned, padding=8, style="Card.TFrame", width=540)
        settings = ttk.Frame(self.main_paned, padding=8, style="Card.TFrame", width=380)
        self.main_paned.add(library, weight=3)
        self.main_paned.add(editor, weight=5)
        self.main_paned.add(settings, weight=4)
        self.root.after(120, self._set_initial_pane_sizes)

        self._build_library(library)
        self._build_editor(editor)
        self._build_settings(settings)

        log_frame = ttk.LabelFrame(main, text="Run Log", padding=8, style="Section.TLabelframe")
        log_frame.grid(row=2, column=0, sticky="nsew")
        main.rowconfigure(2, weight=0)
        self.log_text = tk.Text(
            log_frame,
            height=8,
            state="disabled",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=self.colors["border"],
            bg=self.colors["panel_alt"],
            fg=self.colors["text"],
            insertbackground=self.colors["text"],
            padx=8,
            pady=8,
            wrap="word",
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scroll.set)

        status_frame = ttk.Frame(main, style="Card.TFrame", padding=(10, 8))
        status_frame.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        status_frame.columnconfigure(1, weight=1)
        ttk.Label(status_frame, text="State", style="Stat.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(status_frame, textvariable=self.state_var).grid(row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(status_frame, textvariable=self.count_var, style="Muted.TLabel").grid(row=0, column=2, sticky="e")

    def _set_initial_pane_sizes(self):
        if not hasattr(self, "main_paned"):
            return
        try:
            total = self.main_paned.winfo_width()
            if total <= 100:
                total = max(1100, self.root.winfo_width() - 30)
            left_width = max(300, int(total * 0.30))
            middle_width = max(460, int(total * 0.42))
            first_sash = min(max(240, left_width), max(260, total - 700))
            second_sash = min(total - 320, first_sash + middle_width)
            if second_sash <= first_sash:
                second_sash = first_sash + 420
            self.main_paned.sashpos(0, first_sash)
            self.main_paned.sashpos(1, second_sash)
        except tk.TclError:
            return

    def _build_library(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        ttk.Label(parent, text="Macro Library", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Separator(parent, orient="horizontal").grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 8))

        self.macro_list = tk.Listbox(
            parent,
            height=12,
            activestyle="none",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=self.colors["border"],
            highlightcolor=self.colors["accent"],
            bg=self.colors["panel_alt"],
            fg=self.colors["text"],
            selectbackground=self.colors["accent"],
            selectforeground="#ffffff",
            font=self.font_body,
            exportselection=False,
        )
        self.macro_list.grid(row=2, column=0, sticky="nsew", pady=4)
        self.macro_list.bind("<<ListboxSelect>>", self._on_macro_select)
        scrollbar = ttk.Scrollbar(parent, command=self.macro_list.yview)
        scrollbar.grid(row=2, column=1, sticky="ns")
        self.macro_list.configure(yscrollcommand=scrollbar.set)

        buttons = ttk.Frame(parent)
        buttons.grid(row=3, column=0, sticky="ew", pady=(8, 2))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        buttons.columnconfigure(2, weight=1)
        buttons.columnconfigure(3, weight=1)
        buttons.columnconfigure(4, weight=1)
        ttk.Button(buttons, text="New", style="Primary.TButton", command=self._new_macro).grid(
            row=0, column=0, padx=2, sticky="ew"
        )
        ttk.Button(buttons, text="Rename", style="Ghost.TButton", command=self._rename_macro).grid(
            row=0, column=1, padx=2, sticky="ew"
        )
        ttk.Button(buttons, text="Duplicate", style="Ghost.TButton", command=self._duplicate_macro).grid(
            row=0, column=2, padx=2, sticky="ew"
        )
        ttk.Button(buttons, text="Delete", style="Danger.TButton", command=self._delete_macro).grid(
            row=0, column=3, padx=2, sticky="ew"
        )
        ttk.Button(buttons, text="Import", style="Ghost.TButton", command=self._import_macro).grid(
            row=0, column=4, padx=2, sticky="ew"
        )

    def _build_editor(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        controls = ttk.LabelFrame(parent, text="Playback Controls", padding=8, style="Section.TLabelframe")
        controls.grid(row=0, column=0, sticky="ew")
        controls.columnconfigure(6, weight=1)

        ttk.Button(controls, text="Start Record", style="Primary.TButton", command=self.start_recording).grid(
            row=0, column=0, padx=4
        )
        ttk.Button(controls, text="Stop Record", style="Danger.TButton", command=self.stop_recording).grid(
            row=0, column=1, padx=4
        )
        ttk.Button(controls, text="Play", style="Primary.TButton", command=self.play_macro).grid(
            row=0, column=2, padx=4
        )
        ttk.Button(controls, text="Step", style="Ghost.TButton", command=self.play_next_step).grid(
            row=0, column=3, padx=4
        )
        ttk.Button(controls, text="Stop Playback", style="Danger.TButton", command=self.stop_playback).grid(
            row=0, column=4, padx=4
        )

        ttk.Label(controls, text="Speed:").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Spinbox(
            controls,
            from_=0.1,
            to=5.0,
            increment=0.1,
            textvariable=self.playback_speed_var,
            width=6,
        ).grid(row=1, column=1, sticky="w")

        ttk.Label(controls, text="Loops:").grid(row=1, column=2, sticky="w", pady=4)
        ttk.Spinbox(
            controls, from_=1, to=99, textvariable=self.playback_loops_var, width=6
        ).grid(row=1, column=3, sticky="w")

        ttk.Checkbutton(
            controls, text="Use normalized coords", variable=self.use_normalized_var
        ).grid(row=1, column=4, sticky="w")

        ttk.Label(controls, text="Record mode:").grid(row=2, column=0, sticky="w")
        ttk.Radiobutton(
            controls, text="Replace", variable=self.record_mode_var, value="replace"
        ).grid(row=2, column=1, sticky="w")
        ttk.Radiobutton(
            controls, text="Append", variable=self.record_mode_var, value="append"
        ).grid(row=2, column=2, sticky="w")

        steps_frame = ttk.LabelFrame(parent, text="Macro Steps", padding=8, style="Section.TLabelframe")
        steps_frame.grid(row=2, column=0, sticky="nsew", pady=6)
        steps_frame.columnconfigure(1, weight=1)
        steps_frame.rowconfigure(0, weight=1)

        self.steps_tree = ttk.Treeview(
            steps_frame, columns=("index", "type", "details"), show="headings", height=10
        )
        self.steps_tree.heading("index", text="#")
        self.steps_tree.heading("type", text="Type")
        self.steps_tree.heading("details", text="Details")
        self.steps_tree.column("index", width=40, anchor="center")
        self.steps_tree.column("type", width=120, anchor="w")
        self.steps_tree.column("details", width=300, anchor="w")
        self.steps_tree.grid(row=0, column=0, sticky="nsew")
        self.steps_tree.bind("<<TreeviewSelect>>", self._on_step_select)

        steps_scroll = ttk.Scrollbar(steps_frame, command=self.steps_tree.yview)
        steps_scroll.grid(row=0, column=1, sticky="ns")
        self.steps_tree.configure(yscrollcommand=steps_scroll.set)

        step_controls = ttk.Frame(parent, style="Card.TFrame")
        step_controls.grid(row=3, column=0, sticky="ew", pady=(2, 0))
        step_controls.columnconfigure(5, weight=1)

        self.step_type_var = tk.StringVar(value=STEP_ORDER[0])
        ttk.Combobox(
            step_controls, textvariable=self.step_type_var, values=STEP_ORDER, width=15, state="readonly"
        ).grid(row=0, column=0, padx=4, pady=2)
        ttk.Button(step_controls, text="Add", style="Primary.TButton", command=self.add_step).grid(
            row=0, column=1, padx=4
        )
        ttk.Button(step_controls, text="Edit", style="Ghost.TButton", command=self.edit_step).grid(
            row=0, column=2, padx=4
        )
        ttk.Button(step_controls, text="Delete", style="Danger.TButton", command=self.delete_step).grid(
            row=0, column=3, padx=4
        )
        ttk.Button(step_controls, text="Up", style="Ghost.TButton", command=lambda: self.move_step(-1)).grid(
            row=0, column=4, padx=4
        )
        ttk.Button(step_controls, text="Down", style="Ghost.TButton", command=lambda: self.move_step(1)).grid(
            row=0, column=5, padx=4
        )
        ttk.Button(step_controls, text="Duplicate", style="Ghost.TButton", command=self.duplicate_step).grid(
            row=0, column=6, padx=4
        )

    def _build_settings(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        notebook = ttk.Notebook(parent)
        notebook.grid(row=0, column=0, sticky="nsew")
        notebook.configure(width=360)

        macro_tab = ttk.Frame(notebook, padding=10, style="Card.TFrame")
        record_tab = ttk.Frame(notebook, padding=10, style="Card.TFrame")
        app_tab = ttk.Frame(notebook, padding=10, style="Card.TFrame")
        notebook.add(macro_tab, text="Macro")
        notebook.add(record_tab, text="Recording")
        notebook.add(app_tab, text="App")

        macro_tab.columnconfigure(1, weight=1)

        ttk.Label(macro_tab, text="Name:").grid(row=0, column=0, sticky="w")
        ttk.Entry(macro_tab, textvariable=self.macro_name_var).grid(
            row=0, column=1, sticky="ew", pady=4
        )

        ttk.Label(macro_tab, text="Hotkey:").grid(row=1, column=0, sticky="w")
        ttk.Entry(macro_tab, textvariable=self.macro_hotkey_var).grid(
            row=1, column=1, sticky="ew", pady=4
        )

        ttk.Label(macro_tab, text="Schedule:").grid(row=2, column=0, sticky="w")
        ttk.Combobox(
            macro_tab,
            textvariable=self.schedule_type_var,
            values=["none", "interval", "daily"],
            state="readonly",
        ).grid(row=2, column=1, sticky="ew", pady=4)

        ttk.Label(macro_tab, text="Interval (min):").grid(row=3, column=0, sticky="w")
        ttk.Spinbox(
            macro_tab, from_=1, to=1440, textvariable=self.schedule_interval_var, width=8
        ).grid(row=3, column=1, sticky="w", pady=4)

        ttk.Label(macro_tab, text="Daily time (HH:MM):").grid(row=4, column=0, sticky="w")
        ttk.Entry(macro_tab, textvariable=self.schedule_time_var).grid(
            row=4, column=1, sticky="w", pady=4
        )

        ttk.Button(
            macro_tab, text="Apply Macro Settings", style="Primary.TButton", command=self.apply_macro_settings
        ).grid(
            row=5, column=0, columnspan=2, pady=8
        )

        record_tab.columnconfigure(1, weight=1)
        ttk.Checkbutton(
            record_tab, text="Capture mouse moves", variable=self.capture_moves_var
        ).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(
            record_tab, text="Capture clicks", variable=self.capture_clicks_var
        ).grid(row=1, column=0, sticky="w")
        ttk.Checkbutton(
            record_tab, text="Capture scroll", variable=self.capture_scroll_var
        ).grid(row=2, column=0, sticky="w")
        ttk.Checkbutton(
            record_tab, text="Capture keyboard", variable=self.capture_keys_var
        ).grid(row=3, column=0, sticky="w")

        ttk.Label(record_tab, text="Move min distance (px):").grid(row=4, column=0, sticky="w", pady=4)
        ttk.Spinbox(
            record_tab, from_=0, to=100, textvariable=self.move_min_dist_var, width=8
        ).grid(row=4, column=1, sticky="w")

        ttk.Label(record_tab, text="Move min interval (ms):").grid(row=5, column=0, sticky="w", pady=4)
        ttk.Spinbox(
            record_tab,
            from_=0,
            to=1000,
            textvariable=self.move_min_interval_var,
            width=8,
        ).grid(row=5, column=1, sticky="w")

        ttk.Label(record_tab, text="Anchor mode:").grid(row=6, column=0, sticky="w", pady=4)
        ttk.Combobox(
            record_tab,
            textvariable=self.anchor_mode_var,
            values=["screen", "window"],
            state="readonly",
        ).grid(row=6, column=1, sticky="w")

        ttk.Label(record_tab, text="Window title:").grid(row=7, column=0, sticky="w", pady=4)
        ttk.Entry(record_tab, textvariable=self.window_title_var).grid(
            row=7, column=1, sticky="ew"
        )
        ttk.Button(record_tab, text="Refresh windows", style="Ghost.TButton", command=self.refresh_windows).grid(
            row=8, column=0, columnspan=2, pady=6
        )

        app_tab.columnconfigure(1, weight=1)
        ttk.Label(app_tab, text="Record hotkey:").grid(row=0, column=0, sticky="w")
        ttk.Entry(app_tab, textvariable=self.app_hotkeys_vars["record"]).grid(
            row=0, column=1, sticky="ew"
        )
        ttk.Label(app_tab, text="Stop hotkey:").grid(row=1, column=0, sticky="w")
        ttk.Entry(app_tab, textvariable=self.app_hotkeys_vars["stop"]).grid(
            row=1, column=1, sticky="ew"
        )
        ttk.Label(app_tab, text="Play hotkey:").grid(row=2, column=0, sticky="w")
        ttk.Entry(app_tab, textvariable=self.app_hotkeys_vars["play"]).grid(
            row=2, column=1, sticky="ew"
        )
        ttk.Label(app_tab, text="Stop playback hotkey:").grid(row=3, column=0, sticky="w")
        ttk.Entry(app_tab, textvariable=self.app_hotkeys_vars["stop_playback"]).grid(
            row=3, column=1, sticky="ew"
        )
        ttk.Button(app_tab, text="Apply Hotkeys", style="Primary.TButton", command=self.apply_app_hotkeys).grid(
            row=4, column=0, columnspan=2, pady=8
        )
        ttk.Separator(app_tab, orient="horizontal").grid(row=5, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Label(app_tab, text="Theme:").grid(row=6, column=0, sticky="w")
        self.theme_combo = ttk.Combobox(
            app_tab,
            textvariable=self.theme_var,
            values=[label for _key, label in THEME_CHOICES],
            state="readonly",
        )
        self.theme_combo.grid(row=6, column=1, sticky="ew")
        self.theme_combo.bind("<<ComboboxSelected>>", lambda _event: self.apply_theme())
        ttk.Button(app_tab, text="Apply Theme", style="Ghost.TButton", command=self.apply_theme).grid(
            row=7, column=0, columnspan=2, pady=(8, 0)
        )
        self.dependency_hint_var = tk.StringVar(value="")
        ttk.Separator(app_tab, orient="horizontal").grid(row=8, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Label(app_tab, text="Diagnostics:", style="Muted.TLabel").grid(row=9, column=0, sticky="w")
        ttk.Label(
            app_tab,
            textvariable=self.dependency_hint_var,
            style="Muted.TLabel",
            justify="left",
            wraplength=320,
        ).grid(row=10, column=0, columnspan=2, sticky="w")
        self._update_dependency_hint()

    def _load_macros(self):
        self.macros.clear()
        self.macro_order = []
        profile_paths = ensure_profile_dirs(self.profile_var.get())
        for entry in os.listdir(profile_paths["macros"]):
            if not entry.endswith(".json"):
                continue
            path = os.path.join(profile_paths["macros"], entry)
            data = load_json(path, None)
            if not isinstance(data, dict):
                continue
            fallback = os.path.splitext(entry)[0]
            original = json.loads(json.dumps(data))
            macro = sanitize_macro(data, fallback_id=fallback, fallback_name=fallback)
            issues = validate_macro(macro)
            if issues:
                self.log(f'Macro "{fallback}" had validation issues: {", ".join(issues)}')
            macro_id = macro.get("id") or fallback
            if macro_id in self.macros:
                suffix = 2
                candidate = f"{macro_id}_{suffix}"
                while candidate in self.macros:
                    suffix += 1
                    candidate = f"{macro_id}_{suffix}"
                self.log(f'Duplicate macro id "{macro_id}" detected. Renamed to "{candidate}".')
                macro_id = candidate
            macro["id"] = macro_id
            self.macros[macro_id] = macro
            self.macro_order.append(macro_id)
            if macro != original:
                save_json(path, macro)
        self.macro_order.sort(key=lambda mid: self.macros[mid].get("name", mid).lower())
        self._refresh_macro_list()

    def _refresh_macro_list(self):
        self.macro_list.delete(0, "end")
        for macro_id in self.macro_order:
            macro = self.macros[macro_id]
            self.macro_list.insert("end", macro.get("name", macro_id))
        self.profile_combo["values"] = list_profiles()

    def _restore_last_macro(self):
        last_id = self.settings.get("last_macro_id")
        if last_id and last_id in self.macros:
            self._select_macro_by_id(last_id)
        elif self.macro_order:
            self._select_macro_by_id(self.macro_order[0])

    def _select_macro_by_id(self, macro_id):
        if macro_id not in self.macros:
            return
        self.current_macro_id = macro_id
        self.current_macro = self.macros[macro_id]
        self.dirty = False
        self._load_macro_into_ui()
        try:
            index = self.macro_order.index(macro_id)
            self.macro_list.selection_clear(0, "end")
            self.macro_list.selection_set(index)
            self.macro_list.activate(index)
        except ValueError:
            pass

    def _load_macro_into_ui(self):
        if not self.current_macro:
            return
        self.macro_name_var.set(self.current_macro.get("name", ""))
        self.macro_hotkey_var.set(self.current_macro.get("hotkey", ""))
        schedule = self.current_macro.get("schedule", {"type": "none"})
        self.schedule_type_var.set(schedule.get("type", "none"))
        self.schedule_interval_var.set(schedule.get("interval_minutes", 15))
        self.schedule_time_var.set(schedule.get("time", "09:00"))
        record_settings = self.current_macro.get("recording", {})
        self.anchor_mode_var.set(record_settings.get("anchor_mode", "screen"))
        self.window_title_var.set(record_settings.get("window_title", ""))
        self.playback_index = 0
        self._refresh_steps()

    def _refresh_steps(self):
        self.steps_tree.delete(*self.steps_tree.get_children())
        steps = []
        if self.current_macro:
            steps = self.current_macro.get("steps", [])
        for idx, step in enumerate(steps, start=1):
            self.steps_tree.insert(
                "", "end", iid=str(idx - 1), values=(idx, step.get("type", ""), format_step_summary(step))
            )
        self.count_var.set(f"{len(steps)} steps")

    def _highlight_step(self, index):
        iid = str(index)
        if iid in self.steps_tree.get_children():
            self.steps_tree.selection_set(iid)
            self.steps_tree.see(iid)

    def _refresh_status(self):
        if self.recording:
            elapsed = now() - self.recording_start if self.recording_start else 0
            self.state_var.set(f"Recording ({elapsed:.1f}s)")
        elif self.playing:
            self.state_var.set("Playing")
        else:
            self.state_var.set("Idle")
        self.root.after(200, self._refresh_status)

    def _on_macro_select(self, _event):
        selection = self.macro_list.curselection()
        if not selection:
            return
        index = selection[0]
        macro_id = self.macro_order[index]
        self._select_macro_by_id(macro_id)

    def _new_macro(self):
        name = simpledialog.askstring("New Macro", "Macro name:")
        if not name:
            return
        macro_id = safe_filename(name)
        suffix = 1
        while macro_id in self.macros:
            suffix += 1
            macro_id = f"{safe_filename(name)}_{suffix}"
        macro = build_new_macro(name, macro_id)
        self.macros[macro_id] = macro
        self.macro_order.append(macro_id)
        self.macro_order.sort(key=lambda mid: self.macros[mid].get("name", mid).lower())
        self._save_macro(macro)
        self._refresh_macro_list()
        self._select_macro_by_id(macro_id)
        self._apply_macro_hotkeys()
        self.log(f'Created macro "{name}".')

    def _rename_macro(self):
        if not self.current_macro:
            return
        name = simpledialog.askstring("Rename Macro", "New name:", initialvalue=self.current_macro.get("name"))
        if not name:
            return
        self.current_macro["name"] = name
        self._save_current_macro()
        self._refresh_macro_list()
        self.log(f'Renamed macro to "{name}".')

    def _duplicate_macro(self):
        if not self.current_macro:
            return
        base_name = self.current_macro.get("name", "macro")
        name = f"{base_name} Copy"
        macro_id = safe_filename(name)
        suffix = 1
        while macro_id in self.macros:
            suffix += 1
            macro_id = f"{safe_filename(name)}_{suffix}"
        clone = json.loads(json.dumps(self.current_macro))
        clone["id"] = macro_id
        clone["name"] = name
        clone["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        clone["updated_at"] = clone["created_at"]
        self.macros[macro_id] = clone
        self.macro_order.append(macro_id)
        self.macro_order.sort(key=lambda mid: self.macros[mid].get("name", mid).lower())
        self._save_macro(clone)
        self._refresh_macro_list()
        self._select_macro_by_id(macro_id)
        self._apply_macro_hotkeys()
        self.log(f'Duplicated macro "{name}".')

    def _delete_macro(self):
        if not self.current_macro:
            return
        name = self.current_macro.get("name", self.current_macro_id)
        if not messagebox.askyesno("Delete Macro", f'Delete "{name}"?'):
            return
        path = macro_path(self.profile_paths, self.current_macro_id)
        try:
            os.remove(path)
        except OSError:
            pass
        del self.macros[self.current_macro_id]
        self.macro_order = [mid for mid in self.macro_order if mid != self.current_macro_id]
        self.current_macro_id = ""
        self.current_macro = None
        self._refresh_macro_list()
        self._refresh_steps()
        self._apply_macro_hotkeys()
        self.log(f'Deleted macro "{name}".')

    def _import_macro(self):
        path = filedialog.askopenfilename(
            title="Import macro",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        data = load_json(path, None)
        if data is None:
            messagebox.showerror("Import failed", "Invalid JSON.")
            return
        name = os.path.splitext(os.path.basename(path))[0]
        macro_id = safe_filename(name)
        suffix = 1
        while macro_id in self.macros:
            suffix += 1
            macro_id = f"{safe_filename(name)}_{suffix}"
        if isinstance(data, dict) and data.get("version", 1) >= 2 and "steps" in data:
            macro = data
            macro["id"] = macro_id
            macro["name"] = data.get("name", name)
        else:
            events = []
            screen = pyautogui.size()
            if isinstance(data, dict) and "events" in data:
                events = data.get("events", [])
                screen = data.get("screen", screen)
            elif isinstance(data, list):
                events = data
            macro = build_new_macro(name, macro_id)
            macro["steps"] = events_to_steps(events, screen)
        macro = sanitize_macro(macro, fallback_id=macro_id, fallback_name=name)
        issues = validate_macro(macro)
        if issues:
            self.log(f'Imported macro "{name}" had validation issues: {", ".join(issues)}')
        self.macros[macro_id] = macro
        self.macro_order.append(macro_id)
        self.macro_order.sort(key=lambda mid: self.macros[mid].get("name", mid).lower())
        self._save_macro(macro)
        self._refresh_macro_list()
        self._select_macro_by_id(macro_id)
        self._apply_macro_hotkeys()
        self.log(f'Imported macro "{macro.get("name", name)}".')

    def _save_macro(self, macro):
        fallback_id = macro.get("id", "macro")
        fallback_name = macro.get("name", fallback_id)
        sanitized = sanitize_macro(macro, fallback_id=fallback_id, fallback_name=fallback_name)
        issues = validate_macro(sanitized)
        if issues:
            self.log(f'Save warning for "{fallback_name}": {", ".join(issues)}')
        macro.clear()
        macro.update(sanitized)
        macro["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        path = macro_path(self.profile_paths, macro["id"])
        save_json(path, macro)

    def _save_current_macro(self):
        if not self.current_macro:
            return
        self._save_macro(self.current_macro)
        self.dirty = False

    def _mark_dirty(self):
        self.dirty = True
        if self.auto_save_var.get():
            self._save_current_macro()

    def apply_macro_settings(self):
        if not self.current_macro:
            return
        self.current_macro["name"] = self.macro_name_var.get().strip() or self.current_macro["name"]
        self.current_macro["hotkey"] = self.macro_hotkey_var.get().strip()
        schedule_type = self.schedule_type_var.get()
        schedule = {"type": schedule_type}
        if schedule_type == "interval":
            try:
                schedule["interval_minutes"] = max(1, int(self.schedule_interval_var.get()))
            except (TypeError, ValueError):
                schedule["interval_minutes"] = 15
        elif schedule_type == "daily":
            schedule["time"] = self.schedule_time_var.get().strip()
        self.current_macro["schedule"] = schedule
        record_settings = self.current_macro.get("recording", {})
        record_settings["anchor_mode"] = self.anchor_mode_var.get()
        record_settings["window_title"] = self.window_title_var.get()
        self.current_macro["recording"] = record_settings
        self._mark_dirty()
        self._refresh_macro_list()
        self._apply_macro_hotkeys()
        self.log("Macro settings applied.")

    def apply_app_hotkeys(self):
        for key, var in self.app_hotkeys_vars.items():
            self.settings["app_hotkeys"][key] = var.get().strip()
        self._apply_app_hotkeys()
        self.log("App hotkeys updated.")

    def refresh_windows(self):
        if gw is None:
            messagebox.showinfo("Window list", "pygetwindow not available.")
            return
        titles = list_window_titles()
        if titles:
            self.window_title_var.set(titles[0])
        self.log("Window list refreshed.")

    def add_step(self):
        if not self.current_macro:
            return
        step_type = self.step_type_var.get()
        dialog = StepDialog(self.root, step_type, {}, self)
        if not dialog.result:
            return
        steps = self.current_macro.get("steps", [])
        index = self._selected_step_index()
        insert_at = index + 1 if index is not None else len(steps)
        steps.insert(insert_at, dialog.result)
        self._mark_dirty()
        self._refresh_steps()
        self.log(f"Added step {step_type}.")

    def edit_step(self):
        if not self.current_macro:
            return
        index = self._selected_step_index()
        if index is None:
            return
        steps = self.current_macro.get("steps", [])
        step = steps[index]
        dialog = StepDialog(self.root, step.get("type"), step, self)
        if not dialog.result:
            return
        steps[index] = dialog.result
        self._mark_dirty()
        self._refresh_steps()
        self.log("Step updated.")

    def delete_step(self):
        if not self.current_macro:
            return
        index = self._selected_step_index()
        if index is None:
            return
        steps = self.current_macro.get("steps", [])
        del steps[index]
        self._mark_dirty()
        self._refresh_steps()
        self.log("Step deleted.")

    def duplicate_step(self):
        if not self.current_macro:
            return
        index = self._selected_step_index()
        if index is None:
            return
        steps = self.current_macro.get("steps", [])
        clone = json.loads(json.dumps(steps[index]))
        steps.insert(index + 1, clone)
        self._mark_dirty()
        self._refresh_steps()
        self.log("Step duplicated.")

    def move_step(self, delta):
        if not self.current_macro:
            return
        index = self._selected_step_index()
        if index is None:
            return
        steps = self.current_macro.get("steps", [])
        new_index = index + delta
        if new_index < 0 or new_index >= len(steps):
            return
        steps[index], steps[new_index] = steps[new_index], steps[index]
        self._mark_dirty()
        self._refresh_steps()
        self._highlight_step(new_index)

    def _selected_step_index(self):
        selection = self.steps_tree.selection()
        if not selection:
            return None
        return int(selection[0])

    def _on_step_select(self, _event):
        pass

    def start_recording(self):
        if self.recording or self.playing:
            return
        if not self.current_macro:
            self.log("Create or select a macro first.")
            return
        self.recording = True
        self.recorded_events = []
        self.recording_start = now()
        self.last_move = None

        self.mouse_listener = mouse.Listener(
            on_move=self._on_move, on_click=self._on_click, on_scroll=self._on_scroll
        )
        self.keyboard_listener = keyboard.Listener(
            on_press=self._on_key_press, on_release=self._on_key_release
        )
        self.mouse_listener.start()
        self.keyboard_listener.start()
        self.log("Recording started.")

    def stop_recording(self):
        if not self.recording:
            return
        self.recording = False
        if self.mouse_listener is not None:
            self.mouse_listener.stop()
            self.mouse_listener = None
        if self.keyboard_listener is not None:
            self.keyboard_listener.stop()
            self.keyboard_listener = None

        steps = self._recorded_events_to_steps()
        if self.record_mode_var.get() == "replace":
            self.current_macro["steps"] = steps
        else:
            self.current_macro.setdefault("steps", []).extend(steps)
        screen = pyautogui.size()
        record_settings = self.current_macro.get("recording", {})
        record_settings["screen"] = {"width": screen.width, "height": screen.height}
        record_settings["anchor_mode"] = self.anchor_mode_var.get()
        record_settings["window_title"] = self.window_title_var.get()
        self.current_macro["recording"] = record_settings
        self._mark_dirty()
        self._refresh_steps()
        self.log(f"Recording stopped. Added {len(steps)} steps.")

    def _recorded_events_to_steps(self):
        steps = []
        events = list(self.recorded_events)
        if not events:
            return steps
        screen = pyautogui.size()
        width = screen.width
        height = screen.height
        last_t = 0.0
        for event in events:
            t = event.get("t", 0.0)
            dt = max(0.0, t - last_t)
            if dt > 0:
                steps.append({"type": "delay", "seconds": dt})
            last_t = t
            event_type = event.get("type")
            x = event.get("x")
            y = event.get("y")
            x_norm = None
            y_norm = None
            if width and height and isinstance(x, (int, float)) and isinstance(y, (int, float)):
                x_norm = x / width
                y_norm = y / height
            anchor_mode = self.anchor_mode_var.get()
            window_title = self.window_title_var.get()
            offset_x = 0
            offset_y = 0
            if anchor_mode == "window" and window_title:
                window = find_window_by_title(window_title)
                if window is None:
                    anchor_mode = "screen"
                else:
                    offset_x = int(x - window.left)
                    offset_y = int(y - window.top)
            if event_type == "move":
                steps.append(
                    {
                        "type": "move",
                        "x": x,
                        "y": y,
                        "x_norm": x_norm,
                        "y_norm": y_norm,
                        "anchor_mode": anchor_mode,
                        "window_title": window_title,
                        "offset_x": offset_x,
                        "offset_y": offset_y,
                    }
                )
            elif event_type == "click":
                action = "down" if event.get("pressed") else "up"
                steps.append(
                    {
                        "type": "click",
                        "x": x,
                        "y": y,
                        "x_norm": x_norm,
                        "y_norm": y_norm,
                        "button": event.get("button", "left"),
                        "action": action,
                        "clicks": 1,
                        "interval": 0.0,
                        "anchor_mode": anchor_mode,
                        "window_title": window_title,
                        "offset_x": offset_x,
                        "offset_y": offset_y,
                    }
                )
            elif event_type == "scroll":
                steps.append(
                    {
                        "type": "scroll",
                        "x": x,
                        "y": y,
                        "x_norm": x_norm,
                        "y_norm": y_norm,
                        "dx": event.get("dx", 0),
                        "dy": event.get("dy", 0),
                        "anchor_mode": anchor_mode,
                        "window_title": window_title,
                        "offset_x": offset_x,
                        "offset_y": offset_y,
                    }
                )
            elif event_type == "key":
                steps.append(
                    {
                        "type": "key",
                        "key": event.get("key", ""),
                        "action": "down" if event.get("pressed") else "up",
                    }
                )
        return steps

    def _on_move(self, x, y):
        if not self.recording or not self.capture_moves_var.get():
            return
        t = now() - self.recording_start
        min_dist = max(0, int(self.move_min_dist_var.get()))
        min_interval = max(0, int(self.move_min_interval_var.get())) / 1000.0
        if self.last_move is not None:
            lx, ly, lt = self.last_move
            if abs(x - lx) + abs(y - ly) < min_dist and (t - lt) < min_interval:
                return
        self.last_move = (x, y, t)
        self.recorded_events.append({"t": t, "type": "move", "x": x, "y": y})

    def _on_click(self, x, y, button, pressed):
        if not self.recording or not self.capture_clicks_var.get():
            return
        t = now() - self.recording_start
        self.recorded_events.append(
            {"t": t, "type": "click", "x": x, "y": y, "button": button.name, "pressed": pressed}
        )

    def _on_scroll(self, x, y, dx, dy):
        if not self.recording or not self.capture_scroll_var.get():
            return
        t = now() - self.recording_start
        self.recorded_events.append(
            {"t": t, "type": "scroll", "x": x, "y": y, "dx": dx, "dy": dy}
        )

    def _on_key_press(self, key):
        if not self.recording or not self.capture_keys_var.get():
            return
        normalized = self._normalize_key(key)
        if normalized is None:
            return
        t = now() - self.recording_start
        self.recorded_events.append({"t": t, "type": "key", "key": normalized, "pressed": True})

    def _on_key_release(self, key):
        if not self.recording or not self.capture_keys_var.get():
            return
        normalized = self._normalize_key(key)
        if normalized is None:
            return
        t = now() - self.recording_start
        self.recorded_events.append({"t": t, "type": "key", "key": normalized, "pressed": False})

    def _normalize_key(self, key):
        if isinstance(key, keyboard.KeyCode):
            if key.char is None:
                return None
            if key.char in ("\r", "\n"):
                return "enter"
            if key.char == "\t":
                return "tab"
            if key.char == "\b":
                return "backspace"
            if key.char == " ":
                return "space"
            normalized = key.char.lower()
        else:
            normalized = PYNPUT_TO_PYAUTOGUI.get(key)
        if normalized is None:
            return None
        if normalized in self.ignored_keys:
            return None
        return normalized

    def play_macro(self):
        if self.recording or self.playing:
            return
        if not self.current_macro:
            return
        steps = list(self.current_macro.get("steps", []))
        if not steps:
            self.log("No steps to play.")
            return
        speed = max(0.1, float(self.playback_speed_var.get()))
        loops = max(1, int(self.playback_loops_var.get()))

        self.playing = True
        self.stop_playback_event.clear()
        self.playback_index = 0
        thread = threading.Thread(
            target=self._playback_worker, args=(steps, speed, loops), daemon=True
        )
        thread.start()
        self.log(f"Playback started. Speed {speed:.1f}x, loops {loops}.")

    def play_next_step(self):
        if self.recording or self.playing or not self.current_macro:
            return
        steps = self.current_macro.get("steps", [])
        if self.playback_index >= len(steps):
            self.playback_index = 0
        self.playing = True
        self.stop_playback_event.clear()
        thread = threading.Thread(
            target=self._step_worker, args=(steps, self.playback_index), daemon=True
        )
        thread.start()

    def stop_playback(self):
        if not self.playing:
            return
        self.stop_playback_event.set()
        self.log("Stop requested.")

    def _step_worker(self, steps, index):
        reason = "Step done."
        try:
            if index < len(steps):
                self.ui_queue.put(("highlight", index))
                self._execute_step(steps, index, 1.0, [])
                self.playback_index = index + 1
            else:
                self.playback_index = 0
        except pyautogui.FailSafeException:
            reason = "Playback stopped by failsafe."
        except Exception as exc:
            reason = f"Playback error: {exc}"
        self.root.after(0, lambda: self._on_playback_done(reason))

    def _playback_worker(self, steps, speed, loops):
        reason = "Playback finished."
        try:
            for _ in range(loops):
                if self.stop_playback_event.is_set():
                    break
                loop_stack = []
                index = 0
                while index < len(steps):
                    if self.stop_playback_event.is_set():
                        break
                    self.ui_queue.put(("highlight", index))
                    result = self._execute_step(steps, index, speed, loop_stack)
                    if isinstance(result, int):
                        index = result
                    else:
                        index += 1
        except pyautogui.FailSafeException:
            reason = "Playback stopped by failsafe."
        except Exception as exc:
            reason = f"Playback error: {exc}"
        self.root.after(0, lambda: self._on_playback_done(reason))

    def _on_playback_done(self, reason):
        self.playing = False
        self.stop_playback_event.clear()
        self.state_var.set("Idle")
        self.log(reason)

    def _is_stop_requested(self):
        return self.stop_playback_event.is_set()

    def _wait_or_stop(self, seconds, granularity=0.1):
        remaining = max(0.0, float(seconds))
        chunk = max(0.01, float(granularity))
        while remaining > 0:
            wait_for = min(chunk, remaining)
            if self.stop_playback_event.wait(wait_for):
                return True
            remaining -= wait_for
        return self._is_stop_requested()

    def _execute_step(self, steps, index, speed, loop_stack):
        step = steps[index]
        step_type = step.get("type")
        if self._is_stop_requested():
            return None
        handled, result = self.step_registry.execute(
            step_type,
            steps=steps,
            index=index,
            step=step,
            speed=speed,
            loop_stack=loop_stack,
        )
        if handled:
            return result
        return None

    def _step_delay(self, steps, index, step, speed, loop_stack):
        del steps, index, loop_stack
        self._wait_or_stop(max(0.0, float(step.get("seconds", 0))) / speed)
        return None

    def _step_loop_begin(self, steps, index, step, speed, loop_stack):
        del steps, speed
        count = max(1, int(step.get("count", 1)))
        loop_stack.append({"start": index, "remaining": count})
        return None

    def _step_loop_end(self, steps, index, step, speed, loop_stack):
        del steps, index, step, speed
        if not loop_stack:
            self.log("Loop end without begin.")
            return None
        frame = loop_stack[-1]
        if frame["remaining"] > 1:
            frame["remaining"] -= 1
            return frame["start"] + 1
        loop_stack.pop()
        return None

    def _step_move(self, steps, index, step, speed, loop_stack):
        del steps, index, speed, loop_stack
        x, y = self._resolve_position(step)
        pyautogui.moveTo(x, y, duration=0)
        return None

    def _step_click(self, steps, index, step, speed, loop_stack):
        del steps, index, speed, loop_stack
        x, y = self._resolve_position(step)
        button = step.get("button", "left")
        action = step.get("action", "click")
        clicks = max(1, int(step.get("clicks", 1)))
        interval = float(step.get("interval", 0.0))
        if action == "click":
            pyautogui.click(x=x, y=y, clicks=clicks, interval=interval, button=button)
        elif action == "down":
            pyautogui.mouseDown(x=x, y=y, button=button)
        else:
            pyautogui.mouseUp(x=x, y=y, button=button)
        return None

    def _step_scroll(self, steps, index, step, speed, loop_stack):
        del steps, index, speed, loop_stack
        x, y = self._resolve_position(step)
        dx = int(step.get("dx", 0))
        dy = int(step.get("dy", 0))
        if dy:
            pyautogui.scroll(dy, x=x, y=y)
        if dx:
            pyautogui.hscroll(dx, x=x, y=y)
        return None

    def _step_key(self, steps, index, step, speed, loop_stack):
        del steps, index, speed, loop_stack
        key = step.get("key")
        action = step.get("action", "press")
        if not key:
            return None
        if action == "down":
            pyautogui.keyDown(key)
        elif action == "up":
            pyautogui.keyUp(key)
        else:
            pyautogui.press(key)
        return None

    def _step_text(self, steps, index, step, speed, loop_stack):
        del steps, index, speed, loop_stack
        text = step.get("text", "")
        interval = float(step.get("interval", 0.0))
        pyautogui.typewrite(text, interval=interval)
        return None

    def _step_hotkey(self, steps, index, step, speed, loop_stack):
        del steps, index, speed, loop_stack
        keys = hotkey_to_keys(step.get("keys", ""))
        if keys:
            pyautogui.hotkey(*keys)
        return None

    def _step_window_focus(self, steps, index, step, speed, loop_stack):
        del steps, speed, loop_stack
        window = self._wait_for_window(step.get("title"), float(step.get("timeout", 5.0)))
        if window is None:
            return self._handle_step_fail(step, index)
        activate_window(window)
        return None

    def _step_image_wait(self, steps, index, step, speed, loop_stack):
        del steps, speed, loop_stack
        location = self._wait_for_image(step, float(step.get("timeout", 5.0)))
        if location is None:
            return self._handle_step_fail(step, index, timeout_key="on_timeout")
        return None

    def _step_image_click(self, steps, index, step, speed, loop_stack):
        del steps, speed, loop_stack
        location = self._wait_for_image(step, float(step.get("timeout", 5.0)))
        if location is None:
            return self._handle_step_fail(step, index)
        center = pyautogui.center(location)
        x = center.x + int(step.get("offset_x", 0))
        y = center.y + int(step.get("offset_y", 0))
        button = step.get("button", "left")
        action = step.get("action", "click")
        clicks = max(1, int(step.get("clicks", 1)))
        if action == "click":
            pyautogui.click(x=x, y=y, clicks=clicks, button=button)
        elif action == "down":
            pyautogui.mouseDown(x=x, y=y, button=button)
        else:
            pyautogui.mouseUp(x=x, y=y, button=button)
        return None

    def _step_text_click(self, steps, index, step, speed, loop_stack):
        del steps, speed, loop_stack
        location = self._wait_for_text(step)
        if location is None:
            return self._handle_step_fail(step, index)
        x = location[0] + int(step.get("offset_x", 0))
        y = location[1] + int(step.get("offset_y", 0))
        pyautogui.click(x=x, y=y, button=step.get("button", "left"))
        return None

    def _handle_step_fail(self, step, index, timeout_key="on_fail"):
        action = step.get(timeout_key, step.get("on_fail", "stop"))
        if action == "continue":
            return None
        if action == "skip":
            skip = max(1, int(step.get("skip", 1)))
            return min(index + 1 + skip, len(self.current_macro.get("steps", [])))
        self.stop_playback_event.set()
        return None

    def _resolve_position(self, step):
        anchor_mode = step.get("anchor_mode", "screen")
        window_title = step.get("window_title", "")
        if anchor_mode == "window" and window_title:
            window = find_window_by_title(window_title)
            if window is not None:
                offset_x = int(step.get("offset_x", step.get("x", 0)))
                offset_y = int(step.get("offset_y", step.get("y", 0)))
                return window.left + offset_x, window.top + offset_y
        if self.use_normalized_var.get():
            x_norm = step.get("x_norm")
            y_norm = step.get("y_norm")
            if x_norm is not None and y_norm is not None:
                screen = pyautogui.size()
                return int(x_norm * screen.width), int(y_norm * screen.height)
        return int(step.get("x", 0)), int(step.get("y", 0))

    def _wait_for_image(self, step, timeout):
        image_path = self.resolve_asset_path(step.get("image", ""))
        if not image_path or not os.path.exists(image_path):
            self.log("Image not found on disk.")
            return None
        confidence = float(step.get("confidence", 0.9))
        grayscale = bool(step.get("grayscale", False))
        start = time.time()
        while True:
            if self._is_stop_requested():
                return None
            try:
                location = pyautogui.locateOnScreen(
                    image_path, confidence=confidence, grayscale=grayscale
                )
            except TypeError:
                location = pyautogui.locateOnScreen(image_path, grayscale=grayscale)
            except PYAUTOGUI_IMAGE_ERRORS:
                location = None
            if location:
                return location
            if timeout <= 0:
                return None
            if time.time() - start >= timeout:
                return None
            if self._wait_or_stop(0.2):
                return None

    def _wait_for_window(self, title, timeout):
        if not title:
            return None
        start = time.time()
        while True:
            if self._is_stop_requested():
                return None
            window = find_window_by_title(title)
            if window is not None:
                return window
            if timeout <= 0:
                return None
            if time.time() - start >= timeout:
                return None
            if self._wait_or_stop(0.3):
                return None

    def _wait_for_text(self, step):
        if pytesseract is None:
            self.log("OCR unavailable. Install pytesseract and Tesseract.")
            return None
        target = step.get("text", "")
        if not target:
            return None
        timeout = float(step.get("timeout", 5.0))
        min_conf = int(step.get("min_conf", 60))
        start = time.time()
        while True:
            if self._is_stop_requested():
                return None
            try:
                image = pyautogui.screenshot()
                data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
            except (OSError, RuntimeError):
                return None
            best = None
            target_lower = target.lower()
            for i, word in enumerate(data.get("text", [])):
                if not word:
                    continue
                if target_lower not in word.lower():
                    continue
                try:
                    conf = float(data["conf"][i])
                except (TypeError, ValueError, KeyError, IndexError):
                    conf = 0
                if conf < min_conf:
                    continue
                x = data["left"][i]
                y = data["top"][i]
                w = data["width"][i]
                h = data["height"][i]
                center = (x + w / 2, y + h / 2)
                if best is None or conf > best[0]:
                    best = (conf, center)
            if best:
                return best[1]
            if timeout <= 0:
                return None
            if time.time() - start >= timeout:
                return None
            if self._wait_or_stop(0.3):
                return None

    def resolve_asset_path(self, relative_path):
        if not relative_path:
            return ""
        if os.path.isabs(relative_path):
            return relative_path
        return os.path.join(self.profile_paths["base"], relative_path)

    def import_asset(self, source_path):
        if not source_path:
            return ""
        assets_dir = self.profile_paths["assets"]
        os.makedirs(assets_dir, exist_ok=True)
        filename = os.path.basename(source_path)
        dest = os.path.join(assets_dir, filename)
        if os.path.abspath(source_path) != os.path.abspath(dest):
            base, ext = os.path.splitext(filename)
            counter = 1
            while os.path.exists(dest):
                dest = os.path.join(assets_dir, f"{base}_{counter}{ext}")
                counter += 1
            shutil.copy2(source_path, dest)
        rel = os.path.relpath(dest, self.profile_paths["base"])
        return rel

    def capture_image(self):
        if Image is None or ImageTk is None:
            messagebox.showerror("Capture failed", "Pillow not available.")
            return ""
        screenshot = pyautogui.screenshot()
        overlay = tk.Toplevel(self.root)
        overlay.attributes("-fullscreen", True)
        overlay.attributes("-topmost", True)
        overlay.configure(cursor="crosshair")
        canvas = tk.Canvas(overlay, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        photo = ImageTk.PhotoImage(screenshot)
        canvas.create_image(0, 0, image=photo, anchor="nw")
        overlay.photo = photo

        selection = {"x1": 0, "y1": 0, "x2": 0, "y2": 0, "rect": None}

        def on_press(event):
            selection["x1"] = event.x
            selection["y1"] = event.y
            selection["x2"] = event.x
            selection["y2"] = event.y
            if selection["rect"]:
                canvas.delete(selection["rect"])
            selection["rect"] = canvas.create_rectangle(
                selection["x1"], selection["y1"], selection["x2"], selection["y2"], outline="red", width=2
            )

        def on_drag(event):
            selection["x2"] = event.x
            selection["y2"] = event.y
            canvas.coords(
                selection["rect"],
                selection["x1"],
                selection["y1"],
                selection["x2"],
                selection["y2"],
            )

        def on_release(_event):
            overlay.destroy()

        def on_cancel(_event):
            selection["x1"] = selection["y1"] = selection["x2"] = selection["y2"] = 0
            overlay.destroy()

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_drag)
        canvas.bind("<ButtonRelease-1>", on_release)
        overlay.bind("<Escape>", on_cancel)

        self.root.wait_window(overlay)

        x1, y1, x2, y2 = selection["x1"], selection["y1"], selection["x2"], selection["y2"]
        if x1 == x2 or y1 == y2:
            return ""
        left = min(x1, x2)
        top = min(y1, y2)
        right = max(x1, x2)
        bottom = max(y1, y2)
        cropped = screenshot.crop((left, top, right, bottom))
        filename = f"capture_{int(time.time())}.png"
        dest = os.path.join(self.profile_paths["assets"], filename)
        os.makedirs(self.profile_paths["assets"], exist_ok=True)
        cropped.save(dest)
        return os.path.relpath(dest, self.profile_paths["base"])

    def _apply_app_hotkeys(self):
        if self.app_hotkeys_handle is not None:
            try:
                self.app_hotkeys_handle.stop()
            except (AttributeError, OSError, RuntimeError):
                pass
        mapping = {}
        record_key = normalize_hotkey_string(self.settings["app_hotkeys"]["record"])
        stop_key = normalize_hotkey_string(self.settings["app_hotkeys"]["stop"])
        play_key = normalize_hotkey_string(self.settings["app_hotkeys"]["play"])
        stop_play_key = normalize_hotkey_string(self.settings["app_hotkeys"]["stop_playback"])
        if record_key:
            mapping[record_key] = lambda: self.root.after(0, self.start_recording)
        if stop_key:
            mapping[stop_key] = lambda: self.root.after(0, self.stop_recording)
        if play_key:
            mapping[play_key] = lambda: self.root.after(0, self.play_macro)
        if stop_play_key:
            mapping[stop_play_key] = lambda: self.root.after(0, self.stop_playback)
        if mapping:
            try:
                self.app_hotkeys_handle = keyboard.GlobalHotKeys(mapping)
                self.app_hotkeys_handle.start()
            except (ValueError, OSError, RuntimeError) as exc:
                self.log(f"Hotkey error: {exc}")
        self._update_ignored_keys()

    def _update_ignored_keys(self):
        ignored = set()
        for value in self.settings.get("app_hotkeys", {}).values():
            normalized = normalize_hotkey_string(value)
            if not normalized:
                continue
            parts = [p.strip() for p in normalized.split("+") if p.strip()]
            if len(parts) == 1:
                key = parts[0]
                if key.startswith("<") and key.endswith(">"):
                    key = key[1:-1]
                ignored.add(key.lower())
        self.ignored_keys = ignored

    def _apply_macro_hotkeys(self):
        if self.macro_hotkeys_handle is not None:
            try:
                self.macro_hotkeys_handle.stop()
            except (AttributeError, OSError, RuntimeError):
                pass
        mapping = {}
        for macro_id in self.macro_order:
            macro = self.macros.get(macro_id)
            hotkey = normalize_hotkey_string(macro.get("hotkey", ""))
            if not hotkey:
                continue
            if hotkey in mapping:
                continue
            mapping[hotkey] = lambda mid=macro_id: self.root.after(0, self.run_macro_by_id, mid)
        if mapping:
            try:
                self.macro_hotkeys_handle = keyboard.GlobalHotKeys(mapping)
                self.macro_hotkeys_handle.start()
            except (ValueError, OSError, RuntimeError) as exc:
                self.log(f"Macro hotkey error: {exc}")

    def run_macro_by_id(self, macro_id):
        if self.playing or self.recording:
            self.log("Macro skipped: already running.")
            return
        if macro_id not in self.macros:
            return
        self._select_macro_by_id(macro_id)
        self.play_macro()

    def _start_scheduler(self):
        thread = threading.Thread(target=self._scheduler_worker, daemon=True)
        thread.start()

    def _scheduler_worker(self):
        while not self.scheduler_stop_event.is_set():
            time.sleep(1.0)
            if self.playing or self.recording:
                continue
            now_epoch = time.time()
            now_struct = time.localtime(now_epoch)
            due_macro_ids = run_scheduler_tick(
                self.macro_order,
                self.macros,
                self.schedule_state,
                now_epoch=now_epoch,
                now_struct=now_struct,
            )
            for macro_id in due_macro_ids:
                self.root.after(0, self.run_macro_by_id, macro_id)

    def _create_profile(self):
        name = simpledialog.askstring("New Profile", "Profile name:")
        if not name:
            return
        profile_name = safe_filename(name)
        ensure_profile_dirs(profile_name)
        self.profile_var.set(profile_name)
        self._switch_profile()

    def _delete_profile(self):
        profile_name = self.profile_var.get()
        if profile_name == DEFAULT_PROFILE:
            messagebox.showinfo("Delete Profile", "Default profile cannot be deleted.")
            return
        if not messagebox.askyesno("Delete Profile", f'Delete profile "{profile_name}"?'):
            return
        path = os.path.join(PROFILES_DIR, profile_name)
        try:
            shutil.rmtree(path)
        except OSError:
            pass
        profiles = list_profiles()
        if not profiles:
            ensure_profile_dirs(DEFAULT_PROFILE)
            profiles = [DEFAULT_PROFILE]
        self.profile_var.set(profiles[0])
        self._switch_profile()

    def _switch_profile(self):
        self.profile_paths = ensure_profile_dirs(self.profile_var.get())
        self._load_macros()
        self._restore_last_macro()
        self._apply_macro_hotkeys()
        self.log(f'Switched to profile "{self.profile_var.get()}".')

    def _on_close(self):
        self.scheduler_stop_event.set()
        if self.app_hotkeys_handle is not None:
            try:
                self.app_hotkeys_handle.stop()
            except (AttributeError, OSError, RuntimeError):
                pass
        if self.macro_hotkeys_handle is not None:
            try:
                self.macro_hotkeys_handle.stop()
            except (AttributeError, OSError, RuntimeError):
                pass
        if self.recording:
            self.stop_recording()
        if self.playing:
            self.stop_playback()

        self.settings["last_profile"] = self.profile_var.get()
        self.settings["last_macro_id"] = self.current_macro_id
        self.settings["auto_save_macro"] = self.auto_save_var.get()
        self.settings["use_normalized_coords"] = self.use_normalized_var.get()
        self.settings["record_mode"] = self.record_mode_var.get()
        self.settings["theme"] = THEME_KEY_BY_LABEL.get(self.theme_var.get(), DEFAULT_THEME)
        for key, var in self.app_hotkeys_vars.items():
            self.settings["app_hotkeys"][key] = var.get().strip()

        save_json(SETTINGS_PATH, self.settings)
        self.root.destroy()


def main():
    root = tk.Tk()
    ttk.Style(root)
    app = MacroStudioApp(root)
    app.log("Macro Studio ready.")
    root.mainloop()


if __name__ == "__main__":
    main()
