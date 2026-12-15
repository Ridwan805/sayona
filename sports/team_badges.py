"""Load paired team badges for visible match rows only."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.request import urlopen

from PySide6.QtCore import Qt, QSize, QRect, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from core.paths import data_file
from sports.scoreboards import sport_of, team_key

BASE = "https://a.espncdn.com/i/teamlogos/"
ROLE = Qt.ItemDataRole.UserRole + 1
SIZE = QSize(84, 42)


def bundled_logos():
    path = data_file("team-logos.json")
    if not path.exists():
        return {}
    groups = json.loads(path.read_text(encoding="utf8"))
    return {(sport, name): BASE + suffix for sport, teams in groups.items()
            for name, suffix in teams.items()}


def logo_bytes(url, folder):
    if not re.fullmatch(r"https://a\.espncdn\.com/i/teamlogos/[\w./-]+\.png", url):
        return b""
    path = folder / (hashlib.sha256(url.encode()).hexdigest() + ".png")
    try:
        if path.is_file():
            return path.read_bytes()
    except OSError:
        pass
    with urlopen(url, timeout=8) as response:
        data = response.read(1_000_001)
    if len(data) > 1_000_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return b""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError:
        pass
    return data


class TeamBadges:
    def __init__(self, window, db, folder):
        self.db, self.folder = db, folder
        self.urls = bundled_logos()
        db.execute("""CREATE TABLE IF NOT EXISTS team_logos (
            sport TEXT, team TEXT, url TEXT, PRIMARY KEY(sport,team))""")
        for sport, team, url in db.execute("SELECT sport,team,url FROM team_logos"):
            self.urls[sport, team] = url
        self.pool = ThreadPoolExecutor(max_workers=5)
        self.images, self.pending, self.retry = {}, {}, {}
        self.lists = (window.matches, window.conversation)
        for view in self.lists:
            view.setIconSize(SIZE)
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.update)
        self.timer.start(300)

    def remember(self, rows):
        new = [(sport, team, url) for (sport, team), url in getattr(rows, "logos", {}).items()
               if url.startswith(BASE) and self.urls.get((sport, team)) != url]
        if new:
            with self.db:
                self.db.executemany("INSERT OR REPLACE INTO team_logos VALUES (?,?,?)", new)
            for sport, team, url in new:
                self.urls[sport, team] = url

    def mark(self, item, row):
        sport = sport_of(row[1])
        if sport not in ("Cricket", "Football", "NFL", "Basketball", "Ice hockey", "Baseball", "Rugby"):
            return
        names = re.split(r"\s+(?:vs\.?|at)\s+", row[2].partition(" · ")[0], flags=re.I)
        if len(names) == 2 and all(names):
            item.setData(ROLE, [sport, *names])
            self.paint(item, sport, names)

    def paint(self, item, sport, names):
        urls = [self.urls.get((sport, team_key(name))) for name in names]
        ready = [url if url in self.images else "" for url in urls]
        if item.data(ROLE + 1) == ready:
            return
        canvas = QPixmap(SIZE * 2)
        canvas.setDevicePixelRatio(2)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        for index, url in enumerate(ready):
            x = 1 + 42 * index
            painter.setBrush(QColor("#edf3ff" if url else "#32456d"))
            painter.drawEllipse(x, 2, 38, 38)
            if url:
                image = self.images[url]
                size = image.size().scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatio)
                w, h = size.width() // 2, size.height() // 2
                painter.drawPixmap(QRect(x+19-w//2, 21-h//2, w, h), image)
            else:
                painter.save()
                painter.setPen(QColor("#dfebff"))
                font = painter.font()
                font.setBold(True)
                font.setPixelSize(12)
                painter.setFont(font)
                initials = "".join(part[0] for part in names[index].split()[:2]).upper()
                painter.drawText(QRect(x, 2, 38, 38), Qt.AlignmentFlag.AlignCenter, initials)
                painter.restore()
        painter.end()
        item.setIcon(QIcon(canvas))
        item.setData(ROLE + 1, ready)

    def update(self):
        for url, job in list(self.pending.items()):
            if not job.done():
                continue
            del self.pending[url]
            pixmap = QPixmap()
            try:
                loaded = pixmap.loadFromData(job.result(), "PNG")
            except Exception:
                loaded = False
            if loaded:
                self.images[url] = pixmap.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation)
            else:
                self.retry[url] = time.monotonic() + 300
        for view in self.lists:
            if not view.isVisible():
                continue
            first = max(0, view.indexAt(view.viewport().rect().topLeft()).row())
            for index in range(first, view.count()):
                item = view.item(index)
                rect = view.visualItemRect(item)
                if rect.top() >= view.viewport().height():
                    break
                data = item.data(ROLE)
                if not data or rect.bottom() < 0:
                    continue
                sport, *names = data
                for name in names:
                    url = self.urls.get((sport, team_key(name)))
                    if (url and url not in self.images and url not in self.pending and
                            len(self.pending) < 5 and self.retry.get(url, 0) < time.monotonic()):
                        self.pending[url] = self.pool.submit(logo_bytes, url, self.folder)
                self.paint(item, sport, names)

    def close(self):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
