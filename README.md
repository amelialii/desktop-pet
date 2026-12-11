# desktop-pet

A desktop frog that lives on your screen and does useful things with files you drop on it.
Mac first (Python + PySide6); the OS-specific bits live in `frog/system.py` so Windows can be added later.

## Install

Needs an Apple Silicon Mac (M1 or newer) with macOS 14 or newer.

1. Download the `.dmg` from [Releases](https://github.com/amelialii/desktop-pet/releases).
2. Open it and drag **Frog** into **Applications**.
3. Open Frog. macOS will block it the first time, because Apple hasn't checked this app.
4. Go to **System Settings → Privacy & Security**, scroll down, and click **Open Anyway**.

To remove it, quit Frog and drag it from Applications to the Trash.

To check your download, put the `.sha256` file in the same folder and run `shasum -a 256 -c desktop-pet-*.dmg.sha256`.

## Run from source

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
| Drop any file or folder on it | Non-images go straight into the pocket; for images, pick Keep in pocket from the menu. |
| The pocket | Holds it in a little pouch beside the frog. Drag the pouch (or one file from it) into any folder or app to take it back out. Nothing is copied while it waits; dropping it somewhere makes a copy and leaves the original where it was |
| Take a screenshot (⌘⇧3 / ⌘⇧4 / ⌘⇧5) | Catches it into the pocket, with Copy and Toss (to the Trash, with Undo) buttons. The file stays where Mac saved it; caught screenshots leave the pocket after a day. Turn off with Right-click → Catch screenshots |
| Right-click → Pomodoro | Sits down and reads for 25 or 50 minutes, then tells you to take a break. A small timer shows the countdown, with restart, pause, end and close |
| Right-click it or the menu bar icon | Pomodoro, Pocket, Clean link in clipboard, Catch screenshots, Personality (Chill / Normal / Unhinged), Size, Hide, Quit |

New files are written next to the original (`photo-small.jpg`, `photo.pdf`, …). Originals are never changed.
Click the "done" bubble to show the result in Finder.

Mac only saves a screenshot once its preview thumbnail in the corner goes away (about 5 seconds), so that's
when the frog catches it. Turn off ⌘⇧5 → Options → Show Floating Thumbnail to have it caught right away;
the frog offers to do this for you the first time.

## Project layout

```
main.py                 entry point
frog/app.py             start-up + menu bar icon
frog/pet.py             the frog window: animation, effects, mouse, drops, running skills
frog/bubble.py          speech bubble
frog/assets.py          loads animation folders (or draws a placeholder blob frog)
frog/pomodoro.py        the focus/break clock
frog/timer_panel.py     the countdown panel and its buttons
frog/pocket.py          the list of files in the pocket
frog/pocket_shelf.py    the pouch beside the frog
frog/screenshots.py     notices new screenshots so the frog can catch them
frog/personality.py     lines and behaviour per personality level — edit freely
frog/system.py          Mac-specific bits (no Dock icon, all Spaces, Finder, Trash, screenshot settings)
frog/skills/            one class per skill; add new ones to skills/__init__.py
tools/import_gif.py     turns GIFs / frame folders into animation folders
```

## Art

Animations are folders of PNG frames plus an `anim.json` (`fps`, `loop`, `pingpong`, optional `order`), all on the same
square canvas with the feet on the same baseline. The app loads the first set it finds in
`assets/private/*`, then `assets/public/*`, else draws a placeholder.

| Folder name | Used for |
|---|---|
| `idle` | required, the default loop |
| `laugh*` | happy reactions (double-click, skill done, random) — any number |
| `reading` | Pomodoro focus time (stays in `idle` if missing) |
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

## Release a new version

Use a new version number each time:

```bash
packaging/build_mac.sh 0.1.2
```

This makes `dist/desktop-pet-0.1.2.dmg` and its checksum. Test the `.dmg`, then upload both files to a new
GitHub release. Builds happen on your own Mac because the frog art isn't in this repository.

Third-party licenses: [packaging/THIRD_PARTY_NOTICES.md](packaging/THIRD_PARTY_NOTICES.md).
The MIT license covers the code, not the 奶蛙 character or art.
