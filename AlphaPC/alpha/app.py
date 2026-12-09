"""Alpha for PC: the window."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import __version__, system
from .scanner import Category, Item, Scanner, delete_items, recommended_total, without

# --- Look -----------------------------------------------------------------------

LIGHT = dict(bg="#F4F3F8", card="#FFFFFF", text="#1A1A1F", sub="#6B6A78", primary="#5F4AF4",
             primary_hover="#4E3AE0", border="#E3E1EA", hover="#F1EFF8", danger="#E5484D",
             danger_hover="#D23A3F", green="#2EBD6B", track="#E7E5EE")
DARK = dict(bg="#0F0E14", card="#1C1B24", text="#ECEAF3", sub="#9F9DAD", primary="#8D7CFF",
            primary_hover="#A193FF", border="#2C2B36", hover="#25242F", danger="#E5484D",
            danger_hover="#F06065", green="#34C77A", track="#2C2B36")

#: Segoe MDL2 Assets glyphs (built into Windows 10 and 11). Other systems show a letter.
GLYPHS = {
    "junk": "", "recycle": "", "installers": "", "duplicates": "",
    "downloads": "", "large": "", "apps": "", "tips": "",
}
TINTS = {
    "junk": "#00A3BF", "recycle": "#E5484D", "installers": "#3DA35D", "duplicates": "#E84A7F",
    "downloads": "#2F80ED", "large": "#5B5BD6", "apps": "#8E44AD", "tips": "#E0A800",
}


def is_dark(app: QApplication) -> bool:
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:
        return app.palette().color(QPalette.ColorRole.Window).lightness() < 128


def stylesheet(c: dict) -> str:
    return f"""
    QWidget {{ color: {c['text']}; font-size: 10.5pt; }}
    QMainWindow, #page {{ background: {c['bg']}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    #card {{ background: {c['card']}; border-radius: 16px; }}
    #row:hover {{ background: {c['hover']}; border-radius: 10px; }}
    #title {{ font-size: 26pt; font-weight: 700; }}
    #h2 {{ font-size: 14pt; font-weight: 700; }}
    #big {{ font-size: 28pt; font-weight: 700; }}
    #sub {{ color: {c['sub']}; }}
    #small {{ color: {c['sub']}; font-size: 9pt; }}
    #accent {{ color: {c['primary']}; font-weight: 700; }}
    #warn {{ color: {c['danger']}; font-weight: 600; }}
    QPushButton {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px;
                   padding: 8px 16px; font-weight: 600; }}
    QPushButton:hover {{ background: {c['hover']}; }}
    QPushButton:disabled {{ color: {c['sub']}; }}
    QPushButton#primary {{ background: {c['primary']}; color: white; border: none; padding: 11px 22px; }}
    QPushButton#primary:hover {{ background: {c['primary_hover']}; }}
    QPushButton#danger {{ background: {c['danger']}; color: white; border: none; padding: 11px 22px; }}
    QPushButton#danger:hover {{ background: {c['danger_hover']}; }}
    QPushButton#primary:disabled, QPushButton#danger:disabled {{ background: {c['border']}; color: {c['sub']}; }}
    QPushButton#link {{ background: transparent; border: none; color: {c['primary']}; padding: 4px 0; text-align: left; }}
    QPushButton#link:hover {{ text-decoration: underline; }}
    QProgressBar {{ background: {c['track']}; border: none; border-radius: 4px; height: 8px; }}
    QProgressBar::chunk {{ background: {c['primary']}; border-radius: 4px; }}
    QTreeWidget {{ background: {c['card']}; border: none; border-radius: 16px; padding: 6px;
                   alternate-background-color: {c['hover']}; }}
    QTreeWidget::item {{ padding: 6px 2px; }}
    QTreeWidget::item:selected {{ background: {c['hover']}; color: {c['text']}; }}
    QHeaderView::section {{ background: {c['card']}; color: {c['sub']}; border: none;
                            border-bottom: 1px solid {c['border']}; padding: 6px; font-weight: 600; }}
    #bottombar {{ background: {c['card']}; border-top: 1px solid {c['border']}; }}
    """


def format_bytes(n: int) -> str:
    """Sizes the way Windows Explorer shows them (1 KB = 1024 bytes)."""
    if n < 1024:
        return f"{n} bytes"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1024
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if n < 10 and unit in ("GB", "TB") else f"{n:.0f} {unit}"
    return ""


def format_age(ts: float) -> str:
    days = int((time.time() - ts) // 86400)
    if days < 1:
        return "today"
    if days < 2:
        return "yesterday"
    if days < 30:
        return f"{days} days ago"
    if days < 365:
        months = days // 30
        return "a month ago" if months == 1 else f"{months} months ago"
    years = days // 365
    return "a year ago" if years == 1 else f"{years} years ago"


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def resource(name: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return str(base / "assets" / name)


# --- Small widgets --------------------------------------------------------------

def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return w


def button(text: str, name: str | None = None) -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


class Card(QFrame):
    def __init__(self, spacing: int = 10, margins: int = 20):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(margins, margins, margins, margins)
        self.box.setSpacing(spacing)


class IconTile(QLabel):
    def __init__(self, key: str, fallback: str):
        has_glyphs = "Segoe MDL2 Assets" in QFontDatabase.families()
        super().__init__(GLYPHS.get(key, "") if has_glyphs else fallback[:1].upper())
        self.setFixedSize(40, 40)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = "font-family: 'Segoe MDL2 Assets'; font-size: 15pt;" if has_glyphs else "font-weight: 700; font-size: 14pt;"
        self.setStyleSheet(f"background: {TINTS.get(key, '#5F4AF4')}; color: white; border-radius: 11px; {font}")


class Ring(QWidget):
    """Used space as a ring, with the part Alpha can free in green."""

    def __init__(self, colors: dict, size: int = 116):
        super().__init__()
        self.colors = colors
        self.used = 0.0
        self.freeable = 0.0
        self.setFixedSize(size, size)

    def set_values(self, used: float, freeable: float) -> None:
        self.used = max(0.0, min(used, 1.0))
        self.freeable = max(0.0, min(freeable, self.used))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        stroke = 13
        rect = QRectF(stroke / 2, stroke / 2, self.width() - stroke, self.height() - stroke)
        p.setPen(QPen(QColor(self.colors["track"]), stroke))
        p.drawArc(rect, 0, 360 * 16)
        pen = QPen(QColor(self.colors["primary"]), stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, int(-self.used * 360 * 16))
        if self.freeable > 0.002:
            green = QPen(QColor(self.colors["green"]), stroke)
            green.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(green)
            start = 90 - (self.used - self.freeable) * 360
            p.drawArc(rect, int(start * 16), int(-self.freeable * 360 * 16))
        p.setPen(QColor(self.colors["text"]))
        f = QFont(self.font())
        f.setPointSizeF(15)
        f.setBold(True)
        p.setFont(f)
        p.drawText(rect.adjusted(0, -10, 0, -10), Qt.AlignmentFlag.AlignCenter, f"{round(self.used * 100)}%")
        f.setPointSizeF(8.5)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(self.colors["sub"]))
        p.drawText(rect.adjusted(0, 22, 0, 22), Qt.AlignmentFlag.AlignCenter, "used")


class ClickRow(QFrame):
    clicked = Signal()

    def __init__(self, key: str, title: str, subtitle: str, trailing: str = "", accent: bool = False):
        super().__init__()
        self.setObjectName("row")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(14)
        row.addWidget(IconTile(key, title))
        text = QVBoxLayout()
        text.setSpacing(1)
        t = label(title)
        t.setStyleSheet("font-weight: 600; font-size: 11.5pt;")
        text.addWidget(t)
        text.addWidget(label(subtitle, "sub"))
        row.addLayout(text, 1)
        if trailing:
            row.addWidget(label(trailing, "accent" if accent else "sub"))
        row.addWidget(label("›", "sub"))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


def clear(layout) -> None:
    while layout.count():
        child = layout.takeAt(0)
        widget = child.widget()
        if widget:
            widget.hide()  # deleteLater only takes effect later; hide it now
            widget.setParent(None)
            widget.deleteLater()
        elif child.layout():
            clear(child.layout())


# --- Background work ------------------------------------------------------------------

class Worker(QThread):
    progress = Signal(float, str)
    done = Signal(object)

    def __init__(self, job):
        super().__init__()
        self.job = job
        self.stop = False

    def run(self) -> None:
        result = self.job(lambda f, m: self.progress.emit(f, m), lambda: self.stop)
        self.done.emit(result)


# --- Pages ------------------------------------------------------------------------------

def page_scroll(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    holder = QWidget()
    outer = QHBoxLayout(holder)
    outer.setContentsMargins(28, 22, 28, 28)
    outer.addStretch(1)
    content.setMaximumWidth(880)
    content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    outer.addWidget(content, 100)
    outer.addStretch(1)
    area.setWidget(holder)
    return area


class Header(QWidget):
    def __init__(self, title: str, on_back=None, right: QWidget | None = None):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 6)
        if on_back:
            back = button("‹  Back")
            back.clicked.connect(on_back)
            row.addWidget(back)
            row.addSpacing(10)
            t = label(title, "h2")
            t.setStyleSheet("font-size: 18pt; font-weight: 700;")
        else:
            t = label(title, "title")
        row.addWidget(t, 1)
        if right:
            row.addWidget(right)


class HomePage(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.content = QWidget()
        self.col = QVBoxLayout(self.content)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(14)
        outer.addWidget(page_scroll(self.content))

    def refresh(self) -> None:
        clear(self.col)
        w = self.win
        rescan = None
        if w.phase == "done":
            rescan = button("⟳  Scan again")
            rescan.clicked.connect(w.start_scan)
        self.col.addWidget(Header("Alpha", right=rescan))
        self.col.addWidget(self.drives_card())

        if w.phase == "idle":
            self.col.addWidget(self.start_card())
        elif w.phase == "scanning":
            self.col.addWidget(self.scanning_card())
        else:
            self.col.addWidget(self.recommend_card())
            self.col.addWidget(self.categories_card())

        if w.cleaned_note:
            note = Card()
            note.box.addWidget(label(w.cleaned_note, wrap=True))
            if w.recycle_waiting:
                empty = button("Empty Recycle Bin")
                empty.clicked.connect(w.empty_recycle_bin)
                note.box.addWidget(empty, 0, Qt.AlignmentFlag.AlignLeft)
            self.col.addWidget(note)

        more = Card(spacing=2, margins=10)
        if system.IS_WINDOWS:
            apps = ClickRow("apps", "Installed programs", "See which programs take the most space, and uninstall them")
            apps.clicked.connect(lambda: w.show_page(w.apps_page))
            more.box.addWidget(apps)
        tips = ClickRow("tips", "More ways to free space", "Windows clean-up, hibernation file, restore points, games…")
        tips.clicked.connect(lambda: w.show_page(w.tips_page))
        more.box.addWidget(tips)
        self.col.addWidget(more)

        if w.cleaned_total > 0:
            footer = label(f"✨  {format_bytes(w.cleaned_total)} cleaned with Alpha so far", "small")
            footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.col.addWidget(footer)
        self.col.addStretch(1)
        # Lay out now, so the new widgets never show for a frame at their default sizes.
        self.col.activate()
        self.content.adjustSize()
        self.content.parentWidget().adjustSize()

    def drives_card(self) -> QWidget:
        card = Card(spacing=18)
        freeable, _ = recommended_total(self.win.categories)
        system_drive = os.environ.get("SystemDrive", "C:").rstrip("\\").upper() + "\\" if system.IS_WINDOWS else "/"
        drives = system.drives()
        if not drives:
            card.box.addWidget(label("Couldn't read your drives.", "sub"))
        grid = QHBoxLayout()
        grid.setSpacing(28)
        for d in drives[:3]:
            here = freeable if d.path.upper() == system_drive.upper() else 0
            ring = Ring(self.win.colors)
            ring.set_values(d.used_fraction, here / d.total if d.total else 0)
            row = QHBoxLayout()
            row.setSpacing(16)
            row.addWidget(ring)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addStretch(1)
            text.addWidget(label(d.label + (" (Windows)" if system.IS_WINDOWS and here == freeable and len(drives) > 1 else ""), "sub"))
            text.addWidget(label(format_bytes(d.free), "big"))
            text.addWidget(label(f"free of {format_bytes(d.total)}", "sub"))
            if here:
                g = label(f"●  {format_bytes(here)} Alpha can free")
                g.setStyleSheet(f"color: {self.win.colors['green']}; font-weight: 600;")
                text.addWidget(g)
            text.addStretch(1)
            row.addLayout(text)
            grid.addLayout(row)
        grid.addStretch(1)
        card.box.addLayout(grid)
        return card

    def start_card(self) -> QWidget:
        card = Card()
        card.box.addWidget(label("Find what you can delete", "h2"))
        card.box.addWidget(label(
            "Alpha looks for temporary and cache files, old installers, duplicate files, forgotten downloads "
            "and huge files, then tells you what's safe to remove. Nothing is deleted until you say so, "
            "and your own files go to the Recycle Bin first.", "sub", wrap=True))
        go = button("Scan my PC", "primary")
        go.clicked.connect(self.win.start_scan)
        card.box.addSpacing(4)
        card.box.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft)
        return card

    def scanning_card(self) -> QWidget:
        card = Card()
        top = QHBoxLayout()
        top.addWidget(label("Scanning…", "h2"), 1)
        self.percent = label("0%", "sub")
        top.addWidget(self.percent)
        card.box.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        card.box.addWidget(self.bar)
        self.message = label("Getting ready…", "small")
        card.box.addWidget(self.message)
        cancel = button("Cancel")
        cancel.clicked.connect(self.win.cancel_scan)
        card.box.addWidget(cancel, 0, Qt.AlignmentFlag.AlignLeft)
        return card

    def set_progress(self, fraction: float, message: str) -> None:
        if hasattr(self, "bar") and self.bar is not None:
            try:
                self.bar.setValue(int(fraction * 1000))
                self.percent.setText(f"{int(fraction * 100)}%")
                self.message.setText(message)
            except RuntimeError:
                pass  # widgets were replaced

    def recommend_card(self) -> QWidget:
        card = Card()
        size, count = recommended_total(self.win.categories)
        if size > 0:
            card.box.addWidget(label("Alpha recommends deleting", "sub"))
            card.box.addWidget(label(format_bytes(size), "big"))
            card.box.addWidget(label(
                f"{plural(count, 'item')}: temporary files, extra copies, old installers and downloads. "
                "One copy of every duplicate is always kept.", "sub", wrap=True))
            go = button(f"Free up {format_bytes(size)}", "primary")
            go.clicked.connect(self.win.delete_all_recommended)
            card.box.addSpacing(4)
            row = QHBoxLayout()
            row.addWidget(go)
            row.addSpacing(12)
            row.addWidget(label("or open a category below to choose yourself", "small"))
            row.addStretch(1)
            card.box.addLayout(row)
        else:
            card.box.addWidget(label("✔  Nothing obvious to delete. Check your large files and the tips below.", wrap=True))
        return card

    def categories_card(self) -> QWidget:
        card = Card(spacing=2, margins=10)
        for c in self.win.categories:
            if not c.items:
                subtitle = "Nothing found"
            elif c.grouped:
                sets = len({i.group for i in c.items})
                subtitle = f"{plural(sets, 'set')} · {format_bytes(c.total_size)}"
            elif c.key == "junk":
                subtitle = f"{plural(len(c.items), 'location')} · {format_bytes(c.total_size)}"
            elif c.key == "recycle":
                subtitle = f"{c.items[0].note} · {format_bytes(c.total_size)}"
            else:
                subtitle = f"{plural(len(c.items), 'file')} · {format_bytes(c.total_size)}"
            trailing = format_bytes(c.recommended_size) if c.recommended_size else ("Review" if c.items else "")
            row = ClickRow(c.key, c.title, subtitle, trailing, accent=bool(c.recommended_size))
            row.clicked.connect(lambda key=c.key: self.win.open_category(key))
            card.box.addWidget(row)
        return card


class ReviewPage(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.key = ""
        self.items: list[Item] = []
        self.setObjectName("page")
        self.updating = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(28, 22, 28, 12)
        col.setSpacing(10)
        self.header_slot = QVBoxLayout()
        col.addLayout(self.header_slot)
        self.advice = label("", "sub", wrap=True)
        col.addWidget(self.advice)

        tools = QHBoxLayout()
        for text, fn in (("Select recommended", self.select_recommended), ("Select all", self.select_all), ("Select none", self.select_none)):
            b = button(text)
            b.clicked.connect(fn)
            tools.addWidget(b)
        tools.addStretch(1)
        tools.addWidget(label("Double-click a file to show it in its folder", "small"))
        col.addLayout(tools)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Name", "Size", "Modified", "Location"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.setUniformRowHeights(True)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(0, 300)
        header.resizeSection(1, 90)
        header.resizeSection(2, 120)
        self.tree.itemChanged.connect(self.on_changed)
        self.tree.itemDoubleClicked.connect(self.on_double_click)
        col.addWidget(self.tree, 1)
        outer.addWidget(body, 1)

        bar = QFrame()
        bar.setObjectName("bottombar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(28, 12, 28, 12)
        self.summary = label("", "sub")
        row.addWidget(self.summary, 1)
        self.delete_btn = button("Delete", "danger")
        self.delete_btn.clicked.connect(self.delete_selected)
        row.addWidget(self.delete_btn)
        outer.addWidget(bar)

    def show_category(self, key: str) -> None:
        self.key = key
        c = self.win.category(key)
        clear(self.header_slot)
        self.header_slot.addWidget(Header(c.title if c else "", on_back=self.win.go_home))
        if not c:
            return
        self.advice.setText(c.advice + ("" if c.to_recycle_bin else " These are deleted permanently."))
        self.populate(c)

    def populate(self, c: Category) -> None:
        self.updating = True
        self.tree.clear()
        self.items = c.items
        self.tree.setRootIsDecorated(c.grouped)
        groups: dict[int, QTreeWidgetItem] = {}
        for index, item in enumerate(c.items):
            parent = None
            if c.grouped:
                parent = groups.get(item.group)
                if parent is None:
                    copies = [i for i in c.items if i.group == item.group]
                    parent = QTreeWidgetItem([f"Set {len(groups) + 1}: {len(copies)} copies of {item.name}",
                                              format_bytes(sum(i.size for i in copies)), "", ""])
                    f = parent.font(0)
                    f.setBold(True)
                    parent.setFont(0, f)
                    parent.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    self.tree.addTopLevelItem(parent)
                    groups[item.group] = parent
            name = item.name + ("   (best copy, keep)" if item.keep else "")
            when = "" if item.kind != "file" else datetime.fromtimestamp(item.mtime).strftime("%d %b %Y")
            where = item.path.replace(os.pathsep, "   ·   ") if item.kind == "junk" else item.note
            row = QTreeWidgetItem([name, format_bytes(item.size), when, where])
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(0, Qt.CheckState.Checked if item.recommended else Qt.CheckState.Unchecked)
            row.setData(0, Qt.ItemDataRole.UserRole, index)
            row.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.setToolTip(0, item.path)
            if item.keep:
                row.setForeground(0, QColor(self.win.colors["green"]))
            (parent.addChild(row) if parent else self.tree.addTopLevelItem(row))
        self.tree.expandAll()
        self.updating = False
        self.update_summary()

    def rows(self):
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top.childCount():
                for j in range(top.childCount()):
                    yield top.child(j)
            elif top.data(0, Qt.ItemDataRole.UserRole) is not None:
                yield top

    def checked(self) -> list[Item]:
        return [self.items[r.data(0, Qt.ItemDataRole.UserRole)] for r in self.rows()
                if r.checkState(0) == Qt.CheckState.Checked]

    def set_checked(self, predicate) -> None:
        self.updating = True
        for r in self.rows():
            item = self.items[r.data(0, Qt.ItemDataRole.UserRole)]
            r.setCheckState(0, Qt.CheckState.Checked if predicate(item) else Qt.CheckState.Unchecked)
        self.updating = False
        self.update_summary()

    def select_recommended(self) -> None:
        self.set_checked(lambda i: i.recommended)

    def select_all(self) -> None:
        self.set_checked(lambda i: True)

    def select_none(self) -> None:
        self.set_checked(lambda i: False)

    def on_changed(self, *_args) -> None:
        if not self.updating:
            self.update_summary()

    def on_double_click(self, row: QTreeWidgetItem, _col: int) -> None:
        index = row.data(0, Qt.ItemDataRole.UserRole)
        if index is not None and self.items[index].kind == "file":
            system.show_in_folder(self.items[index].path)

    def update_summary(self) -> None:
        chosen = self.checked()
        c = self.win.category(self.key)
        if not c or not c.items:
            self.summary.setText("Nothing left here. 🎉")
            self.delete_btn.setEnabled(False)
            self.delete_btn.setText("Delete")
            return
        warn = ""
        if c.grouped:
            for g in {i.group for i in c.items}:
                if all(i in chosen for i in c.items if i.group == g):
                    warn = "  ·  ⚠ You're deleting every copy in at least one set"
                    break
        where = "They go to the Recycle Bin." if c.to_recycle_bin else "Deleted permanently."
        self.summary.setText(f"{plural(len(chosen), 'item')} selected  ·  {where}{warn}")
        self.delete_btn.setEnabled(bool(chosen))
        self.delete_btn.setText(f"Delete {format_bytes(sum(i.size for i in chosen))}" if chosen else "Delete")

    def delete_selected(self) -> None:
        self.win.delete(self.checked())


class AppsPage(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.apps: list[system.InstalledApp] = []
        self.setObjectName("page")
        col = QVBoxLayout(self)
        col.setContentsMargins(28, 22, 28, 22)
        col.setSpacing(10)
        settings_btn = button("Open Apps settings")
        settings_btn.clicked.connect(lambda: system.open_target("ms-settings:appsfeatures"))
        col.addWidget(Header("Installed programs", on_back=win.go_home, right=settings_btn))
        col.addWidget(label(
            "Programs sorted by the space they take. Uninstalling runs the program's own uninstaller. "
            "Store apps and games may only appear in Apps settings.", "sub", wrap=True))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Program", "Size", "Installed", "Publisher"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        header = self.tree.header()
        header.resizeSection(0, 340)
        header.resizeSection(1, 90)
        header.resizeSection(2, 110)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self.on_select)
        col.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.summary = label("", "sub")
        row.addWidget(self.summary, 1)
        self.uninstall_btn = button("Uninstall", "danger")
        self.uninstall_btn.clicked.connect(self.uninstall)
        row.addWidget(self.uninstall_btn)
        col.addLayout(row)

    def load(self) -> None:
        self.apps = system.installed_apps()
        self.tree.clear()
        for index, app in enumerate(self.apps):
            date = app.install_date
            if len(date) == 8 and date.isdigit():
                date = f"{date[6:]}/{date[4:6]}/{date[:4]}"
            row = QTreeWidgetItem([app.name, format_bytes(app.size) if app.size else "—", date, app.publisher])
            row.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.setData(0, Qt.ItemDataRole.UserRole, index)
            self.tree.addTopLevelItem(row)
        total = sum(a.size for a in self.apps)
        self.summary.setText(f"{plural(len(self.apps), 'program')} · {format_bytes(total)}" if self.apps
                             else "No programs found (this list is only available on Windows).")
        self.on_select()

    def selected(self) -> system.InstalledApp | None:
        items = self.tree.selectedItems()
        return self.apps[items[0].data(0, Qt.ItemDataRole.UserRole)] if items else None

    def on_select(self) -> None:
        app = self.selected()
        self.uninstall_btn.setEnabled(app is not None)
        self.uninstall_btn.setText(f"Uninstall {app.name[:40]}" if app else "Uninstall")

    def uninstall(self) -> None:
        app = self.selected()
        if not app:
            return
        answer = QMessageBox.question(self, "Uninstall", f"Open the uninstaller for {app.name}?")
        if answer == QMessageBox.StandardButton.Yes and not system.run_uninstaller(app):
            QMessageBox.information(self, "Uninstall", "Couldn't start the uninstaller. Opening Apps settings instead.")
            system.open_target("ms-settings:appsfeatures")


TIPS = [
    ("Turn on Storage Sense",
     "Windows cleans temporary files and the Recycle Bin automatically.",
     ["Open Settings › System › Storage.", "Turn on Storage Sense.", "Click it to choose how often it runs."],
     "Open Storage settings", "ms-settings:storagesense"),
    ("Remove old Windows updates",
     "Often 5–30 GB, especially after a big Windows update (Windows.old).",
     ["Open Disk Cleanup and choose drive C:.", "Click Clean up system files.",
      "Tick Windows Update Cleanup and Previous Windows installation(s), then OK."],
     "Open Disk Cleanup", "cleanmgr.exe"),
    ("Turn off hibernation",
     "Frees a file as big as your RAM (often 8–32 GB). Skip this on laptops if you use Hibernate.",
     ["Click Start, type cmd, right-click Command Prompt and choose Run as administrator.",
      "Type  powercfg /h off  and press Enter.", "This also turns off Fast Startup; your PC just boots a little slower."],
     None, None),
    ("Limit System Restore",
     "Restore points can use 5–10% of your drive.",
     ["Open System Protection.", "Select drive C: and click Configure.",
      "Set Max Usage to about 5%, or click Delete to remove old restore points."],
     "Open System Protection", "SystemPropertiesProtection.exe"),
    ("Uninstall games you've finished",
     "Modern games take 50–150 GB each.",
     ["Steam: Settings › Storage shows every game by size.", "Epic, Xbox app and Battle.net have the same in their library.",
      "You can always download a game again later; your saves are usually in the cloud."],
     "Open Apps settings", "ms-settings:appsfeatures"),
    ("Let OneDrive free up space",
     "Keeps files in the cloud and downloads them only when you open them.",
     ["Right-click a big folder inside OneDrive.", "Choose Free up space.", "The files stay listed and open normally when you need them."],
     None, None),
    ("Save new files on another drive",
     "If you have a second drive, send new apps, music and videos there.",
     ["Open Settings › System › Storage › Advanced storage settings.", "Click Where new content is saved.", "Pick the other drive for each type."],
     "Open save locations", "ms-settings:savelocations"),
]


class TipsPage(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        col.addWidget(Header("More ways to free space", on_back=win.go_home))
        col.addWidget(label("Things Windows keeps that Alpha can't safely remove for you. Each takes a minute.", "sub", wrap=True))
        for title, impact, steps, action, target in TIPS:
            card = Card(spacing=6)
            card.box.addWidget(label(title, "h2"))
            card.box.addWidget(label(impact, "sub", wrap=True))
            for n, step in enumerate(steps, 1):
                card.box.addWidget(label(f"{n}.  {step}", wrap=True))
            if action and system.IS_WINDOWS:
                b = button(action)
                b.clicked.connect(lambda _=False, t=target: system.open_target(t))
                card.box.addSpacing(4)
                card.box.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            col.addWidget(card)
        col.addStretch(1)
        outer.addWidget(page_scroll(content))


# --- Window ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self, colors: dict):
        super().__init__()
        self.colors = colors
        self.settings = QSettings("Alpha", "AlphaPC")
        self.cleaned_total = int(self.settings.value("cleanedBytes", 0))
        self.phase = "idle"
        self.categories: list[Category] = []
        self.cleaned_note = ""
        self.recycle_waiting = False
        self.worker: Worker | None = None
        #: Threads still finishing (e.g. a cancelled scan). Qt crashes if a running thread is destroyed.
        self.background: set[Worker] = set()

        self.setWindowTitle("Alpha")
        self.setWindowIcon(QIcon(resource("alpha.png")))
        self.resize(1040, 780)
        self.setMinimumSize(760, 560)

        self.stack = QStackedWidget()
        self.home = HomePage(self)
        self.review = ReviewPage(self)
        self.apps_page = AppsPage(self)
        self.tips_page = TipsPage(self)
        for page in (self.home, self.review, self.apps_page, self.tips_page):
            self.stack.addWidget(page)
        self.setCentralWidget(self.stack)
        self.home.refresh()

    # Navigation
    def show_page(self, page: QWidget) -> None:
        if page is self.apps_page:
            self.apps_page.load()
        self.stack.setCurrentWidget(page)

    def go_home(self) -> None:
        self.home.refresh()
        self.stack.setCurrentWidget(self.home)

    def category(self, key: str) -> Category | None:
        return next((c for c in self.categories if c.key == key), None)

    def open_category(self, key: str) -> None:
        self.review.show_category(key)
        self.stack.setCurrentWidget(self.review)

    # Scanning
    def start_scan(self) -> None:
        if self.phase == "scanning":
            return
        self.phase = "scanning"
        self.cleaned_note = ""
        self.home.refresh()
        worker = self.run(lambda progress, cancelled: Scanner(progress=progress, cancelled=cancelled).scan())
        worker.progress.connect(self.home.set_progress)
        worker.done.connect(lambda categories, w=worker: self.scan_done(w, categories))

    def run(self, job) -> Worker:
        worker = Worker(job)
        self.worker = worker
        self.background.add(worker)
        worker.finished.connect(lambda w=worker: self.background.discard(w))
        worker.start()
        return worker

    def scan_done(self, worker: Worker, categories: list[Category]) -> None:
        if worker.stop or worker is not self.worker:
            return  # cancelled
        self.categories = categories
        self.phase = "done"
        self.worker = None
        self.home.refresh()

    def cancel_scan(self) -> None:
        if self.worker:
            self.worker.stop = True
            self.worker = None
        self.phase = "done" if self.categories else "idle"
        self.home.refresh()

    # Deleting
    def delete_all_recommended(self) -> None:
        seen, items = set(), []
        for c in self.categories:
            for i in c.recommended:
                if (i.kind, i.path) not in seen:
                    seen.add((i.kind, i.path))
                    items.append(i)
        self.delete(items)

    def delete(self, items: list[Item]) -> None:
        if not items:
            return
        size = sum(i.size for i in items)
        permanent = sum(i.size for i in items if not i.recycle)
        recycled = size - permanent
        parts = []
        if permanent:
            parts.append(f"{format_bytes(permanent)} of temporary files will be deleted permanently.")
        if recycled:
            parts.append(f"{format_bytes(recycled)} of your files will go to the Recycle Bin.")
        answer = QMessageBox.question(
            self, "Delete files", f"Delete {plural(len(items), 'item')} ({format_bytes(size)})?\n\n" + "\n".join(parts))
        if answer != QMessageBox.StandardButton.Yes:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        worker = self.run(lambda progress, cancelled: delete_items(items, progress))
        worker.done.connect(self.delete_done)

    def delete_done(self, result) -> None:
        QApplication.restoreOverrideCursor()
        self.worker = None
        self.categories = without(self.categories, result.deleted)
        self.refresh_recycle_bin()
        self.cleaned_total += result.freed + result.recycled
        self.settings.setValue("cleanedBytes", self.cleaned_total)

        note = []
        if result.freed:
            note.append(f"Freed {format_bytes(result.freed)}.")
        if result.recycled:
            note.append(f"Moved {format_bytes(result.recycled)} to the Recycle Bin. Empty it to get that space back.")
            self.recycle_waiting = True
        if result.failed:
            note.append(f"{plural(len(result.failed), 'item')} couldn't be deleted (probably in use). Close other programs and try again.")
        self.cleaned_note = " ".join(note)

        if self.stack.currentWidget() is self.review:
            self.review.show_category(self.review.key)
        else:
            self.home.refresh()

    def refresh_recycle_bin(self) -> None:
        c = self.category("recycle")
        if c is None:
            return
        size, count = system.recycle_bin_size()
        c.items = [Item("Recycle Bin", size, time.time(), recommended=True, kind="recycle",
                        note=plural(count, "item"))] if size > 0 else []

    def empty_recycle_bin(self) -> None:
        size, _ = system.recycle_bin_size()
        if system.empty_recycle_bin():
            self.cleaned_note = f"Emptied the Recycle Bin and freed {format_bytes(size)}."
        else:
            self.cleaned_note = "Couldn't empty the Recycle Bin."
        self.recycle_waiting = False
        self.refresh_recycle_bin()
        self.home.refresh()


def make_app(argv: list[str]) -> tuple[QApplication, dict]:
    app = QApplication(argv)
    app.setApplicationName("Alpha")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"])
    font.setPointSizeF(10.5)
    app.setFont(font)
    colors = DARK if is_dark(app) else LIGHT
    app.setStyleSheet(stylesheet(colors))
    return app, colors


def self_test(out_dir: str) -> int:
    """Scan, render the main screens to PNGs and write a text report. Used by CI."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    app, colors = make_app(sys.argv[:1])
    win = MainWindow(colors)
    win.resize(1040, 900)
    win.show()
    lines = [f"Alpha {__version__} on {sys.platform}"]
    for d in system.drives():
        lines.append(f"Drive {d.label}: {format_bytes(d.free)} free of {format_bytes(d.total)}")
    started = time.time()
    win.categories = Scanner().scan()
    win.phase = "done"
    lines.append(f"Scan took {time.time() - started:.1f}s")
    for c in win.categories:
        lines.append(f"{c.title}: {len(c.items)} items, {format_bytes(c.total_size)}, recommended {format_bytes(c.recommended_size)}")
        for i in c.items[:8]:
            lines.append(f"    {'[x]' if i.recommended else '[ ]'} {'KEEP ' if i.keep else ''}{i.name}  {format_bytes(i.size)}")
    size, count = recommended_total(win.categories)
    lines.append(f"Recommended: {count} items, {format_bytes(size)}")
    lines.append(f"Installed programs: {len(system.installed_apps())}")
    def settle() -> None:
        for _ in range(10):
            app.processEvents()
            time.sleep(0.02)

    win.home.refresh()
    settle()
    win.grab().save(str(out / "home.png"))
    for key in ("duplicates", "junk"):
        win.open_category(key)
        settle()
        win.grab().save(str(out / f"{key}.png"))
    win.show_page(win.tips_page)
    settle()
    win.grab().save(str(out / "tips.png"))
    (out / "report.txt").write_text("\n".join(lines), encoding="utf-8")
    return 0


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        return self_test(sys.argv[2])
    app, colors = make_app(sys.argv)
    win = MainWindow(colors)
    win.show()
    return app.exec()
