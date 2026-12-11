"""The little pouch beside the frog that shows what's in its pocket.

Folded: a stack of file icons and a count. Drag it to take everything out.
Click it to open the list: drag one file out, click a name to show it in Finder,
x to take it out without dropping it anywhere.
Screenshots the frog caught also get a trash button.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QFileInfo, QMimeData, QPoint, QPointF, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDrag, QFont, QImage, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFileIconProvider, QToolTip, QWidget

from . import system
from .pocket import Pocket

FOLDED = QSize(66, 66)
OPEN_W, ROW_H, HEAD_H, MAX_ROWS = 230, 30, 34, 7
INK, PAPER, EDGE, ACCENT = QColor(60, 45, 25), QColor(255, 253, 245, 245), QColor(60, 50, 30), QColor(235, 170, 40)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}


class PocketShelf(QWidget):
    def __init__(self, pocket: Pocket, on_take: Callable[[list[Path], bool], None], on_add: Callable[[list[Path]], None]):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.pocket, self.on_take, self.on_add = pocket, on_take, on_add
        self.expanded = False
        self.scroll = 0
        self.hover: object = None  # "all", "head", "clear", ("row", i), ("x", i) or ("trash", i)
        self.press: tuple[QPoint, object] | None = None
        self.drop_hover = False
        self._icons: dict[str, QPixmap] = {}
        self.on_resize: Callable[[], None] = lambda: None  # the frog moves us back into place
        self.on_toss: Callable[[Path], None] = lambda path: None  # move a caught screenshot to the Trash
        self.setFixedSize(FOLDED)

    # --- showing ---------------------------------------------------------------

    def sync(self) -> None:
        """Match what's in the pocket: hide when empty, resize when opened/closed."""
        if not len(self.pocket):
            self.expanded = False
        self.scroll = max(0, min(self.scroll, len(self.pocket) - MAX_ROWS))
        if self.expanded:
            rows = min(len(self.pocket), MAX_ROWS)
            self.setFixedSize(OPEN_W, HEAD_H + rows * ROW_H + 8)
        else:
            self.setFixedSize(FOLDED)
        self.on_resize()
        self.update()

    def follow(self, body: QRectF, area: QRectF) -> None:
        """Sit beside the frog's feet, on whichever side has room (right first)."""
        y = body.bottom() - self.height()
        x = body.right() + 2
        if x + self.width() > area.right() - 4:
            x = body.left() - self.width() - 2
        x = min(max(x, area.left() + 4), area.right() - self.width() - 4)
        y = min(max(y, area.top() + 4), area.bottom() - self.height() - 2)
        self.move(int(x), int(y))

    def toggle(self) -> None:
        self.expanded = not self.expanded
        if self.expanded:
            self.pocket.prune()
        self.sync()

    # --- what's where ------------------------------------------------------------

    def rows(self) -> list[tuple[int, QRectF]]:
        shown = self.pocket.items[self.scroll:self.scroll + MAX_ROWS]
        return [(self.scroll + k, QRectF(6, HEAD_H + k * ROW_H, OPEN_W - 12, ROW_H)) for k in range(len(shown))]

    def clear_rect(self) -> QRectF:
        return QRectF(OPEN_W - 66, 7, 58, 20)

    def _at(self, pos: QPointF):
        if not self.expanded:
            return "all"
        if self.clear_rect().contains(pos):
            return "clear"
        if pos.y() < HEAD_H:
            return "head"
        for i, r in self.rows():
            if r.contains(pos):
                if pos.x() > r.right() - 26:
                    return ("x", i)
                if pos.x() > r.right() - 50 and self.pocket.is_caught(self.pocket.items[i]):
                    return ("trash", i)
                return ("row", i)
        return None

    def _files_for(self, spot) -> list[Path]:
        if spot in ("all", "head"):
            return list(self.pocket.items)
        if isinstance(spot, tuple):
            return [self.pocket.items[spot[1]]]
        return []

    # --- mouse ---------------------------------------------------------------------

    def event(self, e) -> bool:
        if e.type() == QEvent.ToolTip:
            spot = self._at(QPointF(e.pos()))
            tips = {
                "all": "Drag to take everything out · click to open",
                "head": "Drag to take everything out · click to fold",
                "clear": "Empty the pocket (files stay where they are)",
            }
            if isinstance(spot, tuple):
                path = self.pocket.items[spot[1]]
                tip = {"x": "Take out of pocket", "trash": "Move to Trash"}.get(
                    spot[0], f"{path}\nDrag out · click to show in Finder")
            else:
                tip = tips.get(spot, "")
            QToolTip.showText(e.globalPos(), tip, self)
            return True
        return super().event(e)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self.press = (e.position().toPoint(), self._at(e.position()))

    def mouseMoveEvent(self, e) -> None:
        if self.press and (e.position().toPoint() - self.press[0]).manhattanLength() > 5:
            spot, self.press = self.press[1], None
            if spot != "clear" and (files := self._files_for(spot)):
                self._drag_out(files)
            return
        spot = self._at(e.position())
        if spot != self.hover:
            self.hover = spot
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        if not self.press:
            return
        spot, self.press = self.press[1], None
        if spot in ("all", "head"):
            self.toggle()
        elif spot == "clear":
            self.on_take([], False)  # empty list = the whole pocket
        elif isinstance(spot, tuple) and spot[0] == "x":
            self.on_take([self.pocket.items[spot[1]]], False)
        elif isinstance(spot, tuple) and spot[0] == "trash":
            self.on_toss(self.pocket.items[spot[1]])
        elif isinstance(spot, tuple):
            system.reveal(self.pocket.items[spot[1]])

    def leaveEvent(self, _e) -> None:
        self.hover = None
        self.update()

    def wheelEvent(self, e) -> None:
        if self.expanded and len(self.pocket) > MAX_ROWS:
            self.scroll -= 1 if e.angleDelta().y() > 0 else -1
            self.sync()

    def _drag_out(self, files: list[Path]) -> None:
        files = [f for f in files if f.exists()]
        if not files:
            self.pocket.prune()
            self.sync()
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(f)) for f in files])
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self._stack_pixmap(files, 56))
        drag.setHotSpot(QPoint(28, 28))
        # Copy only: whatever you drop it on gets a copy, and the original is never moved.
        if drag.exec(Qt.CopyAction, Qt.CopyAction) == Qt.CopyAction:
            self.on_take(files, True)

    # --- dropping more files straight into the pouch ------------------------------

    @staticmethod
    def _paths(mime) -> list[Path]:
        if not mime.hasUrls():
            return []
        return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile() and Path(u.toLocalFile()).exists()]

    def dragEnterEvent(self, e) -> None:
        if e.source() is None and self._paths(e.mimeData()):  # not our own drag coming back
            e.acceptProposedAction()
            self.drop_hover = True
            self.update()
        else:
            e.ignore()

    def dragLeaveEvent(self, _e) -> None:
        self.drop_hover = False
        self.update()

    def dropEvent(self, e) -> None:
        self.drop_hover = False
        e.acceptProposedAction()
        self.on_add(self._paths(e.mimeData()))

    # --- drawing ---------------------------------------------------------------------

    def icon(self, path: Path, size: int) -> QPixmap:
        key = f"{path}|{size}|{self.devicePixelRatioF()}"
        if key not in self._icons:
            px = int(size * self.devicePixelRatioF())
            pm = QPixmap()
            if path.suffix.lower() in IMAGE_EXTS:  # a real thumbnail for pictures
                reader = QImageReader(str(path))
                reader.setAutoTransform(True)
                s = reader.size()
                if s.isValid() and s.width() > 0 and s.height() > 0:
                    reader.setScaledSize(s.scaled(px, px, Qt.KeepAspectRatio))
                    img = reader.read()
                    if not img.isNull():
                        pm = QPixmap.fromImage(img)
            if pm.isNull():
                provider = QFileIconProvider()
                icon = provider.icon(QFileInfo(str(path)))
                if icon.isNull():
                    icon = provider.icon(QFileIconProvider.Folder if path.is_dir() else QFileIconProvider.File)
                pm = icon.pixmap(QSize(size, size), self.devicePixelRatioF())
            pm.setDevicePixelRatio(self.devicePixelRatioF())
            if pm.toImage().convertToFormat(QImage.Format_Alpha8).constBits().tobytes().strip(b"\0"):
                self._icons[key] = pm  # don't remember a blank icon: macOS sometimes isn't ready yet
            return pm
        return self._icons[key]

    def _stack_pixmap(self, files: list[Path], size: int) -> QPixmap:
        dpr = self.devicePixelRatioF()
        out = QPixmap(int(size * dpr), int(size * dpr))
        out.setDevicePixelRatio(dpr)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self._draw_stack(p, files, QRectF(0, 0, size, size))
        if len(files) > 1:
            self._badge(p, len(files), QPointF(size - 10, 10))
        p.end()
        return out

    def _draw_stack(self, p: QPainter, files: list[Path], box: QRectF) -> None:
        """Up to three icons fanned out like a little pile."""
        shown = files[:3][::-1]
        icon = box.width() * 0.62
        for k, f in enumerate(shown):
            off = len(shown) - 1 - k  # the newest ends up on top, in the middle
            angle = (-9, 8, 0)[off] if len(shown) > 1 else 0
            p.save()
            p.translate(box.center() + QPointF((-5, 5, 0)[off] if len(shown) > 1 else 0, 0))
            p.rotate(angle)
            pm = self.icon(f, int(icon))
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            r = QRectF(-w / 2, -h / 2, w, h)
            if f.suffix.lower() in IMAGE_EXTS:  # photos get a white border, like a print
                p.setPen(QPen(QColor(0, 0, 0, 50), 1))
                p.setBrush(QColor("white"))
                p.drawRect(r.adjusted(-2, -2, 2, 2))
            p.drawPixmap(r, pm, QRectF(pm.rect()))
            p.restore()

    @staticmethod
    def _trash_icon(p: QPainter, c: QPointF, hot: bool) -> None:
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(60, 45, 25, 40))
            p.drawEllipse(c, 10, 10)
        p.setPen(QPen(INK, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawLine(c + QPointF(-5, -3.5), c + QPointF(5, -3.5))  # lid
        p.drawLine(c + QPointF(-1.5, -5.5), c + QPointF(1.5, -5.5))  # handle
        p.drawRoundedRect(QRectF(c.x() - 3.5, c.y() - 2, 7, 8), 1.2, 1.2)  # can

    @staticmethod
    def _badge(p: QPainter, n: int, c: QPointF) -> None:
        text = str(n) if n < 100 else "99+"
        font = QFont()
        font.setPointSize(10)
        font.setBold(True)
        p.setFont(font)
        w = max(18, p.fontMetrics().horizontalAdvance(text) + 10)
        r = QRectF(c.x() - w / 2, c.y() - 9, w, 18)
        p.setPen(QPen(QColor("white"), 1.5))
        p.setBrush(ACCENT.darker(105))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor("white"))
        p.drawText(r, Qt.AlignCenter, text)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        items = self.pocket.items
        frame = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setPen(QPen(ACCENT.darker(110) if self.drop_hover else EDGE, 2.5 if self.drop_hover else 1.5))
        p.setBrush(QColor(255, 246, 220, 250) if self.drop_hover or self.hover == "all" else PAPER)
        p.drawRoundedRect(frame, 14, 14)

        if not self.expanded:
            self._draw_stack(p, items, QRectF(4, 6, 56, 56))
            if items:
                self._badge(p, len(items), QPointF(self.width() - 14, 13))
            return

        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        p.setFont(font)
        p.setPen(INK)
        p.drawText(QRectF(14, 7, 140, 20), Qt.AlignLeft | Qt.AlignVCenter, f"Pocket · {len(items)}")
        font.setBold(False)
        font.setPointSize(11)
        p.setFont(font)
        cr = self.clear_rect()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(60, 45, 25, 40 if self.hover == "clear" else 16))
        p.drawRoundedRect(cr, 10, 10)
        p.setPen(INK)
        p.drawText(cr, Qt.AlignCenter, "Empty")

        fm = p.fontMetrics()
        for i, r in self.rows():
            path = items[i]
            hot = isinstance(self.hover, tuple) and self.hover[1] == i
            if hot:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(60, 45, 25, 22))
                p.drawRoundedRect(r, 8, 8)
            pm = self.icon(path, 22)
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            p.drawPixmap(QRectF(r.x() + 6 + (22 - w) / 2, r.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
            p.setPen(INK)
            caught = self.pocket.is_caught(path)
            name = fm.elidedText(path.name, Qt.ElideMiddle, int(r.width() - (90 if caught and hot else 66)))
            p.drawText(QRectF(r.x() + 36, r.y(), r.width() - 66, r.height()), Qt.AlignLeft | Qt.AlignVCenter, name)
            if hot:
                c = QPointF(r.right() - 13, r.center().y())
                if self.hover[0] == "x":
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(60, 45, 25, 40))
                    p.drawEllipse(c, 10, 10)
                p.setPen(QPen(INK, 1.8, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(c + QPointF(-3.5, -3.5), c + QPointF(3.5, 3.5))
                p.drawLine(c + QPointF(-3.5, 3.5), c + QPointF(3.5, -3.5))
                if caught:
                    self._trash_icon(p, QPointF(r.right() - 37, r.center().y()), self.hover[0] == "trash")
        if len(items) > MAX_ROWS:  # a thin scroll hint
            track = QRectF(self.width() - 5, HEAD_H, 2, MAX_ROWS * ROW_H)
            frac = MAX_ROWS / len(items)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(60, 45, 25, 70))
            p.drawRoundedRect(QRectF(track.x(), track.y() + track.height() * self.scroll / len(items),
                                     2, track.height() * frac), 1, 1)
