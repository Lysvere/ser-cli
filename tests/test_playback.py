import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import ANY, Mock, patch

from tests.helpers import SHOW, MpvTest


class Pipeline(u.TestCase):
    def test_playback_title(self):
        from ser_cli.playback.mpv import playback_title

        for name in (None, "", "  ", "Untitled"):
            self.assertEqual(playback_title(SHOW, 2, 6, name), "North Pier — S02E06")
        self.assertEqual(
            playback_title(SHOW, 2, 6, " Café & ${filename} "),
            "North Pier — S02E06 — Café & ${filename}",
        )

    def test_retry(self):
        from contextlib import nullcontext

        from ser_cli import history, playback

        with TemporaryDirectory() as tmp:
            db = history.open_database(Path(tmp) / "test.db")
            history.record(db, SHOW, 1, 2, 32, False)
            with (
                patch(
                    "ser_cli.playback.swarm.open_swarm",
                    side_effect=lambda *_: nullcontext((1, None, None)),
                ),
                patch(
                    "ser_cli.playback.serve",
                    side_effect=lambda *_: nullcontext("http://127.0.0.1:1234/new"),
                ),
                patch(
                    "ser_cli.playback.player",
                    side_effect=[RuntimeError("bad"), (60, False), (80, True)],
                ) as run,
            ):
                with self.assertRaises(RuntimeError):
                    playback.play(db, SHOW, 1, 2, Mock())
                self.assertEqual(history.position(db, 7, 1, 2), 32)
                self.assertFalse(playback.play(db, SHOW, 1, 2, Mock()))
                run.assert_called_with(
                    "http://127.0.0.1:1234/new",
                    32,
                    title="North Pier — S01E02",
                    selected=ANY,
                )
                self.assertTrue(playback.play(db, SHOW, 1, 2, Mock()))
                run.assert_called_with(
                    "http://127.0.0.1:1234/new",
                    60,
                    title="North Pier — S01E02",
                    selected=ANY,
                )
                self.assertEqual(history.recent(db), [(SHOW, 1, 2, None)])
            db.close()

    def test_late_failure_and_early_quit(self):
        from contextlib import closing, contextmanager, nullcontext

        from ser_cli import history, playback

        @contextmanager
        def broken():
            yield "local"
            raise TimeoutError("buffering failed")

        with (
            TemporaryDirectory() as tmp,
            closing(history.open_database(Path(tmp) / "test.db")) as db,
        ):
            history.record(db, SHOW, 1, 2, 32, False)
            with (
                patch(
                    "ser_cli.playback.swarm.open_swarm",
                    side_effect=lambda *_: nullcontext((1, None, None)),
                ),
                patch(
                    "ser_cli.playback.serve",
                    side_effect=[broken(), nullcontext("retry")],
                ),
                patch("ser_cli.playback.player", side_effect=[(80, True), (0, False)]),
            ):
                with self.assertRaises(TimeoutError):
                    playback.play(db, SHOW, 1, 2, Mock())
                self.assertEqual(history.position(db, 7, 1, 2), 32)
                self.assertFalse(playback.play(db, SHOW, 1, 2, Mock()))
                self.assertEqual(history.position(db, 7, 1, 2), 32)


class Engine(MpvTest):
    def test_local_playback(self):
        import subprocess
        from threading import Event
        from time import monotonic, sleep

        import libtorrent as lt

        from ser_cli import playback
        from ser_cli.playback import bridge, swarm

        with TemporaryDirectory() as folder:
            path = Path(folder) / "North.Pier.S01E02.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=size=320x180:rate=24",
                    "-t",
                    "2",
                    "-c:v",
                    "mpeg4",
                    str(path),
                ],
                check=True,
            )
            files = lt.file_storage()
            files.add_file(path.name, path.stat().st_size)
            builder = lt.create_torrent(files)
            lt.set_piece_hashes(builder, folder)
            p = lt.add_torrent_params()
            p.ti = lt.torrent_info(builder.generate())
            p.save_path = folder
            session = local_session()
            h = session.add_torrent(p)
            try:
                end = monotonic() + 10
                while not h.status().is_seeding and monotonic() < end:
                    sleep(0.05)
                self.assertTrue(h.status().is_seeding)
                stop = Event()

                def stream(a, b, session=session, h=h):
                    return swarm.chunks(
                        0,
                        p.ti.piece_length(),
                        a,
                        b,
                        lambda i: swarm.piece(session, h, i, stop, 5),
                    )

                with bridge.serve(path.stat().st_size, stream, stop) as url:
                    self.assertTrue(
                        playback.player(url, 0, ["--vo=null", "--ao=null"])[1]
                    )
            finally:
                session.remove_torrent(h)
                del h, session

    def test_real_quit_and_resume(self):
        import wave
        from contextlib import closing, nullcontext
        from threading import Event

        from ser_cli import history, playback
        from ser_cli.playback import bridge

        with TemporaryDirectory() as folder:
            path = Path(folder) / "clip.wav"
            with wave.open(str(path), "wb") as f:
                f.setparams((1, 2, 8000, 0, "NONE", "none"))
                f.writeframes(bytes(80000))
            data = path.read_bytes()

            def media(*_):
                return nullcontext((len(data), lambda a, b: [data[a : b + 1]], Event()))

            with bridge.serve(
                len(data), lambda a, b: [data[a : b + 1]], Event()
            ) as url:
                pos, watched = playback.player(
                    url, 4.3, ["--vo=null", "--ao=null", self.quit_after(0.4)]
                )
                self.assertEqual(pos, 4)
                self.assertTrue(watched)

            real = playback.player
            calls = []

            def headless(url, start, *, title, selected):
                calls.append((url, start))
                return real(
                    url,
                    start,
                    ["--vo=null", "--ao=null", self.quit_after(1.6)],
                    title=title,
                )

            state = Path(folder) / "state.db"
            with (
                patch("ser_cli.playback.swarm.open_swarm", side_effect=media),
                patch("ser_cli.playback.player", side_effect=headless),
            ):
                with closing(history.open_database(state)) as db:
                    self.assertFalse(playback.play(db, SHOW, 1, 2, Mock()))
                with closing(history.open_database(state)) as db:
                    saved = history.position(db, 7, 1, 2)
                    self.assertGreater(saved, 0)
                    self.assertFalse(playback.play(db, SHOW, 1, 2, Mock()))
                    self.assertNotEqual(calls[0][0], calls[1][0])
                    self.assertEqual(calls[1][1], saved)
                    self.assertGreater(history.position(db, 7, 1, 2), saved)


