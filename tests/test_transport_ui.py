import io
import os
import pty
import subprocess
import sys
import termios
import unittest
import wave
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

from ser_cli import history, playback, settings
from ser_cli import transport_ui as ui
from ser_cli.playback import swarm
from tests.helpers import SHOW, H, MpvTest


class Terminal(unittest.TestCase):
    def setUp(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.master = master
        self.stdin = self.enterContext(os.fdopen(slave, "r"))
        self.original = termios.tcgetattr(slave)
        self.enterContext(patch("sys.stdin", self.stdin))
        self.output = self.enterContext(patch("sys.stdout", io.StringIO()))
        self.enterContext(patch("sys.stdout.isatty", return_value=True))
        self.enterContext(patch.dict(os.environ, TERM="xterm"))

    def test_live_dashboard_seek_pause_and_resize(self):
        from ser_cli.layout import width

        with ui.attempt() as progress:
            progress.title = "界" * 40
            progress.mark("Metadata received")
            progress.ready()
            progress.update(30000, 60000, 1, 1250)
            self.assertIn("Paused", self.output.getvalue())
            self.assertIn("50%", self.output.getvalue())
            self.assertIn("Metadata received", self.output.getvalue())
            progress.update(6000, 60000, 0, -1)
            rows = progress.dashboard("Playing", None, 30, 6)
            self.assertLessEqual(len(rows), 6)
            self.assertTrue(all(width(row) < 30 for row in rows))
            self.assertIn("10%", "".join(rows))
            progress.update(1000, 0, 0, -1)
            self.assertNotIn("%", "".join(progress.last))
            self.assertNotIn("buffered", "".join(progress.last))
            self.assertNotIn("Esc", "".join(progress.last))

    def test_metadata_cancel_and_retry_clean_up_the_swarm(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_CACHE_HOME=folder))
        db = self.enterContext(closing(history.open_database(Path(folder) / "test.db")))
        for key, retry in [
            (b"s", False),
            (b"\x1b", False),
            (b"\x1b\x1b", False),
            (b"\x1br", False),
            (b"R", True),
        ]:
            session = Mock()
            session.pop_alerts.return_value = []
            handle = session.add_torrent.return_value
            handle.torrent_file.side_effect = [
                None,
                None,
                AssertionError("ignored key"),
            ]
            handle.status.return_value = Mock(
                num_peers=3, list_peers=8, download_payload_rate=4096
            )

            def send_key(_, key=key):
                self.assertTrue(termios.tcgetattr(self.stdin)[3] & termios.ISIG)
                os.write(self.master, key)

            with (
                patch.object(swarm, "_pending", session),
                patch.object(swarm, "new_session", side_effect=AssertionError),
                patch.object(swarm.cache, "save_routes"),
                patch.object(swarm, "sleep", send_key),
                self.assertRaises(ui.Cancelled) as caught,
            ):
                playback.play(db, SHOW, 1, 2, Mock(key=H))
            self.assertIs(caught.exception.retry, retry)
            self.assertFalse(ui.natural_end())
            self.assertEqual(termios.tcgetattr(self.stdin), self.original)
            session.remove_torrent.assert_called_once_with(handle)
            self.assertFalse(
                Path(session.add_torrent.call_args.args[0].save_path).exists()
            )
            self.assertFalse(history.recent(db))
        output = self.output.getvalue()
        for text in (
            "Waiting for peers",
            "metadata",
            "3 peers",
            "4.0 KiB/s",
            "0s",
            "Esc",
            "R",
        ):
            self.assertIn(text, output)
        self.assertNotIn("buffer", output.lower())

    def test_configured_discovery_timeout(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_CACHE_HOME=folder))
        session = Mock()
        handle = session.add_torrent.return_value
        handle.torrent_file.return_value = None
        handle.status.return_value = Mock(num_peers=0, list_peers=0)
        clock = [0.0]
        with (
            patch.object(settings, "current", settings.Settings(timeout=2)),
            patch.object(swarm, "monotonic", lambda: clock[0]),
            patch.object(
                swarm, "sleep", lambda delay: clock.__setitem__(0, clock[0] + delay)
            ),
            self.assertRaisesRegex(TimeoutError, "No metadata"),
            swarm.open_swarm(Mock(key=H), 1, 2, make=lambda: session),
        ):
            self.fail("no metadata")
        self.assertAlmostEqual(clock[0], 2)

    def test_bridge_bytes_and_mpv_cache_are_distinct_from_first_frame(self):
        from urllib.request import ProxyHandler, build_opener

        popen = subprocess.Popen
        probe = """
import os
from pathlib import Path
print('SER_WINDOW', flush=True)
print('SER_BUFFER_MS=1250', flush=True)
print('SER_FRAME', flush=True)
print('SER_LIVE=500 1000 1 250', flush=True)
Path(os.environ['SER_RESULT']).write_text('1000 eof 1000')
"""

        def start(*args, **kwargs):
            return popen([sys.executable, "-B", "-c", probe], **kwargs)

        with (
            ui.attempt() as progress,
            playback.serve(3, lambda a, b: [b"abc"], Event()) as url,
            patch.object(subprocess, "Popen", start),
        ):
            progress.wait_for_player()
            self.assertIn("Waiting for first bytes", self.output.getvalue())
            with build_opener(ProxyHandler({})).open(url, timeout=2) as response:
                self.assertEqual(response.read(), b"abc")
            self.assertNotIn("buffer", self.output.getvalue().lower())
            playback.player(url, 0)
            self.assertEqual(termios.tcgetattr(self.stdin), self.original)
        output = self.output.getvalue()
        self.assertIn("Waiting for first frame", output)
        self.assertIn("3 B sent", output)
        self.assertIn("1.25s buffered", output)
        self.assertIn("Playing", output)
        self.assertIn("Paused", output)
        self.assertIn("50%", output)

    def test_silent_player_can_be_cancelled_before_first_frame(self):
        folder = self.enterContext(TemporaryDirectory())
        db = self.enterContext(closing(history.open_database(Path(folder) / "test.db")))
        stop = Event()
        media = (3, lambda a, b: [b"abc"], stop)
        popen = subprocess.Popen
        children = []

        def silent(*args, **kwargs):
            proc = popen(
                [sys.executable, "-B", "-c", "import time; time.sleep(2)"], **kwargs
            )
            children.append(proc)
            os.write(self.master, b"r")
            return proc

        with (
            patch.object(swarm, "open_swarm", return_value=nullcontext(media)),
            patch.object(subprocess, "Popen", silent),
            self.assertRaises(ui.Cancelled) as cancelled,
        ):
            playback.play(db, SHOW, 1, 2, None)
        self.assertTrue(cancelled.exception.retry)
        self.assertLess(children[0].returncode, 0)
        self.assertTrue(stop.is_set())
        self.assertEqual(termios.tcgetattr(self.stdin), self.original)
        self.assertFalse(history.recent(db))

    def test_startup_budget_covers_wait_for_first_frame(self):
        with (
            patch.object(settings, "current", settings.Settings(timeout=5)),
            patch.object(ui, "monotonic", return_value=1) as clock,
            ui.attempt(),
            patch.object(subprocess, "Popen") as spawn,
        ):
            proc = spawn.return_value.__enter__.return_value
            proc.stdout.read.return_value = b""
            clock.return_value = 6
            with self.assertRaisesRegex(TimeoutError, "5s"):
                playback.player("local", 0)
            proc.kill.assert_called_once()

    def test_countdown_keys_restore_terminal(self):
        for key, expected in [
            (b"\x1b", False),
            (b"\x1b\x1b", False),
            (b"\x1b\r", False),
            (b"x\r", True),
        ]:
            with self.subTest(key=key):
                os.write(self.master, key)
                self.assertIs(ui.countdown("Next S01E03", 1), expected)
                self.assertEqual(termios.tcgetattr(self.stdin), self.original)
        self.assertIn("Next S01E03", self.output.getvalue())

    def test_terminal_sequences_do_not_cancel_or_leak_bytes(self):
        with ui._keyboard() as fd:
            for sequence in (b"\x1b[A", b"\x1bOP", b"\x1b[15~", b"\x1b[1;5D"):
                os.write(self.master, sequence + b"r")
                self.assertIsNone(ui._key(fd, 1))
                self.assertEqual(ui._key(fd, 1), b"r")

    def test_countdown_timeout(self):
        with patch.object(ui, "monotonic", side_effect=[100, 110]):
            self.assertTrue(ui.countdown("Next"))


