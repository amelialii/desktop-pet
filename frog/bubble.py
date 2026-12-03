"""The speech bubble that floats above the frog."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from . import system

PAD_X, PAD_Y, TAIL, MAX_TEXT_W = 14, 10, 10, 260


class Bubble(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = ""
        self.on_click: Callable[[], None] | None = None
        self.font_ = QFont()
        self.font_.setPointSize(13)
        self.hide_timer = QTimer(self, singleShot=True, timeout=self.hide)

    def say(self, text: str, anchor: QPoint, ms: int = 3500, on_click: Callable[[], None] | None = None) -> None:
        """Show `text` with the tail pointing at `anchor` (global coords). Empty text = hide."""
        if not text:
            self.hide()
            return
        self.text, self.on_click = text, on_click
        fm = QFontMetrics(self.font_)
        hint = "\nclick to show in Finder" if on_click and system.IS_MAC else ("\nclick to show" if on_click else "")
        self.text_full = text + hint
        r = fm.boundingRect(QRect(0, 0, MAX_TEXT_W, 1000), Qt.TextWordWrap | Qt.AlignHCenter, self.text_full)
        self.resize(r.width() + 2 * PAD_X + 2, r.height() + 2 * PAD_Y + TAIL + 2)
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
        p.setPen(QColor(40, 35, 25))
        p.drawText(QRectF(PAD_X, PAD_Y, w - 2 * PAD_X, h - 2 * PAD_Y), Qt.TextWordWrap | Qt.AlignCenter, self.text_full)

    def mousePressEvent(self, _event) -> None:
        self.hide()  # first, so a bubble opened by the click stays up
        if self.on_click:
            self.on_click()
