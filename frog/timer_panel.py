"""The small countdown panel that sits by the frog while the Pomodoro timer is open."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QToolTip, QWidget

from . import system
from .pomodoro import Pomodoro

W, H = 164, 112
INK, PAPER, EDGE = QColor(60, 45, 25), QColor(255, 253, 245, 245), QColor(60, 50, 30)
COLORS = {"focus": QColor(235, 170, 40), "break": QColor(95, 165, 110), "ready": QColor(150, 140, 120)}
TIPS = {"play": "Start", "pause": "Pause", "restart": "Restart", "end": "End", "close": "Close timer"}


class TimerPanel(QWidget):
    def __init__(self, pomodoro: Pomodoro, on_button: Callable[[str], None]) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setFixedSize(W, H)
        self.pomodoro, self.on_button = pomodoro, on_button
        self.hover: str | None = None
        self.pressed: str | None = None
        self._shown = None

    def open(self) -> None:
        if not self.isVisible():
            self.show()
            system.prepare_window(self)
        self.refresh()

    def refresh(self) -> None:
        """Repaint only when something you can see has changed (about once a second)."""
        p = self.pomodoro
        state = (p.phase, p.clock(), p.paused)
        if state != self._shown:
            self._shown = state
            self.update()

    def follow(self, top: QPoint, bottom: QPoint, area: QRectF) -> bool:
        """Sit above the frog's head, or under its feet if there's no room. True if above."""
        above = top.y() - H - 4 >= area.top()
        y = top.y() - H - 4 if above else min(bottom.y() + 4, area.bottom() - H)
        x = min(max(top.x() - W / 2, area.left() + 4), area.right() - W - 4)
        self.move(int(x), int(y))
        return above

    # --- buttons ----------------------------------------------------------------

    def buttons(self) -> dict[str, QRectF]:
        out = {"close": QRectF(W - 28, 6, 22, 22)}
        main = "pause" if self.pomodoro.running else "play"
        names = [main] if self.pomodoro.phase == "ready" else ["restart", main, "end"]
        size, gap = 30, 12
        x = (W - len(names) * size - (len(names) - 1) * gap) / 2
        for n in names:
            out[n] = QRectF(x, H - 41, size, size)
            x += size + gap
        return out

    def tip(self, name: str) -> str:
        phase = self.pomodoro.phase
        if name == "play" and self.pomodoro.paused:
            return "Resume"
        if name == "end":
            return "End focus, take a break" if phase == "focus" else "End break"
        return TIPS[name]

    def _at(self, pos: QPointF) -> str | None:
        return next((n for n, r in self.buttons().items() if r.contains(pos)), None)

    def event(self, e) -> bool:
        if e.type() == QEvent.ToolTip:
            name = self._at(QPointF(e.pos()))
            QToolTip.showText(e.globalPos(), self.tip(name) if name else "", self)
            return True
        return super().event(e)

    def mouseMoveEvent(self, e) -> None:
        self.hover = self._at(e.position())
        self.update()

    def leaveEvent(self, _e) -> None:
        self.hover = self.pressed = None
        self.update()

    def mousePressEvent(self, e) -> None:
        self.pressed = self._at(e.position()) if e.button() == Qt.LeftButton else None
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        name, self.pressed = self.pressed, None
        self.update()
        if name and name == self._at(e.position()):
            self.on_button(name)

    # --- drawing ----------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pomo = self.pomodoro
        color = COLORS.get(pomo.phase, INK)

        p.setPen(QPen(EDGE, 1.5))
        p.setBrush(PAPER)
        p.drawRoundedRect(QRectF(1, 1, W - 2, H - 2), 14, 14)

        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        p.setFont(font)
        p.setPen(INK)
        p.drawText(QRectF(14, 8, 100, 18), Qt.AlignLeft | Qt.AlignVCenter, pomo.label())

        font.setPointSize(27)
        p.setFont(font)
        p.setPen(QColor(INK.red(), INK.green(), INK.blue(), 120) if pomo.paused else INK)
        # Each character gets its own slot so the numbers don't wobble as they change.
        text, fm = pomo.clock(), p.fontMetrics()
        dw, cw = fm.horizontalAdvance("0") + 1, fm.horizontalAdvance(":") + 4
        x = (W - sum(cw if c == ":" else dw for c in text)) / 2
        for c in text:
            w = cw if c == ":" else dw
            p.drawText(QRectF(x, 24, w, 34), Qt.AlignCenter, c)
            x += w

        bar = QRectF(14, 60, W - 28, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(60, 45, 25, 35))
        p.drawRoundedRect(bar, 2, 2)
        if pomo.total and pomo.left > 0:
            p.setBrush(color)
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(4, bar.width() * pomo.left / pomo.total), 4), 2, 2)

        for name, r in self.buttons().items():
            main = name in ("play", "pause")
            if main:
                fill = color.darker(112) if name in (self.hover, self.pressed) else color
            else:
                strength = 60 if name == self.pressed else 35 if name == self.hover else (0 if name == "close" else 16)
                fill = QColor(60, 45, 25, strength)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawEllipse(r)
            self._icon(p, name, r.center(), QColor("white") if main else INK)

    @staticmethod
    def _icon(p: QPainter, name: str, c: QPointF, color: QColor) -> None:
        x, y = c.x(), c.y()
        pen = QPen(color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        if name == "play":
            p.drawPolygon(QPolygonF([QPointF(x - 4, y - 6.5), QPointF(x - 4, y + 6.5), QPointF(x + 7, y)]))
        elif name == "pause":
            p.drawRoundedRect(QRectF(x - 5.5, y - 6, 4, 12), 1, 1)
            p.drawRoundedRect(QRectF(x + 1.5, y - 6, 4, 12), 1, 1)
        elif name == "end":
            p.drawRoundedRect(QRectF(x - 5, y - 5, 10, 10), 2, 2)
        elif name == "close":
            p.setPen(pen)
            p.drawLine(QPointF(x - 4, y - 4), QPointF(x + 4, y + 4))
            p.drawLine(QPointF(x - 4, y + 4), QPointF(x + 4, y - 4))
        elif name == "restart":
            path = QPainterPath()
            r = QRectF(x - 6, y - 6, 12, 12)
            path.arcMoveTo(r, 50)
            path.arcTo(r, 50, -290)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            tip = path.pointAtPercent(0)  # arrow head at the open end
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPolygon(QPolygonF([tip + QPointF(2.5, -4), tip + QPointF(2.5, 3), tip + QPointF(-4.5, 2)]))
