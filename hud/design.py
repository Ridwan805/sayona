"""Shared visual components for the desktop shell and sports page."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
import math
import re
import time
from urllib.request import urlopen

from PySide6.QtCore import Qt, QSize, QRect, QRectF, QTimer, QEvent, QPointF
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QStyledItemDelegate, QStyle, QVBoxLayout, QWidget, QListWidgetItem,
)

from sports.team_badges import ROLE

U = int(Qt.ItemDataRole.UserRole)
MATCH, KIND, ARTICLE, BOOKED = U + 5, U + 6, U + 7, U + 8
LEFT = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
RIGHT = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
CENTER = Qt.AlignmentFlag.AlignCenter
ICONS = {
    "down": "M6 9l6 6 6-6",
    "Briefing": "M4 3h13v17H5a2 2 0 0 1-2-2V3h1 M17 8h4v10a2 2 0 0 1-2 2h-2 M7 7h6 M7 11h6 M7 15h4",
    "Sports": "M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0 M12 7l5 4-2 5H9l-2-5z M12 7V3 M7 11L3 9 M17 11l4-2 M9 16l-3 3 M15 16l3 3",
    "Reminders": "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M3 10h18 M8 3v4 M16 3v4 M7 15l3 3 6-5",
    "My PC": "M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M12 17v4 M7 21h10",
    "News Alerts": "M12 10a2 2 0 1 1 0 4a2 2 0 1 1 0-4 M8 7q-5 5 0 10 M16 7q5 5 0 10 M5 4q-8 8 0 16 M19 4q8 8 0 16",
    "Assistant": "M10 3Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 3Z M19 2v6 M16 5h6",
    "Settings": "M10 2h4l1 3 3 1 3 0 1 4-2 2 2 3-2 4-3-1-2 1-1 3h-4l-1-3-3-1-2 1-2-4 2-3-2-2 2-4h3l2-1z M16 12a4 4 0 1 1-8 0a4 4 0 1 1 8 0",
    "prefs": "M3 7h5m4 0h9M3 17h11m4 0h3 M12 7a2 2 0 1 1-4 0a2 2 0 1 1 4 0 M18 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0",
    "refresh": "M20 11a8 8 0 1 0-1 5 M20 4v7h-7",
    "search": "M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0M15 15l6 6",
    "send": "M12 20V4M5 11l7-7 7 7",
    "star": "M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z",
    "bell": "M4 17h16l-2-4v-3a6 6 0 0 0-12 0v3z M10 20q2 3 4 0",
    "clock": "M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0 M12 6v6l4 2",
    "mic": "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0z M5 10v1a7 7 0 0 0 14 0v-1 M12 18v4 M9 22h6",
    "trophy": "M7 3h10v6a5 5 0 0 1-10 0z M7 5H3q0 6 5 6 M17 5h4q0 6-5 6 M12 14v6 M7 21h10",
    "arrow": "M5 19L19 5M6 5h13v13",
    "sound": "M3 9h4l5-5v16l-5-5H3z M16 8q4 4 0 8 M19 5q6 7 0 14",
}


@lru_cache(maxsize=96)
def icon(name, color="#dce4f6", filled=False):
    markup = (f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
              f'<path d="{ICONS[name]}" fill="{color if filled else "none"}" stroke="{color}" '
              'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    with QPainter(pix) as p:
        QSvgRenderer(markup.encode()).render(p)
    return QIcon(pix)


def named(widget, name):
    widget.setObjectName(name)
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    return widget


def label(text, style="muted"):
    return named(QLabel(text), style)


def button(text, action, glyph=None, style="", tip=""):
    b = named(QPushButton(text), style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if glyph:
        b.setIcon(icon(glyph, "#111427" if style == "primary" else "#dce4f6"))
        b.setIconSize(QSize(19, 19))
    if action:
        b.clicked.connect(action)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    return b


def column(style="", margin=0, gap=10):
    box = named(QWidget(), style)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return box, layout


@lru_cache(maxsize=72)
def orb_frame(frame):
    """Layer curved luminous filaments across a shaded sphere."""
    t = math.tau * frame / 72
    pix = QPixmap(216, 216)
    pix.fill(Qt.GlobalColor.transparent)
    with QPainter(pix) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        glow = QRadialGradient(108, 108, 108)
        for at, c in [(0, "#162344"), (.76, "#1824ad"), (.81, "#0095fe"), (.87, "#405333f1"), (1, "#00154cec")]:
            glow.setColorAt(at, QColor(c))
        p.setBrush(glow)
        p.drawEllipse(0, 0, 216, 216)
        path = QPainterPath()
        path.addEllipse(20, 20, 176, 176)
        p.setClipPath(path)
        base = QRadialGradient(125, 101, 103)
        for at, c in [(0, "#161047"), (.55, "#111c62"), (.78, "#29369e"), (.94, "#248af5"), (1, "#022255")]:
            base.setColorAt(at, QColor(c))
        p.fillPath(path, base)
        p.translate(108, 108)
        p.rotate(-26 + 9*math.cos(t))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for j, colors in enumerate([("#09dfff","#4766ff","#c28bff"),("#30a5ff","#bf97ff","#8d45ff"),("#00baff","#1f6bff","#933aff")]):
            grad = QLinearGradient(-90, 0, 90, 0)
            for pos, color in zip((0, .54, 1), colors):
                grad.setColorAt(pos, QColor(color))
            wave = 35 * math.sin(t + j*2.1)
            for i in range(-24, 25):
                y = -48 + j*46 + 13*math.sin(t+j)
                line = QPainterPath(QPointF(-100, y+wave+i*1.9))
                line.cubicTo(-10, y-120+i*2, 7, y+108+wave+i*2.5, 101, y-21-i*1.8)
                p.setOpacity(.06 + .46*math.exp(-abs(i)/4))
                p.setPen(QPen(grad, 2.7))
                p.drawPath(line)
            p.setOpacity(.82)
            p.setPen(QPen(QColor(colors[1]).lighter(155), 1.7))
            p.drawPath(line)
    return pix


class Orb(QWidget):
    def __init__(self, size=96):
        super().__init__()
        self.setFixedSize(size, size)
        self.frame = 0
        self.active = False
        self.motion = True
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    def advance(self):
        self.frame = (self.frame + (2 if self.active else 1)) % 72
        self.update()

    def showEvent(self, event):
        self.animate(self.motion)

    def hideEvent(self, event):
        self.timer.stop()

    def animate(self, enabled):
        self.motion = enabled
        if self.isVisible() and enabled:
            self.timer.start(55 if self.active else 120)
        else:
            self.timer.stop()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            inset = int(self.width()*.036*(1+math.sin(self.frame*.5))) if self.active else 0
            p.drawPixmap(self.rect().adjusted(inset, inset, -inset, -inset), orb_frame(self.frame))


class Dropdown(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            icon("down", "#aebcda").paint(painter, QRect(self.width()-22, self.height()//2-8, 16, 16))


def composer(placeholder, action, microphone=None):
    box = named(QWidget(), "composer")
    row = QHBoxLayout(box)
    row.setContentsMargins(12, 8, 10, 8)
    row.addWidget(Orb(36))
    edit = named(QLineEdit(), "prompt")
    edit.setPlaceholderText(placeholder)
    edit.setAccessibleName(placeholder)
    edit.setMinimumWidth(50)
    edit.returnPressed.connect(action)
    row.addWidget(edit, 1)
    if microphone:
        row.addWidget(button("", microphone, "mic", "quiet", "Dictate one message"))
    send = button("", action, "send", "primary", "Send message")
    send.setFixedSize(38, 38)
    send.setStyleSheet("QPushButton#primary {padding:0; min-height:0; border:0; border-radius:18px; background:#a39eff;}")
    row.addWidget(send)
    return box, edit


def draw_text(p, rect, value, size=14, color="#f1f5f9", weight=500, align=LEFT):
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(rect, align, p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, max(1, rect.width())))


def card_start(p, opt):
    p.save()
    p.setClipRect(opt.rect)
    p.translate(opt.rect.topLeft())
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    w, h = opt.rect.width(), opt.rect.height()
    if opt.state & QStyle.StateFlag.State_Selected:
        p.fillRect(0, 0, w, h, QColor("#222d49"))
    elif opt.state & QStyle.StateFlag.State_MouseOver:
        p.fillRect(0, 0, w, h, QColor("#18233a"))
    p.fillRect(8, h-1, w-16, 1, QColor("#28344a"))
    return w, h


def score_text(score):
    match = re.fullmatch(r"(\d{1,3})\s*[–-]\s*(\d{1,3})", score)
    if not match:
        match = re.fullmatch(r"(?:[^|]*?\s)?(\d{1,3})\s*\|\s*(?:[^|]*?\s)?(\d{1,3})", score)
    return " – ".join(match.groups()) if match else ""


def can_remind(row):
    return row[6] == "pre" and row[3] not in ("Postponed", "Time TBD", "Delayed") and row[0].timestamp() > time.time()


class MatchDelegate(QStyledItemDelegate):
    def __init__(self, view, toggle):
        super().__init__(view)
        self.toggle = toggle

    def sizeHint(self, opt, idx):
        kind = idx.data(KIND)
        if kind in ("date", "league"):
            return QSize(0, 48 if kind == "date" else 39)
        row = idx.data(MATCH)
        if not row:
            return super().sizeHint(opt, idx)
        return QSize(0, 84 if row[6] != "pre" or " · " in row[2] else 66)

    def editorEvent(self, event, model, opt, idx):
        row = idx.data(MATCH)
        if row and can_remind(row) and event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
            if event.position().x() >= opt.rect.right() - 42 and event.button() == Qt.MouseButton.LeftButton:
                if event.type() == QEvent.Type.MouseButtonRelease:
                    QTimer.singleShot(0, lambda: self.toggle(row))
                return True
        return super().editorEvent(event, model, opt, idx)

    def paint(self, p, opt, idx):
        kind, row = idx.data(KIND), idx.data(MATCH)
        if not kind and not row:
            return super().paint(p, opt, idx)
        w, h = card_start(p, opt)
        if kind == "date":
            draw_text(p, QRect(12, 0, w-148, h), idx.data(), 18, weight=700)
            icon("clock").paint(p, QRect(w-131, 16, 17, 17))
            draw_text(p, QRect(w-108, 0, 104, h), idx.data(KIND+10), 13, "#becbe2")
        elif kind == "league":
            p.fillRect(0, 0, w, h-1, QColor("#151e32"))
            icon("trophy", "#afabff").paint(p, QRect(12, 9, 21, 21))
            draw_text(p, QRect(43, 0, w-138, h), idx.data(), 14, "#e1e6fd", 600)
            draw_text(p, QRect(w-98, 0, 86, h), idx.data(KIND+10), 12, "#b3bfd6", 400, RIGHT)
        else:
            when, _, title, status, score, _, state = row
            teams = idx.data(ROLE)
            mid, cy = w//2, 33
            if teams:
                _, home, away = teams
                size = 34 if w > 490 else 25
                space = 56 if w > 490 else 43
                font_size = 15 if w > 630 else 13
                width = mid-space-size-13
                draw_text(p, QRect(4, 0, width, 66), home, font_size, align=RIGHT)
                draw_text(p, QRect(mid+space+size+9, 0, width-(37 if state == "pre" else 0), 66), away, font_size)
                pix = idx.data(Qt.ItemDataRole.DecorationRole)
                if pix:
                    pair = pix.pixmap(168, 84)
                    for i, x in enumerate((mid-space-size, mid+space)):
                        p.drawPixmap(QRect(x, cy-size//2, size, size), pair,
                                     QRect(i*pair.width()//2, 0, pair.width()//2, pair.height()))
                center = when.strftime("%I:%M %p").lstrip("0")
                sub = title.partition(" · ")[2]
                if state != "pre":
                    compact = score_text(score) if teams[0] != "Cricket" else ""
                    center = compact or ("LIVE" if state == "in" else "Final")
                    detail = "Full time" if status.startswith("Final ·") else status
                    sub = "   ·   ".join(filter(None, [sub, "" if compact else score, detail]))
                elif not can_remind(row):
                    center = status if status in ("Postponed", "Time TBD", "Delayed") else "Pending"
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#412038" if state == "in" else "#202b43"))
                p.drawRoundedRect(QRect(mid-space+6, cy-15, 2*space-12, 30), 7, 7)
                draw_text(p, QRect(mid-space, cy-15, space*2, 30), center, (17 if "–" in center else 14) if w>490 else 12,
                          "#ff8196" if state=="in" else "#eef3ff", 600, CENTER)
                if sub:
                    draw_text(p, QRect(6, 54, w-12, 23), sub, 13, "#bac8e0", 500, CENTER)
            else:
                draw_text(p, QRect(12, 7, w-60, 26), title, 15, weight=600)
                draw_text(p, QRect(12, 34, w-40, 24), " · ".join(filter(None, [when.strftime("%I:%M %p"),status,score])), 13, "#b8c6e1")
            if can_remind(row):
                active = bool(idx.data(BOOKED))
                icon("bell", "#aaa4ff" if active else "#bfcae0", active).paint(p, QRect(w-33, 21, 22, 22))
        p.restore()


class Photos:
    """Small bounded image cache for photos supplied by RSS publishers."""
    def __init__(self, owner):
        self.images = OrderedDict()
        self.jobs = {}
        self.failed = {}
        self.views = []
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.timer = QTimer(owner)
        self.timer.timeout.connect(self.poll)
        self.timer.start(350)

    @staticmethod
    def read(url):
        with urlopen(url, timeout=8) as response:
            return response.read(1_500_000)

    def request(self, url):
        if url in self.images:
            self.images.move_to_end(url)
            return self.images[url]
        if (url.startswith("https://ichef.bbci.co.uk/") and url not in self.jobs
                and len(self.jobs)<4 and time.monotonic()>self.failed.get(url,0)):
            self.jobs[url] = self.pool.submit(self.read, url)
        return None

    def poll(self):
        for url, job in list(self.jobs.items()):
            if not job.done():
                continue
            del self.jobs[url]
            pix = QPixmap()
            try:
                ok = pix.loadFromData(job.result())
            except Exception:
                ok = False
            if ok:
                self.images[url] = pix
                if len(self.images)>64:
                    self.images.popitem(last=False)
            else:
                self.failed[url] = time.monotonic()+600
            for view in self.views:
                view.viewport().update()

    def close(self):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)


class NewsDelegate(QStyledItemDelegate):
    def __init__(self, view, photos, hero=False):
        super().__init__(view)
        self.photos, self.hero = photos, hero
        photos.views.append(view)

    def sizeHint(self, opt, idx):
        if not idx.data(ARTICLE):
            return super().sizeHint(opt,idx)
        return QSize(0, 240 if self.hero and idx.row()==0 and idx.data(ARTICLE)[2] else 105)

    def paint(self, p, opt, idx):
        data = idx.data(ARTICLE)
        if not data:
            return super().paint(p,opt,idx)
        title, source, url = data
        w,h = card_start(p,opt)
        lead = h > 165
        x,y = 8, 9
        if url:
            rect = QRect(8, 10, w-16 if lead else min(108, w//3), 140 if lead else 82)
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), 8, 8)
            p.save()
            p.setClipPath(path)
            pic = self.photos.request(url)
            if pic:
                scaled = pic.size().scaled(rect.size(),Qt.AspectRatioMode.KeepAspectRatioByExpanding)
                target = QRect(0,0,scaled.width(),scaled.height())
                target.moveCenter(rect.center())
                p.drawPixmap(target, pic)
            else:
                p.fillRect(rect, QColor("#263553"))
                icon("Briefing","#a6b0da").paint(p,QRect(rect.center().x()-13,rect.center().y()-13,26,26))
            p.restore()
            if lead:
                y = 155
            else:
                x = rect.right()+13
        font = QFont("Segoe UI")
        font.setPixelSize(17 if lead else 14)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#eff3ff"))
        width = max(10, w-x-8)
        fm = p.fontMetrics()
        for i in range(2 if lead else 3):
            if not title:
                break
            line = fm.elidedText(title,Qt.TextElideMode.ElideRight,width)
            if line != title and i < (1 if lead else 2):
                line = line.rstrip("…")
                if " " in line:
                    line = line.rsplit(" ",1)[0]
            p.drawText(QRect(x,y,width,fm.height()),LEFT,line)
            title = title[len(line):].strip()
            y += fm.height()
        draw_text(p, QRect(x,h-28,width,20),source,12,"#a9b7d0",400)
        p.restore()


def news_item(title, source, url, link):
    item = QListWidgetItem(title + "\n" + source)
    item.setData(ARTICLE, [title,source,url or ""])
    item.setData(U,link)
    item.setToolTip(title)
    return item


WEATHER = U + 20


class ChatDelegate(QStyledItemDelegate):
    """Wrap chat bubbles against the viewport, including when a sidebar moves."""
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def measure(self, idx):
        text = idx.data() or ""
        user = text.startswith("You · ")
        pair = bool(idx.data(ROLE))
        pad = 112 if pair else 32
        width = max(160, int(self.view.viewport().width() * (.77 if user else .93)) - pad - 20)
        font = QFont("Segoe UI")
        font.setPixelSize(15)
        metrics = QFontMetrics(font)
        flags = Qt.TextFlag.TextWordWrap
        if any(metrics.horizontalAdvance(word) > width for word in text.split()):
            flags = Qt.TextFlag.TextWrapAnywhere
        rect = metrics.boundingRect(QRect(0, 0, width, 100000), int(flags), text)
        return font, text, flags, user, pair, min(width, rect.width()+4)+pad, max(48 if pair else 23, rect.height())+22

    def sizeHint(self, opt, idx):
        return QSize(0, self.measure(idx)[-1]+12)

    def paint(self, p, opt, idx):
        font, text, flags, user, pair, width, height = self.measure(idx)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(opt.rect)
        p.translate(opt.rect.topLeft())
        x = opt.rect.width()-width-6 if user else 3
        active = opt.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        weather = bool(idx.data(WEATHER))
        color = "#343263" if user else "#163337" if weather else "#141e32"
        p.setBrush(QColor(color).lighter(120 if active else 100))
        p.setPen(QColor("#454c75" if user else "#283953"))
        p.drawRoundedRect(QRect(x, 5, width, height), 13, 13)
        left = x+15
        if pair and (pix := idx.data(Qt.ItemDataRole.DecorationRole)):
            pix.paint(p, QRect(x+8, 5+(height-42)//2, 84, 42))
            left += 80
        p.setFont(font)
        p.setPen(QColor("#b3f0e3" if weather else "#f1f5f9"))
        p.drawText(QRect(left, 16, width-(left-x)-15, height-19), int(flags), text)
        p.restore()


DEFAULT_GREETING = "Good {time_of_day}, {name}. How can I help you today?"
DEFAULT_USER_NAME = "sir"


def format_greeting(template, name, now=None):
    hour = (now or datetime.now()).hour
    tod = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    cleaned = (template or DEFAULT_GREETING).strip() or DEFAULT_GREETING
    user = (name or DEFAULT_USER_NAME).strip() or DEFAULT_USER_NAME
    try:
        return cleaned.format(name=user, time_of_day=tod)
    except (KeyError, ValueError, IndexError):
        return cleaned


class VoiceMeter(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(94, 19)
        self.level = 0
        self.setToolTip("Microphone input level")

    def set_level(self, level):
        bars = int(min(15, math.log1p(level / 40) * 3.4))
        if self.level != bars:
            self.level = bars
            self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            for i in range(15):
                height = 4 + i
                painter.fillRect(i * 6, 19 - height, 4, height,
                                 QColor("#26e5eb" if i < self.level else "#2c4057"))


class HudPanel(QWidget):
    """Fine grid, edge markers and traces behind the five live instruments."""
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        glow = QRadialGradient(w / 2, h / 2, w * .56)
        glow.setColorAt(0, QColor("#0d3550"))
        glow.setColorAt(.5, QColor("#092035"))
        glow.setColorAt(1, QColor("#061423"))
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 15, 15)
        p.fillPath(frame, glow)
        p.setPen(QPen(QColor("#18506a"), 1))
        p.drawPath(frame)
        p.setClipPath(frame)
        p.setPen(QColor(87, 196, 240, 13))
        for x in range(w // 2 % 22, w, 22):
            p.drawLine(x, 0, x, h)
        for y in range(h // 2 % 22, h, 22):
            p.drawLine(0, y, w, y)
        for x, y in ((0, 0), (0, h), (w, 0), (w, h)):
            p.save()
            p.translate(x, y)
            p.scale(-1 if x else 1, -1 if y else 1)
            p.setPen(QPen(QColor(70, 181, 221, 110), 1.2))
            p.drawLine(11, 30, 11, 18)
            p.drawLine(11, 18, 18, 11)
            p.drawLine(18, 11, 58, 11)
            p.setPen(QPen(QColor(70, 181, 221, 60), 1))
            edge = w // 2 - 100
            p.drawLine(94, 20, edge, 20)
            p.drawLine(edge, 20, edge + 11, 31)
            for i in range(4):
                p.drawLine(66 + i*5, 14, 70 + i*5, 9)
            p.restore()


class TelemetryRing(QWidget):
    """Compact glowing circular HUD gauge for Date, CPU, Memory, or Local Time."""

    def __init__(self, title, primary="--", secondary="", progress=0.65, accent="#00e5ff", size=104):
        super().__init__()
        self.title = title
        self.primary = primary
        self.secondary = secondary
        self.progress = max(0.0, min(1.0, progress))
        self.accent = QColor(accent)
        self.setFixedSize(size, size)

    def update_values(self, primary, secondary="", progress=None):
        self.primary = primary
        self.secondary = secondary
        if progress is not None:
            self.progress = max(0.0, min(1.0, progress))
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        radius = min(cx, cy) - 10
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)

        p.setPen(QPen(QColor(0, 229, 255, 50), 1.0))
        for deg in range(0, 360, 15):
            rad = math.radians(deg)
            r1, r2 = radius + 3, radius + (6 if deg % 45 == 0 else 4.5)
            p.drawLine(cx + math.cos(rad) * r1, cy + math.sin(rad) * r1,
                       cx + math.cos(rad) * r2, cy + math.sin(rad) * r2)

        p.setPen(QPen(QColor(15, 58, 86, 160), 4))
        p.drawEllipse(rect)

        glow = QColor(self.accent)
        glow.setAlpha(60)
        p.setPen(QPen(glow, 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 90 * 16, -int(self.progress * 360 * 16))
        p.setPen(QPen(self.accent, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 90 * 16, -int(self.progress * 360 * 16))

        p.setPen(QColor("#7dd3fc"))
        p.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        p.drawText(QRectF(0, cy - 26, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.title.upper())

        p.setPen(QColor("#f0f9ff"))
        p.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        p.drawText(QRectF(0, cy - 12, self.width(), 22), Qt.AlignmentFlag.AlignCenter, self.primary)

        if self.secondary:
            p.setPen(QColor("#94a3b8"))
            p.setFont(QFont("Segoe UI", 7))
            p.drawText(QRectF(4, cy + 12, self.width() - 8, 14), Qt.AlignmentFlag.AlignCenter, self.secondary)


class ReactorCore(QWidget):
    """Interactive animated concentric HUD core showing Sayona voice state."""

    def __init__(self, on_click, label="S A Y O N A", size=280):
        super().__init__()
        self.on_click = on_click
        self.label = label
        self.state = "STANDBY"
        self.phase = 0.0
        self.level = 0.0
        self.setMinimumSize(220, 220)
        self.setMaximumSize(380, 380)
        self.resize(size, size)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Say the wake phrase or tap to start a conversation")
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._advance)
        self.motion = True

    def set_level(self, level):
        norm = max(0.0, min(1.0, float(level) / 1400.0)) if level > 0 else 0.0
        self.level = self.level * 0.55 + norm * 0.45

    def animate(self, enabled):
        self.motion = enabled
        if enabled and self.isVisible():
            if not self._anim.isActive():
                self._anim.start(40)
        else:
            self._anim.stop()

    def showEvent(self, event):
        self.animate(self.motion)

    def hideEvent(self, event):
        self._anim.stop()

    def set_state(self, state):
        if self.state != state:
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
        speed = {
            "IDLE": 0.7, "STANDBY": 0.85, "READY": 1.6, "LISTENING": 3.2,
            "THINKING": 4.8, "SPEAKING": 2.6, "MUTED": 0.25, "ERROR": 1.8, "OFFLINE": 0.5,
        }.get(self.state, 1.0)
        self.phase = (self.phase + speed) % 360.0
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_click()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        base_r = min(cx, cy) - 14

        palette = {
            "IDLE": ("#00e5ff", "#0284c7"),
            "STANDBY": ("#00e5ff", "#0284c7"),
            "READY": ("#22d3ee", "#34d399"),
            "LISTENING": ("#22d3ee", "#34d399"),
            "THINKING": ("#38bdf8", "#818cf8"),
            "SPEAKING": ("#67e8f9", "#0ea5e9"),
            "MUTED": ("#ef4444", "#7f1d1d"),
            "ERROR": ("#f59e0b", "#b45309"),
            "OFFLINE": ("#f59e0b", "#b45309"),
        }
        c1_hex, c2_hex = palette.get(self.state, palette["STANDBY"])
        c1, c2 = QColor(c1_hex), QColor(c2_hex)

        speak_pulse = 0.08 * abs(math.sin(math.radians(self.phase * 5))) if self.state == "SPEAKING" else 0.0
        audio_boost = self.level * 0.12 if self.state in ("LISTENING", "READY") else 0.0
        pulse = 1.0 + 0.04 * math.sin(math.radians(self.phase * 4)) + speak_pulse + audio_boost
        glow = QRadialGradient(cx, cy, base_r * 1.18 * pulse)
        glow_center = QColor(c1)
        glow_center.setAlpha(45 if self.state == "MUTED" else (82 if self.state in ("LISTENING", "SPEAKING", "THINKING") else 46))
        glow.setColorAt(0.0, glow_center)
        glow.setColorAt(0.7, QColor(c1.red(), c1.green(), c1.blue(), 18))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(glow)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - base_r * 1.18, cy - base_r * 1.18, base_r * 2.36, base_r * 2.36))

        p.save()
        p.translate(cx, cy)
        for tick in range(72):
            major = tick % 6 == 0
            p.setPen(QPen(QColor(c1.red(), c1.green(), c1.blue(), 165 if major else 60), 1.2))
            p.drawLine(QPointF(0, base_r + 2), QPointF(0, base_r + (9 if major else 5)))
            p.rotate(5)
        p.restore()

        if self.state in ("LISTENING", "READY", "SPEAKING"):
            wave_amp = (0.04 + self.level * 0.14) if self.state in ("LISTENING", "READY") else (0.04 + 0.06 * abs(math.sin(math.radians(self.phase * 6))))
            p.setPen(QPen(QColor(c2.red(), c2.green(), c2.blue(), 180), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for idx in range(36):
                ang = math.radians(idx * 10 + self.phase * 1.5)
                mod = abs(math.sin(ang * 3 + math.radians(self.phase * 4)))
                r_in = base_r * 0.50
                r_out = r_in + base_r * wave_amp * (0.35 + mod)
                p.drawLine(QPointF(cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in),
                           QPointF(cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out))

        for idx, (r_scale, width, span, offset_mult, col) in enumerate((
            (1.00, 1.6, 72, 1.0, QColor(c1.red(), c1.green(), c1.blue(), 130)),
            (0.90, 4.2, 110, -1.35, c1),
            (0.77, 2.8, 85, 1.85, c2),
            (0.64, 4.4, 140, -2.25, c1),
        )):
            r = base_r * r_scale
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            p.setPen(QPen(col, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            start_angle = (self.phase * offset_mult + idx * 45) % 360
            p.drawArc(rect, int(start_angle * 16), int(span * 16))
            p.drawArc(rect, int((start_angle + 180) * 16), int(span * 16))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c1.red(), c1.green(), c1.blue(), 190))
        for pt in range(4):
            ang = math.radians(self.phase * (1.2 if pt % 2 == 0 else -1.5) + pt * 90)
            pr = base_r * (0.95 if pt % 2 == 0 else 0.70)
            p.drawEllipse(QPointF(cx + math.cos(ang) * pr, cy + math.sin(ang) * pr), 2.3, 2.3)

        inner_r = base_r * 0.46
        p.setPen(QPen(QColor(c1.red(), c1.green(), c1.blue(), 165), 1.4))
        p.setBrush(QColor(4, 14, 28, 225))
        p.drawEllipse(QRectF(cx - inner_r, cy - inner_r, inner_r * 2, inner_r * 2))

        p.setPen(QColor("#f8fafc"))
        p.setFont(QFont("Segoe UI", max(10, int(base_r * 0.11)), QFont.Weight.Bold))
        text = self.label
        if p.fontMetrics().horizontalAdvance(text) > base_r:
            text = text.replace(" ", "")
        text = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(base_r))
        p.drawText(QRectF(0, cy - 20, self.width(), 22), Qt.AlignmentFlag.AlignCenter, text)

        p.setPen(c1)
        p.setFont(QFont("Segoe UI", max(8, int(base_r * 0.085)), QFont.Weight.Bold))
        p.drawText(QRectF(0, cy + 5, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.state)


class AudioWaveform(QWidget):
    """Lightweight animated microphone waveform for the bottom HUD bar."""

    def __init__(self, bars=24):
        super().__init__()
        self.bars = bars
        self.level = 0.0
        self.active = False
        self.muted = False
        self.phase = 0.0
        self.setFixedSize(128, 28)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(60)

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
        color = QColor("#ef4444" if self.muted else ("#34d399" if self.active else "#38bdf8"))
        if not self.active and not self.muted:
            color.setAlpha(110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        step = self.width() / self.bars
        mid = self.height() / 2
        for i in range(self.bars):
            wave = abs(math.sin(self.phase + i * 0.55))
            amp = (0.14 if self.muted else (0.18 + self.level * 0.78 * wave)) if self.active else 0.14
            h = max(3.0, self.height() * amp)
            p.drawRoundedRect(QRectF(i * step + 1, mid - h / 2, max(2.0, step - 2), h), 1.5, 1.5)


class HudCard(QWidget):
    """Translucent holographic HUD panel with glowing cyan border and clickable header."""

    def __init__(self, title, on_expand=None):
        super().__init__()
        self.setObjectName("hudCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            QWidget#hudCard {
                background: rgba(5, 18, 36, 195);
                border: 1px solid rgba(0, 229, 255, 70);
                border-radius: 12px;
            }
            QLabel#hudCardTitle {
                color: #38bdf8; font-size: 11px; font-weight: 700; letter-spacing: 1.4px;
            }
            QPushButton#hudExpand {
                background: rgba(14, 48, 78, 170); color: #7dd3fc;
                border: 1px solid rgba(0, 229, 255, 80); border-radius: 6px;
                padding: 2px 8px; font-size: 10px;
            }
            QPushButton#hudExpand:hover { background: rgba(20, 74, 118, 220); color: #ffffff; }
        """)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(12, 10, 12, 10)
        self.box.setSpacing(6)
        head = QHBoxLayout()
        lbl = QLabel(title.upper())
        lbl.setObjectName("hudCardTitle")
        head.addWidget(lbl, 1)
        if on_expand is not None:
            btn = QPushButton("Expand")
            btn.setObjectName("hudExpand")
            btn.clicked.connect(on_expand)
            head.addWidget(btn)
        self.box.addLayout(head)


