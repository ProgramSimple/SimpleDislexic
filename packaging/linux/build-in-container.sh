#!/bin/sh
# Builds the .deb and .rpm inside a Debian 12 container (podman or docker),
# so they run on Debian 12+, Ubuntu 24.04+ and current Fedora.
set -eu
cd "$(dirname "$0")/../.."
ENGINE=$(command -v podman || command -v docker)
"$ENGINE" run --rm -v "$PWD":/src:Z -w /src docker.io/library/python:3.12-bookworm \
    sh -c 'apt-get update -qq && apt-get install -y -qq libgl1 libegl1 libxkbcommon0 libfontconfig1 libdbus-1-3 >/dev/null \
           && VENV=build/venv-bookworm sh packaging/linux/build.sh'
