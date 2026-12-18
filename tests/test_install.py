import subprocess
import unittest
from unittest.mock import patch

from ser_cli import playback


class Install(unittest.TestCase):
    def test_browse_without_bindings(self):
        subprocess.run(
            [
                "/usr/bin/python3",
                "-BS",
                "-c",
                "import sys; sys.modules['libtorrent'] = None; "
                "from ser_cli import ui; from unittest.mock import patch; "
                "p = patch('shutil.which', return_value='/bin/mpv'); p.start(); "
                "from unittest import TestCase; "
                "TestCase().assertRaisesRegex(RuntimeError, 'libtorrent', ui.playback.require_player)",
            ],
            check=True,
        )

    def test_missing_player(self):
        with patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Install mpv"):
                playback.require_player()
