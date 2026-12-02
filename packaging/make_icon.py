"""Draw the app icon (build/icon.png) from the art set's icon.png, else its first idle frame."""
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication([])
from frog import assets

if "--public" in sys.argv:
    assets.SEARCH_DIRS = [root / "assets" / "public"]
    os.environ.pop("FROG_ASSETS", None)
art = assets.load_assets()
portrait = art.folder / "icon.png" if art.folder else None  # optional square picture, fills the tile

img = QImage(1024, 1024, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
p.setPen(Qt.NoPen)
tile = QRectF(100, 100, 824, 824)
if portrait and portrait.exists():
    p.setBrush(QColor("white"))
    p.drawRoundedRect(tile, 185, 185)
    clip = QPainterPath()
    clip.addRoundedRect(tile, 185, 185)
    p.setClipPath(clip)
    pm = QPixmap(str(portrait))
    p.drawPixmap(tile, pm, QRectF(pm.rect()))
else:
    idle = art.get("idle")
    pm, b = idle.frames[0], idle.bounds
    src = QRectF(b.x() * pm.width(), b.y() * pm.height(), b.width() * pm.width(), b.height() * pm.height())
    p.setBrush(QColor(176, 214, 232))
    p.drawRoundedRect(tile, 185, 185)
    h = 680.0
    w = h * src.width() / src.height()
    p.drawPixmap(QRectF(512 - w / 2, 512 - h / 2, w, h), pm, src)
p.end()
out = root / "build" / "icon.png"
out.parent.mkdir(exist_ok=True)
img.save(str(out))
