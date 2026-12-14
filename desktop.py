"""On-demand Windows integrations and compact desktop controls."""
import array
from collections import deque
import ctypes as ct
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import wave

from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

import design as ui

try:
    import sounddevice as sd
    import speech_recognition as sr
except ImportError:
    sd = sr = None


def windows_command(script, timeout):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         r"$env:PSModulePath=$PSHOME+'\Modules';"
         "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script],
        timeout=timeout, capture_output=True, encoding="utf-8-sig", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    return result.stdout.strip()


def _pcm_rms(pcm_bytes):
    samples = array.array("h")
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return 0.0
    samples.frombytes(pcm_bytes[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


def _windows_dictate_file(wav_path):
    escaped = wav_path.replace("'", "''")
    return windows_command(f"""
        Add-Type -AssemblyName System.Speech
        $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
        try {{
            $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
            $engine.SetInputToWaveFile('{escaped}')
            $result = $engine.Recognize()
            if ($result) {{ $result.Text }}
        }} finally {{ $engine.Dispose() }}
    """, 18)


def dictate():
    if sd is None or sr is None:
        return windows_command("""
            Add-Type -AssemblyName System.Speech
            $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
            try {
                $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
                $engine.SetInputToDefaultAudioDevice()
                $result = $engine.Recognize([TimeSpan]::FromSeconds(7))
                if ($result) { $result.Text }
            } finally { $engine.Dispose() }
        """, 18)

    sample_rate = 16000
    chunk_frames = 1600  # 100 ms
    chunks = []
    ambient = 0.0
    speech_detected = False
    started = time.monotonic()
    last_speech = started
    try:
        with sd.RawInputStream(samplerate=sample_rate, channels=1, dtype="int16", blocksize=chunk_frames) as stream:
            for idx in range(120):  # up to 12 seconds
                data, _ = stream.read(chunk_frames)
                raw = bytes(data)
                chunks.append(raw)
                rms = _pcm_rms(raw)
                if idx < 3 and not speech_detected:
                    ambient = ((ambient * idx) + rms) / (idx + 1)
                threshold = max(250.0, ambient * 2.2)
                now = time.monotonic()
                if rms >= threshold:
                    speech_detected = True
                    last_speech = now
                if speech_detected and now - last_speech >= 1.2:
                    break
                if not speech_detected and now - started >= 6.0:
                    break
    except Exception as error:
        raise OSError(str(error)) from error

    if not speech_detected:
        return ""
    pcm = b"".join(chunks)
    recognizer = sr.Recognizer()
    try:
        return recognizer.recognize_google(sr.AudioData(pcm, sample_rate, 2)).strip()
    except sr.UnknownValueError:
        return ""
    except sr.RequestError:
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                temp_path = tmp.name
            with wave.open(temp_path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sample_rate)
                wav.writeframes(pcm)
            return _windows_dictate_file(temp_path)
        finally:
            if temp_path:
                Path(temp_path).unlink(missing_ok=True)


def gpu_usage():
    # Aggregate processes on the same engine. Show the busiest hardware engine.
    result = windows_command(r"""
        $c = (Get-Counter '\GPU Engine(*)\Utilization Percentage').CounterSamples
        $v = $c | Group-Object { $_.InstanceName -replace '^pid_\d+_', '' } |
            ForEach-Object { ($_.Group | Measure-Object CookedValue -Sum).Sum } |
            Measure-Object -Maximum
        if ($v.Count) { [int]$v.Maximum }
    """, 9)
    return min(100, max(0, int(result)))


def system_times():
    values = [ct.c_ulonglong() for _ in range(3)]
    if ct.windll.kernel32.GetSystemTimes(*(ct.byref(v) for v in values)):
        idle, kernel, user = (v.value for v in values)
        return idle, kernel + user


def memory_usage():
    # MEMORYSTATUSEX starts with length, memory load and seven DWORDLONGs.
    data = (ct.c_uint32 * 16)(64)
    if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(data)):
        return data[1]


def power_info():
    status = (ct.c_ubyte * 12)()
    if not ct.windll.kernel32.GetSystemPowerStatus(ct.byref(status)):
        return "Battery unavailable"
    if status[1] == 128:
        return "No battery"
    power = {0: "On battery", 1: "Plugged in"}.get(status[0], "Power")
    return f"{power} · {status[2]}%" if status[2] <= 100 else power


class Trend(QWidget):
    def __init__(self, color):
        super().__init__()
        self.setMinimumHeight(62)
        self.setMaximumHeight(105)
        self.values = deque(maxlen=42)
        self.color = QColor(color)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = self.width(), self.height()-6
            p.setPen(QColor("#29364e"))
            for i in range(5):
                p.drawLine(0, 3+i*h//4, w, 3+i*h//4)
            if not self.values:
                return
            path = QPainterPath()
            for i, value in enumerate(self.values):
                pt = QPointF(w - 3 - (len(self.values)-1-i)*(w-6)/41, 3+h*(1-value/100))
                if i:
                    path.lineTo(pt)
                else:
                    path.moveTo(pt)
            p.setPen(QPen(self.color, 2.3))
            p.drawPath(path)
            p.setBrush(self.color)
            p.drawEllipse(pt, 2, 2)


class Monitor(QWidget):
    def __init__(self, pool):
        super().__init__()
        self.pool, self.gpu_job = pool, None
        self.previous, self.next_gpu = None, 0
        self.plots = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        cards = QHBoxLayout()
        layout.addLayout(cards)
        for name, color in zip(("CPU", "Memory", "GPU"), ("#9997ff", "#47d7ac", "#79beff")):
            card, col = ui.column("card", 14)
            text = ui.label(f"{name}   …", "sectionHeading")
            plot = Trend(color)
            if name == "GPU":
                text.setToolTip("Busiest graphics engine · N/A if Windows has no accessible GPU counters")
            self.plots[name] = (text, plot)
            col.addWidget(text)
            col.addWidget(plot)
            cards.addWidget(card, 1)
        self.info = ui.label("")
        layout.addWidget(self.info)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sample)

    def showEvent(self, event):
        self.previous = None
        self.sample()
        self.timer.start(2000)

    def hideEvent(self, event):
        self.timer.stop()

    def record(self, name, value):
        text, plot = self.plots[name]
        text.setText(f"{name}    {round(value)}%" if value is not None else f"{name}    N/A")
        if value is not None:
            plot.values.append(value)
        plot.update()

    def sample(self):
        if os.name != "nt":
            return
        current = system_times()
        if self.previous and current:
            elapsed = current[1] - self.previous[1]
            if elapsed > 0:
                self.record("CPU", max(0, min(100, 100*(1-(current[0]-self.previous[0])/elapsed))))
        self.previous = current
        self.record("Memory", memory_usage())
        power = power_info()
        try:
            drive = os.environ.get("SystemDrive", "C:")
            usage = shutil.disk_usage(drive + "\\")
            self.info.setText(f"{drive}   {usage.free / 2**30:.1f} GB free   ·   {usage.used/usage.total:.0%} used       {power}")
        except OSError:
            self.info.setText(power)
        if self.gpu_job and self.gpu_job.done():
            try:
                self.record("GPU", self.gpu_job.result())
            except (OSError, ValueError, subprocess.SubprocessError):
                self.record("GPU", None)
                self.next_gpu = time.monotonic() + 60
            self.gpu_job = None
        if not self.gpu_job and time.monotonic() >= self.next_gpu:
            self.gpu_job = self.pool.submit(gpu_usage)
            self.next_gpu = time.monotonic() + 10


class FloatingOrb(ui.Orb):
    def __init__(self, owner):
        super().__init__(68)
        self.owner = owner
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Chat with Sayona · Drag to move")
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right()-92, area.bottom()-104)
        self.chat = ui.named(QWidget(None, flags), "floatingChat")
        self.chat.setStyleSheet(owner.styleSheet())
        self.chat.setFixedSize(385, 365)
        layout = QVBoxLayout(self.chat)
        header = QHBoxLayout()
        header.addWidget(ui.label("Sayona", "sectionHeading"), 1)
        self.alerts = ui.button("", self.toggle_alerts, "bell", tip="Recent notifications")
        self.alerts.setCheckable(True)
        header.addWidget(self.alerts)
        header.addWidget(ui.button("", self.expand, "arrow", tip="Open Assistant"))
        header.addWidget(ui.button("×", self.chat.hide, style="quiet", tip="Collapse chat"))
        layout.addLayout(header)
        self.reply = "How can I help?"
        self.output = QPlainTextEdit(self.reply)
        self.output.setReadOnly(True)
        self.output.setStyleSheet("background:#141c2e;border:0;padding:10px")
        layout.addWidget(self.output)
        prompt, self.edit = ui.composer("Ask Sayona…", self.send)
        layout.addWidget(prompt)

    def send(self):
        question = self.edit.text().strip()
        if not question or self.owner.assistant_pending:
            return
        self.alerts.setChecked(False)
        self.show_reply("Checking…")
        self.edit.clear()
        self.owner.quick_request = True
        self.owner.answer_command(question)

    def toggle_alerts(self):
        self.output.setPlainText(("\n\n".join(self.owner.notifications) or "No new notifications.")
                                 if self.alerts.isChecked() else self.reply)

    def show_reply(self, text):
        self.reply = text
        self.toggle_alerts()

    def expand(self):
        self.chat.hide()
        self.owner.navigation.setCurrentRow(5)
        self.owner.open()

    def hideEvent(self, event):
        self.chat.hide()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        self.start = event.globalPosition().toPoint()
        self.origin = self.pos()

    def mouseMoveEvent(self, event):
        pointer = event.globalPosition().toPoint()
        area = (QApplication.screenAt(pointer) or self.screen()).availableGeometry()
        pos = self.origin + pointer - self.start
        self.move(max(area.left(), min(pos.x(), area.right()-self.width())),
                  max(area.top(), min(pos.y(), area.bottom()-self.height())))
        self.chat.hide()

    def mouseReleaseEvent(self, event):
        if (self.pos() - self.origin).manhattanLength() > 5 or self.chat.isVisible():
            self.chat.hide()
            return
        area = self.screen().availableGeometry()
        x = min(self.x()+self.width(), area.right()) - self.chat.width()
        y = self.y()-self.chat.height() if self.y()-area.top() >= self.chat.height() else self.y()+self.height()
        self.chat.move(max(area.left(), x), min(area.bottom()-self.chat.height(), y))
        self.chat.show()
        self.chat.activateWindow()
        self.edit.setFocus()
