"""Real Windows telemetry helpers, network history graph, and floating wireframe nodes."""
from collections import deque
import ctypes as ct
import json
import os
import subprocess
from urllib.parse import urlencode
from urllib.request import urlopen

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme


def memory_details():
    """Return (used_pct, available_gb, total_gb) from Windows GlobalMemoryStatusEx."""
    if os.name != "nt":
        return None
    class MEMORYSTATUSEX(ct.Structure):
        _fields_ = [
            ("dwLength", ct.c_uint32),
            ("dwMemoryLoad", ct.c_uint32),
            ("ullTotalPhys", ct.c_uint64),
            ("ullAvailPhys", ct.c_uint64),
            ("ullTotalPageFile", ct.c_uint64),
            ("ullAvailPageFile", ct.c_uint64),
            ("ullTotalVirtual", ct.c_uint64),
            ("ullAvailVirtual", ct.c_uint64),
            ("ullAvailExtendedVirtual", ct.c_uint64),
        ]
    stat = MEMORYSTATUSEX()
    stat.dwLength = ct.sizeof(MEMORYSTATUSEX)
    if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(stat)):
        return stat.dwMemoryLoad, stat.ullAvailPhys / 2**30, stat.ullTotalPhys / 2**30
    return None


def battery_details():
    """Return (percent_or_None, plugged_in_bool) from Windows GetSystemPowerStatus."""
    if os.name != "nt":
        return None, True
    status = (ct.c_ubyte * 12)()
    if ct.windll.kernel32.GetSystemPowerStatus(ct.byref(status)):
        ac_online = status[0] == 1
        pct = status[2]
        return (pct if pct <= 100 else None), ac_online
    return None, True


def process_count():
    """Return active Windows process count without spawning PowerShell."""
    if os.name != "nt":
        return 0
    arr = (ct.c_uint32 * 4096)()
    needed = ct.c_uint32()
    if ct.windll.psapi.EnumProcesses(ct.byref(arr), ct.sizeof(arr), ct.byref(needed)):
        return int(needed.value // ct.sizeof(ct.c_uint32))
    return 0


def per_core_cpu():
    """Return list of up to 8 per-core CPU percentages on Windows."""
    if os.name != "nt":
        return []
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "(Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor | "
        "Where-Object { $_.Name -match '^\\d+$' } | Sort-Object { [int]$_.Name } | "
        "Select-Object -First 8 -ExpandProperty PercentProcessorTime) -join ','"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        return [max(0, min(100, int(x))) for x in out.split(",") if x.strip().isdigit()]
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def weather_details(city="Dhaka"):
    """Fetch temperature, humidity, pressure, condition, and location from Open-Meteo."""
    lat, lon, label = 23.8103, 90.4125, "Dhaka, BD"
    if city.strip().casefold() not in ("", "dhaka", "dhaka, bangladesh"):
        params = urlencode({"name": city, "count": 1, "language": "en"})
        with urlopen(f"https://geocoding-api.open-meteo.com/v1/search?{params}", timeout=6) as r:
            res = json.load(r).get("results", [])
        if res:
            lat, lon = res[0]["latitude"], res[0]["longitude"]
            label = ", ".join(filter(None, (res[0]["name"], res[0].get("country_code"))))
    params = urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto",
        "current": "temperature_2m,relative_humidity_2m,surface_pressure,weather_code",
    })
    with urlopen(f"https://api.open-meteo.com/v1/forecast?{params}", timeout=6) as r:
        cur = json.load(r)["current"]
    code = cur.get("weather_code")
    cond = (
        "Clear" if code in (0, 1) else
        "Cloudy" if code in (2, 3) else
        "Foggy" if code in (45, 48) else
        "Storms" if code in (95, 96, 99) else
        "Showers" if code is not None and 51 <= code <= 82 else
        "Mild"
    )
    return {
        "location": label,
        "temp": f"{round(cur['temperature_2m'])}°C",
        "humidity": f"{round(cur['relative_humidity_2m'])}%",
        "pressure": f"{round(cur['surface_pressure'])} hPa",
        "condition": cond,
    }


