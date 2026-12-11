"""The frog's pocket: a short list of files it holds for you until you drag them back out.

Only the paths are kept (nothing is copied), and they're remembered between launches.
Files that were moved or deleted since just drop out of the pocket.
Screenshots the frog caught by itself drop out after a day; things you put in stay.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from PySide6.QtCore import QSettings

MAX_ITEMS = 50
CAUGHT_KEEP = 24 * 60 * 60  # seconds a caught screenshot stays in the pocket


class Pocket:
    def __init__(self, settings: QSettings) -> None:
        self.settings = settings
        saved = settings.value("pocket") or []
        if isinstance(saved, str):  # QSettings gives a lone string back for a one-item list
            saved = [saved]
        self.items: list[Path] = [Path(p) for p in saved]
        try:  # path -> when it was caught
            self.caught: dict[str, float] = dict(json.loads(settings.value("pocket_caught") or "{}"))
        except (TypeError, ValueError):
            self.caught = {}
        self.prune()

    def add(self, paths: list[Path], caught: bool = False) -> int:
        """Put files in (newest first). Returns how many were new.

        `caught`: screenshots the frog grabbed on its own; they drop out after a day.
        """
        new = [p for p in paths if p.exists() and p not in self.items]
        for p in paths:
            if caught and p in new:
                self.caught[str(p)] = time.time()
            elif not caught:
                self.caught.pop(str(p), None)  # you put it in yourself, so it stays
        self.items = (new + [p for p in self.items if p not in new])[:MAX_ITEMS]
        self._save()
        return len(new)

    def remove(self, paths: list[Path]) -> None:
        self.items = [p for p in self.items if p not in paths]
        self._save()

    def clear(self) -> None:
        self.items = []
        self._save()

    def is_caught(self, path: Path) -> bool:
        return str(path) in self.caught

    def prune(self) -> bool:
        """Forget files that are gone, and caught screenshots older than a day. True if anything changed."""
        old = time.time() - CAUGHT_KEEP
        kept = [p for p in self.items if p.exists() and self.caught.get(str(p), old + 1) > old]
        changed = kept != self.items
        self.items = kept
        if changed:
            self._save()
        return changed

    def _save(self) -> None:
        names = {str(p) for p in self.items}
        self.caught = {k: v for k, v in self.caught.items() if k in names}
        self.settings.setValue("pocket", [str(p) for p in self.items])
        self.settings.setValue("pocket_caught", json.dumps(self.caught))

    def __len__(self) -> int:
        return len(self.items)