class Headless(unittest.TestCase):
    def test_bridge_probe_does_not_require_curses(self):
        probe = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; sys.modules['curses'] = None; from ser_cli.playback import bridge",
            ],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            check=False,
            text=True,
            timeout=5,
        )
        self.assertEqual(probe.returncode, 0, probe.stderr)


class EndReason(MpvTest):
    def test_only_successful_natural_eof_allows_autoplay(self):
        path = self.profile / "sample.wav"
        with wave.open(str(path), "wb") as sample:
            sample.setparams((1, 2, 8000, 0, "NONE", "none"))
            sample.writeframes(bytes(16000))

        @contextmanager
        def broken():
            yield str(path)
            raise TimeoutError("late bridge failure")

        real = playback.player
        flags = ["--vo=null", "--ao=null", "--no-config", "--force-window=no"]

        def headless(url, start, **kwargs):
            result = real(url, start, flags, **kwargs)
            self.assertTrue(
                ui.current.get().playing, "audio playback never signalled ready"
            )
            return result

        with (
            closing(history.open_database(self.profile / "test.db")) as db,
            patch("ser_cli.playback.swarm.open_swarm", return_value=nullcontext(())),
            patch.object(
                playback,
                "serve",
                side_effect=[nullcontext(str(path)), broken(), nullcontext(str(path))],
            ),
            patch.object(playback, "player", headless),
        ):
            self.assertTrue(playback.play(db, SHOW, 1, 2, None))
            self.assertTrue(ui.natural_end())
            with self.assertRaisesRegex(TimeoutError, "late bridge"):
                playback.play(db, SHOW, 1, 2, None)
            self.assertFalse(ui.natural_end())
            # Quit above the watched threshold, but well short of EOF.
            with wave.open(str(path), "wb") as sample:
                sample.setparams((1, 2, 8000, 0, "NONE", "none"))
                sample.writeframes(bytes(160000))
            flags.extend(["--start=9", self.quit_after(0.4)])
            self.assertTrue(playback.play(db, SHOW, 1, 2, None))
            self.assertFalse(ui.natural_end())
