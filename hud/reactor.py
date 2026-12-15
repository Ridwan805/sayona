"""3D & 2D procedural QPainter AI Reactor Core.

Reactor3D 3-D projection, cached layer blitting, and depth-cued rings adapted from
Mark LVIII (gui/reactor.py) by FatihMakes, licensed under CC BY-NC 4.0
(https://creativecommons.org/licenses/by-nc/4.0/).
"""
import math

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme

_PITCH = math.radians(17.0)
_CAM_D = 4.2
_N_RING = 72
_N_GLOBE = 44
_FLOOR_Y = -1.02
_SPHERE = 0.46


def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def _with_alpha(col: QColor, a: float) -> QColor:
    c = QColor(col)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


class Reactor3D:
    """3-D perspective-projected holographic reactor with cached static layers."""

    def __init__(self):
        t = np.linspace(0.0, 2 * math.pi, _N_RING, endpoint=False)
        self._ring = np.vstack([np.cos(t), np.zeros_like(t), np.sin(t)])
        g = np.linspace(0.0, 2 * math.pi, _N_GLOBE, endpoint=False)
        self._glat = [
            np.vstack([np.cos(g) * math.cos(math.radians(lat)),
                       np.full_like(g, math.sin(math.radians(lat))),
                       np.sin(g) * math.cos(math.radians(lat))])
            for lat in (-58, -30, 0, 30, 58)
        ]
        self._glon = [
            np.vstack([np.cos(g) * math.cos(k * math.pi / 6),
                       np.sin(g),
                       np.cos(g) * math.sin(k * math.pi / 6)])
            for k in range(6)
        ]
        rng = np.random.default_rng(57)
        self._motes = [
            (float(rng.uniform(1.18, 1.55)), float(rng.uniform(0, 2 * math.pi)),
             float(rng.uniform(-0.55, 0.55)), float(rng.uniform(0.25, 0.9)))
            for _ in range(22)
        ]
        self.spin = 0.0
        self._view = _rx(_PITCH)
        self._cache_key = None
        self._under: QPixmap | None = None
        self._lat_front: QPixmap | None = None
        self._box = QRectF()

    def step(self, dt: float, state: str, motion_scale: float) -> None:
        dt = min(0.10, max(0.0, dt)) * motion_scale
        rate = {
            "MUTED": 0.12, "THINKING": 1.85, "SPEAKING": 1.25, "LISTENING": 1.05,
        }.get(state, 0.42)
        self.spin += dt * rate

    def _project(self, pts, cx, cy, r):
        v = self._view @ pts
        s = _CAM_D / (_CAM_D - v[2])
        return cx + v[0] * s * r, cy - v[1] * s * r, v[2], s

    @staticmethod
    def _cued(p, X, Y, Z, col, a_front, a_back, width, part):
        zm = (Z + np.roll(Z, -1)) * 0.5
        if part == "back":
            mask = zm < 0
            if not mask.any():
                return
            alpha = a_back * (0.35 + 0.65 * np.maximum(1.0 + zm, 0.0))
        else:
            mask = zm >= 0
            if not mask.any():
                return
            alpha = a_front * (0.55 + 0.45 * np.minimum(zm, 1.0))
        idx = np.flatnonzero(mask)
        av = alpha[idx]
        top = float(av.max())
        levels = np.minimum((av * (2.999 / max(1e-6, top))).astype(np.int8), 2).tolist()
        xs, ys = X[idx].tolist(), Y[idx].tolist()
        xe, ye = np.roll(X, -1)[idx].tolist(), np.roll(Y, -1)[idx].tolist()
        buckets = ([], [], [])
        for i, lv in enumerate(levels):
            buckets[lv].append(QLineF(xs[i], ys[i], xe[i], ye[i]))
        for k, lines in enumerate(buckets):
            if lines:
                pen = QPen(_with_alpha(col, top * (0.45 + 0.275 * k)), width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawLines(lines)

    def _layer(self, dpr: float):
        pm = QPixmap(max(1, int(self._box.width() * dpr)), max(1, int(self._box.height() * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        lp = QPainter(pm)
        lp.setRenderHint(QPainter.RenderHint.Antialiasing)
        lp.translate(-self._box.left(), -self._box.top())
        return pm, lp

    def _build_layers(self, cx, cy, r, main, dpr):
        self._box = QRectF(cx - r * 2.1, cy - r * 1.3, r * 4.2, r * 3.4)
        pm, p = self._layer(dpr)
        fx, fy, _, _ = self._project(np.array([[0.0], [_FLOOR_Y], [0.0]]), cx, cy, r)
        fx, fy = float(fx[0]), float(fy[0])
        p.save()
        p.translate(fx, fy)
        p.scale(1.0, math.sin(_PITCH) * 1.25)
        glow_r = r * 1.3
        g = QRadialGradient(0, 0, glow_r)
        g.setColorAt(0.0, _with_alpha(main, 0.24))
        g.setColorAt(0.45, _with_alpha(main, 0.08))
        g.setColorAt(1.0, _with_alpha(main, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(0, 0), glow_r, glow_r)
        p.restore()
        for rr, a, w in ((1.20, 0.55, 1.4), (1.02, 0.32, 1.0), (0.74, 0.40, 1.2), (0.46, 0.22, 1.0)):
            pts = self._ring * rr
            pts[1] += _FLOOR_Y
            X, Y, Z, _ = self._project(pts, cx, cy, r)
            self._cued(p, X, Y, Z, main, a, a * 0.75, w, "back")
            self._cued(p, X, Y, Z, main, a, a * 0.75, w, "front")
        lats = [self._project(pts * _SPHERE, cx, cy, r) for pts in self._glat]
        for X, Y, Z, _ in lats:
            self._cued(p, X, Y, Z, main, 0.5, 0.16, 1.0, "back")
        p.end()
        self._under = pm

        pm, p = self._layer(dpr)
        for X, Y, Z, _ in lats:
            self._cued(p, X, Y, Z, main, 0.46, 0.16, 1.0, "front")
        p.end()
        self._lat_front = pm

    def paint(self, p: QPainter, cx: float, cy: float, r: float, main: QColor, acc: QColor,
              white: QColor, amp: float, live: bool) -> None:
        spin = self.spin
        amp = max(0.0, min(1.0, amp))
        dev = p.device()
        dpr = float(dev.devicePixelRatioF()) if dev is not None else 1.0
        key = (round(cx), round(cy), round(r, 1), main.rgba(), dpr)
        if key != self._cache_key or self._under is None:
            self._build_layers(cx, cy, r, main, dpr)
            self._cache_key = key

        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(self._box.topLeft(), self._under)

        # Platform spectrum ticks
        n_t = 64
        ang = np.linspace(0, 2 * math.pi, n_t, endpoint=False) + spin * 0.25
        wob = 0.5 + 0.5 * np.sin(ang * 5.0 + spin * 6.0) * np.cos(ang * 3.0 - spin * 2.3)
        h = 0.03 + (0.20 * amp * wob if live else 0.0)
        base = np.vstack([np.cos(ang) * 1.20, np.full(n_t, _FLOOR_Y), np.sin(ang) * 1.20])
        tip = base.copy()
        tip[1] += h
        bX, bY, bZ, _ = self._project(base, cx, cy, r)
        tX, tY, _, _ = self._project(tip, cx, cy, r)
        bXl, bYl, tXl, tYl = bX.tolist(), bY.tolist(), tX.tolist(), tY.tolist()
        front = (bZ >= 0).tolist()
        col_t = acc if live else main
        for want, a in ((False, 0.25), (True, 0.65)):
            lines = [QLineF(bXl[i], bYl[i], tXl[i], tYl[i]) for i in range(n_t) if front[i] == want]
            if lines:
                p.setPen(QPen(_with_alpha(col_t, a * (0.5 + amp)), 1.4))
                p.drawLines(lines)

        # Projector beam into the sphere
        fx, fy, _, _ = self._project(np.array([[0.0], [_FLOOR_Y], [0.0]]), cx, cy, r)
        fx, fy = float(fx[0]), float(fy[0])
        beam_w = r * 0.30
        top = cy - r * 0.05
        hg = QLinearGradient(fx - beam_w, 0, fx + beam_w, 0)
        hg.setColorAt(0.0, _with_alpha(main, 0.0))
        hg.setColorAt(0.5, _with_alpha(main, 0.16 + 0.22 * amp))
        hg.setColorAt(1.0, _with_alpha(main, 0.0))
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(hg))
        steps, hgt = 8, fy - top
        for k in range(steps):
            p.setOpacity(((k + 1) / steps) ** 1.6)
            p.drawRect(QRectF(fx - beam_w, top + hgt * k / steps, beam_w * 2, hgt / steps + 0.5))
        p.restore()

        rings = (
            (self._project(_ry(spin * 0.9) @ _rz(math.radians(64)) @ (self._ring * 0.90), cx, cy, r), acc, 0.80, 1.7),
            (self._project(_ry(-spin * 1.25) @ _rx(math.radians(58)) @ (self._ring * 0.78), cx, cy, r), main, 0.62, 1.3),
            (self._project(self._ring * 1.08, cx, cy, r), main, 0.45, 1.1),
        )
        spin_g = _ry(spin * 0.6)
        meridians = [self._project(spin_g @ (pts * _SPHERE), cx, cy, r) for pts in self._glon]

        for (X, Y, Z, _s), col, a, w in rings:
            self._cued(p, X, Y, Z, col, a, a * 0.55, w, "back")
        for X, Y, Z, _s in meridians:
            self._cued(p, X, Y, Z, main, 0.5, 0.16, 1.0, "back")

        sr = r * _SPHERE
        shade = QRadialGradient(QPointF(cx, cy), sr, QPointF(cx - sr * 0.38, cy - sr * 0.42))
        shade.setColorAt(0.0, _with_alpha(white, 0.55 + 0.3 * amp))
        shade.setColorAt(0.18, _with_alpha(main, 0.55 + 0.25 * amp))
        shade.setColorAt(0.70, _with_alpha(main, 0.16))
        shade.setColorAt(1.0, _with_alpha(main, 0.05))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(shade))
        p.drawEllipse(QPointF(cx, cy), sr, sr)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_with_alpha(main, 0.65), 1.3))
        p.drawEllipse(QPointF(cx, cy), sr, sr)

        hr = sr * (0.20 + 0.16 * amp) * 2.4
        heart = QRadialGradient(cx, cy, hr)
        heart.setColorAt(0.0, _with_alpha(white, 0.95))
        heart.setColorAt(0.25, _with_alpha(acc if live else main, 0.75))
        heart.setColorAt(1.0, _with_alpha(main, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(heart))
        p.drawEllipse(QPointF(cx, cy), hr, hr)

        p.drawPixmap(self._box.topLeft(), self._lat_front)
        for X, Y, Z, _s in meridians:
            self._cued(p, X, Y, Z, main, 0.46, 0.16, 1.0, "front")
        for (X, Y, Z, _s), col, a, w in rings:
            self._cued(p, X, Y, Z, col, a, a * 0.55, w, "front")

        # Orbit tracers
        (X, Y, Z, _s), _c, _a, _w = rings[2]
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(3):
            i = int((k * _N_RING / 3 + spin * 7.0) % _N_RING)
            depth = float(Z[i])
            rad = (2.2 + 1.6 * max(0.0, depth)) * 2.8
            x, y = float(X[i]), float(Y[i])
            tg = QRadialGradient(x, y, rad)
            tg.setColorAt(0.0, _with_alpha(white, 0.9 if depth >= 0 else 0.35))
            tg.setColorAt(0.35, _with_alpha(acc, 0.6 if depth >= 0 else 0.2))
            tg.setColorAt(1.0, _with_alpha(acc, 0.0))
            p.setBrush(QBrush(tg))
            p.drawEllipse(QPointF(x, y), rad, rad)

        # Drifting motes
        a = np.array([ph + spin * sp for _r0, ph, _y, sp in self._motes])
        r0 = np.array([m[0] for m in self._motes])
        pts = np.vstack([np.cos(a) * r0, np.array([m[2] for m in self._motes]), np.sin(a) * r0])
        MX, MY, MZ, _ = self._project(pts, cx, cy, r)
        for x, y, d in zip(MX.tolist(), MY.tolist(), MZ.tolist()):
            d = max(0.0, d)
            p.setBrush(QBrush(_with_alpha(main, 0.25 + 0.35 * d)))
            p.drawEllipse(QPointF(x, y), 1.1 + 0.8 * d, 1.1 + 0.8 * d)
        p.restore()


class HolographicReactor(QWidget):
    """Interactive central AI reactor supporting both Mark-58 3D Reactor and 2D Arc Core."""

    def __init__(self, on_click, label="S A Y O N A"):
        super().__init__()
        self.on_click = on_click
        self.label = label
        self.state = "STANDBY"
        self.phase = 0.0
        self.level = 0.0
        self.power_level = 1.0
        self.pulse_boost = 0.0
        self.motion = True
        self._r3d = Reactor3D()
        self.setMinimumSize(290, 290)
        self.setMaximumSize(640, 640)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Say the wake phrase or tap to talk with Sayona")
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._advance)

    def set_level(self, level):
        norm = max(0.0, min(1.0, float(level) / 1300.0)) if level > 0 else 0.0
        self.level = self.level * 0.5 + norm * 0.5

    def trigger_wake_pulse(self):
        self.pulse_boost = 1.0

    def set_power_level(self, val):
        self.power_level = max(0.0, min(1.0, float(val)))
        self.update()

    def animate(self, enabled):
        self.motion = enabled
        if enabled and self.isVisible():
            if not self._anim.isActive():
                self._anim.start(33)
        else:
            self._anim.stop()

    def showEvent(self, _event):
        self.animate(self.motion)

    def hideEvent(self, _event):
        self._anim.stop()

    def set_state(self, state):
        if self.state != state:
            if state in ("LISTENING", "READY") and self.state in ("STANDBY", "IDLE"):
                self.pulse_boost = 0.8
            self.state = state
            self.update()

    def set_label(self, name):
        spaced = " ".join((name or "Sayona").strip().upper())
        if self.label != spaced:
            self.label = spaced
            self.update()

    def _advance(self):
        win = self.window()
        if win and win.isMinimized():
            return
        mscale = theme.LOOK.motion_scale
        if mscale == 0.0:
            return
        speed = {
            "IDLE": 0.65, "STANDBY": 0.85, "READY": 1.35, "LISTENING": 2.9,
            "THINKING": 4.6, "SPEAKING": 2.4, "MUTED": 0.2, "ERROR": 1.6, "OFFLINE": 0.7,
        }.get(self.state, 0.9)
        self.phase = (self.phase + speed * mscale) % 360.0
        self._r3d.step(0.033, self.state, mscale)
        if self.pulse_boost > 0.01:
            self.pulse_boost *= 0.88
        else:
            self.pulse_boost = 0.0
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_click()

    def paintEvent(self, _event):
        if self.power_level <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self.power_level)
        cx, cy = self.width() / 2, self.height() / 2
        base_r = (min(cx, cy) - 18) * (0.65 + 0.35 * self.power_level)

        palettes = {
            "IDLE": (theme.Palette.PRI, theme.Palette.ELEC, theme.Palette.WHITE),
            "STANDBY": (theme.Palette.PRI, theme.Palette.ELEC, theme.Palette.WHITE),
            "READY": (theme.Palette.BRIGHT, theme.ACTIVE_GREEN, theme.Palette.WHITE),
            "LISTENING": (theme.ACTIVE_GREEN, theme.Palette.BRIGHT, theme.Palette.WHITE),
            "THINKING": (theme.Palette.ELEC, "#818CF8", theme.Palette.BRIGHT),
            "SPEAKING": (theme.Palette.BRIGHT, theme.Palette.PRI, theme.Palette.WHITE),
            "MUTED": (theme.MUTED_RED, "#7F1D1D", "#FFD0D8"),
            "ERROR": (theme.WARNING_AMBER, "#B45309", "#FEF3C7"),
            "OFFLINE": (theme.WARNING_AMBER, "#92400E", "#FEF3C7"),
        }
        c1_h, c2_h, c_core_h = palettes.get(self.state, palettes["STANDBY"])
        c1, c2, c_core = QColor(c1_h), QColor(c2_h), QColor(c_core_h)

        if theme.LOOK.get("reactor", "3d") == "3d":
            live = self.state in ("LISTENING", "READY", "SPEAKING", "THINKING")
            amp = self.level if self.state in ("LISTENING", "READY") else (
                0.55 * abs(math.sin(math.radians(self.phase * 5))) + 0.2 if self.state == "SPEAKING" else 0.15
            )
            self._r3d.paint(p, cx, cy - base_r * 0.06, base_r * 0.80, c1, c2, c_core, amp, live)
            p.setPen(c_core)
            p.setFont(theme.hud_font(max(10, int(base_r * 0.085)), bold=True))
            p.drawText(QRectF(0, cy + base_r * 0.68, self.width(), 22), Qt.AlignmentFlag.AlignCenter, f"{self.label}  ·  {self.state}")
            return

        # Classic 2-D multi-ring Arc Core
        glow_r = base_r * (1.16 + 0.04 * math.sin(math.radians(self.phase * 3.5)) + self.pulse_boost * 0.12)
        glow = QRadialGradient(cx, cy, glow_r)
        g_center = QColor(c1)
        g_center.setAlpha(int(min(130, 75 * theme.LOOK.glow_scale)))
        glow.setColorAt(0.0, g_center)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(glow)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - glow_r, cy - glow_r, glow_r * 2, glow_r * 2))

        for r_scale, span, offset_mult, width in (
            (1.00, 48, 0.75, 1.8), (0.90, 108, 1.45, 4.2), (0.77, 64, -1.9, 2.4), (0.64, 130, 2.35, 3.8),
        ):
            r = base_r * r_scale
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            p.setPen(QPen(c1 if offset_mult > 0 else c2, width))
            ang = (self.phase * offset_mult) % 360
            p.drawArc(rect, int(ang * 16), int(span * 16))
            p.drawArc(rect, int((ang + 180) * 16), int(span * 16))

        sphere_r = base_r * 0.45
        p.setPen(QPen(c1, 1.6))
        p.setBrush(QColor(3, 17, 28, 225))
        p.drawEllipse(QRectF(cx - sphere_r, cy - sphere_r, sphere_r * 2, sphere_r * 2))
        p.setPen(c_core)
        p.setFont(theme.hud_font(max(11, int(base_r * 0.10)), bold=True))
        p.drawText(QRectF(0, cy - 20, self.width(), 22), Qt.AlignmentFlag.AlignCenter, self.label)
        p.setPen(c1)
        p.setFont(theme.hud_font(max(8, int(base_r * 0.072)), bold=True))
        p.drawText(QRectF(0, cy + 5, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.state)
