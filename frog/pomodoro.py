"""Pomodoro timer: focus, then a break, with a longer break after every 4th focus.

Just the clock. The frog (pet.py) decides how each phase looks and what to say,
and timer_panel.py shows the countdown and buttons.
"""
from __future__ import annotations

import math
import time

FOCUS_CHOICES = {25: 5, 50: 10}  # focus minutes -> break minutes
LONG_BREAK = 15                  # minutes, after every ROUNDS_PER_SET focus rounds
ROUNDS_PER_SET = 4


class Pomodoro:
    def __init__(self) -> None:
        self.phase: str | None = None  # None | "focus" | "break" | "ready" (waiting for the next focus)
        self.focus_min = 25
        self.break_min = 5
        self.rounds = 0  # focus rounds fully finished since the timer was opened
        self.total = 0.0  # seconds in this phase
        self.ends_at = 0.0
        self.paused_left: float | None = None  # seconds left when paused

    def start_focus(self, minutes: int | None = None) -> None:
        self.focus_min = minutes or self.focus_min
        self._begin("focus", self.focus_min)

    def start_break(self) -> None:
        """A focus that ran all the way counts as a round; one ended early doesn't."""
        if self.finished:
            self.rounds += 1
            long = self.rounds % ROUNDS_PER_SET == 0
        else:
            long = False
        self.break_min = LONG_BREAK if long else FOCUS_CHOICES.get(self.focus_min, 5)
        self._begin("break", self.break_min)

    def end_break(self) -> None:
        self._begin("ready", self.focus_min)
        self.paused_left = self.total

    def close(self) -> None:
        self.phase, self.rounds, self.paused_left = None, 0, None

    def pause(self) -> None:
        if self.running:
            self.paused_left = max(0.0, self.ends_at - time.time())

    def resume(self) -> None:
        if self.paused:
            self.ends_at = time.time() + self.paused_left
            self.paused_left = None

    def restart(self) -> None:
        """Run the current phase again from its full time."""
        if self.phase in ("focus", "break"):
            self._begin(self.phase, self.total / 60)

    def _begin(self, phase: str, minutes: float) -> None:
        self.phase, self.total, self.paused_left = phase, minutes * 60, None
        # Wall clock, so the time while the Mac is asleep counts too.
        self.ends_at = time.time() + self.total

    @property
    def running(self) -> bool:
        return self.phase in ("focus", "break") and self.paused_left is None

    @property
    def paused(self) -> bool:
        return self.phase in ("focus", "break") and self.paused_left is not None

    @property
    def left(self) -> float:
        if not self.phase:
            return 0.0
        return self.paused_left if self.paused_left is not None else max(0.0, self.ends_at - time.time())

    @property
    def finished(self) -> bool:
        return self.running and time.time() >= self.ends_at

    def clock(self) -> str:
        s = math.ceil(self.left)
        return f"{s // 60:02d}:{s % 60:02d}"

    def label(self) -> str:
        if self.paused:
            return "Paused"
        return {"focus": "Focus", "break": "Break", "ready": "Ready?"}.get(self.phase, "")
