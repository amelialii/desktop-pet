"""The small amount of OS-specific code. Windows support means filling in the non-mac branches."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

_prepared: set[int] = set()


def setup_app() -> None:
    """Hide the Dock icon so the frog lives only on the desktop + menu bar."""
    if IS_MAC:
        try:
            from AppKit import NSApplication, NSApplicationActivationPolicyAccessory

            NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        except ImportError:
            pass


def activate_app() -> None:
    """Bring the app forward so popup menus get clicks (the frog app is normally in the background)."""
    if IS_MAC:
        try:
            from AppKit import NSApplication

            NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        except ImportError:
            pass


def prepare_window(widget) -> None:
    """Mac: show on every Space and over fullscreen apps, no window shadow. Call after show()."""
    if not IS_MAC:
        return
    wid = int(widget.winId())
    if wid in _prepared:
        return
    try:
        import objc
        from AppKit import (
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorIgnoresCycle,
            NSWindowCollectionBehaviorStationary,
        )

        window = objc.objc_object(c_void_p=wid).window()
        window.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorIgnoresCycle
        )
        window.setHasShadow_(False)
        _prepared.add(wid)
    except Exception as e:  # never let cosmetics crash the pet
        print(f"[frog] couldn't set window behaviour: {e}", file=sys.stderr)


def heic_to_png(path: Path) -> bytes:
    """Decode an iPhone photo with macOS's own converter (keeps EXIF, avoids bundling GPL codecs)."""
    if not IS_MAC:
        raise OSError("HEIC photos are only supported on macOS")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "photo.png"
        subprocess.run(
            ["/usr/bin/sips", "-s", "format", "png", str(path.resolve()), "--out", str(out)],
            check=True, capture_output=True,
        )
        return out.read_bytes()


def reveal(path: Path) -> None:
    """Show a file in Finder / Explorer."""
    if IS_MAC:
        subprocess.Popen(["open", "-R", str(path)])
    elif IS_WIN:
        subprocess.Popen(["explorer", "/select,", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])
