"""Angled/clipped holographic diagnostic panels, segmented bars, and mini rings."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme


class ChamferPanel(QWidget):
    """Translucent diagnostic HUD panel with angled corners and dynamic accent ticks."""

    def __init__(self, title, on_expand=None, chamfer=10):
        super().__init__()
        self.chamfer = chamfer
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)

        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(12, 9, 12, 10)
        self.box.setSpacing(5)

        head = QHBoxLayout()
        head.setSpacing(6)
        self._dot = QLabel("◆")
        self._dot.setStyleSheet(f"color: {theme.Palette.PRI}; font-size: 9px;")
        head.addWidget(self._dot)

        self.title_label = QLabel(title.upper())
        self.title_label.setFont(theme.hud_font(9, bold=True))
        self.title_label.setStyleSheet(f"color: {theme.Palette.BRIGHT}; letter-spacing: 1.4px;")
        head.addWidget(self.title_label, 1)

        if on_expand is not None:
            btn = QPushButton("OPEN")
            btn.setFixedHeight(19)
            btn.setStyleSheet(
                f"QPushButton {{ background: rgba(0, 140, 255, 35); color: {theme.Palette.BRIGHT}; "
                f"border: 1px solid {theme.Palette.BORDER}; padding: 0px 7px; font-size: 9px; border-radius: 2px; }}"
                f"QPushButton:hover {{ border-color: {theme.Palette.PRI}; color: {theme.Palette.WHITE}; }}"
            )
            btn.clicked.connect(on_expand)
            head.addWidget(btn)
        self.box.addLayout(head)

    def refresh_palette(self):
        self._dot.setStyleSheet(f"color: {theme.Palette.PRI}; font-size: 9px;")
        self.title_label.setStyleSheet(f"color: {theme.Palette.BRIGHT}; letter-spacing: 1.4px;")
        self.update()

    def set_illumination(self, alpha):
        self._opacity.setOpacity(max(0.0, min(1.0, alpha)))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, c = self.width() - 1, self.height() - 1, self.chamfer
        path = QPainterPath()
        path.moveTo(c, 1)
        path.lineTo(w - c, 1)
        path.lineTo(w, c)
        path.lineTo(w, h - c)
        path.lineTo(w - c, h)
        path.lineTo(c, h)
        path.lineTo(1, h - c)
        path.lineTo(1, c)
        path.closeSubpath()

        p.fillPath(path, theme.panel_bg_color())
        p.setPen(QPen(QColor(theme.Palette.BORDER), 1.1))
        p.drawPath(path)

        p.setPen(QPen(QColor(theme.Palette.PRI), 1.6))
        p.drawLine(c, 1, c + 14, 1)
        p.drawLine(1, c, 1, c + 12)
        p.drawLine(w - c - 14, h, w - c, h)
        p.drawLine(w, h - c - 12, w, h - c)

        sep = QColor(theme.Palette.BORDER)
        sep.setAlpha(170)
        p.setPen(QPen(sep, 1.0))
        p.drawLine(10, 28, w - 10, 28)


class SegmentedBar(QWidget):
    """Thin horizontal glowing segmented progress bar."""

    def __init__(self, segments=18, accent=None):
        super().__init__()
        self.segments = segments
        self.value = 0.0
        self.accent = QColor(accent or theme.Palette.PRI)
        self.setFixedHeight(8)

    def set_value(self, ratio, accent=None):
        self.value = max(0.0, min(1.0, float(ratio)))
        self.accent = QColor(accent or theme.Palette.PRI)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        gap = 2.0
        seg_w = max(2.0, (self.width() - gap * (self.segments - 1)) / self.segments)
        lit = int(round(self.value * self.segments))
        off = QColor(theme.Palette.BORDER)
        off.setAlpha(110)
        for i in range(self.segments):
            x = i * (seg_w + gap)
            p.fillRect(QRectF(x, 1, seg_w, self.height() - 2), self.accent if i < lit else off)


class MiniRing(QWidget):
    """Small circular holographic indicator for health or task completion."""

    def __init__(self, label="", value=0.0, accent=None, size=56):
        super().__init__()
        self.label = label
        self.value = max(0.0, min(1.0, value))
        self.accent = QColor(accent or theme.Palette.PRI)
        self.text = "--"
        self.setFixedSize(size, size)

    def set_progress(self, value, text, accent=None):
        self.value = max(0.0, min(1.0, float(value)))
        self.text = text
        self.accent = QColor(accent or theme.Palette.PRI)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        r = min(cx, cy) - 6
        rect = QRectF(cx - r, cy - r, r * 2, r * 2)
        track = QColor(theme.Palette.BORDER)
        track.setAlpha(160)
        p.setPen(QPen(track, 3.5))
        p.drawEllipse(rect)
        p.setPen(QPen(self.accent, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 90 * 16, -int(self.value * 360 * 16))
        p.setPen(QColor(theme.Palette.WHITE))
        p.setFont(theme.hud_font(8, bold=True))
        p.drawText(QRectF(0, cy - 8, self.width(), 16), Qt.AlignmentFlag.AlignCenter, self.text)
