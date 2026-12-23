import importlib.util
import sys

# Import name -> pip package name for every runtime dependency.
_REQUIRED = {
    "PySide6": "PySide6",
    "psutil": "psutil",
    "requests": "requests",
    "pynput": "pynput",
}


def _missing_dependencies() -> list[str]:
    return [pkg for mod, pkg in _REQUIRED.items() if importlib.util.find_spec(mod) is None]


if __name__ == "__main__":
    missing = _missing_dependencies()
    if missing:
        python = f'"{sys.executable}"' if " " in sys.executable else sys.executable
        sys.stderr.write(
            "SimpleDislexic can't start because these packages are not installed:\n"
            f"    {', '.join(missing)}\n\n"
            "Install them from the SimpleDislexic folder with:\n"
            f"    {python} -m pip install -r requirements.txt\n"
            "(or:  pip install -e .  to also get the 'simpledislexic' command)\n"
        )
        sys.exit(1)

    from simpledislexic.app import main

    sys.exit(main())
