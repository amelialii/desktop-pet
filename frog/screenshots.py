"""Notices new screenshots in the folder macOS saves them to, so the frog can catch them.

It works with Mac's own screenshot keys (⌘⇧3 / ⌘⇧4 / ⌘⇧5); nothing here takes screenshots.
Mac only writes the file once its floating preview thumbnail goes away (about 5 seconds),
so that's when the catch happens unless the thumbnail is turned off.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from . import system

NEW_ENOUGH = 120  # seconds: an older screenshot moved into the folder isn't a new catch


class ScreenshotWatcher(QObject):
    caught = Signal(Path)

    def __init__(self, parent: QObject | None = None, folder: Path | None = None) -> None:
        super().__init__(parent)
        self.fixed_folder = folder  # tests watch a folder of their own
        self.folder: Path | None = None
        self.known: set[str] = set()
        self.fs = QFileSystemWatcher(self)
        self.fs.directoryChanged.connect(self._scan)
        # The screenshot folder can be changed in ⌘⇧5 → Options; look again now and then.
        self.recheck = QTimer(self, interval=20_000, timeout=self._update_folder)

    @property
    def running(self) -> bool:
        return self.recheck.isActive()

    def start(self) -> None:
        if not self.running:
            self._update_folder()
            self.recheck.start()

    def stop(self) -> None:
        self.recheck.stop()
        if self.fs.directories():
            self.fs.removePaths(self.fs.directories())
        self.folder = None

    def _update_folder(self) -> None:
        folder = self.fixed_folder or system.screenshot_folder()
        if folder == self.folder:
            return
        if self.fs.directories():
            self.fs.removePaths(self.fs.directories())
        self.folder = folder
        self.known = self._names()  # what's already there doesn't count
        if folder.is_dir():
            self.fs.addPath(str(folder))

    def _names(self) -> set[str]:
        try:
            return {n for n in os.listdir(self.folder) if not n.startswith(".")}
        except OSError:  # gone, or no permission to look
            return set()

    def _scan(self, *_args) -> None:
        names = self._names()
        new, self.known = names - self.known, names
        for name in new:
            # Give the file a moment to finish being written.
            QTimer.singleShot(400, lambda p=self.folder / name: self._check(p))

    def _check(self, path: Path) -> None:
        try:
            st = path.stat()
        except OSError:
            return
        born = getattr(st, "st_birthtime", st.st_mtime)
        if path.is_file() and st.st_size > 0 and time.time() - born < NEW_ENOUGH and system.is_screenshot(path):
            self.caught.emit(path)
