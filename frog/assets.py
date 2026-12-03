"""Loading animation folders (made by tools/import_gif.py), with a drawn placeholder fallback.

An asset set is a folder of animation folders:

    assets/private/milkfrog/
        idle/    0000.png 0001.png ... anim.json   <- required
        laugh1/  ...                                <- any "laugh*" = happy reaction
        reading/ ...                                <- Pomodoro focus time
        dragged/ working/ fail/ sleep/              <- optional, code effects fill in if missing

anim.json: {"fps": 10, "loop": true, "pingpong": false}, plus an optional "order" list of
frame numbers to play (for holding or repeating frames without extra files).
"""
from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap

ROOT = Path(__file__).resolve().parent.parent
SEARCH_DIRS = [ROOT / "assets" / "private", ROOT / "assets" / "public"]
FRAME_EXTS = {".png", ".webp"}


@dataclass
class Animation:
    name: str
    frames: list[QPixmap]
    fps: float = 10.0
    loop: bool = True
    pingpong: bool = False
    order: list[int] | None = None  # which frames to show, in order; default is all of them

    def __post_init__(self) -> None:
        order = self.order or list(range(len(self.frames)))
        if not self.order and self.pingpong and len(order) > 2:
            order += order[-2:0:-1]
        self.order = order
        self.bounds = visible_bounds(self.frames)

    @property
    def duration(self) -> float:
        return len(self.order) / self.fps

    def frame_at(self, t: float, once: bool = False) -> QPixmap:
        n = int(t * self.fps)
        if once:
            n = min(n, len(self.order) - 1)
        return self.frames[self.order[n % len(self.order)]]


def visible_bounds(frames: list[QPixmap]) -> QRectF:
    """Where the frog actually is inside the canvas, across all frames, as fractions (0-1).

    Used as the frog's "body" for screen edges, so the transparent padding around it
    doesn't stop it from reaching the edge.
    """
    left = top = 1.0
    right = bottom = 0.0
    for pm in frames:
        img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
        w, h = img.width(), img.height()
        rows = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())
        alpha = rows[:, : w * 4].reshape(h, w, 4)[..., 3] > 40  # ARGB32 is stored B,G,R,A
        if not alpha.any():
            continue
        ys, xs = np.where(alpha)
        left, right = min(left, xs.min() / w), max(right, (xs.max() + 1) / w)
        top, bottom = min(top, ys.min() / h), max(bottom, (ys.max() + 1) / h)
    if right <= left:
        return QRectF(0, 0, 1, 1)
    return QRectF(left, top, right - left, bottom - top)


class AssetSet:
    def __init__(self, name: str, anims: dict[str, Animation], folder: Path | None = None):
        if "idle" not in anims:
            raise ValueError(f"asset set {name!r} has no idle animation")
        self.name = name
        self.folder = folder
        self.anims = anims
        self.canvas = anims["idle"].frames[0].size()

    def get(self, name: str) -> Animation | None:
        return self.anims.get(name)

    def pick(self, prefix: str) -> Animation | None:
        matches = [a for n, a in self.anims.items() if n.startswith(prefix)]
        return random.choice(matches) if matches else None

    @classmethod
    def from_dir(cls, folder: Path) -> "AssetSet":
        anims = {}
        for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
            files = sorted(p for p in sub.iterdir() if p.suffix.lower() in FRAME_EXTS)
            if not files:
                continue
            meta_file = sub / "anim.json"
            meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
            anims[sub.name] = Animation(
                sub.name,
                [QPixmap(str(f)) for f in files],
                fps=float(meta.get("fps", 10)),
                loop=bool(meta.get("loop", True)),
                pingpong=bool(meta.get("pingpong", False)),
                order=meta.get("order"),
            )
        return cls(folder.name, anims, folder)


def load_assets() -> AssetSet:
    """FROG_ASSETS env var > assets/private/* > assets/public/* > drawn placeholder."""
    candidates = []
    if env := os.environ.get("FROG_ASSETS"):
        candidates.append(Path(env).expanduser())
    for base in SEARCH_DIRS:
        if base.is_dir():
            candidates += sorted(p for p in base.iterdir() if (p / "idle").is_dir())
    for folder in candidates:
        if (folder / "idle").is_dir():
            return AssetSet.from_dir(folder)
    return placeholder_assets()


# --- placeholder: a drawn blob frog so the app runs with no art at all ---------

def _draw_blob(mouth_open: float, size: int = 320) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 320
    outline = QPen(QColor(150, 120, 30), 3 * s)

    p.setPen(outline)
    p.setBrush(QColor(246, 206, 72))
    p.drawEllipse(QRectF(80 * s, 270 * s, 60 * s, 34 * s))   # feet
    p.drawEllipse(QRectF(180 * s, 270 * s, 60 * s, 34 * s))
    body = QPainterPath()
    body.addRoundedRect(QRectF(70 * s, 60 * s, 180 * s, 230 * s), 90 * s, 100 * s)
    p.drawPath(body)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(250, 238, 205))
    p.drawEllipse(QRectF(100 * s, 160 * s, 120 * s, 110 * s))  # belly

    p.setBrush(QColor(40, 30, 20))
    eye_h = 6 * s if mouth_open > 0.5 else 16 * s                 # squint when laughing
    p.drawEllipse(QRectF(118 * s, 105 * s - eye_h / 2, 16 * s, eye_h))
    p.drawEllipse(QRectF(186 * s, 105 * s - eye_h / 2, 16 * s, eye_h))

    if mouth_open > 0:
        p.setBrush(QColor(90, 30, 30))
        p.drawEllipse(QRectF(140 * s, 125 * s, 40 * s, 10 * s + 28 * s * mouth_open))
    else:
        p.setPen(QPen(QColor(60, 40, 20), 3 * s))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(145 * s, 120 * s, 30 * s, 16 * s), 200 * 16, 140 * 16)
    p.end()
    return pm


def placeholder_assets() -> AssetSet:
    idle = _draw_blob(0)
    laugh = [_draw_blob(v) for v in (0.4, 1.0, 0.7, 1.0, 0.5, 1.0, 0.8, 0.3)]
    return AssetSet(
        "placeholder",
        {
            "idle": Animation("idle", [idle], fps=1),
            "laugh": Animation("laugh", laugh, fps=8, loop=False),
        },
    )
