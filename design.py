"""Shared visual components for the desktop shell and sports page."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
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
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStyledItemDelegate, QStyle,
    QVBoxLayout, QWidget, QListWidgetItem,
)

from team_badges import ROLE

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
