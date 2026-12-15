"""Render the editable SVG as application PNG and multi-resolution Windows ICO."""

from io import BytesIO
from pathlib import Path
import struct

from PySide6.QtCore import QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


ASSETS = Path(__file__).resolve().parent
SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_png(renderer: QSvgRenderer, size: int) -> bytes:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError(f"Could not render {size}px icon")
    buffer.close()
    return bytes(data)


def main() -> None:
    app = QGuiApplication([])
    renderer = QSvgRenderer(str(ASSETS / "controle_convenios.svg"))
    if not renderer.isValid():
        raise RuntimeError("Invalid icon SVG")

    images = [(size, render_png(renderer, size)) for size in SIZES]
    (ASSETS / "controle_convenios.png").write_bytes(images[-1][1])

    # ICO header + image directory + PNG payloads (supported by modern Windows).
    output = BytesIO()
    output.write(struct.pack("<HHH", 0, 1, len(images)))
    offset = 6 + 16 * len(images)
    for size, png in images:
        output.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
    for _, png in images:
        output.write(png)
    (ASSETS / "controle_convenios.ico").write_bytes(output.getvalue())


if __name__ == '__main__':
    raise SystemExit('Inicie a plataforma pelo Iniciar.cmd da pasta raiz.')
