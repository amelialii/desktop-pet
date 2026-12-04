"""The frog's pocket: a short list of files it holds for you until you drag them back out.

Only the paths are kept (nothing is copied), and they're remembered between launches.
Files that were moved or deleted since just drop out of the pocket.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings

MAX_ITEMS = 50


class Pocket:
    def __init__(self, settings: QSettings) -> None:
        self.settings = settings
        saved = settings.value("pocket") or []
        if isinstance(saved, str):  # QSettings gives a lone string back for a one-item list
            saved = [saved]
        self.items: list[Path] = [Path(p) for p in saved]
        self.prune()

    def add(self, paths: list[Path]) -> int:
        """Put files in (newest first). Returns how many were new."""
        new = [p for p in paths if p.exists() and p not in self.items]
        self.items = (new + [p for p in self.items if p not in new])[:MAX_ITEMS]
        self._save()
        return len(new)

    def remove(self, paths: list[Path]) -> None:
        self.items = [p for p in self.items if p not in paths]
        self._save()

    def clear(self) -> None:
        self.items = []
        self._save()

    def prune(self) -> bool:
        """Forget files that are gone. True if anything changed."""
        kept = [p for p in self.items if p.exists()]
        changed = kept != self.items
        self.items = kept
        if changed:
            self._save()
        return changed

    def _save(self) -> None:
        self.settings.setValue("pocket", [str(p) for p in self.items])

    def __len__(self) -> int:
        return len(self.items)
