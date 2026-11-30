"""Serves the monochrome SVG icons in any colour: ``image://icons/<name>/<rrggbb>``.

Tinting is done here (CPU, once per name/colour/size) instead of with Qt's
icon colour shader, which does not render on some GPU/driver combinations.
"""
from __future__ import annotations

import re

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

from simpledislexic import config

ICON_DIR = config.PACKAGE_DIR / "data" / "icons"
_NAME = re.compile(r"^[a-z0-9-]+$")
_HEX = re.compile(r"^(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


class IconProvider(QQuickImageProvider):
    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._svg: dict[str, bytes] = {}

    def _source(self, name: str) -> bytes | None:
        if name not in self._svg:
            path = ICON_DIR / f"{name}.svg"
            if not _NAME.match(name) or not path.exists():
                return None
            self._svg[name] = path.read_bytes()
        return self._svg[name]

    def requestImage(self, icon_id: str, size: QSize, requested: QSize) -> QImage:
        name, _, colour = icon_id.partition("/")
        colour = colour.split("?", 1)[0]
        w = requested.width() if requested.width() > 0 else 24
        h = requested.height() if requested.height() > 0 else w
        image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        svg = self._source(name)
        if svg is None:
            return image
        if _HEX.match(colour):
            # QML colours are #rrggbb or #aarrggbb; SVG wants #rrggbb (+ opacity)
            rgb, alpha = (colour[2:], int(colour[:2], 16) / 255) if len(colour) == 8 else (colour, 1.0)
            svg = svg.replace(b'"#000"', f'"#{rgb}"'.encode())
            if alpha < 1:
                svg = svg.replace(b"<svg ", f'<svg opacity="{alpha:.3f}" '.encode(), 1)
        renderer = QSvgRenderer(QByteArray(svg))
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        return image
