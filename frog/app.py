"""Start-up: create the app, the frog, and the menu bar icon."""
from __future__ import annotations

import signal
import sys

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import system
from .assets import load_assets
from .pet import PetWindow


def main() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C in the terminal quits
    app = QApplication(sys.argv)
    app.setApplicationName("Frog")
    app.setQuitOnLastWindowClosed(False)
    system.setup_app()

    assets = load_assets()
    print(f"[frog] using asset set: {assets.name} ({', '.join(assets.anims)})")
    pet = PetWindow(assets, QSettings("desktop-pet", "frog"))

    tray = QSystemTrayIcon(QIcon(assets.get("idle").frames[0].scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
    tray.setToolTip("Frog")
    tray_menu = QMenu()
    tray_menu.aboutToShow.connect(lambda: pet.populate_menu(tray_menu))
    pet.populate_menu(tray_menu)
    tray.setContextMenu(tray_menu)
    tray.show()

    pet.show()
    system.prepare_window(pet)
    sys.exit(app.exec())
