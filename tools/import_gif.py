#!/usr/bin/env python3
"""Turn GIFs (or folders of PNG frames) into animation folders the pet can load.

Every animation is placed on the same square canvas with the frog's feet on the
same baseline and the body centred, so switching animations never makes the
frog jump or change size.

Usage:
    python tools/import_gif.py OUT_DIR NAME=SOURCE[:START-END][@SCALE] ...

    NAME     animation name: idle, laugh1, sleep, dragged, working, fail, ...
             (anything starting with "laugh" is used as a happy reaction)
    SOURCE   a .gif/.webp file, or a folder of numbered .png frames
    START-END  optional inclusive frame range, e.g. :0-19
    @SCALE   optional size nudge if one clip's frog looks too big/small, e.g. @1.05

Example:
    python tools/import_gif.py assets/private/milkfrog \\
        idle=references/milkfrog-1.gif:0-19 \\
        laugh1=references/milkfrog-2.gif \\
        laugh2=references/milkfrog-3.gif \\
        --pingpong idle
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

SPEC = re.compile(
    r"^(?P<name>[A-Za-z0-9_]+)=(?P<src>.+?)(?::(?P<a>\d+)-(?P<b>\d+))?(?:@(?P<scale>[\d.]+))?$"
)
ALPHA_MIN = 16  # pixels fainter than this don't count as "frog" when measuring


def load_frames(src: Path) -> tuple[list[Image.Image], list[int]]:
    if src.is_dir():
        files = sorted(p for p in src.iterdir() if p.suffix.lower() in {".png", ".webp"})
        return [Image.open(p).convert("RGBA") for p in files], [100] * len(files)
    im = Image.open(src)
    frames, durations = [], []
    for frame in ImageSequence.Iterator(im):
        frames.append(frame.convert("RGBA"))
        durations.append(frame.info.get("duration") or 100)
    return frames, durations


def bbox(frame: Image.Image) -> tuple[int, int, int, int] | None:
    alpha = np.asarray(frame.getchannel("A")) > ALPHA_MIN
    if not alpha.any():
        return None
    ys, xs = np.where(alpha)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path, help="asset set folder, e.g. assets/private/milkfrog")
    ap.add_argument("specs", nargs="+", help="NAME=SOURCE[:START-END][@SCALE]")
    ap.add_argument("--canvas", type=int, default=320, help="square canvas size in px (default 320, ~2x display size)")
    ap.add_argument("--fill", type=float, default=0.82, help="typical frog height as a fraction of the canvas")
    ap.add_argument("--baseline", type=float, default=0.04, help="gap under the feet as a fraction of the canvas")
    ap.add_argument("--pingpong", default="", help="comma-separated names to play forwards then backwards")
    ap.add_argument("--once", default="", help="comma-separated names that play once instead of looping")
    args = ap.parse_args()

    pingpong = {n for n in args.pingpong.split(",") if n}
    once = {n for n in args.once.split(",") if n}
    C = args.canvas
    floor_y = C * (1 - args.baseline)

    for raw in args.specs:
        m = SPEC.match(raw)
        if not m:
            raise SystemExit(f"can't parse {raw!r}; expected NAME=SOURCE[:START-END][@SCALE]")
        name, src = m["name"], Path(m["src"]).expanduser()
        frames, durations = load_frames(src)
        if m["a"] is not None:
            a, b = int(m["a"]), int(m["b"])
            frames, durations = frames[a : b + 1], durations[a : b + 1]
        if not frames:
            raise SystemExit(f"{name}: no frames in {src}")

        boxes = [bx for f in frames if (bx := bbox(f))]
        if not boxes:
            raise SystemExit(f"{name}: every frame is fully transparent")
        left = min(bx[0] for bx in boxes)
        top = min(bx[1] for bx in boxes)
        right = max(bx[2] for bx in boxes)
        bottom = max(bx[3] for bx in boxes)
        # Median height/centre = the frog's usual standing size, so a few frames of
        # arms-up or bending over don't change how big the frog is drawn.
        typical_h = statistics.median(bx[3] - bx[1] for bx in boxes)
        centre_x = statistics.median((bx[0] + bx[2]) / 2 for bx in boxes)

        scale = C * args.fill / typical_h * float(m["scale"] or 1)
        # Never let any frame poke outside the canvas.
        fit = min(
            (C * 0.98) / (2 * max(centre_x - left, right - centre_x)),
            floor_y / (bottom - top),
        )
        if scale > fit:
            print(f"  {name}: shrunk {scale / fit:.2f}x so every frame fits the canvas")
            scale = fit

        dest = args.out / name
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)

        ox = C / 2 - centre_x * scale
        oy = floor_y - bottom * scale
        for i, frame in enumerate(frames):
            crop = frame.crop((left, top, right, bottom))
            size = (max(1, round(crop.width * scale)), max(1, round(crop.height * scale)))
            crop = crop.resize(size, Image.LANCZOS)
            out = Image.new("RGBA", (C, C), (0, 0, 0, 0))
            out.paste(crop, (round(ox + left * scale), round(oy + top * scale)), crop)
            out.save(dest / f"{i:04d}.png", optimize=True)

        fps = round(1000 / statistics.median(durations), 2)
        meta = {"fps": fps, "loop": name not in once, "pingpong": name in pingpong}
        (dest / "anim.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(f"{name}: {len(frames)} frames @ {fps} fps, scale {scale:.3f} -> {dest}")


if __name__ == "__main__":
    main()
