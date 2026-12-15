"""Circular futuristic bottom dock buttons with custom monochrome cyan line icons.

Circular DockButton design adapted from Mark LVIII (gui/look.py) by FatihMakes,
licensed under CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/).
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import theme


def line_icon(kind, color=None):
    pix = QPixmap(24, 24)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color or theme.Palette.BRIGHT), 1.5, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if kind == "home":
        p.drawPolygon([QPointF(12, 4), QPointF(20, 11), QPointF(18, 11), QPointF(18, 19), QPointF(6, 19), QPointF(6, 11), QPointF(4, 11)])
    elif kind == "news":
        p.drawRect(5, 5, 14, 14)
        p.drawLine(8, 9, 16, 9)
        p.drawLine(8, 13, 16, 13)
        p.drawLine(8, 16, 13, 16)
    elif kind == "sports":
        p.drawEllipse(QPointF(12, 12), 7.5, 7.5)
        p.drawLine(7, 7, 17, 17)
        p.drawLine(17, 7, 7, 17)
    elif kind == "tasks":
        p.drawRect(5, 5, 14, 14)
        p.drawLine(8, 12, 11, 15)
        p.drawLine(11, 15, 16, 9)
    elif kind == "apps":
        for x in (6, 13):
            for y in (6, 13):
                p.drawRect(x, y, 5, 5)
    elif kind == "pc":
        p.drawRect(4, 5, 16, 11)
        p.drawLine(9, 19, 15, 19)
        p.drawLine(12, 16, 12, 19)
    elif kind == "history":
        p.drawRoundedRect(4, 5, 16, 12, 2, 2)
        p.drawLine(8, 17, 6, 20)
        p.drawLine(8, 10, 16, 10)
    elif kind == "mic":
        p.drawRoundedRect(9, 4, 6, 10, 3, 3)
        p.drawArc(QRectF(7, 8, 10, 9), 180 * 16, 180 * 16)
        p.drawLine(12, 17, 12, 20)
    elif kind == "music":
        p.drawEllipse(QPointF(8, 17), 2.5, 2.0)
        p.drawEllipse(QPointF(16, 15), 2.5, 2.0)
        p.drawLine(10.5, 17, 10.5, 7)
        p.drawLine(18.5, 15, 18.5, 5)
        p.drawLine(10.5, 7, 18.5, 5)
    elif kind == "settings":
        p.drawEllipse(QPointF(12, 12), 4.0, 4.0)
        p.drawEllipse(QPointF(12, 12), 7.5, 7.5)
    elif kind == "appearance":
        p.drawEllipse(QPointF(12, 12), 7.5, 7.5)
        p.drawEllipse(QPointF(9.5, 10), 1.4, 1.4)
        p.drawEllipse(QPointF(14.5, 10), 1.4, 1.4)
        p.drawEllipse(QPointF(12, 15), 1.8, 1.8)
    elif kind == "power":
        p.drawArc(QRectF(6, 6, 12, 12), 125 * 16, 290 * 16)
        p.drawLine(12, 4, 12, 11)
    p.end()
    return QIcon(pix)


class DockButton(QPushButton):
    """Circular futuristic icon button with cyan hover glow and active ring."""

    def __init__(self, kind, title, tip):
        super().__init__()
        self.kind = kind
        self.setCheckable(True)
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{title} — {tip}")

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = self.isChecked()
        hovered = self.underMouse()
        pri = QColor(theme.Palette.RED if (self.kind == "mic" and active) else theme.Palette.PRI)
        bg = QColor(theme.Palette.BG2)
        bg.setAlpha(215 if (active or hovered) else 165)
        p.setBrush(bg)
        border = QColor(pri)
        border.setAlpha(235 if active else (180 if hovered else 85))
        p.setPen(QPen(border, 1.8 if active else 1.1))
        p.drawEllipse(QRectF(2, 2, 32, 32))
        if active or hovered:
            inner = QColor(pri)
            inner.setAlpha(42 if active else 24)
            p.setBrush(inner)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(4, 4, 28, 28))
        ico = line_icon(self.kind, pri.name() if (active or hovered) else theme.Palette.BRIGHT)
        ico.paint(p, 6, 6, 24, 24)


class BottomNavStrip(QWidget):
    """Circular futuristic dock across the bottom of the HUD."""

    ITEMS = (
        ("mic", "Microphone", "Mute or unmute microphone (Ctrl+Shift+M)"),
        ("history", "Conversation", "Expand or collapse conversation transcript"),
        ("news", "News", "World & breaking news overlay"),
        ("sports", "Sports", "Live scores & fixtures overlay"),
        ("tasks", "Reminders", "Tasks & reminders overlay"),
        ("apps", "Applications", "Installed applications & launcher"),
        ("pc", "System Monitoring", "PC diagnostics & activity overlay"),
        ("music", "Music", "Spotify & music controls"),
        ("settings", "Settings", "System & voice settings overlay"),
        ("appearance", "Appearance", "Customize accent, 3D reactor, backdrop & glass"),
        ("power", "Power", "Minimize, tray or quit menu"),
    )

    def __init__(self, callbacks):
        super().__init__()
        self.buttons = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 2, 10, 2)
        row.setSpacing(10)
        row.addStretch(1)
        for key, title, tip in self.ITEMS:
            btn = DockButton(key, title, tip)
            if key in callbacks:
                btn.clicked.connect(callbacks[key])
            row.addWidget(btn)
            self.buttons[key] = btn
        row.addStretch(1)

    def set_active(self, active_key):
        for key in ("news", "sports", "tasks", "pc", "settings", "appearance"):
            if key in self.buttons:
                self.buttons[key].setChecked(key == active_key)
