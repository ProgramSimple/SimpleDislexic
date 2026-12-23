"""The app icon: every size is drawn by hand, and the app and installers use them all."""
import importlib.util
import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from simpledislexic import config, icons  # noqa: E402

ROOT = config.PACKAGE_DIR.parent


def load_prepare():
    spec = importlib.util.spec_from_file_location("prepare", ROOT / "packaging" / "prepare.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def drawn(size):
    return icons.ICON_DIR / f"app-{size}.png"


def test_every_size_is_drawn():
    for size in icons.APP_ICON_SIZES:
        image = QImage(str(drawn(size)))
        assert (image.width(), image.height()) == (size, size)


def test_window_icon_has_every_size():
    QApplication.instance() or QApplication([])
    sizes = sorted(s.width() for s in icons.app_icon().availableSizes())
    assert sizes == list(icons.APP_ICON_SIZES)


def test_qml_and_installers_use_the_same_sizes():
    theme = (config.PACKAGE_DIR / "qml" / "Theme.qml").read_text(encoding="utf-8")
    qml_sizes = re.search(r"const size = \[([\d, ]+)\]", theme).group(1)
    assert tuple(int(n) for n in qml_sizes.split(",")) == icons.APP_ICON_SIZES
    assert load_prepare().ICON_SIZES == icons.APP_ICON_SIZES
    nfpm = (ROOT / "packaging" / "linux" / "nfpm.yaml").read_text(encoding="utf-8")
    for size in icons.APP_ICON_SIZES:
        assert (f"src: simpledislexic/data/icons/app-{size}.png\n"
                f"    dst: /usr/share/icons/hicolor/{size}x{size}/apps/simpledislexic.png") in nfpm


def test_windows_ico_keeps_each_drawn_size(tmp_path, monkeypatch):
    Image = pytest.importorskip("PIL.Image")
    prepare = load_prepare()
    monkeypatch.setattr(prepare, "OUT", tmp_path)
    prepare.icons()
    with Image.open(tmp_path / "simpledislexic.ico") as ico:
        assert ico.info["sizes"] == {(s, s) for s in icons.APP_ICON_SIZES}
        for size in icons.APP_ICON_SIZES:
            ico.size = (size, size)
            ico.load()
            with Image.open(drawn(size)) as png:
                assert ico.convert("RGBA").tobytes() == png.convert("RGBA").tobytes(), size
