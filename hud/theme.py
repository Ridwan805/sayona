"""Sayona OS futuristic HUD color system, typography, and accent-linked palette.

Color-shift logic adapted from Mark LVIII (gui/theme.py) by FatihMakes,
licensed under CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/).
"""
import colorsys
import json

from PySide6.QtGui import QColor, QFont, QFontDatabase

BG_BLACK = "#000306"
BG_SECONDARY = "#020B13"
BG_NAVY = "#041525"
PANEL_BG = QColor(3, 17, 28, 204)
CYAN_PRIMARY = "#00BFFF"
ELECTRIC_BLUE = "#008CFF"
CYAN_BRIGHT = "#55DFFF"
CORE_WHITE = "#E8FCFF"
TEXT_PRIMARY = "#83D9FF"
TEXT_SECONDARY = "#3889B8"
PANEL_BORDER = "#123B58"
ACTIVE_GREEN = "#00FFD0"
WARNING_AMBER = "#FFB347"
MUTED_RED = "#FF405C"


class Palette:
    BG = BG_BLACK
    BG2 = BG_SECONDARY
    NAVY = BG_NAVY
    PRI = CYAN_PRIMARY
    ELEC = ELECTRIC_BLUE
    BRIGHT = CYAN_BRIGHT
    WHITE = CORE_WHITE
    TEXT = TEXT_PRIMARY
    DIM = TEXT_SECONDARY
    BORDER = PANEL_BORDER
    GREEN = ACTIVE_GREEN
    AMBER = WARNING_AMBER
    RED = MUTED_RED


_HUE_KEYS = ("BG", "BG2", "NAVY", "PRI", "ELEC", "BRIGHT", "WHITE", "TEXT", "DIM", "BORDER")
_DEFAULTS = {k: getattr(Palette, k) for k in _HUE_KEYS}

ACCENT_SWATCHES = (
    ("Cyan", "#00BFFF"),
    ("Electric", "#008CFF"),
    ("Emerald", "#00FFD0"),
    ("Amber", "#FFB347"),
    ("Crimson", "#FF405C"),
    ("Violet", "#A78BFA"),
    ("Ice", "#93C5FD"),
)

LOOK_DEFAULTS = {
    "accent": "#00BFFF",
    "reactor": "3d",      # "3d" | "arc"
    "backdrop": "grid",   # "grid" | "hex" | "stars" | "plain"
    "motion": "full",     # "full" | "calm" | "off"
    "glow": 75,           # 0..100
    "glass": 80,          # 0..100
    "fullscreen": False,
    "modules": {
        "diag": True, "cpu": True, "mem": True, "net": True, "env": True,
        "apps": True, "intel": True, "ops": True,
    },
}


class LookState(dict):
    """Live appearance dictionary persisted to Sayona's SQLite preferences."""

    def __init__(self):
        super().__init__(json.loads(json.dumps(LOOK_DEFAULTS)))
        self._db = None
        self._listeners = []

    def bind_db(self, db):
        self._db = db
        try:
            row = db.execute("SELECT value FROM preferences WHERE key='hud_look'").fetchone()
            if row and row[0]:
                loaded = json.loads(row[0])
                for k, v in loaded.items():
                    if k == "modules" and isinstance(v, dict):
                        self["modules"].update(v)
                    else:
                        self[k] = v
        except Exception:
            pass
        apply_ui_accent(self.get("accent", "#00BFFF"))

    def set_value(self, key, value, save=True):
        self[key] = value
        if key == "accent":
            apply_ui_accent(value)
        if save and self._db is not None:
            try:
                with self._db:
                    self._db.execute("INSERT OR REPLACE INTO preferences VALUES ('hud_look', ?)", (json.dumps(dict(self)),))
            except Exception:
                pass
        for fn in list(self._listeners):
            try:
                fn(key)
            except Exception:
                pass

    def on_change(self, fn):
        self._listeners.append(fn)

    @property
    def motion_scale(self):
        return {"full": 1.0, "calm": 0.4, "off": 0.0}.get(self.get("motion", "full"), 1.0)

    @property
    def glow_scale(self):
        return max(0.0, min(1.5, int(self.get("glow", 75)) / 75.0))

    @property
    def glass_alpha(self):
        return int(40 + (max(0, min(100, int(self.get("glass", 80)))) / 100.0) * 190)

    def module_on(self, name):
        return bool((self.get("modules") or {}).get(name, True))


LOOK = LookState()


