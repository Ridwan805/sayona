"""Bottom-central contextual status console, segmented bars, and voice visualizer."""
import math

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme


class SegmentedPulseBar(QWidget):
    """Animated segmented bars underneath the central status message."""

    def __init__(self, count=28):
        super().__init__()
        self.count = count
        self.level = 0.0
        self.active = False
        self.muted = False
        self.phase = 0.0
        self.setFixedHeight(14)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(55)

    def set_audio(self, level, active=True, muted=False):
        self.active = active
        self.muted = muted
        norm = max(0.0, min(1.0, float(level) / 1200.0)) if level > 0 else 0.0
        self.level = self.level * 0.5 + norm * 0.5
        self.update()

    def _tick(self):
        win = self.window()
        if win and win.isMinimized():
            return
        self.phase = (self.phase + 0.35) % (math.pi * 2)
        if self.active or self.level > 0.02:
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        gap = 3.0
        seg_w = max(3.0, (self.width() - gap * (self.count - 1)) / self.count)
        color = QColor(theme.MUTED_RED if self.muted else (theme.ACTIVE_GREEN if self.active else theme.CYAN_PRIMARY))
        mid = self.height() / 2
        for i in range(self.count):
            wave = abs(math.sin(self.phase + i * 0.45))
            ratio = (0.18 if self.muted else (0.22 + (0.2 + self.level * 0.78) * wave)) if self.active else 0.16
            h = max(3.0, (self.height() - 2) * ratio)
            c = QColor(color)
            if not self.active and not self.muted:
                c.setAlpha(105)
            p.fillRect(QRectF(i * (seg_w + gap), mid - h / 2, seg_w, h), c)


class StatusConsole(QWidget):
    """Distinctive status & response panel underneath the central reactor."""

    def __init__(self, on_expand_history):
        super().__init__()
        self._full_reply = ""
        self._shown_chars = 0
        self._reveal_timer = QTimer(self)
        self._reveal_timer.timeout.connect(self._step_reveal)

        box = QVBoxLayout(self)
        box.setContentsMargins(14, 8, 14, 8)
        box.setSpacing(5)

        top = QHBoxLayout()
        self.status_label = QLabel("SYSTEM ONLINE")
        self.status_label.setFont(theme.hud_font(11, bold=True))
        self.status_label.setStyleSheet(f"color: {theme.CORE_WHITE}; letter-spacing: 2px;")
        top.addWidget(self.status_label, 1)

        self.transcript_btn = QPushButton("TRANSCRIPT")
        self.transcript_btn.setCheckable(True)
        self.transcript_btn.setFixedHeight(20)
        self.transcript_btn.toggled.connect(on_expand_history)
        top.addWidget(self.transcript_btn)

        self.details_btn = QPushButton("DETAILS")
        self.details_btn.setCheckable(True)
        self.details_btn.setFixedHeight(20)
        self.details_btn.hide()
        top.addWidget(self.details_btn)
        box.addLayout(top)

        self.reply_label = QLabel("AWAITING YOUR COMMAND")
        self.reply_label.setWordWrap(True)
        self.reply_label.setStyleSheet(f"color: {theme.Palette.TEXT}; font-size: 12px;")
        box.addWidget(self.reply_label)

        self.details_label = QLabel("")
        self.details_label.setWordWrap(True)
        self.details_label.setStyleSheet(f"color: {theme.Palette.DIM}; font-size: 10px;")
        self.details_label.hide()
        self.details_btn.toggled.connect(self.details_label.setVisible)
        box.addWidget(self.details_label)

        self.bars = SegmentedPulseBar()
        box.addWidget(self.bars)

    def set_status(self, text):
        self.status_label.setText((text or "SYSTEM ONLINE").upper())

    def reveal_reply(self, text, details=""):
        self._full_reply = (text or "").strip()
        if details:
            self.details_label.setText(details)
            self.details_btn.show()
        else:
            self.details_label.clear()
            self.details_label.hide()
            self.details_btn.setChecked(False)
            self.details_btn.hide()
        if not self._full_reply:
            return
        self._shown_chars = 0
        self.reply_label.setText("")
        self._reveal_timer.start(16)

    def _step_reveal(self):
        if self._shown_chars >= len(self._full_reply):
            self._reveal_timer.stop()
            return
        self._shown_chars = min(len(self._full_reply), self._shown_chars + 4)
        self.reply_label.setText(self._full_reply[:self._shown_chars])

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width() - 1, self.height() - 1
        p.fillRect(1, 1, w - 1, h - 1, theme.PANEL_BG)
        p.setPen(QPen(QColor(theme.PANEL_BORDER), 1.1))
        p.drawRect(1, 1, w - 1, h - 1)
        p.setPen(QPen(QColor(theme.CYAN_PRIMARY), 1.6))
        p.drawLine(1, 1, 22, 1)
        p.drawLine(w - 22, 1, w, 1)
        p.drawLine(1, h, 22, h)
        p.drawLine(w - 22, h, w, h)
