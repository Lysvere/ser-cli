Browsing requires Python 3.11+ with curses. Only opening a nonempty release list checks for mpv and loads libtorrent, before warming the torrent session.

## Standalone Linux build

Use Debian 12 x86-64 with python3-venv, libpython3.11, python3-libtorrent, binutils and mpv installed. Build from the repository root.

```sh
/usr/bin/python3 -m venv --system-site-packages /tmp/ser-build
. /tmp/ser-build/bin/activate
python -m pip install --ignore-installed -r packaging/requirements.txt
packaging/build.sh dev
packaging/smoke.sh dev
```

The output in dist includes SHA256SUMS. The build host determines the minimum glibc version. PyInstaller extracts libraries to a temporary directory at launch. If /tmp is mounted noexec, set TMPDIR to a private directory on an executable filesystem. The player receives the original library path so system mpv can use its own libraries.

## Releases

Run the Linux executable workflow manually to test a dev artifact. Pushing a v-prefixed version tag builds that version and publishes the binary and checksum to GitHub Releases only after smoke tests pass on Debian 12, Ubuntu 24.04 and Arch Linux. The smoke test uses the script utility from util-linux to open Home in a pseudo-terminal and exit with Escape.

The dependency tests use an isolated Python process without site packages to check that importing the UI still works without libtorrent.

Debian 12 ships libtorrent 2.0. Read torrent file metadata with files() on this binding and layout() on newer bindings. The offline playback fixture uses file_storage to support both.
