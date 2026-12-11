"""The frog window: animation, code-driven effects (breathing, squash, dangle, jitter),
mouse handling, file drops, and running skills in the background."""
from __future__ import annotations

import math
import random
import time
from pathlib import Path

import numpy as np

from PySide6.QtCore import (
    QMimeData, QObject, QPoint, QPointF, QRectF, QRunnable, QSettings, Qt, QThreadPool, QTimer, QUrl, Signal,
)
from PySide6.QtGui import QAction, QActionGroup, QCursor, QGuiApplication, QImage, QPainter, QTransform
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from . import personality as P
from . import system
from .assets import Animation, AssetSet
from .bubble import Bubble
from .pocket import Pocket
from .pocket_shelf import PocketShelf
from .pomodoro import FOCUS_CHOICES, Pomodoro
from .screenshots import ScreenshotWatcher
from .skills import Skill, SkillResult, skills_for
from .skills.text import clean_url
from .timer_panel import TimerPanel

SIZES = {"Small": 150, "Medium": 210, "Large": 290}  # on-screen canvas size in points
WINDOW_PAD = 1.45  # window is bigger than the frog so spins/dangles aren't clipped

# Code effects: name -> duration in seconds
HIT_MASK = 96  # frames are checked for "is the pointer on the frog" at this size: cheap, and plenty exact

EFFECTS = {"squash": 0.45, "boing": 0.4, "shake": 0.7, "spin": 0.75, "hop": 0.45}

MORPH_TIME = 0.7   # seconds to turn from one resting pose into another (standing <-> reading)
MORPH_SWAP = 0.34  # how far through that the old drawing becomes the new one, at the squashed point
MORPH_FADE = 0.06  # overlap on either side of the swap where both are drawn


class _JobSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Job(QRunnable):
    """Runs a skill on a worker thread so the frog keeps animating."""

    def __init__(self, skill: Skill, paths: list[Path]):
        super().__init__()
        self.setAutoDelete(False)
        self.skill, self.paths = skill, paths
        self.signals = _JobSignals()

    def run(self) -> None:
        try:
            self.signals.done.emit(self.skill.run(self.paths))
        except Exception as e:
            self.signals.failed.emit(str(e) or type(e).__name__)