def local_session():
    import libtorrent as lt

    return lt.session(
        {
            "listen_interfaces": "127.0.0.1:0",
            "enable_dht": False,
            "enable_lsd": False,
            "enable_upnp": False,
            "enable_natpmp": False,
        }
    )


class Completion(u.TestCase):
    def test_threshold(self):
        from ser_cli.playback.mpv import completed

        self.assertTrue(completed("quit", 2766000, 3060000))
        self.assertTrue(completed("stop", 85000, 100000))
        self.assertFalse(completed("quit", 84999, 100000))
        self.assertFalse(completed("quit", 1000, 0))
        self.assertTrue(completed("eof", 1000, 0))
        with self.assertRaises(RuntimeError):
            completed("error", 99000, 100000)


class MoviePlayback(MpvTest):
    def test_movie_threshold_does_not_change_episodes(self):
        from ser_cli.playback.mpv import completed

        for reason in ("quit", "stop"):
            self.assertFalse(completed(reason, 94999, 100000, movie=True))
            self.assertTrue(completed(reason, 95000, 100000, movie=True))
            self.assertFalse(completed(reason, 95000, 0, movie=True))
            self.assertTrue(completed(reason, 85000, 100000))
        self.assertTrue(completed("eof", 0, 0, movie=True))
        with self.assertRaises(RuntimeError):
            completed("error", 99999, 100000, movie=True)

    def test_one_position_per_movie_and_failed_restart(self):
        from contextlib import closing, nullcontext

        from ser_cli import history, playback
        from tests.helpers import MOVIE

        with (
            patch(
                "ser_cli.playback.swarm.open_swarm",
                side_effect=lambda *args, **kwargs: nullcontext((1, None, None)),
            ) as swarm,
            patch(
                "ser_cli.playback.serve", side_effect=lambda *_: nullcontext("local")
            ),
            patch(
                "ser_cli.playback.player",
                side_effect=[
                    (55, False),
                    playback.ResumeUnavailable(),
                    (0, False),
                    (63, True),
                    (28, False),
                ],
            ) as run,
        ):
            path = self.profile / "db"
            first, second = Mock(), Mock()
            with closing(history.open_database(path)) as db:
                history.record(db, SHOW, 1, 2, 10, False)
                self.assertFalse(playback.play(db, MOVIE, None, None, first))
                swarm.assert_called_once_with(first, None, None, movie=MOVIE)
            with closing(history.open_database(path)) as db:
                with self.assertRaises(playback.ResumeUnavailable):
                    playback.play(db, MOVIE, None, None, second)
                run.assert_called_with(
                    "local", 55, movie=True, title="North Pier (2020)", selected=ANY
                )
                self.assertFalse(
                    playback.play(db, MOVIE, None, None, second, restart=True)
                )
                self.assertEqual(run.call_args.args[1], 0)
                self.assertEqual(history.movie_status(db, "Q7"), (55, 0))
                self.assertTrue(playback.play(db, MOVIE, None, None, first))
                self.assertEqual(history.recent(db), [(SHOW, 1, 2, 10)])
                self.assertFalse(playback.play(db, MOVIE, None, None, second))
                self.assertEqual(run.call_args.args[1], 0)
                self.assertEqual(history.movie_status(db, "Q7"), (28, 0))

    def test_real_movie_resume_past_end_is_not_completion(self):
        import wave

        from ser_cli import playback

        path = self.profile / "short.wav"
        with wave.open(str(path), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", "none"))
            f.writeframes(bytes(16000))
        opts = ["--vo=null", "--ao=null"]
        with self.assertRaises(playback.ResumeUnavailable):
            playback.player(str(path), 120, opts, movie=True)
        self.assertTrue(playback.player(str(path), 0, opts, movie=True)[1])
