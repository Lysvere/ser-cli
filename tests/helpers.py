import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SHOW = {
    "id": 7,
    "name": "North Pier",
    "premiered": "2020-02-01",
    "externals": {"imdb": "tt0000123"},
}

H = "a" * 40
TITLE = "North.Pier.S01E02.1080p"
EZ = {
    "title": TITLE,
    "hash": H.upper(),
    "seeds": "8",
    "size_bytes": "1000",
    "season": "1",
    "episode": "2",
}
BAY = {"name": TITLE, "info_hash": H, "seeders": "12", "size": "1000"}


class MpvTest(u.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", MPV_HOME=str(self.profile)))

    def quit_after(self, seconds):
        script = self.profile / "timer.lua"
        script.write_text(
            f"mp.add_timeout({seconds}, function() mp.commandv('quit') end)"
        )
        return f"--script={script}"


MOVIE = {
    "type": "movie",
    "id": "Q7",
    "name": "North Pier",
    "premiered": "2020",
    "externals": {"imdb": "tt0123456"},
}
