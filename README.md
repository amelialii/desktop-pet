# desktop-pet

A desktop frog that lives on your screen and does useful things with files you drop on it.
Mac first (Python + PySide6); the OS-specific bits live in `frog/system.py` so Windows can be added later.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

The frog appears near the bottom-right of your screen, with an icon in the menu bar. Ctrl+C in the terminal quits.

## What it does

| Do this | Frog does |
|---|---|
| Drag it | Dangles, then squishes when dropped (position is remembered) |
| Click / double-click it | Boing / laughs |
| Drop image(s) on it | Menu: Convert to JPG/PNG, Shrink to under 1/2/5/10 MB, Save as / Combine into a PDF |
| Right-click it or the menu bar icon | Clean link in clipboard, Personality (Chill / Normal / Unhinged), Size, Hide, Quit |

New files are written next to the original (`photo-small.jpg`, `photo.pdf`, …). Originals are never changed.
Click the "done" bubble to show the result in Finder.

## Project layout

```
main.py                 entry point
frog/app.py             start-up + menu bar icon
frog/pet.py             the frog window: animation, effects, mouse, drops, running skills
frog/bubble.py          speech bubble
frog/assets.py          loads animation folders (or draws a placeholder blob frog)
frog/personality.py     lines and behaviour per personality level — edit freely
frog/system.py          Mac-specific bits (no Dock icon, all Spaces, reveal in Finder)
frog/skills/            one class per skill; add new ones to skills/__init__.py
tools/import_gif.py     turns GIFs / frame folders into animation folders
```

## Art

Animations are folders of PNG frames plus an `anim.json` (`fps`, `loop`, `pingpong`), all on the same
square canvas with the feet on the same baseline. The app loads the first set it finds in
`assets/private/*`, then `assets/public/*`, else draws a placeholder.

| Folder name | Used for |
|---|---|
| `idle` | required, the default loop |
| `laugh*` | happy reactions (double-click, skill done, random) — any number |
| `dragged`, `working`, `fail` | optional; code effects cover them if missing |

A set can also have a `tray.png` (black shape on transparent: the menu bar icon, tinted by macOS) and a square `icon.png` (the app icon).

Make them from GIFs or from frames extracted from AI video clips:

```bash
.venv/bin/python tools/import_gif.py assets/private/milkfrog \
    idle=references/milkfrog-1.gif:0-19 \
    laugh1=references/milkfrog-2.gif \
    laugh2=references/milkfrog-3.gif \
    --pingpong idle
```

`assets/private/` and `references/` are git-ignored: keep art you don't own there.
Original art you make yourself can go in `assets/public/`.
