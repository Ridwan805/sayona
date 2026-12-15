"""Mark-58-inspired Appearance customization overlay for Sayona OS.

AppearanceOverlay layout and live-customization pattern adapted from Mark LVIII
(gui/look.py) by FatihMakes, licensed under CC BY-NC 4.0
(https://creativecommons.org/licenses/by-nc/4.0/).
"""
import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QColorDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from . import theme


class _Swatch(QPushButton):
    def __init__(self, name, hx):
        super().__init__()
        self.hex = hx
        self.on = False
        self.setFixedSize(26, 26)
        self.setToolTip(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.hex)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(5, 5, 16, 16)
        if self.on or self.underMouse():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme.Palette.WHITE) if self.on else c, 1.5))
            p.drawEllipse(2, 2, 22, 22)


class _Seg(QWidget):
    picked = Signal(str)

    def __init__(self, options, current):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self._btns = {}
        for key, label in options:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(key == current)
            b.setFixedHeight(26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._select(k))
            row.addWidget(b, 1)
            self._btns[key] = b

    def _select(self, key):
        for k, b in self._btns.items():
            b.setChecked(k == key)
        self.picked.emit(key)


class AppearanceOverlay(QFrame):
    """Live appearance customization panel saved locally in Sayona's SQLite DB."""

    look_changed = Signal(str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AppearanceOverlay")
        self.setStyleSheet(
            f"#AppearanceOverlay {{ background: rgba(2, 11, 19, 240); border: 1px solid {theme.Palette.PRI}; border-radius: 4px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("APPEARANCE")
        t.setFont(theme.hud_font(13, bold=True))
        t.setStyleSheet(f"color: {theme.Palette.PRI}; letter-spacing: 3px;")
        head.addWidget(t)
        head.addStretch()
        done_btn = QPushButton("DONE")
        done_btn.setFixedSize(76, 26)
        done_btn.clicked.connect(self.closed.emit)
        head.addWidget(done_btn)
        lay.addLayout(head)

        sub = QLabel("Changes apply live across the HUD and persist locally.")
        sub.setStyleSheet(f"color: {theme.Palette.DIM}; font-size: 11px;")
        lay.addWidget(sub)

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 6, 0)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        rowi = [0]

        def add_row(label, widget):
            lb = QLabel(label)
            lb.setFont(theme.hud_font(9, bold=True))
            lb.setStyleSheet(f"color: {theme.Palette.TEXT};")
            grid.addWidget(lb, rowi[0], 0, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(widget, rowi[0], 1)
            rowi[0] += 1

        # Swatches + custom color wheel
        sw_box = QWidget()
        sw = QHBoxLayout(sw_box)
        sw.setContentsMargins(0, 0, 0, 0)
        sw.setSpacing(3)
        self._swatches = []
        for name, hx in theme.ACCENT_SWATCHES:
            s = _Swatch(name, hx)
            s.clicked.connect(lambda _=False, h=hx: self._pick_accent(h))
            sw.addWidget(s)
            self._swatches.append(s)
        custom_btn = QPushButton("CUSTOM…")
        custom_btn.setFixedHeight(26)
        custom_btn.clicked.connect(self._pick_custom_color)
        sw.addStretch()
        sw.addWidget(custom_btn)
        add_row("ACCENT", sw_box)
        self._mark_accent(theme.LOOK.get("accent", "#00BFFF"))

        def seg(key, options, label):
            s = _Seg(options, theme.LOOK.get(key))
            s.picked.connect(lambda v, k=key: self._set(k, v))
            add_row(label, s)

        seg("reactor", (("3d", "3D REACTOR"), ("arc", "ARC CORE")), "REACTOR")
        seg("backdrop", (("grid", "GRID"), ("hex", "HEX"), ("stars", "STARS"), ("plain", "PLAIN")), "BACKGROUND")
        seg("motion", (("full", "FULL"), ("calm", "CALM"), ("off", "REDUCED")), "MOTION")

        def slider(key, label):
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(0, 100)
            s.setValue(int(theme.LOOK.get(key, 75)))
            s.valueChanged.connect(lambda v, k=key: self._set(k, int(v), save=False))
            s.sliderReleased.connect(lambda k=key, w=s: self._set(k, int(w.value())))
            add_row(label, s)

        slider("glow", "GLOW INTENSITY")
        slider("glass", "TRANSPARENCY")

        # Panel visibility + Fullscreen toggle
        vis_box = QWidget()
        vis_grid = QGridLayout(vis_box)
        vis_grid.setContentsMargins(0, 0, 0, 0)
        vis_grid.setSpacing(4)
        for idx, (mkey, mlabel) in enumerate((
            ("diag", "DIAG"), ("cpu", "CPU"), ("mem", "MEMORY"), ("net", "NETWORK"),
            ("env", "WEATHER"), ("apps", "APPS"), ("intel", "INTEL"), ("ops", "TASKS"),
        )):
            b = QPushButton(mlabel)
            b.setCheckable(True)
            b.setChecked(theme.LOOK.module_on(mkey))
            b.setFixedHeight(24)
            b.toggled.connect(lambda on, k=mkey: self._set_module(k, on))
            vis_grid.addWidget(b, idx // 4, idx % 4)
        add_row("PANELS", vis_box)

        fs_btn = QPushButton("TOGGLE FULLSCREEN")
        fs_btn.setCheckable(True)
        fs_btn.setChecked(bool(theme.LOOK.get("fullscreen", False)))
        fs_btn.toggled.connect(lambda on: self._set("fullscreen", bool(on)))
        add_row("WINDOW", fs_btn)

        bl.addLayout(grid)
        reset_btn = QPushButton("RESET TO DEFAULT")
        reset_btn.clicked.connect(self._reset)
        bl.addWidget(reset_btn, 0, Qt.AlignmentFlag.AlignLeft)
        bl.addStretch()

        sc = QScrollArea()
        sc.setWidget(body)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        sc.viewport().setStyleSheet("background: transparent;")
        lay.addWidget(sc, 1)

    def _set(self, key, val, save=True):
        theme.LOOK.set_value(key, val, save=save)
        self.look_changed.emit(key)

    def _set_module(self, name, on):
        mods = dict(theme.LOOK.get("modules") or {})
        mods[name] = bool(on)
        self._set("modules", mods)

    def _pick_accent(self, hx):
        self._mark_accent(hx)
        self._set("accent", hx)

    def _pick_custom_color(self):
        col = QColorDialog.getColor(QColor(theme.LOOK.get("accent", "#00BFFF")), self, "Select HUD Accent")
        if col.isValid():
            self._pick_accent(col.name())

    def _mark_accent(self, hx):
        for s in self._swatches:
            s.on = s.hex.lower() == str(hx or "").lower()
            s.update()

    def _reset(self):
        defaults = json.loads(json.dumps(theme.LOOK_DEFAULTS))
        for k, v in defaults.items():
            theme.LOOK.set_value(k, v, save=(k == "fullscreen"))
        self._mark_accent(defaults["accent"])
        self.look_changed.emit("*")
        self.closed.emit()
