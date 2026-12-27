import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from tests.helpers import TITLE, H


class Files(u.TestCase):
    def test_archive_only_release_has_no_playable_video(self):
        from ser_cli.playback.files import choose

        paths = ["release.nfo", "Other.Show.S01E09.1080p.WEB.H264[EZTVx.to].zip"]
        with self.assertRaisesRegex(ValueError, "no supported non-sample video file"):
            choose(paths, 2, 9, "episode")

    def test_folder_can_repeat_the_filename_episode(self):
        from ser_cli.playback.files import choose

        for kind in ("episode", "pack"):
            with self.subTest(kind=kind):
                paths = ["North.S01/North.S1E002.1080p/North.S01E02.mkv"]
                self.assertEqual(choose(paths, 1, 2, kind), 0)

    def test_episode_folder_requires_an_agreeing_filename(self):
        from ser_cli.playback.files import choose

        for path in (
            "North.S01E03/North.S01E02.mkv",
            "North.S01E02-03/North.S01E02.mkv",
            "North.S01E02E03/North.S01E02.mkv",
            "North.S02/North.S01E02/North.S01E02.mkv",
            "North.S01E02/North.S01E03/North.S01E02.mkv",
            "North.S01E02/North.S01E03.mkv",
            "North.S01E02/video.mkv",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path], 1, 2, "episode")

    def test_single_episode_fallback_ignores_companions_and_samples(self):
        from ser_cli.playback.files import choose

        paths = ["release.nfo", "video.mkv", "video.srt", "sample.mp4"]
        self.assertEqual(choose(paths, 1, 2, "episode"), 1)
        with self.assertRaises(ValueError):
            choose(paths, 1, 2, "pack")

    def test_single_episode_fallback_rejects_another_video(self):
        from ser_cli.playback.files import choose

        for other in ("bonus.mp4", "S01E03.mkv", "03.mkv", "S02/video.mkv"):
            with self.subTest(other=other), self.assertRaises(ValueError):
                choose(["release.nfo", "video.mkv", other], 1, 2, "episode")
        with self.assertRaisesRegex(ValueError, "unsafe torrent path"):
            choose(["video.mkv", "../release.nfo"], 1, 2, "episode")

    def test_numeric_fallback_must_agree(self):
        from ser_cli.playback.files import choose

        for path in ("03.mkv", "dir/20.mp4", "003.webm"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path], 1, 2, "episode")
        self.assertEqual(choose(["02.mkv"], 1, 2, "episode"), 0)
        with self.assertRaises(ValueError):
            choose(["02.mkv"], 1, 2, "pack")

    def test_codec_after_numeric_label(self):
        from ser_cli.playback.files import choose

        for path in (
            "S01E02.HDR10.x265.mkv",
            "S01E02.HDR10.x264.mkv",
            "North.HDR10.x265/S01E02.mkv",
        ):
            with self.subTest(path=path):
                self.assertEqual(choose([path], 1, 2, "pack"), 0)
        for path in ("S01E02.North1x265.mkv", "S01E02.North1 x03.HDR10.x265.mkv"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path], 1, 2, "pack")

    def test_embedded_alternate(self):
        from ser_cli.playback.files import choose

        for kind, path in [
            ("episode", "North1x03.mkv"),
            ("pack", "S01E02.North1x03.mkv"),
            ("pack", "North1x03/S01E02.mkv"),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                choose([path], 1, 2, kind)

    def test_pack(self):
        from ser_cli.playback.files import choose

        paths = [
            "dir/S01E01.mkv",
            "dir/S01E02.sample.mp4",
            "dir/S01E02.mkv",
            "note.txt",
        ]
        self.assertEqual(choose(paths, 1, 2, "pack"), 2)
        self.assertEqual(choose(["video.mp4"], 1, 2, "episode"), 0)
        for group in [
            ["S01E03.mkv"],
            ["../S01E02.mkv"],
            ["S01E02.mkv", "S01E02.mp4"],
            ["S01E02E03.mkv"],
            ["S01E02-03.mkv"],
            ["S01E02.mkv.exe"],
        ]:
            with self.assertRaises(ValueError):
                choose(group, 1, 2, "episode")
        with self.assertRaises(ValueError):
            choose(["video.mp4"], 1, 2, "pack")

    def test_conflicting_or_sample(self):
        from ser_cli.playback.files import choose

        for stem in (
            "S01E02.E03",
            "S01E02.S02",
            "S01E02 1x03",
            "S01E02 + 03",
            "S01E02 – 03",
            "S01E02 to 03",
            "S01 E03",
            "Season 2 Episode 3",
            "S01E02.E 03",
            "S01E02 03",
            "S01E020",
            "S01E02-03-04",
            "S02/video",
            "S02/S01E02",
            "Samples/S01E02",
            "sample_1/video",
            "NorthS01E03",
            "S01E02.NorthS02E03",
            "S01E02 thru 03",
            "S01E02-sample1",
            "S01E02sample",
            "S01E02.S01E03",
        ):
            with self.subTest(stem=stem), self.assertRaises(ValueError):
                choose([stem + ".mkv"], 1, 2, "episode")
        self.assertEqual(choose(["North.S01/North_S01E02_1080p.mkv"], 1, 2, "pack"), 0)


class Pieces(u.TestCase):
    def test_boundary(self):
        from threading import Event

        from ser_cli.playback.swarm import chunks, piece

        read = Mock(side_effect=[b"xxAB", b"CDEF", b"Gzzz"])
        self.assertEqual(b"".join(chunks(2, 4, 1, 6, read)), b"BCDEFG")
        self.assertEqual([c.args[0] for c in read.call_args_list], [0, 1, 2])
        handle = Mock()
        handle.status.return_value = Mock(num_peers=2, download_payload_rate=4096)
        with self.assertRaisesRegex(TimeoutError, "Piece 0 stalled .*2 peers, 4 KiB/s"):
            piece(Mock(), handle, 0, Event(), timeout=0)
        with self.assertRaises(OSError):
            list(chunks(2, 4, 0, 1, lambda i: b"x"))

    def test_alert_and_cancel(self):
        from threading import Event

        from ser_cli.playback.swarm import lt, piece

        session, handle, stop = Mock(), Mock(), Event()
        data = bytearray(b"piece")
        alert = Mock(spec=lt.read_piece_alert, piece=3, buffer=data)
        alert.error.value.return_value = 0
        session.pop_alerts.return_value = [
            Mock(spec=lt.read_piece_alert, piece=1),
            alert,
        ]
        result = piece(session, handle, 3, stop, 1)
        data.clear()
        self.assertEqual(result, b"piece")
        handle.set_piece_deadline.assert_called_once_with(
            3, 0, lt.torrent_handle.alert_when_available
        )
        alert.error.value.return_value = 1
        with self.assertRaises(OSError):
            piece(session, handle, 3, stop, 1)
        stop.set()
        with self.assertRaises(InterruptedError):
            piece(session, handle, 3, stop, 1)


class Lifetime(u.TestCase):
    def test_tcp_mode_keeps_dht_discovery(self):
        from ser_cli import settings
        from ser_cli.playback import swarm as w

        with TemporaryDirectory() as tmp, patch.dict("os.environ", clear=True):
            for value, enabled in [
                (None, False),
                ("", False),
                ("1", False),
                ("0", True),
            ]:
                env = {"XDG_CONFIG_HOME": tmp}
                if value is not None:
                    env["SER_CLI_TCP_ONLY"] = value
                with (
                    patch.object(settings, "current", settings.load(env)),
                    patch.object(w.cache, "restore", return_value=None),
                    patch.object(w.lt, "session") as create,
                ):
                    w.new_session()
                    flags = {**w.lt.default_settings(), **create.call_args.args[0]}
                    self.assertTrue(flags["enable_dht"])
                    for direction in ("incoming", "outgoing"):
                        self.assertTrue(flags[f"enable_{direction}_tcp"])
                        self.assertEqual(flags[f"enable_{direction}_utp"], enabled)

    def test_cleanup(self):
        from ser_cli.playback import swarm as w
        from ser_cli.sources import Release

        r = Release("A", TITLE, H, 8, 1000, 1080, "episode")
        session = Mock()
        h = session.add_torrent.return_value
        h.torrent_file.return_value = None
        with (
            self.assertRaises(TimeoutError),
            w.open_swarm(r, 1, 2, lambda: session, timeout=0),
        ):
            self.fail("no metadata")
        session.remove_torrent.assert_called_once_with(h)
        self.assertFalse(Path(session.add_torrent.call_args.args[0].save_path).exists())
        with self.assertRaises(ValueError):
            w.params(H + "&tr=bad", ".")

    def fixture(self):
        from ser_cli.sources import Release

        session = Mock()
        h = session.add_torrent.return_value
        ti = h.torrent_file.return_value
        ti.priv.return_value = False
        ti.piece_length.return_value = 4
        fs = ti.layout.return_value
        fs.num_files.return_value = 2
        fs.file_flags.return_value = 0
        fs.file_path.side_effect = ["S01E01.mkv", "S01E02.mkv"]
        fs.file_size.return_value = 3
        fs.file_offset.return_value = 2
        return Release("A", TITLE, H, 8, 1000, 1080, "pack"), session, h, ti

    def test_startup_stages(self):
        from ser_cli.playback import swarm as w

        r, session, h, ti = self.fixture()
        h.torrent_file.side_effect = [None, None, ti]
        h.status.return_value.list_peers = 1
        h.get_file_priorities.return_value = [0, 4]
        with (
            patch("ser_cli.playback.swarm.sleep"),
            patch("ser_cli.playback.swarm.diag.event") as log,
            patch("ser_cli.playback.swarm.piece", return_value=b"xxAB"),
            w.open_swarm(r, 1, 2, lambda: session) as (_, stream, _),
        ):
            self.assertEqual(b"".join(stream(0, 1)), b"AB")
        events = {c.args[0]: c.kwargs for c in log.call_args_list}
        self.assertIn("swarm.peer", events)
        self.assertIn("retrieval_ms", events["swarm.metadata"])
        self.assertIn("buffer_ms", events["swarm.first_piece"])

    def test_cold_start_retries_after_bootstrap(self):
        from ser_cli.playback import swarm as w

        r, session, h, ti = self.fixture()
        h.get_file_priorities.return_value = [0, 4]
        h.status.return_value.num_peers = 0
        clock = [0.0]
        lookups = []
        h.force_dht_announce.side_effect = lambda: lookups.append(clock[0])
        h.torrent_file.side_effect = lambda: ti if lookups else None
        with (
            patch("ser_cli.playback.swarm.monotonic", lambda clock=clock: clock[0]),
            patch(
                "ser_cli.playback.swarm.sleep",
                lambda delay, clock=clock: clock.__setitem__(0, clock[0] + delay),
            ),
            w.open_swarm(r, 1, 2, lambda: session, timeout=10) as media,
        ):
            self.assertEqual(media[0], 3)
        self.assertEqual(len(lookups), 1)
        self.assertAlmostEqual(lookups[0], 4, delta=0.2)

    def test_discovery_timeout_is_bounded_and_reports_peers(self):
        from ser_cli.playback import swarm as w

        for connected, retries in [(0, 3), (2, 0)]:
            with self.subTest(connected=connected):
                r, session, h, _ = self.fixture()
                h.torrent_file.return_value = None
                h.status.return_value.num_peers = connected
                h.status.return_value.list_peers = 8
                clock = [0.0]
                with (
                    patch(
                        "ser_cli.playback.swarm.monotonic", lambda clock=clock: clock[0]
                    ),
                    patch(
                        "ser_cli.playback.swarm.sleep",
                        lambda delay, clock=clock: clock.__setitem__(
                            0, clock[0] + delay
                        ),
                    ),
                    self.assertRaisesRegex(
                        TimeoutError, f"{connected} connected, 8 known"
                    ),
                    w.open_swarm(r, 1, 2, Mock(return_value=session)),
                ):
                    self.fail("metadata unavailable")
                self.assertEqual(h.force_dht_announce.call_count, retries)
                self.assertAlmostEqual(clock[0], 60, delta=0.2)
                session.remove_torrent.assert_called_once_with(h)

    def test_unsafe_metadata(self):
        from ser_cli.playback import swarm as w

        for private in (False, True):
            r, session, h, ti = self.fixture()
            ti.priv.return_value = private
            if not private:
                ti.layout.return_value.file_flags.side_effect = [
                    w.lt.file_storage.flag_symlink,
                    0,
                ]
            with (
                self.assertRaises(ValueError),
                w.open_swarm(r, 1, 2, Mock(return_value=session), timeout=0),
            ):
                self.fail("unsafe metadata")
            h.prioritize_files.assert_not_called()
            session.remove_torrent.assert_called_once_with(h)

    def test_ready_and_stalled(self):
        from ser_cli.playback import swarm as w

        r, session, h, _ = self.fixture()
        h.get_file_priorities.side_effect = [[0, 0], [0, 4]]
        with w.open_swarm(r, 1, 2, lambda: session, timeout=1) as (size, stream, stop):
            self.assertEqual(h.get_file_priorities.call_count, 2)
            h.prioritize_files.assert_called_once_with([0, 4])
            self.assertEqual(size, 3)
            with patch("ser_cli.playback.swarm.piece", side_effect=[b"xxAB", b"Czzz"]):
                self.assertEqual(b"".join(stream(0, 2)), b"ABC")
            with self.assertRaises(ValueError):
                list(stream(0, 3))
        self.assertTrue(stop.is_set())
        session.remove_torrent.assert_called_once_with(h)
        r, session, h, _ti = self.fixture()
        h.get_file_priorities.return_value = [0, 0]
        with (
            self.assertRaises(TimeoutError),
            w.open_swarm(r, 1, 2, lambda: session, timeout=0),
        ):
            self.fail("priority not ready")
        session.remove_torrent.assert_called_once_with(h)

    def test_offline_binding(self):
        self.offline_binding(b"S01E01.mkv", b"S01E02.mkv")

    def test_offline_movie_binding(self):
        from tests.helpers import MOVIE

        self.offline_binding(b"sample.mp4", b"North.Pier.2020.mkv", movie=MOVIE)

    def offline_binding(self, companion, main, *, movie=None):
        from functools import partial
        from hashlib import sha1

        from ser_cli.playback import swarm as w
        from ser_cli.sources import Release

        lt = w.lt
        info = {
            b"name": b"test",
            b"piece length": 16384,
            b"pieces": sha1(b"abcdef").digest(),
            b"files": [
                {b"path": [companion], b"length": 2},
                {b"path": [main], b"length": 4},
            ],
        }
        r = Release(
            "A",
            main.decode(),
            sha1(lt.bencode(info)).hexdigest(),
            8,
            6,
            1080,
            "movie" if movie else "pack",
        )
        session = lt.session(
            {
                "enable_dht": False,
                "enable_lsd": False,
                "enable_natpmp": False,
                "enable_upnp": False,
                "listen_interfaces": "127.0.0.1:0",
            }
        )

        def add(p):
            self.assertFalse(p.trackers)
            self.assertTrue(p.flags & lt.torrent_flags.default_dont_download)
            handle = session.add_torrent(p)
            handle.set_metadata(lt.bencode(info))
            return handle

        adapter = Mock(wraps=session)
        adapter.add_torrent.side_effect = add
        s, e = (None, None) if movie else (1, 2)
        with w.open_swarm(r, s, e, lambda: adapter, timeout=3, movie=movie) as (
            size,
            stream,
            stop,
        ):
            (h,) = session.get_torrents()
            self.assertEqual(h.get_file_priorities(), [0, 4])
            h.add_piece(0, b"abcdef", 0)
            with patch(
                "ser_cli.playback.swarm.piece", side_effect=partial(w.piece, timeout=3)
            ):
                self.assertEqual(b"".join(stream(1, size - 1)), b"def")
        self.assertTrue(stop.is_set())
        self.assertFalse(session.get_torrents())


class Scheduling(u.TestCase):
    def test_window_limits_and_seek(self):
        from ser_cli.playback.swarm import Window

        h = Mock()
        window = Window(h, 2**21, 25)
        window.move(3)
        self.assertEqual(h.set_piece_deadline.call_count, 8)
        h.set_piece_deadline.assert_called_with(11, 2000)
        window.move(4)
        h.clear_piece_deadlines.assert_not_called()
        window.move(24)
        h.clear_piece_deadlines.assert_called_once()
        h.set_piece_deadline.assert_called_with(25, 250)
        self.assertEqual(Window(h, 16384, 100).count, 16)
