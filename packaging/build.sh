#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test "$(uname -m)" = x86_64
export SER_VERSION=${1:-$(cat ser_cli/VERSION)}
python -c 'import curses, libtorrent, sqlite3'
python -m PyInstaller --clean --noconfirm packaging/ser-cli.spec
cd dist
sha256sum ser-cli-linux-x86_64 > SHA256SUMS