class NetworkHistoryGraph(QWidget):
    """Animated real-time download/upload sparkline graph."""

    def __init__(self, samples=30):
        super().__init__()
        self.dl = deque([0.0] * samples, maxlen=samples)
        self.ul = deque([0.0] * samples, maxlen=samples)
        self.setFixedHeight(44)

    def push(self, dl_kbps, ul_kbps):
        self.dl.append(max(0.0, float(dl_kbps)))
        self.ul.append(max(0.0, float(ul_kbps)))
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor(2, 11, 19, 170))
        p.setPen(QPen(QColor(18, 59, 88, 120), 1))
        p.drawRect(0, 0, w - 1, h - 1)
        p.drawLine(0, h // 2, w, h // 2)

        peak = max(16.0, max(self.dl), max(self.ul))
        for series, color in ((self.dl, theme.CYAN_PRIMARY), (self.ul, theme.ACTIVE_GREEN)):
            path = QPainterPath()
            n = len(series)
            for i, val in enumerate(series):
                x = 2 + (w - 4) * (i / max(1, n - 1))
                y = (h - 4) - (h - 8) * (val / peak)
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            p.setPen(QPen(QColor(color), 1.5))
            p.drawPath(path)


class WireframeIcon(QWidget):
    """Small holographic wireframe icon (globe, chip, audio, power, bell)."""

    def __init__(self, kind="chip", size=22):
        super().__init__()
        self.kind = kind
        self.setFixedSize(size, size)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(theme.CYAN_BRIGHT), 1.2))
        if self.kind == "globe":
            r = min(w, h) * 0.38
            cx, cy = w / 2, h / 2
            p.drawEllipse(QPointF(cx, cy), r, r)
            p.drawEllipse(QPointF(cx, cy), r * 0.5, r)
            p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        elif self.kind == "audio":
            for i, amp in enumerate((0.25, 0.55, 0.8, 0.45, 0.3)):
                x = 3 + i * 3.8
                bh = h * amp
                p.drawLine(QPointF(x, (h - bh) / 2), QPointF(x, (h + bh) / 2))
        elif self.kind == "power":
            p.drawRect(3, 6, w - 8, h - 12)
            p.drawLine(w - 5, 9, w - 5, h - 9)
        elif self.kind == "bell":
            p.drawArc(QRectF(5, 4, w - 10, h - 9), 0, 180 * 16)
            p.drawLine(4, h - 6, w - 4, h - 6)
        else:  # chip
            p.drawRect(5, 5, w - 10, h - 10)
            for d in (7, w // 2, w - 7):
                p.drawLine(d, 2, d, 5)
                p.drawLine(d, h - 5, d, h - 2)


class WireframeNode(QWidget):
    """Compact floating info readout around the central reactor."""

    def __init__(self, title, kind="chip", value="--"):
        super().__init__()
        self.setStyleSheet(
            f"background: rgba(3, 17, 28, 175); border: 1px solid {theme.PANEL_BORDER}; border-radius: 3px;"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(7, 4, 8, 4)
        row.setSpacing(6)
        row.addWidget(WireframeIcon(kind, 20))
        col = QVBoxLayout()
        col.setSpacing(0)
        t = QLabel(title.upper())
        t.setStyleSheet(f"color: {theme.TEXT_SECONDARY}; font-size: 8px; border: none; background: transparent;")
        self.val = QLabel(value)
        self.val.setStyleSheet(f"color: {theme.CORE_WHITE}; font-size: 10px; font-weight: 700; border: none; background: transparent;")
        col.addWidget(t)
        col.addWidget(self.val)
        row.addLayout(col)

    def set_value(self, text, color=None):
        self.val.setText(text)
        if color:
            self.val.setStyleSheet(f"color: {color}; font-size: 10px; font-weight: 700; border: none; background: transparent;")
