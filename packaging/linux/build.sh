#!/bin/sh
# Builds dist/installers/simpledislexic_<ver>_amd64.deb and simpledislexic-<ver>-1.x86_64.rpm.
#
# Run it on Debian 12 (bookworm) or in CI: the oldest glibc you build on is the
# oldest one the packages run on. On any other machine use build-in-container.sh.
set -eu
cd "$(dirname "$0")/../.."
PY=${PYTHON:-python3}
NFPM_VERSION=2.41.1

VENV=${VENV:-build/venv}
[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
VPY=$VENV/bin/python
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet -r requirements.txt "pyinstaller>=6.10"

export VERSION=$("$VPY" packaging/prepare.py version)
QT_QPA_PLATFORM=offscreen "$VPY" packaging/prepare.py icons

rm -rf build/pyinstaller
"$VPY" -m PyInstaller --noconfirm --clean --log-level WARN \
    --distpath build/pyinstaller/dist --workpath build/pyinstaller/work \
    packaging/simpledislexic.spec
BUNDLE=build/pyinstaller/dist/SimpleDislexic
du -sh "$BUNDLE"

if ! command -v nfpm >/dev/null 2>&1; then
    mkdir -p build/tools
    curl -fsSL "https://github.com/goreleaser/nfpm/releases/download/v${NFPM_VERSION}/nfpm_${NFPM_VERSION}_Linux_x86_64.tar.gz" \
        | tar -xz -C build/tools nfpm
    PATH="$PWD/build/tools:$PATH"
fi

# nfpm only expands variables in some fields, so fill them in ourselves.
sed -e "s|@VERSION@|$VERSION|g" -e "s|@BUNDLE@|$BUNDLE|g" packaging/linux/nfpm.yaml > build/nfpm.yaml
mkdir -p dist/installers
nfpm package --config build/nfpm.yaml --packager deb --target dist/installers/
nfpm package --config build/nfpm.yaml --packager rpm --target dist/installers/
ls -lh dist/installers/
