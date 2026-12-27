import curses
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from ser_cli import __main__ as cli
from ser_cli import history, library, movies, settings, terminal, ui
from ser_cli.sources import Release
from tests.helpers import MOVIE, SHOW

RELEASE = Release("Bay", "North.Pier.2020.1080p", "a" * 40, 10, 1000, 1080, "movie")


class MovieUI(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", XDG_CACHE_HOME=str(self.root)))
        self.db = self.enterContext(closing(history.open_database(self.root / "db")))
        self.tv = self.enterContext(
            patch("ser_cli.catalog.shows", side_effect=AssertionError("wrong catalog"))
        )
        self.episodes = self.enterContext(
            patch(
                "ser_cli.catalog.episodes",
                side_effect=AssertionError("unexpected episodes"),
            )
        )
        self.lookup = self.enterContext(
            patch.object(movies, "search", return_value=[MOVIE])
        )
        self.search = self.enterContext(
            patch.object(ui.sources, "search", return_value=([RELEASE], []))
        )
        self.engine = self.enterContext(patch.object(ui.playback, "require_player"))
        self.play = self.enterContext(
            patch.object(ui.playback, "play", return_value=True)
        )
        self.enterContext(
            patch.object(settings, "current", settings.Settings(autoplay=True))
        )

    def keys(self, *keys, columns=100):
        win = Mock()
        win.getmaxyx.return_value = (22, columns)
        win.get_wch.side_effect = keys
        self.enterContext(patch("curses.wrapper", lambda fn, *args: fn(win, *args)))
        self.enterContext(patch("curses.has_colors", return_value=False))
        return win

    def test_cli_and_home_route_to_the_movie_prompt(self):
        with (
            patch.dict("os.environ", HOME=str(self.root), clear=True),
            patch("ser_cli.ui.home") as home,
            patch("sys.argv", ["ser-cli", "--movie", "North", "Pier"]),
        ):
            self.assertEqual(cli.main(), 0)
            self.assertEqual(home.call_args.args[1], "North Pier")
            self.assertTrue(home.call_args.kwargs["movie"])
        win = self.keys(curses.KEY_DOWN, "\n", "A", "\n", "\x1b", "\x1b")
        ui.home(self.db)
        text = " ".join(c.args[2] for c in win.addstr.call_args_list)
        self.assertIn("Search movies ›", text)
        self.assertIn("Movies / A", text)
        self.lookup.assert_called_once_with("A")
        self.search.assert_not_called()
        self.assertEqual(history.searches(self.db, 10), ["A"])

    def test_bare_flag_cancel_returns_home(self):
        with (
            patch.object(ui, "prompt", return_value="") as prompt,
            patch.object(ui, "home_action", return_value=None) as home,
        ):
            ui.home(self.db, movie=True)
            prompt.assert_called_once_with([], title="Search movies")
            home.assert_called_once()
            self.lookup.assert_not_called()

    def test_enter_opens_sources_without_episode_counter_or_autoplay(self):
        for width in (48, 118):
            with self.subTest(width=width):
                win = self.keys("\n", "\n", "\x1b", "\x1b", columns=width)
                ui.home(self.db, "North Pier", movie=True)
                text = " ".join(c.args[2] for c in win.addstr.call_args_list)
                self.assertIn("North Pier (2020) / Sources", text)
                self.assertNotIn("0/1 watched", text)
                self.assertNotIn("S01", text)
                self.assertEqual(
                    self.play.call_args.args, (self.db, MOVIE, None, None, RELEASE)
                )
        self.assertEqual(self.play.call_count, 2)

    def test_shortcuts_before_playback_and_information_attribution(self):
        self.lookup.return_value = [
            dict(MOVIE, summary="A film", article="https://en.wikipedia.org/wiki/Test")
        ]
        self.keys("/", "f", "\x1b", "f", "w", "i", "r", "\x1b", "\x1b")
        with (
            patch.object(ui.actions, "confirm", return_value=False),
            patch.object(ui.actions, "info") as info,
        ):
            ui.home(self.db, "North Pier", movie=True)
        self.assertEqual(library.watchlist(self.db), [MOVIE])
        self.assertEqual(history.movie_status(self.db, "Q7"), (0, history.MANUAL))
        self.assertIn("CC BY-SA 4.0", str(info.call_args))
        self.assertIn("https://en.wikipedia.org/wiki/Test", str(info.call_args))
        self.search.assert_not_called()
        self.engine.assert_not_called()

    def test_mixed_actions_and_hidden_resume(self):
        library.toggle(self.db, SHOW)
        library.toggle(self.db, MOVIE)
        history.record_movie(self.db, MOVIE, 4354, False)
        history.record(self.db, SHOW, 1, 2, 10, False)
        rows = history.recent(self.db)
        label = ui.recent_with_status(self.db, rows[1])
        self.assertIn("Movie", str(label))
        self.assertIn("1:12:34", str(label))
        self.assertNotIn("Seasons", str(label.actions()))
        self.assertIn("Series", str(ui.recent_with_status(self.db, rows[0])))
        with patch.object(ui, "pick", side_effect=[MOVIE, None, None]) as pick:
            ui.watchlist(self.db)
            self.assertIn("Series", str(pick.call_args.args[2](SHOW)))
            self.assertIn("Movie", str(pick.call_args.args[2](MOVIE)))
        with patch.object(ui, "pick", return_value=None):
            ui.open_recent(self.db, rows[1])
        self.assertEqual(self.search.call_count, 2)
        with patch.object(ui.actions, "confirm", return_value=True):
            ui.open_recent(self.db, terminal.Shortcut(rows[1], "D"))
        self.assertEqual(history.recent(self.db), [rows[0]])
        self.assertEqual(history.movie_status(self.db, "Q7"), (4354, 0))

    def test_no_providers_preserves_selected_result(self):
        self.search.side_effect = ValueError(
            "No movie providers enabled. Open Settings"
        )
        with (
            patch.object(ui, "pick", side_effect=[MOVIE, None, None]),
            patch.object(ui, "notice") as notice,
        ):
            ui.home(self.db, "North Pier", movie=True)
        self.assertIn("Settings", notice.call_args.args[0])
        self.engine.assert_not_called()

    def test_failed_seek_can_restart_without_clearing_position_first(self):
        history.record_movie(self.db, MOVIE, 46, False)
        self.play.side_effect = [ui.playback.ResumeUnavailable("too short"), True]
        with patch.object(
            ui, "pick", side_effect=[MOVIE, RELEASE, "Play from beginning", None, None]
        ):
            ui.home(self.db, "North Pier", movie=True)
        self.assertTrue(self.play.call_args.kwargs["restart"])
        self.assertEqual(history.movie_status(self.db, "Q7"), (46, 0))

    def test_movie_cancellation_retry_and_series_independence(self):
        from ser_cli.transport_ui import Cancelled

        self.play.side_effect = [Cancelled(), RuntimeError("lost"), True]
        self.keys("\n", "\n", "\n", "\n", "\n", "\x1b", "\x1b")
        ui.home(self.db, "North Pier", movie=True)
        self.assertEqual(self.play.call_count, 3)
        self.engine.return_value.discard.assert_called_once()
        self.assertEqual(self.search.call_count, 1)

    def test_results_refresh_movie_only(self):
        with patch.object(
            ui, "pick", side_effect=[terminal.Shortcut(MOVIE, "F5"), None, None]
        ):
            ui.home(self.db, "North Pier", movie=True)
        self.assertEqual(
            self.lookup.call_args_list,
            [call("North Pier"), call("North Pier", force=True)],
        )
        self.search.assert_not_called()

    def test_shared_list_shortcuts_confirm_destructive_actions(self):
        library.toggle(self.db, MOVIE)
        library.toggle(self.db, SHOW)
        history.record_movie(self.db, MOVIE, 96, False)
        history.record(self.db, SHOW, 1, 1, 18, False)
        movie = history.recent(self.db)[1]
        with patch.object(
            ui.actions, "confirm", side_effect=[False, True, False, True]
        ) as confirm:
            for remaining in (True, False):
                ui.open_recent(self.db, terminal.Shortcut(movie, "F"))
                self.assertEqual(library.contains(self.db, MOVIE["id"]), remaining)
            for pos in (96, 0):
                ui.open_recent(self.db, terminal.Shortcut(movie, "R"))
                self.assertEqual(history.movie_status(self.db, MOVIE["id"]), (pos, 0))
        self.assertTrue(
            all("North Pier (2020)" in c.args[0] for c in confirm.call_args_list)
        )
        self.assertEqual(library.watchlist(self.db), [SHOW])
        self.assertEqual(history.recent(self.db), [(SHOW, 1, 1, 18)])
        self.search.assert_not_called()

    def test_movie_info_offline_and_refresh_in_watchlist(self):
        library.toggle(self.db, MOVIE)
        updated = dict(MOVIE, name="New title")
        with (
            patch.object(
                movies, "details", side_effect=[OSError("offline"), updated]
            ) as details,
            patch.object(ui.actions, "info") as info,
            patch.object(
                ui,
                "pick",
                side_effect=[
                    terminal.Shortcut(MOVIE, "I"),
                    terminal.Shortcut(MOVIE, "F5"),
                    None,
                ],
            ),
            patch.object(ui.catalog, "stale", return_value=False),
        ):
            ui.watchlist(self.db)
        self.assertIn("Offline", str(info.call_args))
        self.assertIn("North Pier", str(info.call_args))
        self.assertEqual(details.call_args_list, [call("Q7"), call("Q7", force=True)])
        self.assertEqual(library.watchlist(self.db), [updated])
        self.search.assert_not_called()

    def test_movie_help_filter_and_selection_are_separate_from_series(self):
        second = dict(MOVIE, id="Q8", premiered="1984")
        self.lookup.return_value = [MOVIE, second]
        self.tv.side_effect = None
        self.tv.return_value = [SHOW, dict(SHOW, id=8)]
        win = self.keys(
            "?",
            "\x1b",
            "/",
            "8",
            "4",
            "\n",
            "\x1b",
            "\x1b",
            "\x1b",
            "f",
            "\x1b",
            "f",
            "\x1b",
        )
        with terminal.session():
            ui.results(self.db, "North Pier", movie=True)
            ui.results(self.db, "North Pier")
            ui.results(self.db, "North Pier", movie=True)
        labels = [c.args[2] for c in win.addstr.call_args_list]
        for label in (
            "Mark watched",
            "Movie information",
            "Reset progress",
            "Clear filter",
            "Sources",
        ):
            self.assertIn(label, labels)
        self.assertNotIn("Seasons", labels)
        self.search.assert_called_once_with(second)
        self.assertEqual(library.watchlist(self.db), [second, SHOW])

    def test_uncertain_only_label_survives_filter_and_retry_at_40_columns(self):
        from dataclasses import replace

        release = replace(RELEASE, uncertain=True, title="North.Pier.1080p")
        self.search.return_value = [release], []
        self.play.side_effect = RuntimeError("failed")
        win = self.keys(
            "\n", "/", "p", "\n", "\n", "\x1b", "\x1b", "\x1b", "\x1b", columns=40
        )
        ui.home(self.db, "North Pier", movie=True)
        labels = [c.args[2] for c in win.addstr.call_args_list]
        self.assertGreaterEqual(
            sum(text.startswith("? Uncertain") for text in labels), 4
        )
        self.assertTrue(any("? Uncertain · Failed" in text for text in labels))
        self.assertNotIn("Back to episodes", labels)

    def test_failed_seek_allows_a_different_release(self):
        from dataclasses import replace

        second = replace(RELEASE, key="b" * 40)
        self.search.return_value = [RELEASE, second], []
        history.record_movie(self.db, MOVIE, 4354, False)
        self.play.side_effect = [ui.playback.ResumeUnavailable("too short"), False]
        with patch.object(
            ui, "pick", side_effect=[RELEASE, "Try another source", second]
        ) as pick:
            ui.open_sources(self.db, MOVIE)
        self.assertIn("Resume 1:12:34", pick.call_args.kwargs["warning"])
        self.assertEqual(self.play.call_args.args[-1], second)
        self.assertFalse(self.play.call_args.kwargs["restart"])

    def test_movie_search_failures_return_home(self):
        self.lookup.side_effect = [[], OSError("offline")]
        with (
            patch.object(ui, "home_action", return_value=None),
            patch.object(ui, "notice") as notice,
        ):
            ui.home(self.db, "missing", movie=True)
            notice.assert_called_once_with("No movies found")
            ui.home(self.db, "missing", movie=True)
            self.assertIn("offline", notice.call_args.args[0])
        self.search.assert_not_called()