def apply_ui_accent(accent_hex):
    """Shift hue of all accent-linked HUD colors while preserving contrast."""
    hx = (accent_hex or "").strip()
    if not (hx.startswith("#") and len(hx) == 7):
        return False
    try:
        int(hx[1:], 16)
    except ValueError:
        return False

    def _hsv(val):
        return colorsys.rgb_to_hsv(int(val[1:3], 16) / 255, int(val[3:5], 16) / 255, int(val[5:7], 16) / 255)

    base_h = _hsv(_DEFAULTS["PRI"])[0]
    acc_h, acc_s, _ = _hsv(hx)
    dh = acc_h - base_h
    grey = acc_s < 0.08
    for key, hex0 in _DEFAULTS.items():
        h, s, v = _hsv(hex0)
        if grey:
            s *= 0.15
        r, g, b = colorsys.hsv_to_rgb((h + dh) % 1.0, s, v)
        setattr(Palette, key, "#{:02x}{:02x}{:02x}".format(int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5)))
    return True


def panel_bg_color():
    c = QColor(Palette.BG2)
    c.setAlpha(LOOK.glass_alpha)
    return c


def hud_font_family():
    available = set(QFontDatabase.families())
    for name in ("Orbitron", "Rajdhani", "Bahnschrift", "Segoe UI"):
        if name in available:
            return name
    return "Segoe UI"


def hud_font(size=10, bold=False):
    font = QFont(hud_font_family(), size)
    if bold:
        font.setWeight(QFont.Weight.Bold)
    return font


def build_hud_qss():
    return f"""
QWidget#sayona {{
    background: {Palette.BG};
    color: {Palette.TEXT};
    font-family: "Bahnschrift", "Segoe UI";
    font-size: 13px;
}}
QLabel {{ color: {Palette.TEXT}; background: transparent; }}
QLabel#muted {{ color: {Palette.DIM}; }}
QLabel#title {{ color: {Palette.WHITE}; font-size: 20px; font-weight: 700; letter-spacing: 2px; }}
QLabel#sectionHeading {{ color: {Palette.BRIGHT}; font-size: 13px; font-weight: 700; letter-spacing: 1.5px; }}
QLabel#brand {{ color: {Palette.WHITE}; font-size: 18px; font-weight: 700; letter-spacing: 4px; }}
QLabel#accent {{ color: {Palette.PRI}; font-size: 12px; }}
QLineEdit, QDateEdit, QTimeEdit, QComboBox {{
    background: rgba(2, 11, 19, 220);
    color: {Palette.WHITE};
    border: 1px solid {Palette.BORDER};
    border-radius: 3px;
    padding: 6px 10px;
}}
QLineEdit:focus, QComboBox:focus {{
    border: 1px solid {Palette.PRI};
}}
QComboBox QAbstractItemView {{
    background: {Palette.BG2};
    color: {Palette.WHITE};
    selection-background-color: {Palette.NAVY};
    border: 1px solid {Palette.PRI};
}}
QPushButton {{
    background: rgba(4, 21, 37, 200);
    color: {Palette.TEXT};
    border: 1px solid {Palette.BORDER};
    border-radius: 3px;
    padding: 5px 11px;
    font-size: 11px;
}}
QPushButton:hover {{
    border: 1px solid {Palette.PRI};
    color: {Palette.WHITE};
    background: rgba(0, 140, 255, 45);
}}
QPushButton:checked {{
    border: 1px solid {Palette.BRIGHT};
    background: rgba(0, 191, 255, 60);
    color: {Palette.WHITE};
}}
QPushButton#micMute:checked {{
    border: 1px solid {Palette.RED};
    background: rgba(255, 64, 92, 50);
    color: #ffd0d8;
}}
QListWidget {{
    background: rgba(2, 11, 19, 190);
    color: {Palette.TEXT};
    border: 1px solid {Palette.BORDER};
    border-radius: 3px;
}}
QListWidget::item {{
    padding: 6px 8px;
    border-bottom: 1px solid rgba(18, 59, 88, 90);
}}
QListWidget::item:selected {{
    background: rgba(0, 191, 255, 45);
    color: {Palette.WHITE};
}}
QScrollBar:vertical {{
    width: 8px;
    background: {Palette.BG2};
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {Palette.BORDER};
    min-height: 24px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:hover {{ background: {Palette.PRI}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QCheckBox {{ color: {Palette.TEXT}; spacing: 8px; }}
"""


HUD_QSS = build_hud_qss()
