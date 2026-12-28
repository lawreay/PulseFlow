"""Build a multi-resolution Windows ICO from the shipped PulseFlow SVG mark."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
SVG_PATH = ROOT / "src" / "pulseflow" / "assets" / "snowflake.svg"
OUTPUT_DIR = ROOT / "build"
PNG_PATH = OUTPUT_DIR / "PulseFlow.png"
ICO_PATH = OUTPUT_DIR / "PulseFlow.ico"


def main() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    renderer = QSvgRenderer(str(SVG_PATH))
    if not renderer.isValid():
        raise RuntimeError(f"Could not load PulseFlow icon: {SVG_PATH}")
    image = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    if not image.save(str(PNG_PATH), "PNG"):
        raise RuntimeError("Could not render PulseFlow SVG to PNG")
    with Image.open(PNG_PATH) as rendered:
        rendered.convert("RGBA").save(
            ICO_PATH,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    PNG_PATH.unlink(missing_ok=True)
    if not ICO_PATH.is_file() or ICO_PATH.stat().st_size == 0:
        raise RuntimeError("Windows icon generation failed")
    print(f"Created {ICO_PATH}")
    app.quit()


if __name__ == "__main__":
    main()
