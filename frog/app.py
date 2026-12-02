"""Start-up: create the app, the frog, and the menu bar icon."""
from __future__ import annotations

import signal
import sys

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import system
from .assets import AssetSet, load_assets
from .pet import PetWindow


def tray_icon(assets: AssetSet) -> QIcon:
    """The set's tray.png as a one-color icon macOS tints to match the menu bar, else the idle frame."""
    if assets.folder and (png := assets.folder / "tray.png").exists():
        icon = QIcon(str(png))
        icon.setIsMask(True)
        return icon
    return QIcon(assets.get("idle").frames[0].scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))


def main() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C in the terminal quits
    app = QApplication(sys.argv)
    app.setApplicationName("Frog")
    app.setQuitOnLastWindowClosed(False)
    system.setup_app()

    assets = load_assets()
    print(f"[frog] using asset set: {assets.name} ({', '.join(assets.anims)})")
    pet = PetWindow(assets, QSettings("desktop-pet", "frog"))

    tray = QSystemTrayIcon(tray_icon(assets))
    tray.setToolTip("Frog")
    tray_menu = QMenu()
    tray_menu.aboutToShow.connect(lambda: pet.populate_menu(tray_menu))
    pet.populate_menu(tray_menu)
    tray.setContextMenu(tray_menu)
    tray.show()

    pet.show()
    system.prepare_window(pet)
    sys.exit(app.exec())
