import subprocess
import unittest
from unittest.mock import patch

from ser_cli import playback


class Install(unittest.TestCase):
    def test_browse_without_bindings(self):
        probe = """
import sys
from unittest import TestCase
from unittest.mock import patch

sys.modules["libtorrent"] = None
from ser_cli import ui

with patch("shutil.which", return_value="/bin/mpv"):
    TestCase().assertRaisesRegex(RuntimeError, "libtorrent", ui.playback.require_player)
"""
        subprocess.run(["/usr/bin/python3", "-BS", "-c", probe], check=True)

    def test_missing_player(self):
        with (
            patch("shutil.which", return_value=None),
            self.assertRaisesRegex(RuntimeError, "Install mpv"),
        ):
            playback.require_player()
