import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from ser_cli import __main__ as cli
from tests.helpers import SHOW


class Diagnostics(u.TestCase):
    def setUp(self):
        from ser_cli import diagnostics as diag

        self.d = diag
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", XDG_STATE_HOME=str(self.tmp)))
        self.addCleanup(diag.finish)

    def test_rotation(self):
        d = self.d
        d.start()
        root = self.tmp / "ser-cli"
        self.assertEqual(root.stat().st_mode & 0o777, 0o700)
        active = Path(d.hint().split("Log: ")[1])
        self.assertEqual(active.stat().st_mode & 0o777, 0o600)
        unrelated = root / "ser-cli-notes.log"
        unrelated.touch()
        other = d.SessionLog()
        self.addCleanup(other.finish)
        with patch.object(d, "LIMIT", 100), patch.object(d, "KEEP", 2):
            other.rotate()
            for i in range(12):
                other.handle(d.logging.makeLogRecord({"msg": "x" * 60}))
            other.finish()
            d.prune(root)
            self.assertTrue(active.exists())
            self.assertTrue(unrelated.exists())
            self.assertEqual(len(list(root.glob("*.log"))), 4)

    def test_unavailable_and_fallback(self):
        d = self.d
        with patch.dict("os.environ", XDG_STATE_HOME="", HOME=str(self.tmp)):
            self.assertEqual(d.state_dir(), self.tmp / ".local/state/ser-cli")
        (self.tmp / "ser-cli").touch()
        d.start()
        d.event("test")
        self.assertEqual(d.hint(), "")

    def test_events(self):
        from threading import Event

        from ser_cli import playback, sources, ui
        from ser_cli.playback import swarm

        d = self.d
        d.start()
        token = "x_-Z" * 8
        private = [token, "192.0.2.5:44", "[2001:db8::123]:80", "::ffff:192.0.2.5"]
        message = "http://localhost/" + token + " " + " ".join(private)
        error = ui.failure(RuntimeError(message))
        path = Path(error.split("Log: ")[1])
        sources.search(
            SHOW, 1, 2, {"Bay": Mock(side_effect=sources.PartialResults([]))}
        )
        handle = Mock()
        handle.status.return_value = Mock(num_peers=3, download_payload_rate=2048)
        with self.assertRaises(TimeoutError):
            swarm.piece(Mock(), handle, 5, Event(), timeout=0)
        with (
            patch("ser_cli.playback.mpv.subprocess.Popen") as popen,
            self.assertRaises(RuntimeError) as caught,
        ):
            proc = popen.return_value.__enter__.return_value
            proc.stdout.read.side_effect = [message.encode(), b""]
            proc.returncode = proc.wait.return_value = 7
            playback.player("http://localhost/" + token, 0)
        log = path.read_text()
        for value in private:
            self.assertNotIn(value, log + error + str(caught.exception))
        for text in (
            "provider.partial provider=Bay",
            "swarm.stall",
            "piece=5 peers=3",
            "mpv.exit status=7",
        ):
            self.assertIn(text, log)

    def test_startup(self):
        with (
            patch("sys.argv", ["ser-cli"]),
            patch("ser_cli.ui.home"),
            patch("ser_cli.settings.load"),
            patch.object(cli.settings, "current"),
        ):
            self.assertEqual(cli.main(), 0)
        log = next(self.d.state_dir().glob("*.log")).read_text()
        self.assertIn("startup.ready history_ms=", log)
        self.assertIn("ui.shutdown status=0", log)

    def test_movie_queries_and_releases_stay_out_of_session_log(self):
        from ser_cli import movies, playback, settings, sources, ui
        from tests.helpers import MOVIE

        query = "private-query"
        release = sources.Release(
            "Bay", "private-release", "b" * 40, 1, 10, 720, "movie"
        )
        with (
            patch.dict(
                "os.environ",
                XDG_CONFIG_HOME=str(self.tmp),
                XDG_CACHE_HOME=str(self.tmp),
            ),
            patch("sys.argv", ["ser-cli", "--movie", query]),
            patch.object(settings, "current"),
            patch.object(
                settings, "load", return_value=settings.Settings(providers=("bay",))
            ),
            patch.object(movies, "search", return_value=[MOVIE]),
            patch.object(sources, "bay", return_value=[release]),
            patch.object(playback, "require_player"),
            patch.object(playback, "play", side_effect=RuntimeError(release.title)),
            patch.object(ui, "pick", side_effect=[MOVIE, release, None, None, None]),
        ):
            self.assertEqual(cli.main(), 0)
        log = next(self.d.state_dir().glob("*.log")).read_text()
        self.assertIn("catalog.loaded", log)
        self.assertIn("provider.loaded provider=Bay", log)
        self.assertIn("ui.failure", log)
        for value in (query, MOVIE["name"], MOVIE["id"], release.title, release.key):
            self.assertNotIn(value, log)
