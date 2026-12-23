# PyInstaller spec: builds a self-contained folder (Python + Qt + app) used by
# every installer. Run from the repository root:
#     pyinstaller --noconfirm --distpath build/pyinstaller/dist \
#                 --workpath build/pyinstaller/work packaging/simpledislexic.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
PKG = ROOT / "simpledislexic"
WINDOWS = sys.platform == "win32"

import importlib.util


def submodules_on_disk(package):
    """List a package's modules without importing it. (pynput refuses to import
    without a display, so collect_submodules() finds nothing on a build server.)"""
    root = Path(importlib.util.find_spec(package).origin).parent
    names = []
    for py in root.rglob("*.py"):
        rel = py.relative_to(root.parent).with_suffix("")
        parts = list(rel.parts)
        if parts[-1] == "__init__":
            parts.pop()
        names.append(".".join(parts))
    return names


# pynput picks its backend (xorg / win32 / uinput) with importlib at runtime.
hidden = submodules_on_disk("pynput") + collect_submodules("simpledislexic")

# Piper (natural voices) ships espeak-ng's data and a native library in its package.
piper_datas, piper_binaries, piper_hidden = collect_all("piper_tts")
hidden += piper_hidden
if not WINDOWS:
    hidden += submodules_on_disk("Xlib")

# Qt modules the app never uses: keeps the installers much smaller.
# (QtMultimedia is used: it plays the natural voice.)
unused_qt = [
    "Qt3DAnimation", "Qt3DCore", "Qt3DExtras", "Qt3DInput", "Qt3DLogic", "Qt3DRender",
    "QtBluetooth", "QtCharts", "QtConcurrent", "QtDataVisualization", "QtDesigner",
    "QtGraphs", "QtGraphsWidgets", "QtHelp", "QtHttpServer", "QtLocation",
    "QtMultimediaWidgets", "QtNetworkAuth", "QtNfc", "QtPdf", "QtPdfWidgets",
    "QtPositioning", "QtQuick3D", "QtRemoteObjects", "QtScxml", "QtSensors",
    "QtSerialBus", "QtSerialPort", "QtSpatialAudio", "QtSql", "QtStateMachine",
    "QtTest", "QtUiTools", "QtWebChannel", "QtWebEngineCore", "QtWebEngineQuick",
    "QtWebEngineWidgets", "QtWebSockets", "QtWebView", "QtXml",
]
excludes = ["tkinter", "pytest", "wordfreq"] + [f"PySide6.{m}" for m in unused_qt]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(PKG / "data"), "simpledislexic/data"),
        (str(PKG / "qml"), "simpledislexic/qml"),
    ] + piper_datas,
    binaries=piper_binaries,
    hiddenimports=hidden,
    excludes=excludes,
    noarchive=False,
)

# The QtQml hook collects every installed QML module and the Qt libraries they
# need (WebEngine, 3D, ...). Keep only what the app's QML imports use.
DROP_LIB_PARTS = (
    "Qt6WebEngine", "Qt63D", "Qt6Quick3D", "Qt6SpatialAudio", "Qt6MultimediaQuick",
    "Qt6Pdf", "Qt6Charts", "Qt6Graphs", "Qt6DataVisualization", "Qt6Location",
    "Qt6Positioning", "Qt6Sensors", "Qt6VirtualKeyboard", "Qt6Scxml", "Qt6RemoteObjects",
    "Qt6WebChannel", "Qt6WebSockets", "Qt6WebView", "Qt6Bluetooth", "Qt6Nfc",
    "Qt6SerialPort", "Qt6SerialBus", "Qt6Sql", "Qt6Test", "Qt6QuickTest", "Qt6Designer",
    "Qt6Help", "Qt6Lottie", "Qt6ShaderTools", "Qt6QuickTimeline", "Qt6QuickParticles",
    "QtWebEngineProcess", "qtwebengine", "Qt6Canvas", "Qt6Protobuf", "Qt6Grpc",
)
KEEP_QML = {"QtQml", "QtQuick", "QtCore"}
DROP_QUICK_SUB = {"VirtualKeyboard", "Scene3D", "Scene2D", "Pdf", "Particles", "Timeline",
                  "Effects", "VectorImage"}

SYSTEM_LIBS = (
    "libdbus-1.", "libexpat.", "libfontconfig.", "libfreetype.", "libglib-2.0.",
    "libgobject-2.0.", "libgio-2.0.", "libgmodule-2.0.", "libpng16.", "libX", "libxcb",
    "libxkbcommon", "libz.", "libzstd.", "libGL", "libEGL", "libdrm.", "libgbm.",
    "libwayland-", "libpulse", "libasound.", "libstdc++.", "libgcc_s.", "libgthread-2.0.",
    "libcairo", "libpango", "libgdk_pixbuf", "libharfbuzz.", "libfribidi.", "libthai.",
    "libdatrie.", "libgraphite2.", "libpixman-1.", "libsystemd.", "libudev.", "libselinux.",
    "libmount.", "libblkid.", "libpcre2-", "libffi.", "libbsd.", "libmd.", "libcap.",
    "libgcrypt.", "libgpg-error.", "liblz4.", "liblzma.", "libbrotli",
)


def _wanted(entry):
    dest = entry[0].replace("\\", "/")
    parts = dest.split("/")
    if "PySide6" in parts and "qml" in parts:  # Qt's QML modules, not the app's own qml/
        i = parts.index("qml")
        top = parts[i + 1] if len(parts) > i + 1 else ""
        if top not in KEEP_QML:
            return False
        if top == "QtQuick" and len(parts) > i + 2 and parts[i + 2] in DROP_QUICK_SUB:
            return False
    name = parts[-1]
    if any(p in name for p in DROP_LIB_PARTS):
        return False
    # Linux: use the desktop's own copies of these. Bundled (older) ones clash
    # with newer system configs and plugins (fontconfig errors, read aloud fails).
    if not WINDOWS and len(parts) == 1 and name.startswith(SYSTEM_LIBS):
        return False
    return True


a.binaries = [e for e in a.binaries if _wanted(e)]
a.datas = [e for e in a.datas if _wanted(e)]
pyz = PYZ(a.pure)

icon = ROOT / "build" / "icons" / "simpledislexic.ico"
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SimpleDislexic" if WINDOWS else "simpledislexic",
    console=False,
    icon=str(icon) if WINDOWS and icon.exists() else None,
    version=str(ROOT / "build" / "icons" / "version_info.txt") if WINDOWS else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SimpleDislexic", strip=False, upx=False)
