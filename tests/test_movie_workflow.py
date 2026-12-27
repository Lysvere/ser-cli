"""The same film and series across independent CLI launches with local playback."""

import curses
import subprocess
from contextlib import closing, nullcontext
from threading import Event
from unittest.mock import Mock, patch

from ser_cli import __main__ as cli
from ser_cli import catalog, history, library, movies, playback, settings, sources
from ser_cli.playback import swarm
from ser_cli.playback.files import choose_movie
from tests.helpers import BAY, MOVIE, SHOW, MpvTest


class MovieWorkflow(MpvTest):
    def launch(self, args, keys):
        window = Mock()
        window.getmaxyx.return_value = (24, 100)
        window.get_wch.side_effect = keys
        with (
            patch("sys.argv", ["ser-cli", *args]),
            patch("curses.wrapper", lambda fn, *args: fn(window, *args)),
            patch("curses.has_colors", return_value=False),
            patch("ser_cli.terminal.interactive", return_value=False),
        ):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(window.get_wch.call_count, len(keys))
        return [c.args[2] for c in window.addstr.call_args_list]

    def test_two_fargo_titles_two_movie_releases_and_one_resume(self):
        series = dict(SHOW, name="Fargo", premiered="2014-04-15")
        movie = dict(MOVIE, name="Fargo", premiered="1996", id="Q222720")
        self.enterContext(
            patch.dict(
                "os.environ",
                XDG_STATE_HOME=str(self.profile),
                XDG_CACHE_HOME=str(self.profile),
            )
        )
        self.enterContext(patch.object(settings, "current"))
        self.enterContext(
            patch.object(
                settings,
                "load",
                return_value=settings.Settings(
                    providers=("bay",), autoplay=True, mpv_clean=True
                ),
            )
        )
        self.enterContext(patch.object(catalog, "shows", return_value=[series]))
        self.enterContext(
            patch.object(
                catalog, "episodes", return_value=[(1, 1, "First"), (1, 2, "Second")]
            )
        )
        self.enterContext(patch.object(movies, "search", return_value=[movie]))
        self.enterContext(patch.object(swarm, "warm"))
        self.enterContext(patch.object(swarm, "discard"))

        clip = self.profile / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=size=160x90:rate=24",
                "-t",
                "4",
                "-c:v",
                "mpeg4",
                str(clip),
            ],
            check=True,
        )
        data = clip.read_bytes()
        timer = self.profile / "quit.lua"
        timer.write_text(
            "mp.observe_property('time-pos','number',function(_,t) if t and t >= 1.25 then mp.commandv('quit') end end)"
        )
        real_player = playback.player

        def headless(url, start, **options):
            flags = ["--vo=null", "--ao=null", "--force-window=no"]
            if not start:
                flags.append(f"--script={timer}")
            return real_player(url, start, flags, **options)

        def local_media(release, s, e, *, movie):
            self.assertEqual(
                choose_movie(["sample.mkv", release.title + ".mp4"], movie), 1
            )
            return nullcontext((len(data), lambda a, b: [data[a : b + 1]], Event()))

        bay = sources.bay

        def provider(item, s, e):
            rows = (
                [
                    dict(BAY, name="Fargo.1996.1080p.WEB-DL"),
                    dict(BAY, name="Fargo.1996.720p.BluRay", info_hash="b" * 40),
                ]
                if movies.is_movie(item)
                else [dict(BAY, name="Fargo.S01E02.1080p")]
            )
            return bay(item, s, e, get=lambda _: rows)

        index = self.enterContext(patch.object(sources, "bay", side_effect=provider))
        stream = self.enterContext(
            patch.object(swarm, "open_swarm", side_effect=local_media)
        )
        player = self.enterContext(
            patch.object(playback, "player", side_effect=headless)
        )

        with closing(history.open_database()) as db:
            history.record(db, series, 1, 2, 42, False)
        esc, enter, down = "\x1b", "\n", curses.KEY_DOWN
        self.launch(["fargo"], ["f", esc, esc])
        self.launch(["--movie", "fargo"], ["f", enter, enter, esc, esc])
        with closing(history.open_database()) as db:
            self.assertEqual(library.watchlist(db), [movie, series])
            saved, done = history.movie_status(db, movie["id"])
            self.assertGreater(saved, 0)
            self.assertFalse(done)
            self.assertEqual(
                history.recent(db), [(movie, None, None, saved), (series, 1, 2, 42)]
            )

        # Reopen Continue watching, choose the other source, let the film
        # finish, and open the remaining series row at its original episode.
        text = self.launch(
            [], [down, down, enter, enter, down, enter, enter, esc, esc, esc]
        )
        self.assertIn("Fargo / S01E02 / Sources", " ".join(text))
        self.assertEqual(
            [c.args[0].key for c in stream.call_args_list], ["a" * 40, "b" * 40]
        )
        self.assertEqual([c.args[1] for c in player.call_args_list], [0, saved])
        self.assertTrue(
            all(c.kwargs["title"] == "Fargo (1996)" for c in player.call_args_list)
        )
        self.assertNotEqual(
            player.call_args_list[0].args[0], player.call_args_list[1].args[0]
        )
        index.assert_called_with(series, 1, 2)
        with closing(history.open_database()) as db:
            self.assertEqual(history.movie_status(db, movie["id"])[1], 1)
            self.assertEqual(history.recent(db), [(series, 1, 2, 42)])
            self.assertEqual(history.last_selection(db, series["id"]), (1, 2))
            self.assertEqual(history.position(db, series["id"], 1, 2), 42)
            self.assertEqual(library.watchlist(db), [movie, series])
