"""Frog --self-test: run every file skill once on throwaway images. Used to check release builds."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from . import system
from .skills.images import ConvertImage, ImagesToPdf, ShrinkImage


def run() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        rgb = d / "noise.png"
        Image.frombytes("RGB", (900, 600), os.urandom(900 * 600 * 3)).save(rgb)
        alpha = d / "alpha.png"
        Image.new("RGBA", (200, 100), (0, 200, 0, 90)).save(alpha)

        jpg = ConvertImage("JPG").run([rgb]).outputs[0]
        assert Image.open(jpg).size == (900, 600)
        assert len(ConvertImage("JPG").run([alpha]).outputs) == 1
        small = ShrinkImage(0.1).run([rgb]).outputs[0]
        assert small.stat().st_size <= 100_000
        pdf = ImagesToPdf().run([rgb, alpha]).outputs[0]
        assert pdf.read_bytes().startswith(b"%PDF")

        if system.IS_MAC:
            turned = d / "turned.jpg"
            exif = Image.Exif()
            exif[0x0112] = 6  # "rotate me", like a phone photo
            Image.new("RGB", (400, 200), "red").save(turned, exif=exif.tobytes())
            heic = d / "photo.heic"
            subprocess.run(
                ["/usr/bin/sips", "-s", "format", "heic", str(turned), "--out", str(heic)],
                check=True, capture_output=True,
            )
            assert Image.open(ConvertImage("JPG").run([heic]).outputs[0]).size == (200, 400)
    print("self-test passed")
