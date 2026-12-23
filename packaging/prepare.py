"""Build helpers shared by the Linux and Windows installer scripts.

    python packaging/prepare.py version   -> prints the app version
    python packaging/prepare.py icons     -> build/icons/{simpledislexic.ico, version_info.txt}
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "icons"
ICONS = ROOT / "simpledislexic" / "data" / "icons"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)  # same as simpledislexic.icons.APP_ICON_SIZES


def version() -> str:
    text = (ROOT / "simpledislexic" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def icons() -> None:
    # The app icon is drawn by hand at each size (data/icons/app-<size>.png).
    # The Windows .ico keeps every one of them as drawn, rather than shrinking
    # the biggest. The Linux packages install the PNGs themselves (nfpm.yaml).
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except ImportError:
        print("Pillow not installed: skipping .ico (only needed on Windows)")
    else:
        drawn = [Image.open(ICONS / f"app-{size}.png").convert("RGBA") for size in ICON_SIZES]
        drawn[-1].save(OUT / "simpledislexic.ico", sizes=[im.size for im in drawn],
                       append_images=drawn[:-1])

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
