"""Image skills: convert, shrink under a size limit, strip metadata, combine into a PDF.

Outputs are always written next to the original with a new name; originals are never touched.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps

from .base import Skill, SkillError, SkillResult, Skip, human_size, unique_path

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # HEIC support is optional
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".tif", ".tiff", ".gif"}
JPEG_EXTS = {".jpg", ".jpeg"}
HEIF_EXTS = {".heic", ".heif"}


def is_image(p: Path) -> bool:
    return p.suffix.lower() in IMAGE_EXTS


def open_image(path: Path) -> Image.Image:
    try:
        im = Image.open(path)
        im.load()
        return im
    except Exception as e:
        raise SkillError(f"couldn't open {path.name}") from e


def upright(im: Image.Image) -> Image.Image:
    """Apply the EXIF rotation so phone photos aren't sideways once metadata is gone."""
    return ImageOps.exif_transpose(im) or im


def flatten_rgb(im: Image.Image, bg=(255, 255, 255)) -> Image.Image:
    """JPEG/PDF have no transparency: put transparent images on white."""
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        base = Image.new("RGB", im.size, bg)
        base.paste(im, mask=im.getchannel("A"))
        return base
    return im.convert("RGB")


def pixels_only(im: Image.Image) -> Image.Image:
    """A copy with the same pixels and none of the original's metadata."""
    if im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
    return Image.frombytes(im.mode, im.size, im.tobytes())


class ImageSkill(Skill):
    """Runs process() on each dropped image and summarises the results."""

    def accepts(self, paths: list[Path]) -> bool:
        return bool(paths) and all(is_image(p) for p in paths)

    def process(self, path: Path) -> Path:
        raise NotImplementedError

    def run(self, paths: list[Path]) -> SkillResult:
        outputs, skipped, errors = [], [], []
        for p in paths:
            try:
                outputs.append(self.process(p))
            except Skip as e:
                skipped.append(str(e))
            except SkillError as e:
                errors.append(str(e))
            except Exception as e:
                errors.append(f"{p.name}: {e}")

        if not outputs:
            if errors:
                raise SkillError(errors[0] if len(errors) == 1 else f"{len(errors)} files failed. First: {errors[0]}")
            return SkillResult(skipped[0] if len(skipped) == 1 else f"nothing to do for those {len(skipped)} files")

        if len(outputs) == 1:
            msg = f"made {outputs[0].name} ({human_size(outputs[0].stat().st_size)})"
        else:
            msg = f"made {len(outputs)} files"
        if skipped:
            msg += f", skipped {len(skipped)}"
        if errors:
            msg += f", {len(errors)} failed"
        return SkillResult(msg, outputs)


class ConvertImage(ImageSkill):
    FORMATS = {"JPG": (".jpg", "JPEG", JPEG_EXTS), "PNG": (".png", "PNG", {".png"})}

    def __init__(self, fmt: str):
        self.fmt = fmt
        self.ext, self.pil_format, self.same_exts = self.FORMATS[fmt]
        self.label = f"Convert to {fmt}"

    def accepts(self, paths: list[Path]) -> bool:
        return super().accepts(paths) and any(p.suffix.lower() not in self.same_exts for p in paths)

    def process(self, path: Path) -> Path:
        if path.suffix.lower() in self.same_exts:
            raise Skip(f"{path.name} is already a {self.fmt}")
        im = upright(open_image(path))
        exif = im.getexif()
        kwargs = {"exif": exif.tobytes()} if len(exif) else {}  # converting keeps metadata; "Remove metadata" strips it
        if im.info.get("icc_profile"):
            kwargs["icc_profile"] = im.info["icc_profile"]
        out = unique_path(path.with_suffix(self.ext))
        if self.pil_format == "JPEG":
            flatten_rgb(im).save(out, "JPEG", quality=92, optimize=True, **kwargs)
        else:
            if im.mode not in ("RGB", "RGBA", "L", "LA", "P"):
                im = im.convert("RGBA")
            im.save(out, "PNG", **kwargs)
        return out


class ShrinkImage(ImageSkill):
    group = "Shrink to…"

    def __init__(self, megabytes: float):
        self.limit = int(megabytes * 1_000_000)
        self.label = f"under {megabytes:g} MB"

    def process(self, path: Path) -> Path:
        if path.stat().st_size <= self.limit:
            raise Skip(f"{path.name} is already {self.label}")
        im = flatten_rgb(upright(open_image(path)))
        scale = 1.0
        for _ in range(12):
            candidate = im if scale == 1.0 else im.resize(
                (max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS
            )
            data = best_jpeg_under(candidate, self.limit)
            if data:
                out = unique_path(path.with_name(f"{path.stem}-small.jpg"))
                out.write_bytes(data)  # metadata dropped too, which is what you want when sharing
                return out
            scale *= 0.8
        raise SkillError(f"couldn't get {path.name} {self.label}")


def best_jpeg_under(im: Image.Image, limit: int, lo: int = 40, hi: int = 92) -> bytes | None:
    """Highest JPEG quality that fits under `limit` bytes (binary search), or None."""
    best = None
    while lo <= hi:
        q = (lo + hi) // 2
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        if buf.tell() <= limit:
            best, lo = buf.getvalue(), q + 1
        else:
            hi = q - 1
    return best


class StripMetadata(ImageSkill):
    label = "Remove location && metadata"  # "&&" = a literal "&" in Qt menus

    def accepts(self, paths: list[Path]) -> bool:
        return super().accepts(paths) and all(p.suffix.lower() != ".gif" for p in paths)

    def process(self, path: Path) -> Path:
        im = open_image(path)
        ext = path.suffix.lower()
        icc = {"icc_profile": im.info["icc_profile"]} if im.info.get("icc_profile") else {}  # colours, not personal

        if ext in JPEG_EXTS:
            out = unique_path(path.with_name(f"{path.stem}-clean.jpg"))
            if im.getexif().get(0x0112, 1) == 1:
                # Not rotated: reuse the original compression so quality doesn't drop.
                im.save(out, "JPEG", quality="keep", exif=b"", xmp=b"", **icc)
            else:
                flatten_rgb(pixels_only(upright(im))).save(out, "JPEG", quality=95, **icc)
        elif ext in HEIF_EXTS:
            out = unique_path(path.with_name(f"{path.stem}-clean.jpg"))
            flatten_rgb(pixels_only(upright(im))).save(out, "JPEG", quality=92, **icc)
        else:
            out = unique_path(path.with_name(f"{path.stem}-clean{ext}"))
            clean = pixels_only(upright(im))
            fmt = Image.registered_extensions()[ext]
            if fmt == "WEBP":
                clean.save(out, fmt, quality=92, **icc)
            else:
                clean.save(out, fmt, **icc)
        return out


class ImagesToPdf(ImageSkill):
    label = "Combine into a PDF"

    def label_for(self, paths: list[Path]) -> str:
        return "Save as PDF" if len(paths) == 1 else self.label

    def run(self, paths: list[Path]) -> SkillResult:
        pages = [flatten_rgb(upright(open_image(p))) for p in paths]
        stem = paths[0].stem if len(paths) == 1 else f"{paths[0].stem}-and-{len(paths) - 1}-more"
        out = unique_path(paths[0].with_name(f"{stem}.pdf"))
        pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=150)
        n = len(pages)
        return SkillResult(f"made {out.name} ({n} page{'s' if n > 1 else ''})", [out])
