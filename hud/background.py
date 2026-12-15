"""Cached holographic HUD backdrop with selectable grid, hex, stars, or plain styles.

Backdrop rendering adapted from Mark LVIII (gui/look.py) by FatihMakes,
licensed under CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/).
"""
import math
import random

from PySide6.QtCore import QLineF, QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient

from . import theme


class HudBackgroundMixin:
    """Mixin providing a cached, accent-aware holographic backdrop and drifting particles."""

    def init_hud_background(self):
        self._bg_cache = None
        self._bg_key = None
        self._bg_fade = 1.0
        rng = random.Random(42)
        self._particles = [
            [rng.uniform(0.05, 0.95), rng.uniform(0.08, 0.92),
             rng.uniform(-0.0004, 0.0004), rng.uniform(-0.0005, 0.0005),
             rng.uniform(1.0, 2.2), rng.randint(45, 130)]
            for _ in range(22)
        ]
        self._bg_timer = QTimer(self)
        self._bg_timer.timeout.connect(self._step_particles)
        self._bg_timer.start(45)

    def _step_particles(self):
        if self.isMinimized() or not self.isVisible() or theme.LOOK.motion_scale == 0.0:
            return
        scale = theme.LOOK.motion_scale
        for pt in self._particles:
            pt[0] = (pt[0] + pt[2] * scale) % 1.0
            pt[1] = (pt[1] + pt[3] * scale) % 1.0
        self.update()

    def _build_bg_cache(self, w, h, dpr):
        pix = QPixmap(max(1, int(w * dpr)), max(1, int(h * dpr)))
        pix.setDevicePixelRatio(dpr)
        pix.fill(QColor(theme.Palette.BG))
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pri = QColor(theme.Palette.PRI)
        glow_s = theme.LOOK.glow_scale
        grad = QRadialGradient(w * 0.5, h * 0.45, max(w, h) * 0.68)
        c_center = QColor(pri)
        c_center.setAlphaF(min(0.20, 0.10 * glow_s))
        c_mid = QColor(theme.Palette.NAVY)
        c_mid.setAlphaF(0.75)
        grad.setColorAt(0.0, c_center)
        grad.setColorAt(0.45, c_mid)
        grad.setColorAt(1.0, QColor(theme.Palette.BG))
        p.fillRect(0, 0, w, h, grad)

        kind = theme.LOOK.get("backdrop", "grid")
        if kind == "grid":
            step = 32
            for x in range(0, w, step):
                major = (x // step) % 4 == 0
                c = QColor(pri)
                c.setAlphaF(0.07 if major else 0.03)
                p.setPen(QPen(c, 1))
                p.drawLine(x, 0, x, h)
            for y in range(0, h, step):
                major = (y // step) % 4 == 0
                c = QColor(pri)
                c.setAlphaF(0.07 if major else 0.03)
                p.setPen(QPen(c, 1))
                p.drawLine(0, y, w, y)
            cross = QColor(pri)
            cross.setAlphaF(0.20)
            p.setPen(QPen(cross, 1))
            for x in range(0, w, step * 4):
                for y in range(0, h, step * 4):
                    p.drawLine(x - 3, y, x + 3, y)
                    p.drawLine(x, y - 3, x, y + 3)
        elif kind == "hex":
            s = 22.0
            hh = s * math.sqrt(3)
            c = QColor(pri)
            c.setAlphaF(0.055)
            p.setPen(QPen(c, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            row = 0
            y = -hh
            while y < h + hh:
                x = -s * 1.5 + (s * 1.5 if row % 2 else 0)
                while x < w + s * 3:
                    p.drawPolygon(QPolygonF([
                        QPointF(x + s * math.cos(math.radians(a)), y + s * math.sin(math.radians(a)))
                        for a in range(0, 360, 60)
                    ]))
                    x += s * 3
                y += hh / 2
                row += 1
        elif kind == "stars":
            rnd = random.Random(58)
            p.setPen(Qt.PenStyle.NoPen)
            for _ in range(max(40, int(w * h / 2600))):
                c = QColor(pri)
                c.setAlphaF(rnd.uniform(0.08, 0.35))
                p.setBrush(c)
                p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)), rnd.uniform(0.8, 1.8), rnd.uniform(0.8, 1.8))

        # Technical connector lines radiating from reactor center
        cx, cy = w * 0.5, h * 0.45
        conn = QColor(theme.Palette.BORDER)
        conn.setAlpha(140)
        p.setPen(QPen(conn, 1.0))
        for dx, dy in ((-0.26, -0.18), (-0.26, 0.16), (0.26, -0.18), (0.26, 0.16)):
            x2, y2 = cx + w * dx, cy + h * dy
            mid_x = cx + w * (dx * 0.55)
            p.drawLine(QPointF(cx, cy), QPointF(mid_x, y2))
            p.drawLine(QPointF(mid_x, y2), QPointF(x2, y2))

        p.setPen(QPen(QColor(theme.Palette.BORDER), 1.4))
        p.drawRect(1, 1, w - 2, h - 2)
        p.setPen(QPen(pri, 2.0))
        for x, y, sx, sy in ((2, 2, 1, 1), (w - 2, 2, -1, 1), (2, h - 2, 1, -1), (w - 2, h - 2, -1, -1)):
            p.drawLine(x, y, x + 22 * sx, y)
            p.drawLine(x, y, x, y + 22 * sy)
        p.end()
        self._bg_cache = pix

    def paint_hud_background(self, painter):
        w, h = max(1, self.width()), max(1, self.height())
        dpr = float(self.devicePixelRatioF() or 1.0)
        key = (w, h, dpr, theme.Palette.PRI, theme.LOOK.get("backdrop"), theme.LOOK.get("glow"))
        if self._bg_cache is None or self._bg_key != key:
            self._build_bg_cache(w, h, dpr)
            self._bg_key = key
        painter.setOpacity(self._bg_fade)
        painter.drawPixmap(0, 0, self._bg_cache)

        if theme.LOOK.motion_scale > 0.0:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            pri = QColor(theme.Palette.BRIGHT)
            for px, py, _, _, radius, alpha in self._particles:
                c = QColor(pri)
                c.setAlpha(int(alpha * self._bg_fade))
                painter.setBrush(c)
                painter.drawEllipse(QPointF(px * w, py * h), radius, radius)
        painter.setOpacity(1.0)
