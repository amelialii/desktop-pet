"""The speech bubble that floats above the frog."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from . import system

PAD_X, PAD_Y, TAIL, MAX_TEXT_W = 14, 10, 10, 260
BTN_H, BTN_PAD, BTN_GAP = 24, 12, 8  # buttons under the text, e.g. [Copy] [Toss]
INK = QColor(40, 35, 25)


class Bubble(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = ""
        self.on_click: Callable[[], None] | None = None
        self.actions: list[tuple[str, Callable[[], None]]] = []
        self.button_rects: list[QRectF] = []
        self.hover = -1
        self.setMouseTracking(True)
        self.font_ = QFont()
        self.font_.setPointSize(13)
        self.hide_timer = QTimer(self, singleShot=True, timeout=self.hide)

    def say(self, text: str, anchor: QPoint, ms: int = 3500, on_click: Callable[[], None] | None = None,
            actions: list[tuple[str, Callable[[], None]]] | None = None) -> None:
        """Show `text` with the tail pointing at `anchor` (global coords). Empty text = hide.

        `actions` are (label, callback) buttons drawn under the text.
        """
        if not text:
            self.hide()
            return
        self.text, self.on_click, self.actions, self.hover = text, on_click, actions or [], -1
        fm = QFontMetrics(self.font_)
        hint = "\nclick to show in Finder" if on_click and system.IS_MAC else ("\nclick to show" if on_click else "")
        self.text_full = text + hint
        r = fm.boundingRect(QRect(0, 0, MAX_TEXT_W, 1000), Qt.TextWordWrap | Qt.AlignHCenter, self.text_full)
        widths = [fm.horizontalAdvance(label) + 2 * BTN_PAD for label, _ in self.actions]
        row_w = sum(widths) + BTN_GAP * max(0, len(widths) - 1)
        w = max(r.width(), row_w) + 2 * PAD_X + 2
        h = r.height() + 2 * PAD_Y + TAIL + 2 + (BTN_H + 8 if self.actions else 0)
        self.text_h = r.height()
        x, y = (w - row_w) / 2, PAD_Y + r.height() + 8
        self.button_rects = []
        for bw in widths:
            self.button_rects.append(QRectF(x, y, bw, BTN_H))
            x += bw + BTN_GAP
        self.ms = ms
        self.resize(w, h)
        self.follow(anchor)
        self.show()
        self.raise_()
        system.prepare_window(self)
        self.update()
        self.hide_timer.start(ms)

    def follow(self, anchor: QPoint) -> None:
        """Sit above `anchor`, but slide/drop so the whole bubble stays on screen."""
        x, y = anchor.x() - self.width() // 2, anchor.y() - self.height()
        screen = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(x, area.left() + 4), area.right() - self.width() - 4)
        y = min(max(y, area.top() + 4), area.bottom() - self.height() - 4)
        self.move(x, y)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width() - 2, self.height() - TAIL - 2
        path = QPainterPath()
        path.addRoundedRect(QRectF(1, 1, w, h), 12, 12)
        cx = self.width() / 2
        tail = QPainterPath()
        tail.addPolygon(QPolygonF([QPointF(cx - 8, h - 1), QPointF(cx + 8, h - 1), QPointF(cx, h + TAIL)]))
        path = path.united(tail)
        p.setPen(QPen(QColor(60, 50, 30), 1.5))
        p.setBrush(QColor(255, 253, 245, 245))
        p.drawPath(path)
        p.setFont(self.font_)
        p.setPen(INK)
        p.drawText(QRectF(PAD_X, PAD_Y, w - 2 * PAD_X, self.text_h), Qt.TextWordWrap | Qt.AlignCenter, self.text_full)
        for i, (r, (label, _)) in enumerate(zip(self.button_rects, self.actions)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(60, 45, 25, 45 if i == self.hover else 20))
            p.drawRoundedRect(r, BTN_H / 2, BTN_H / 2)
            p.setPen(INK)
            p.drawText(r, Qt.AlignCenter, label)

    def _button_at(self, pos: QPointF) -> int:
        return next((i for i, r in enumerate(self.button_rects) if r.contains(pos)), -1)

    def mouseMoveEvent(self, e) -> None:
        if (i := self._button_at(e.position())) != self.hover:
            self.hover = i
            self.update()

    def enterEvent(self, _e) -> None:
        if self.actions:
            self.hide_timer.stop()  # stay up while you're deciding

    def leaveEvent(self, _e) -> None:
        self.hover = -1
        self.update()
        if self.actions and self.isVisible():
            self.hide_timer.start(min(self.ms, 2500))

    def mousePressEvent(self, e) -> None:
        button = self._button_at(e.position())
        self.hide()  # first, so a bubble opened by the click stays up
        if button >= 0:
            self.actions[button][1]()
        elif self.on_click:
            self.on_click()