class PetWindow(QWidget):
    def __init__(self, assets: AssetSet, settings: QSettings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)  # don't vanish when another app is focused
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)

        self.assets, self.settings = assets, settings
        self.level = int(settings.value("personality", 1))
        self.size_name = str(settings.value("size", "Medium"))
        if self.size_name not in SIZES:
            self.size_name = "Medium"
        self.bubble = Bubble()
        self.pool = QThreadPool.globalInstance()
        self.jobs: set[_Job] = set()

        self.t0 = time.monotonic()
        self.mode = "idle"  # idle | react | working
        self.anim: Animation = assets.get("idle")
        self.anim_start = self.t0
        self.anim_once = False
        self.effects: dict[str, float] = {}
        self.morph_start: float | None = None
        self.morph_from = None  # (frame, its Animation) we're turning from
        self.pomodoro = Pomodoro()
        self.panel = TimerPanel(self.pomodoro, self._panel_button)
        self.pocket = Pocket(settings)
        self.shelf = PocketShelf(self.pocket, self.take_out, self.keep_in_pocket)
        self.shelf.on_resize = lambda: self.shelf.isVisible() and self._place_shelf()
        self.shelf.on_toss = self.toss
        self.catcher = ScreenshotWatcher(self)
        self.catcher.caught.connect(self.catch_screenshot)
        if self.catching:
            self.catcher.start()
        # Caught screenshots drop out of the pocket after a day; check now and then.
        self.tidy_timer = QTimer(self, interval=60_000, timeout=lambda: self.pocket.prune() and self.sync_shelf())
        self.tidy_timer.start()
        self.panel_above = True
        self.frozen_at: float | None = None  # reading is held on this moment while paused
        self.hovering = False  # a file is being dragged over us
        self.dragging = False  # we're being carried
        self.press_global: QPoint | None = None
        self.press_offset = QPoint()
        self.last_transform = QTransform()
        self._masks: dict[int, np.ndarray] = {}  # frame -> where it's see-through, for hit tests
        self._click_through: bool | None = None  # None = not set yet
        self.next_random = self._schedule_random()

        self._apply_size()
        self._restore_position()
        self.timer = QTimer(self, timeout=self._tick)
        self.timer.start(16)

    # --- layout ----------------------------------------------------------------

    def _apply_size(self) -> None:
        self.disp = SIZES[self.size_name]
        self._scaled_cache: dict = {}
        side = int(self.disp * WINDOW_PAD)
        self.setFixedSize(side, side)
        x = (side - self.disp) / 2
        y = side - self.disp - side * 0.02
        self.home_rect = QRectF(x, y, self.disp, self.disp)  # where the frog sits in the window normally
        self.shift = QPointF()  # pushed up/sideways inside the window when the window itself can't go further

    @property
    def frog_rect(self) -> QRectF:
        return self.home_rect.translated(self.shift)

    def _restore_position(self) -> None:
        pos = self.settings.value("pos")
        if not (isinstance(pos, QPoint) and any(s.geometry().contains(pos) for s in QGuiApplication.screens())):
            g = QGuiApplication.primaryScreen().availableGeometry()
            pos = QPoint(g.right() - self.width() - 40, g.bottom() - self.height())
        self.frog_pos = pos
        self.place(pos)

    # --- screen edges are walls --------------------------------------------------
    #
    # frog_pos is where the window *would* be. The frog's visible body is clamped to the
    # screen (minus menu bar and Dock). The real window is then kept fully on screen too,
    # because macOS refuses to put windows over the menu bar; any difference is made up by
    # drawing the frog shifted inside the window's transparent padding.

    def _shown_anim(self) -> Animation:
        if self.dragging and (dragged := self.assets.get("dragged")):
            return dragged
        return self.anim

    def body_rect(self, anim: Animation | None = None, shifted: bool = True) -> QRectF:
        """The visible frog (not the transparent padding) in window coordinates."""
        b = (anim or self._shown_anim()).bounds
        r = self.frog_rect if shifted else self.home_rect
        return QRectF(r.x() + b.x() * r.width(), r.y() + b.y() * r.height(), b.width() * r.width(), b.height() * r.height())

    def _screen_area(self, near: QPoint) -> QRectF:
        screen = QGuiApplication.screenAt(near) or self.screen() or QGuiApplication.primaryScreen()
        return QRectF(screen.availableGeometry())

    def place(self, pos: QPoint, near: QPoint | None = None) -> None:
        """Put the frog as close to window-position `pos` as the screen walls allow.

        `near` picks the screen (the cursor while dragging, so it can be carried to another monitor).
        """
        body = self.body_rect(shifted=False)
        area = self._screen_area(near if near is not None else pos + body.center().toPoint())
        x = min(max(pos.x(), area.left() - body.left()), area.right() + 1 - body.right())
        y = min(max(pos.y(), area.top() - body.top()), area.bottom() + 1 - body.bottom())
        self.frog_pos = QPoint(round(x), round(y))
        wx = min(max(self.frog_pos.x(), area.left()), area.right() + 1 - self.width())
        wy = min(max(self.frog_pos.y(), area.top()), area.bottom() + 1 - self.height())
        self.shift = QPointF(self.frog_pos.x() - wx, self.frog_pos.y() - wy)
        self.move(int(wx), int(wy))
        self._follow()
        self.update()

    def _follow(self) -> None:
        """Keep the timer panel and speech bubble next to the frog."""
        if self.panel.isVisible():
            self._place_panel()
        if self.shelf.isVisible():
            self._place_shelf()
        if self.bubble.isVisible():
            self.bubble.follow(self.bubble_anchor())

    def _place_panel(self) -> None:
        # Uses the resting pose, so a laugh doesn't bump the panel around.
        body = self.body_rect(self._base_anim())
        top = body.top()
        if self.morph_start is not None:  # glide to the new head height
            q = min(1.0, (time.monotonic() - self.morph_start) / MORPH_TIME)
            old = self.body_rect(self.morph_from[1]).top()
            top = old + (top - old) * q * q * (3 - 2 * q)
        x = int(body.center().x())
        at = self.mapToGlobal(QPoint(x, int(top)))
        feet = self.mapToGlobal(QPoint(x, int(body.bottom())))
        self.panel_above = self.panel.follow(at, feet, self._screen_area(self.mapToGlobal(body.center().toPoint())))

    def _place_shelf(self) -> None:
        body = self.body_rect(self._base_anim())
        top_left = QPointF(self.mapToGlobal(body.topLeft().toPoint()))
        rect = QRectF(top_left, body.size())
        self.shelf.follow(rect, self._screen_area(rect.center().toPoint()))

    def bubble_anchor(self) -> QPoint:
        if self.panel.isVisible() and self.panel_above:
            return QPoint(self.panel.geometry().center().x(), self.panel.y() - 2)
        top = self.frog_rect.top() + self.disp * 0.1
        return self.mapToGlobal(QPoint(int(self.frog_rect.center().x()), int(top)))

    def say(self, text: str, ms: int = 3500, on_click=None, actions=None) -> None:
        self.bubble.say(text, self.bubble_anchor(), ms, on_click, actions)
        self.float_companions()

    def float_companions(self) -> None:
        """Bubble, pouch and timer stay above the frog's window, or its invisible edges block their clicks."""
        for w in (self.shelf, self.panel, self.bubble):
            system.float_above(w, self)

    def moveEvent(self, event) -> None:
        self._follow()
        super().moveEvent(event)

    # --- animation state ------------------------------------------------------

    def play(self, anim: Animation | None, once: bool = False) -> None:
        anim = anim or self.assets.get("idle")
        if self.morph_start is not None and anim is not self.anim:
            self.morph_start = None  # something else took over
        self.anim = anim
        self.anim_start = time.monotonic()
        self.anim_once = once
        if self.isVisible():  # e.g. a wide laugh next to an edge: step back inside the wall
            self.place(self.frog_pos)

    def rest(self) -> None:
        """Go back to the resting look without restarting it if it's already showing."""
        if self.anim is not self._base_anim() or self.anim_once:
            self.play(self._base_anim())

    def morph_to_rest(self) -> None:
        """Squash down, swap drawings while squashed, spring back up in the new pose."""
        target = self._base_anim()
        if target is self.anim and not self.anim_once:
            return
        old = (self.current_pixmap(), self.anim)
        if self.mode == "react":
            self.mode = "idle"
        self.effects.clear()
        self.play(target)
        self.morph_from, self.morph_start = old, time.monotonic()

    @property
    def focusing(self) -> bool:
        return self.pomodoro.phase == "focus"

    def react(self) -> None:
        """Happy reaction: a laugh clip if we have one, else a hop."""
        if self.mode == "working":
            return
        laugh = self.assets.pick("laugh")
        if laugh and not self.focusing:  # no standing up mid-book
            self.mode = "react"
            self.play(laugh, once=True)
        else:
            self.effect("hop")

    def fail(self, message: str) -> None:
        self.effect("shake")
        fail_anim = self.assets.get("fail")
        if fail_anim and not self.focusing:
            self.mode = "react"
            self.play(fail_anim, once=True)
        self.say(f"{P.line('fail', self.level)}\n{message}", ms=5000)

    def effect(self, name: str) -> None:
        self.effects[name] = time.monotonic()

    def _schedule_random(self) -> float | None:
        span = P.RANDOM_REACT_EVERY[self.level]
        return time.monotonic() + random.uniform(*span) if span else None

    def _tick(self) -> None:
        now = time.monotonic()
        if self.anim_once and now - self.anim_start >= self.anim.duration:
            self.mode = "working" if self.mode == "working" else "idle"
            self.play(self._base_anim())
        if self.morph_start is not None and now - self.morph_start >= MORPH_TIME:
            self.morph_start = self.morph_from = None
            self._follow()
        if self.morph_start is not None:
            self._follow()
        if self.panel.isVisible():
            self.panel.refresh()
        if self.pomodoro.finished and not self.dragging:
            self._pomodoro_next()
        for name, start in list(self.effects.items()):
            if now - start > EFFECTS[name]:
                del self.effects[name]
        if self.next_random and now >= self.next_random:
            if self.mode == "idle" and not self.focusing and not self.dragging and not self.hovering:
                if random.random() < P.SPIN_CHANCE[self.level]:
                    self.effect("spin")
                else:
                    self.react()
            self.next_random = self._schedule_random()
        # Full 60fps only while something is moving fast; gentle breathing looks fine at 15fps
        # and keeps an always-on pet light on CPU.
        busy = self.dragging or self.hovering or self.mode != "idle" or self.effects or self.morph_start
        self.timer.setInterval(16 if busy else 66)
        self.update()
        self._update_click_through()

    def _update_click_through(self) -> None:
        """The window is bigger than the frog (room to spin and dangle). Let clicks on its empty
        parts fall through to whatever is behind, so only the frog itself catches them."""
        if not self.isVisible():
            return
        if self.press_global is not None or self.dragging or self.hovering:
            through = False  # never drop the frog mid-drag, or a file that's on its way in
        else:
            local = self.mapFromGlobal(QCursor.pos())
            if not self.rect().contains(local):
                return  # the pointer isn't over our window, so it doesn't matter yet
            through = not self._hit(QPointF(local))
        if through != self._click_through:
            self._click_through = through
            system.set_click_through(self, through)

    def _base_anim(self) -> Animation:
        if self.focusing and (reading := self.assets.get("reading")):
            return reading
        if self.mode == "working" and (working := self.assets.get("working")):
            return working
        return self.assets.get("idle")

    # --- drawing ----------------------------------------------------------------

    def current_pixmap(self):
        if self.frozen_at is not None and self.anim is self.assets.get("reading"):
            return self.anim.frame_at(self.frozen_at - self.anim_start)
        if self.dragging and (dragged := self.assets.get("dragged")):
            return dragged.frame_at(time.monotonic() - self.anim_start)
        return self.anim.frame_at(time.monotonic() - self.anim_start, once=self.anim_once)

    def _transform(self) -> QTransform:
        now = time.monotonic()
        t = now - self.t0
        r = self.frog_rect
        sx = sy = 1.0
        rot = dx = dy = 0.0
        pivot = QPointF(r.center().x(), r.bottom())  # feet

        breathe = math.sin(t * 2 * math.pi / 3.2)
        sy *= 1 + 0.012 * breathe
        sx *= 1 - 0.006 * breathe

        if self.hovering:  # a file is hovering: lean in, excited
            s = 1.07 + 0.015 * math.sin(t * 14)
            sx, sy = sx * s, sy * s
            rot += 3 * math.sin(t * 7)
        if self.dragging:  # carried by the scruff: dangle from the head
            pivot = QPointF(r.center().x(), r.top() + self.disp * 0.15)
            rot += 8 * math.sin(t * 7)
            sy *= 1.04
            sx *= 0.97
        if self.mode == "working":
            j = P.WORK_JITTER[self.level]
            dx += random.uniform(-j, j)
            dy -= abs(math.sin(t * 10)) * j * 1.5

        for name, start in self.effects.items():
            p = min(1.0, (now - start) / EFFECTS[name])
            if name in ("squash", "boing"):
                amp = 0.18 if name == "squash" else 0.1
                a = amp * (1 - p) * math.cos(p * 3 * math.pi)
                sy *= 1 - a
                sx *= 1 + a * 0.6
            elif name == "shake":
                dx += math.sin(p * 40) * 9 * (1 - p)
            elif name == "spin":
                pivot = r.center()
                rot += 360 * (1 - (1 - p) ** 3)
            elif name == "hop":
                dy -= math.sin(p * math.pi) * self.disp * 0.12

        tr = QTransform()
        tr.translate(pivot.x() + dx, pivot.y() + dy)
        tr.rotate(rot)
        tr.scale(sx, sy)
        tr.translate(-pivot.x(), -pivot.y())
        return tr

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        self.last_transform = self._transform()
        p.setTransform(self.last_transform)
        if self.morph_start is not None:
            self._paint_morph(p)
            return
        self._draw_frame(p, self.current_pixmap())

    def _draw_frame(self, p: QPainter, frame) -> None:
        pm = self._scaled(frame)
        p.drawPixmap(self.frog_rect, pm, QRectF(pm.rect()))

    def _paint_morph(self, p: QPainter) -> None:
        """Both poses are stretched to the same in-between body box, so the outline flows
        from one shape into the other instead of jumping."""
        q = min(1.0, (time.monotonic() - self.morph_start) / MORPH_TIME)
        frame, old_anim = self.morph_from
        a, b = self.body_rect(old_anim), self.body_rect(self.anim)
        low_w = max(a.width(), b.width()) * 1.06  # the squashed shape they meet at
        low_h = min(a.height(), b.height()) * 0.66
        if q < MORPH_SWAP:
            k = q / MORPH_SWAP
            k = k * k * (3 - 2 * k)
            w, h = a.width() + (low_w - a.width()) * k, a.height() + (low_h - a.height()) * k
            cx = a.center().x() + (b.center().x() - a.center().x()) * k
        else:
            k = (q - MORPH_SWAP) / (1 - MORPH_SWAP)
            k = 1 - math.exp(-5 * k) * math.cos(2.5 * math.pi * k)  # springy: overshoots, then settles
            w, h = low_w + (b.width() - low_w) * k, low_h + (b.height() - low_h) * k
            cx = b.center().x()
        new_alpha = min(1.0, max(0.0, (q - MORPH_SWAP + MORPH_FADE) / (2 * MORPH_FADE)))
        base = p.transform()
        for body, pm, alpha in ((a, frame, min(1.0, 2 * (1 - new_alpha))), (b, self.current_pixmap(), min(1.0, 2 * new_alpha))):
            if alpha <= 0:
                continue
            p.save()
            t = QTransform()
            t.translate(cx, body.bottom())
            t.scale(w / body.width(), h / body.height())
            t.translate(-body.center().x(), -body.bottom())
            p.setTransform(t * base)
            p.setOpacity(alpha)
            self._draw_frame(p, pm)
            p.restore()

    def _scaled(self, pm):
        """Frames resized to on-screen size once, so each repaint is a cheap draw, not a resample."""
        px = round(self.disp * self.devicePixelRatioF())
        key = (pm.cacheKey(), px)
        if key not in self._scaled_cache:
            self._scaled_cache[key] = pm.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return self._scaled_cache[key]

    def _hit(self, pos: QPointF) -> bool:
        """True if `pos` (widget coords) is on a visible part of the frog, not empty space."""
        inv, ok = self.last_transform.inverted()
        if not ok:
            return True
        local = inv.map(pos)
        if not self.frog_rect.contains(local):
            return False
        mask = self._mask(self.current_pixmap())
        fx = int((local.x() - self.frog_rect.left()) / self.disp * HIT_MASK)
        fy = int((local.y() - self.frog_rect.top()) / self.disp * HIT_MASK)
        return 0 <= fx < HIT_MASK and 0 <= fy < HIT_MASK and bool(mask[fy, fx])

    def _mask(self, pm) -> np.ndarray:
        """Where a frame is solid, at a small size, worked out once per frame."""
        key = pm.cacheKey()
        if key not in self._masks:
            img = pm.toImage().scaled(HIT_MASK, HIT_MASK, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            img = img.convertToFormat(QImage.Format_Alpha8)
            rows = np.frombuffer(img.constBits(), np.uint8).reshape(HIT_MASK, img.bytesPerLine())
            self._masks[key] = rows[:, :HIT_MASK] > 40
        return self._masks[key]

    # --- mouse ----------------------------------------------------------------

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        if not self._hit(e.position()):
            e.ignore()
            return
        self.press_global = e.globalPosition().toPoint()
        self.press_offset = self.press_global - self.frog_pos

    def mouseMoveEvent(self, e) -> None:
        if self.press_global is None:
            return
        g = e.globalPosition().toPoint()
        if not self.dragging and (g - self.press_global).manhattanLength() > 4:
            self.dragging = True
            if self.assets.get("dragged"):
                self.anim_start = time.monotonic()
            if self.mode != "working" and (msg := P.line("dragged", self.level)):
                self.say(msg, ms=1500)
        if self.dragging:
            self.place(g - self.press_offset, near=g)

    def mouseReleaseEvent(self, e) -> None:
        if self.dragging:
            self.dragging = False
            self.effect("squash")
            self.settings.setValue("pos", self.frog_pos)
        elif self.press_global is not None:
            self.effect("boing")
            if self.mode == "idle" and not self.focusing and (msg := P.line("poke", self.level)):
                self.say(msg, ms=1500)
        self.press_global = None

    def mouseDoubleClickEvent(self, e) -> None:
        if self._hit(e.position()):
            self.react()

    def contextMenuEvent(self, e) -> None:
        menu = QMenu()
        self.populate_menu(menu)
        system.activate_app()
        menu.exec(e.globalPos())

    # --- file drops ---------------------------------------------------------------

    @staticmethod
    def _paths(mime) -> list[Path]:
        if not mime.hasUrls():
            return []
        paths = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]
        return [p for p in paths if p.exists()]  # folders too: they can go in the pocket

    def dragEnterEvent(self, e) -> None:
        if e.source() is None and self._paths(e.mimeData()):  # not a file coming back out of the pocket
            e.acceptProposedAction()
            self.hovering = True
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:
        e.acceptProposedAction()

    def dragLeaveEvent(self, _e) -> None:
        self.hovering = False

    def dropEvent(self, e) -> None:
        paths = self._paths(e.mimeData())
        e.acceptProposedAction()
        self.hovering = False
        self.effect("squash")  # gulp
        # Open the menu after the drop finishes, or macOS keeps the drag session stuck.
        QTimer.singleShot(0, lambda: self.offer_skills(paths, QCursor.pos()))

    def offer_skills(self, paths: list[Path], where: QPoint) -> None:
        skills = skills_for(paths) if all(p.is_file() for p in paths) else []
        if not skills:  # pocketing is the only thing to do, so don't ask
            self.keep_in_pocket(paths)
            return
        menu = QMenu()
        noun = paths[0].name if len(paths) == 1 else f"{len(paths)} items"
        header = menu.addAction(noun)
        header.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Keep in pocket", lambda: self.keep_in_pocket(paths))
        if skills:
            menu.addSeparator()
        submenus: dict[str, QMenu] = {}
        for skill in skills:
            target = menu
            if skill.group:
                target = submenus.get(skill.group) or submenus.setdefault(skill.group, menu.addMenu(skill.group))
            act = target.addAction(skill.label_for(paths))
            act.triggered.connect(lambda _=False, s=skill: self.run_skill(s, paths))
        system.activate_app()
        menu.exec(where)

    def run_skill(self, skill: Skill, paths: list[Path]) -> None:
        if self.mode == "working":
            self.say(P.line("busy", self.level))
            return
        self.mode = "working"
        self.rest()
        self.say(P.line("working", self.level), ms=60_000)
        job = _Job(skill, paths)
        self.jobs.add(job)
        job.signals.done.connect(lambda result, j=job: self._job_done(j, result))
        job.signals.failed.connect(lambda msg, j=job: self._job_failed(j, msg))
        self.pool.start(job)

    def _job_done(self, job: _Job, result: SkillResult) -> None:
        self.jobs.discard(job)
        self.mode = "idle"
        self.rest()
        on_click = None
        if result.outputs:
            first = result.outputs[0]
            on_click = lambda: system.reveal(first)
            self.react()
        self.say(f"{P.line('done', self.level)}\n{result.message}", ms=6000, on_click=on_click)

    def _job_failed(self, job: _Job, message: str) -> None:
        self.jobs.discard(job)
        self.mode = "idle"
        self.rest()
        self.fail(message)

    # --- pocket ---------------------------------------------------------------------

    def keep_in_pocket(self, paths: list[Path]) -> None:
        if not self.pocket.add(paths):
            return
        self.effect("squash")  # gulp
        self.sync_shelf()
        self.say(P.line("pocket_in", self.level), ms=2000)

    def take_out(self, paths: list[Path], handed: bool = False) -> None:
        """`handed`: dragged out to somewhere. An empty list means everything."""
        self.pocket.remove(paths) if paths else self.pocket.clear()
        self.sync_shelf()
        if handed:
            self.effect("hop")
            self.say(P.line("pocket_out", self.level), ms=1500)
        elif not paths:
            self.say(P.line("pocket_empty", self.level), ms=1500)

    def open_pocket(self) -> None:
        self.shelf.expanded = True
        self.sync_shelf()

    def sync_shelf(self) -> None:
        self.shelf.sync()
        if len(self.pocket) and self.isVisible():
            if not self.shelf.isVisible():
                self.shelf.show()
                system.prepare_window(self.shelf)
                self.float_companions()
            self._place_shelf()
        else:
            self.shelf.hide()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._click_through = None  # set it again on the next tick, whatever it was
        QTimer.singleShot(0, self.sync_shelf)

    # --- catching screenshots ----------------------------------------------------------

    @property
    def catching(self) -> bool:
        return str(self.settings.value("catch_screenshots", True)).lower() not in ("false", "0")

    def set_catching(self, on: bool) -> None:
        self.settings.setValue("catch_screenshots", on)
        if on:
            self.catcher.start()
            self.say("I'll catch your screenshots!", ms=2000)
        else:
            self.catcher.stop()
            self.say("ok, no more catching", ms=2000)

    def catch_screenshot(self, path: Path) -> None:
        if not self.isVisible():  # hidden means leave me alone
            return
        if not self.pocket.add([path], caught=True):
            return
        self.sync_shelf()
        self.effect("hop")
        self.say(P.line("caught", self.level), ms=6000,
                 actions=[("Copy", lambda: self.copy_file(path)), ("Toss", lambda: self.toss(path))])
        if not self.settings.value("offered_instant_catch"):
            QTimer.singleShot(6500, self._offer_instant_catch)

    def copy_file(self, path: Path) -> None:
        """Pictures go on the clipboard as the picture itself (paste into any chat); other files as the file."""
        mime = QMimeData()
        image = QImage(str(path))
        if not image.isNull():
            mime.setImageData(image)
        else:
            mime.setUrls([QUrl.fromLocalFile(str(path))])
        QGuiApplication.clipboard().setMimeData(mime)
        self.say(P.line("copied", self.level), ms=1500)

    def toss(self, path: Path) -> None:
        """Move a caught screenshot to the Trash, with an Undo."""
        try:
            where = system.trash(path)
        except OSError as e:
            self.fail(str(e))
            return
        self.pocket.remove([path])
        self.sync_shelf()
        self.effect("squash")
        self.say(P.line("tossed", self.level), ms=5000, actions=[("Undo", lambda: self.untoss(where, path))])

    def untoss(self, where: Path, path: Path) -> None:
        try:
            system.untrash(where, path)
        except OSError as e:
            self.fail(str(e))
            return
        self.pocket.add([path], caught=True)
        self.sync_shelf()
        self.say("it's back!", ms=1500)

    def _offer_instant_catch(self) -> None:
        """Once: offer to turn off Mac's floating thumbnail, which holds screenshots back ~5 seconds."""
        if self.settings.value("offered_instant_catch") or not self.isVisible():
            return
        if not system.screenshot_thumbnail_on():
            self.settings.setValue("offered_instant_catch", True)
            return
        if self.bubble.isVisible():  # don't talk over another bubble
            QTimer.singleShot(3000, self._offer_instant_catch)
            return
        self.settings.setValue("offered_instant_catch", True)
        self.say(
            "want screenshots right away?\nMac holds them ~5 sec for its little preview. "
            "I can turn the preview off (undo anytime: ⌘⇧5 → Options)",
            ms=20_000, actions=[("Yes, turn it off", self._catch_instantly), ("No thanks", lambda: None)],
        )

    def _catch_instantly(self) -> None:
        try:
            system.set_screenshot_thumbnail(False)
        except Exception:
            self.fail("couldn't change that setting. You can turn it off in ⌘⇧5 → Options")
            return
        self.react()
        self.say("done! screenshots come straight to me now", ms=3000)

    # --- Pomodoro -------------------------------------------------------------------

    def start_focus(self, minutes: int | None = None) -> None:
        self.frozen_at = None
        self.pomodoro.start_focus(minutes)
        self._timer_changed(P.line("focus_start", self.level))

    def end_phase(self) -> None:
        """Focus -> break -> waiting for you to start the next focus."""
        self.frozen_at = None
        if self.focusing:
            self.pomodoro.start_break()
            self._timer_changed(P.line("focus_done", self.level), ms=8000)
        else:
            self.pomodoro.end_break()
            self.effect("hop")
            self._timer_changed(P.line("break_done", self.level), ms=8000)

    def toggle_pause(self) -> None:
        if self.pomodoro.phase == "ready":
            self.start_focus()
        elif self.pomodoro.paused:
            self.pomodoro.resume()
            if self.frozen_at is not None:  # carry on from the same page
                self.anim_start += time.monotonic() - self.frozen_at
                self.frozen_at = None
        else:
            self.pomodoro.pause()
            self.frozen_at = time.monotonic()
        self.panel.refresh()

    def restart_phase(self) -> None:
        if self.pomodoro.paused:
            self.toggle_pause()
        self.pomodoro.restart()
        self.panel.refresh()

    def close_timer(self) -> None:
        """Back to the normal standing frog."""
        self.frozen_at = None
        self.pomodoro.close()
        self.panel.hide()
        self.bubble.hide()
        self.morph_to_rest()

    def _panel_button(self, name: str) -> None:
        {"play": self.toggle_pause, "pause": self.toggle_pause, "restart": self.restart_phase,
         "end": self.end_phase, "close": self.close_timer}[name]()

    def _timer_changed(self, text: str, ms: int = 3500) -> None:
        self.morph_to_rest()
        if self.isVisible():
            self.panel.open()
            self.float_companions()
            self._place_panel()
            self.say(text, ms=ms)

    def _pomodoro_next(self) -> None:
        """The clock ran out: move on, and make sure it gets noticed."""
        if not self.isVisible():
            self.toggle_visible()
        QApplication.beep()
        self.end_phase()

    def _pomodoro_menu(self, menu: QMenu) -> None:
        pomo = menu.addMenu("Pomodoro")
        t = self.pomodoro
        if not t.phase:
            for focus, rest in FOCUS_CHOICES.items():
                pomo.addAction(f"Focus {focus} min, break {rest}", lambda m=focus: self.start_focus(m))
            return
        pomo.addAction(f"{t.label()} {t.clock()}").setEnabled(False)
        pomo.addSeparator()
        if t.phase == "ready":
            pomo.addAction("Start", self.toggle_pause)
        else:
            pomo.addAction("Pause" if t.running else "Resume", self.toggle_pause)
            pomo.addAction("Restart", self.restart_phase)
            pomo.addAction("End focus, take a break" if t.phase == "focus" else "End break", self.end_phase)
        pomo.addAction("Close timer", self.close_timer)

    # --- menu (shared by right-click and the menu bar icon) ------------------------

    def clean_clipboard_link(self) -> None:
        cb = QGuiApplication.clipboard()
        text = cb.text()
        cleaned = clean_url(text)
        if cleaned is None:
            self.fail("there's no link in your clipboard")
        elif cleaned == text.strip():
            self.say(P.line("link_already_clean", self.level))
        else:
            cb.setText(cleaned)
            self.react()
            short = cleaned if len(cleaned) <= 60 else cleaned[:57] + "…"
            self.say(f"{P.line('link_cleaned', self.level)}\n{short}", ms=5000)

    def set_level(self, level: int) -> None:
        self.level = level
        self.settings.setValue("personality", level)
        self.next_random = self._schedule_random()
        if level == 2:
            self.effect("spin")
        self.say(P.line("level", level))

    def set_size(self, name: str) -> None:
        old = self.frog_pos + self.home_rect.center().toPoint()  # keep the frog centred where it was
        old_bottom = self.frog_pos.y() + self.height()
        self.size_name = name
        self.settings.setValue("size", name)
        self._apply_size()
        self.place(QPoint(old.x() - round(self.home_rect.center().x()), old_bottom - self.height()))
        self.settings.setValue("pos", self.frog_pos)

    def toggle_visible(self) -> None:
        if self.isVisible():
            self.bubble.hide()
            self.panel.hide()
            self.shelf.hide()
            self.hide()
        else:
            self.show()
            system.prepare_window(self)
            if self.pomodoro.phase:
                self.panel.open()
                self.float_companions()
                self._place_panel()

    def populate_menu(self, menu: QMenu) -> None:
        menu.clear()
        menu.addAction("Clean link in clipboard", self.clean_clipboard_link)
        self._pomodoro_menu(menu)
        if len(self.pocket):
            pocket = menu.addMenu(f"Pocket ({len(self.pocket)})")
            pocket.addAction("Open pocket", self.open_pocket)
            pocket.addAction("Empty pocket", lambda: self.take_out([]))
        menu.addSeparator()
        catch = QAction("Catch screenshots", menu, checkable=True, checked=self.catching)
        catch.triggered.connect(self.set_catching)
        menu.addAction(catch)

        personality = menu.addMenu("Personality")
        group = QActionGroup(personality)
        for i, name in enumerate(P.LEVELS):
            act = QAction(name, personality, checkable=True, checked=(i == self.level))
            act.triggered.connect(lambda _=False, i=i: self.set_level(i))
            group.addAction(act)
            personality.addAction(act)

        size = menu.addMenu("Size")
        sgroup = QActionGroup(size)
        for name in SIZES:
            act = QAction(name, size, checkable=True, checked=(name == self.size_name))
            act.triggered.connect(lambda _=False, n=name: self.set_size(n))
            sgroup.addAction(act)
            size.addAction(act)

        menu.addSeparator()
        menu.addAction("Hide frog" if self.isVisible() else "Show frog", self.toggle_visible)
        menu.addSeparator()
        menu.addAction("Quit", QApplication.quit)
