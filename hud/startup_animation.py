"""Phased 2.5-second HUD startup sequence."""
from PySide6.QtCore import QTimer


class StartupSequence:
    """Animate background -> reactor -> panels -> ready + spoken greeting."""

    def __init__(self, window, panels, on_ready):
        self.window = window
        self.panels = panels
        self.on_ready = on_ready
        self._step = 0
        self._timer = QTimer(window)
        self._timer.timeout.connect(self._advance)

    def start(self, enabled=True):
        if not enabled:
            self.window._bg_fade = 1.0
            self.window.hud_core.set_power_level(1.0)
            for panel in self.panels:
                panel.set_illumination(1.0)
            self.on_ready()
            return
        self.window._bg_fade = 0.25
        self.window.hud_core.set_power_level(0.15)
        for panel in self.panels:
            panel.set_illumination(0.05)
        self._step = 0
        self._timer.start(60)

    def stop(self):
        self._timer.stop()

    def _advance(self):
        if not self.window.isVisible():
            self._timer.stop()
            return
        self._step += 1
        t = self._step * 0.06  # seconds
        if t <= 0.5:
            self.window._bg_fade = 0.25 + 0.75 * (t / 0.5)
        elif t <= 1.2:
            self.window._bg_fade = 1.0
            self.window.hud_core.set_power_level(0.15 + 0.85 * ((t - 0.5) / 0.7))
        elif t <= 2.0:
            self.window.hud_core.set_power_level(1.0)
            prog = (t - 1.2) / 0.8
            for idx, panel in enumerate(self.panels):
                local = max(0.05, min(1.0, prog * len(self.panels) - idx * 0.5))
                panel.set_illumination(local)
        else:
            for panel in self.panels:
                panel.set_illumination(1.0)
            self._timer.stop()
            self.on_ready()
        self.window.update()
