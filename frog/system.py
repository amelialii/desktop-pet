"""The small amount of OS-specific code. Windows support means filling in the non-mac branches."""
from __future__ import annotations

import ctypes
import shutil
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


def float_above(widget, base) -> None:
    """Mac: keep `widget` one layer above `base`, even after `base` is clicked and comes forward.

    The frog's window is bigger than the frog (room for spins and dangles) and its invisible
    edges still take clicks, so the pouch, timer and bubble next to it must stay on top.
    """
    if not IS_MAC or not widget.isVisible():
        return
    try:
        import objc

        window = objc.objc_object(c_void_p=int(widget.winId())).window()
        under = objc.objc_object(c_void_p=int(base.winId())).window()
        if window.level() != under.level() + 1:
            window.setLevel_(under.level() + 1)
    except Exception as e:  # never let cosmetics crash the pet
        print(f"[frog] couldn't layer window: {e}", file=sys.stderr)


def set_click_through(widget, through: bool) -> None:
    """Mac: let clicks fall through `widget`'s window to whatever is behind it (or stop doing that)."""
    if not IS_MAC:
        return
    try:
        import objc

        objc.objc_object(c_void_p=int(widget.winId())).window().setIgnoresMouseEvents_(through)
    except Exception as e:  # never let cosmetics crash the pet
        print(f"[frog] couldn't change click-through: {e}", file=sys.stderr)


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


# --- screenshots ---------------------------------------------------------------------

_SCREENCAPTURE = "com.apple.screencapture"
_SCREENSHOT_NAMES = ("Screenshot", "Screen Shot", "Screen Recording")


def screenshot_folder() -> Path:
    """Where Mac saves screenshots: the folder picked in ⌘⇧5 → Options, else the Desktop."""
    if IS_MAC:
        try:
            from CoreFoundation import CFPreferencesAppSynchronize, CFPreferencesCopyAppValue

            CFPreferencesAppSynchronize(_SCREENCAPTURE)  # pick up a change made since we last looked
            location = CFPreferencesCopyAppValue("location", _SCREENCAPTURE)
            if location and (folder := Path(str(location)).expanduser()).is_dir():
                return folder
        except Exception:
            pass
        return Path.home() / "Desktop"
    return Path.home() / "Pictures" / "Screenshots"


def is_screenshot(path: Path) -> bool:
    """Mac tags every screenshot file it makes, whatever language the file name is in."""
    if IS_MAC:
        try:
            libc = ctypes.CDLL(None)
            libc.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t,
                                      ctypes.c_uint32, ctypes.c_int]
            libc.getxattr.restype = ctypes.c_ssize_t
            tag = b"com.apple.metadata:kMDItemIsScreenCapture"
            if libc.getxattr(str(path).encode(), tag, None, 0, 0, 0) > 0:
                return True
        except Exception:
            pass
    return path.name.startswith(_SCREENSHOT_NAMES)


def screenshot_thumbnail_on() -> bool:
    """Is Mac's floating preview thumbnail on? (⌘⇧5 → Options → Show Floating Thumbnail)"""
    if not IS_MAC:
        return False
    try:
        from CoreFoundation import CFPreferencesAppSynchronize, CFPreferencesCopyAppValue

        CFPreferencesAppSynchronize(_SCREENCAPTURE)
        value = CFPreferencesCopyAppValue("show-thumbnail", _SCREENCAPTURE)
        return value is None or bool(value)  # not set means on
    except Exception:
        return False


def set_screenshot_thumbnail(on: bool, domain: str = _SCREENCAPTURE) -> None:
    """The same switch as ⌘⇧5 → Options → Show Floating Thumbnail."""
    from CoreFoundation import CFPreferencesAppSynchronize, CFPreferencesSetAppValue

    CFPreferencesSetAppValue("show-thumbnail", on, domain)
    CFPreferencesAppSynchronize(domain)


# --- Trash ------------------------------------------------------------------------------

def trash(path: Path) -> Path:
    """Move a file to the Trash (not deleted: it can be put back). Returns where it went."""
    if not IS_MAC:
        raise OSError("moving to the Trash is only supported on macOS for now")
    from Foundation import NSURL, NSFileManager

    ok, where, error = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
        NSURL.fileURLWithPath_(str(path)), None, None
    )
    if not ok:
        raise OSError(str(error.localizedDescription()) if error else "couldn't move it to the Trash")
    return Path(where.path())


def untrash(in_trash: Path, original: Path) -> None:
    """Put a file moved by trash() back where it was."""
    if original.exists():
        raise FileExistsError(f"there's already a file called {original.name}")
    shutil.move(str(in_trash), str(original))
