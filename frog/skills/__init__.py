"""The list of skills the frog offers when files are dropped on it, in menu order."""
from __future__ import annotations

from pathlib import Path

from .base import Skill, SkillError, SkillResult
from .images import ConvertImage, ImagesToPdf, ShrinkImage, StripMetadata

SKILLS: list[Skill] = [
    ConvertImage("JPG"),
    ConvertImage("PNG"),
    ShrinkImage(1),
    ShrinkImage(2),
    ShrinkImage(5),
    ShrinkImage(10),
    StripMetadata(),
    ImagesToPdf(),
]


def skills_for(paths: list[Path]) -> list[Skill]:
    return [s for s in SKILLS if s.accepts(paths)]


__all__ = ["SKILLS", "Skill", "SkillError", "SkillResult", "skills_for"]
