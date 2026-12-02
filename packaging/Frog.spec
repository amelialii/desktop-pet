# PyInstaller recipe. Run it through packaging/build_mac.sh, not directly.
import os
from pathlib import Path

root = Path(SPECPATH).parent
public = os.environ.get("FROG_PUBLIC") == "1"
version = os.environ.get("FROG_VERSION", "0.1.0")

datas = []
for kind in ("public",) if public else ("private", "public"):
    folder = root / "assets" / kind
    if folder.is_dir():
        datas.append((str(folder), f"assets/{kind}"))

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    datas=datas,
    hiddenimports=["objc", "AppKit"],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Frog", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Frog")
app = BUNDLE(
    coll,
    name="Frog.app",
    icon=str(root / "build" / "icon.png"),
    bundle_identifier="com.amelialii.frog",
    version=version,
    info_plist={
        "LSUIElement": True,  # no Dock icon
        "NSHighResolutionCapable": True,
        "NSDesktopFolderUsageDescription": "Frog saves new files next to the ones you drop on it.",
        "NSDocumentsFolderUsageDescription": "Frog saves new files next to the ones you drop on it.",
        "NSDownloadsFolderUsageDescription": "Frog saves new files next to the ones you drop on it.",
    },
)
