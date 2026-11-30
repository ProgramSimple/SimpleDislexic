"""Build helpers shared by the Linux and Windows installer scripts.

    python packaging/prepare.py version   -> prints the app version
    python packaging/prepare.py icons     -> build/icons/{png sizes, .ico, version_info.txt}
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "icons"


def version() -> str:
    text = (ROOT / "simpledislexic" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def icons() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication.instance() or QGuiApplication(["prepare", "-platform", "offscreen"])
    OUT.mkdir(parents=True, exist_ok=True)
    renderer = QSvgRenderer(str(ROOT / "simpledislexic" / "data" / "icons" / "app.svg"))
    pngs = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()
        path = OUT / f"simpledislexic-{size}.png"
        image.save(str(path))
        pngs.append(path)
    del app

    try:
        from PIL import Image
    except ImportError:
        print("Pillow not installed: skipping .ico (only needed on Windows)")
    else:
        big = Image.open(pngs[-1])
        big.save(OUT / "simpledislexic.ico",
                 sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])

    v = version()
    nums = (v.split(".") + ["0"] * 4)[:4]
    tup = ", ".join(str(int(re.match(r"\d*", n).group() or 0)) for n in nums)
    (OUT / "version_info.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({tup}), prodvers=({tup})),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'SimpleDislexic'),
    StringStruct('FileDescription', 'SimpleDislexic word predictor'),
    StringStruct('FileVersion', '{v}'),
    StringStruct('InternalName', 'SimpleDislexic'),
    StringStruct('OriginalFilename', 'SimpleDislexic.exe'),
    StringStruct('ProductName', 'SimpleDislexic'),
    StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""", encoding="utf-8")
    print(f"icons written to {OUT}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "version":
        print(version())
    elif cmd == "icons":
        icons()
    else:
        sys.exit(__doc__)
