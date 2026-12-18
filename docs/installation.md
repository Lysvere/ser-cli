Browsing requires Python 3.11+ with curses. Only opening a nonempty release list checks for mpv and loads libtorrent, before warming the torrent session.

## Standalone Linux build

Use Debian 12 x86-64 with python3-venv, python3-libtorrent, binutils and mpv installed. Build from the repository root.

```sh
/usr/bin/python3 -m venv --system-site-packages /tmp/ser-build
. /tmp/ser-build/bin/activate
python -m pip install --ignore-installed -r packaging/requirements.txt
packaging/build.sh dev
packaging/smoke.sh dev
```

The output in dist includes SHA256SUMS. The build host determines the minimum glibc version. PyInstaller extracts libraries to a temporary directory at launch. If /tmp is mounted noexec, set TMPDIR to a private directory on an executable filesystem. The player receives the original library path so system mpv can use its own libraries.