class GreetingDialog(QDialog):
    """Customize assistant name, wake word, startup greeting, and listening mode."""

    def __init__(self, parent, assistant_name, wake_word, current_greeting, current_name,
                 auto_greet, always_listen, hands_free, speak_fn):
        super().__init__(parent)
        self.setWindowTitle("Voice, Wake Word & Greeting")
        self.setMinimumWidth(570)
        self.speak_fn = speak_fn
        self.setStyleSheet("""
            QDialog { background: #0a1628; color: #e2f1ff; font-family: "Segoe UI"; font-size: 13px; }
            QLineEdit { background: #10213a; color: #f0f9ff; border: 1px solid #2b4c7e; border-radius: 6px; padding: 7px; }
            QCheckBox { color: #cbd5e1; spacing: 8px; }
            QPushButton { background: #173a61; color: #e0f2fe; border: 1px solid #38bdf8; border-radius: 6px; padding: 7px 14px; }
            QPushButton:hover { background: #1e4d80; }
        """)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.assistant_input = QLineEdit(assistant_name)
        self.assistant_input.setMaxLength(14)
        self.assistant_input.setPlaceholderText("Sayona")
        self.wake_input = QLineEdit(wake_word)
        self.wake_input.setMaxLength(40)
        self.wake_input.setPlaceholderText("sayona (or hey jarvis)")
        self.name_input = QLineEdit(current_name)
        self.name_input.setPlaceholderText("e.g. sir, Ridwan")
        self.greeting_input = QLineEdit(current_greeting)
        self.greeting_input.setPlaceholderText(DEFAULT_GREETING)
        self.greeting_input.setCursorPosition(0)
        form.addRow("Assistant name:", self.assistant_input)
        form.addRow("Wake phrase:", self.wake_input)
        form.addRow("Your name / title:", self.name_input)
        form.addRow("Startup greeting:", self.greeting_input)
        layout.addLayout(form)

        hint = QLabel("Say your wake phrase before a request. Follow up within 25 seconds. Audio stays on this PC. Use {time_of_day} and {name} in your greeting.")
        hint.setStyleSheet("color: #7dd3fc; font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.always_listen_box = QCheckBox("Also listen for the wake phrase while minimized or in the tray")
        self.always_listen_box.setChecked(always_listen)

        self.auto_greet_box = QCheckBox("Speak greeting automatically when app opens")
        self.auto_greet_box.setChecked(auto_greet)
        layout.addWidget(self.auto_greet_box)

        self.hands_free_box = QCheckBox("Hands-free voice while Sayona is open")
        self.hands_free_box.setChecked(hands_free)
        layout.addWidget(self.hands_free_box)
        layout.addWidget(self.always_listen_box)
        self.always_listen_box.setEnabled(hands_free)
        self.hands_free_box.toggled.connect(self.always_listen_box.setEnabled)

        btn_row = QHBoxLayout()
        test_btn = QPushButton("Test greeting")
        test_btn.clicked.connect(lambda: self.speak_fn(format_greeting(self.greeting_input.text(), self.name_input.text())))
        btn_row.addWidget(test_btn)
        btn_row.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        btn_row.addWidget(buttons)
        layout.addLayout(btn_row)
