"""What every skill looks like. A skill = something the frog can do with dropped files.

To add one: subclass Skill, implement accepts() and run(), and list an instance in
skills/__init__.py. run() executes on a background thread, so it must not touch Qt widgets.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SkillResult:
    message: str
    outputs: list[Path] = field(default_factory=list)


class SkillError(Exception):
    """Something went wrong; the message is shown to the user in the frog's bubble."""


class Skip(SkillError):
    """Nothing to do for this file (e.g. it's already small enough). Not counted as a failure."""


class Skill:
    label: str = ""
    group: str | None = None  # skills sharing a group appear in one submenu

    def accepts(self, paths: list[Path]) -> bool:
        raise NotImplementedError

    def label_for(self, paths: list[Path]) -> str:
        """Menu text for these files; override when wording depends on what was dropped."""
        return self.label

    def run(self, paths: list[Path]) -> SkillResult:
        raise NotImplementedError


def unique_path(path: Path) -> Path:
    """photo.jpg -> photo.jpg, or photo-2.jpg if that exists, never overwriting anything."""
    if not path.exists():
        return path
    n = 2
    while (candidate := path.with_name(f"{path.stem}-{n}{path.suffix}")).exists():
        n += 1
    return candidate


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n} B"
