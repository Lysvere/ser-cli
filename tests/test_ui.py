import curses
import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from ser_cli import __main__ as cli
from ser_cli import terminal
from tests.helpers import SHOW


class Menu(u.TestCase):
    def test_layout(self):
        from ser_cli.layout import clip, preview, preview_width, wrap

        self.assertEqual(preview_width(100, 16), 40)
        self.assertEqual(preview_width(99, 16), 0)
        self.assertEqual(preview_width(100, 15), 0)
        self.assertEqual(clip("界a", 2), "界")
        self.assertEqual(wrap("界界a", 3), ["界", "界a"])
        show = {"summary": "<p>A &amp; B</p>\x1b", "rating": None}
        self.assertEqual(preview(show), ["A & B"])
        self.assertEqual(preview({}), ["No synopsis available."])

    def test_fullscreen_cleanup(self):
        from io import StringIO

        for error in (None, KeyboardInterrupt, EOFError, RuntimeError, AssertionError):
            with (
                self.subTest(error=error),
                patch("ser_cli.terminal.interactive", return_value=True),
                patch("sys.stdout", new_callable=StringIO) as out,
            ):

                def session(error=error):
                    with terminal.fullscreen():
                        print("inside")
                        if error:
                            raise error()

                if error:
                    self.assertRaises(error, session)
                else:
                    session()
                self.assertEqual(
                    out.getvalue(),
                    "\033[?1049h\033[2J\033[Hser-cli\ninside\n\033[0m\033[?25h\033[?1049l",
                )

    def test_redirected_output(self):
        from io import StringIO

        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("sys.stdout", new_callable=StringIO) as out,
            terminal.fullscreen(),
        ):
            terminal.redraw()
            self.assertEqual(out.getvalue(), "")

    def keys(self, *keys):
        window = Mock()
        window.getmaxyx.return_value = (16, 100)
        window.get_wch.side_effect = keys
        self.enterContext(patch("curses.wrapper", lambda fn, *a: fn(window, *a)))
        self.enterContext(patch("curses.has_colors", return_value=False))
        return window

    def test_wide_title_stays_before_preview(self):
        from ser_cli.layout import Row

        win = self.keys("\n")
        item = Row("㉈" * 55, trailing="2020", details=("Preview",))
        terminal.pick("Shows", [item], lambda r: r)
        line = next(
            c.args[2] for c in win.addstr.call_args_list if c.args[2].startswith("❯")
        )
        self.assertTrue(line.endswith("2020"))
        self.assertLessEqual(len(line) + line.count("㉈"), 58)

    def test_filename_page_stops_at_end(self):
        from ser_cli.layout import Row

        win = self.keys(*([curses.KEY_NPAGE] * 5), curses.KEY_PPAGE, "\n")
        item = Row("Release", filename="x" * 388 + "end")
        terminal.pick("Sources", [item], lambda r: r)
        lines = [
            c.args[2]
            for c in win.addstr.call_args_list
            if c.args[2] in ("x" * 97, "end")
        ]
        self.assertEqual(lines, ["x" * 97] * 4 + ["end"] * 5 + ["x" * 97] * 4)

    def test_bottom_details_toggle(self):
        from ser_cli.layout import Row

        win = self.keys("\t", curses.KEY_DOWN, "\t", "\n")
        win.getmaxyx.return_value = (38, 92)
        rows = [Row("A", details=("First",)), Row("B", details=("Second",))]
        self.assertIs(terminal.pick("Results", rows, lambda x: x), rows[1])
        lines = [
            c.args
            for c in win.addstr.call_args_list
            if c.args[2] in ("First", "Second")
        ]
        self.assertEqual([line[2] for line in lines], ["First", "Second"])
        self.assertGreater(lines[0][0], 3)

    def test_result_metadata(self):
        from ser_cli import ui

        show = dict(SHOW, genres=["Drama"], rating={"average": 8.4})
        self.assertEqual(ui.show_label(show).details[1], "2020 · Drama · ★ 8.4/10")

    def test_release_sort_and_filter(self):
        from ser_cli import ui
        from ser_cli.sources.models import Release

        rows = [
            Release("Bay", f"Pier.S01E0{i}.1080p.WEB-DL", "", n, size, 1080, "episode")
            for i, (n, size) in enumerate([(2, 20), (60, 30), (10, 10)])
        ]
        self.assertEqual(ui.release_label(rows[0]).text, "WEB-DL")
        for keys, expected in [("S", 0), ("SS", 0), ("/S01E02", 2)]:
            self.keys(*keys, "\n")
            self.assertIs(
                terminal.pick("Sources", rows, ui.release_label), rows[expected]
            )
        self.keys("s", curses.KEY_UP, "\n")
        self.assertIs(terminal.pick("Sources", rows, ui.release_label), rows[2])
        self.keys("s", "s", curses.KEY_UP, "\n")
        self.assertIs(terminal.pick("Sources", rows, ui.release_label), rows[2])

    def test_identity(self):
        win = self.keys(curses.KEY_DOWN, "\n", "\n", "z", "\x1b", "\x1b")
        self.assertEqual(terminal.pick("Title", [7, 8], lambda x: "Same\x1b"), 8)
        self.assertNotIn("\x1b", "".join(c.args[2] for c in win.addstr.call_args_list))
        self.assertEqual(terminal.pick("Title", [7, 8], initial=1), 8)
        self.assertIsNone(terminal.pick("Back", [1]))
        self.assertEqual(win.get_wch.call_count, 6)
        self.assertIsNone(terminal.pick("Empty", []))

    def test_quit_even_without_matches(self):
        from ser_cli.layout import Row

        win = self.keys("z", "\x03")
        with self.assertRaises(KeyboardInterrupt):
            terminal.pick("Title", [Row("one", details=("Synopsis",))], lambda r: r)
        text = [c.args[2] for c in win.addstr.call_args_list]
        self.assertEqual(text.count("Synopsis"), 1)
        self.assertIn("No matches", text)

    def test_search_editing(self):
        self.keys("a", "b", curses.KEY_LEFT, "c", curses.KEY_DC, "\n", "\x1b")
        self.assertEqual(terminal.prompt(), "ac")
        self.assertEqual(terminal.prompt(), "")

    def test_search_recall(self):
        self.keys(curses.KEY_DOWN, curses.KEY_DOWN, "\n")
        self.assertEqual(terminal.prompt(["First", "Older"]), "Older")

    def test_manual_toggle_restores_partial_after_restart(self):
        from contextlib import closing

        from ser_cli import history, ui

        path = Path(self.enterContext(TemporaryDirectory())) / "history.db"
        self.enterContext(
            patch("ser_cli.ui.catalog.episodes", return_value=[(1, 1, "Pilot")])
        )
        self.keys(
            "\n",
            "w",
            "\x1b",
            "\x1b",
            "\n",
            "W",
            "\x1b",
            "\x1b",
            "\n",
            "W",
            "\x1b",
            "\x1b",
        )
        with closing(history.open_database(path)) as db:
            history.record(db, SHOW, 1, 1, 52, False)
            ui.browse(db, SHOW)
            self.assertEqual(history.position(db, 7, 1, 1), 0)
            self.assertEqual(history.recent(db), [(SHOW, 1, 1, None)])
        with closing(history.open_database(path)) as db:
            ui.browse(db, SHOW)
            self.assertEqual(history.position(db, 7, 1, 1), 52)
            self.assertEqual(history.recent(db), [(SHOW, 1, 1, 52)])
            history.record(db, SHOW, 1, 1, 900, True)
            ui.browse(db, SHOW)
            self.assertEqual(history.position(db, 7, 1, 1), 0)
            self.assertEqual(history.season_progress(db, 7, 1), {})

    def test_paste_batches_redraws_and_preserves_cursor_edits(self):
        text = "界" * 120 + "END"
        win = self.keys(*text, curses.KEY_LEFT, "!", "\n")
        self.assertEqual(terminal.prompt(), text[:-1] + "!D")
        self.assertLess(win.erase.call_count, 12)
        self.assertTrue(any("EN▏D" in c.args[2] for c in win.addstr.call_args_list))

    def test_singular_menu_counts(self):
        from contextlib import closing

        from ser_cli import history, ui
        from ser_cli.sources.models import Release

        win = self.keys("\x1b", "\x1b", "\x1b", "\x1b")
        terminal.pick("Search", [SHOW], ui.show_label)
        terminal.pick("Search", [SHOW, SHOW], ui.show_label)
        release = Release("Bay", "QA.S01E01", "", 3, 10, 720, "episode")
        terminal.pick("Sources", [release], ui.release_label)
        with (
            TemporaryDirectory() as tmp,
            closing(history.open_database(Path(tmp) / "history.db")) as db,
            patch("ser_cli.ui.catalog.episodes", return_value=[(1, 1, "Pilot")]),
        ):
            ui.browse(db, SHOW)
        labels = [c.args[2] for c in win.addstr.call_args_list]
        for label in (
            "1 result",
            "2 results",
            "Ranked · 1 source",
            "1 season",
            "Season 1 · 1 episode",
        ):
            self.assertIn(label, labels)

    def test_toggle_and_seasons(self):
        from contextlib import closing

        from ser_cli import history, ui

        path = Path(self.enterContext(TemporaryDirectory())) / "history.db"
        eps = [(1, 1, "Pilot"), (1, 2, "Winter")]
        self.enterContext(patch("ser_cli.ui.catalog.episodes", return_value=eps))
        win = self.keys("\n", curses.KEY_DOWN, "w", "W", "w", "\x1b", "\x1b")
        with closing(history.open_database(path)) as db:
            history.record(db, SHOW, 1, 2, 2766, False)
            ui.browse(db, SHOW)
        with closing(history.open_database(path)) as db:
            self.assertEqual(history.season_progress(db, 7, 1), {2: 1})
            self.assertEqual(history.last_selection(db, 7), (1, 2))
            self.assertEqual(history.position(db, 7, 1, 2), 0)
            win.get_wch.side_effect = [curses.KEY_DOWN] * 7 + ["S", "\x1b"]
            with patch("ser_cli.ui.browse") as browse:
                ui.home(db)
                browse.assert_called_once_with(db, SHOW)
        text = [c.args[2] for c in win.addstr.call_args_list]
        self.assertIn("1/2 watched", text)
        self.assertIn("Caught up", text)

    def test_shortcut_filter(self):
        from ser_cli.layout import Row

        self.keys("/", "w", "\n")
        rows = [Row(name, shortcut=("W", "Watched")) for name in ("Pilot", "Winter")]
        self.assertEqual(terminal.pick("Episodes", rows, lambda row: row), rows[1])

    def test_direct_resume(self):
        from ser_cli import ui

        win = self.keys(*([curses.KEY_DOWN] * 7), "\n", "\x1b")
        recent = [(SHOW, 2, 3, 42)]
        with (
            patch("ser_cli.ui.history.recent", return_value=recent),
            patch("ser_cli.ui.browse") as browse,
        ):
            ui.home(None)
        browse.assert_called_once_with(None, SHOW, True)
        text = [c.args[2] for c in win.addstr.call_args_list]
        self.assertIn("CONTINUE WATCHING", text)
        self.assertFalse(any("S01E04" in x for x in text))

    def test_pack_before_long_title(self):
        from ser_cli import ui

        r = Mock(
            height=1080,
            seeds=38,
            size=2**30,
            source="Bay",
            kind="pack",
            title="North" * 100,
        )
        row = ui.release_label(r)
        self.assertEqual(row.filename, r.title)
        self.assertIs(row.release, r)
        win = self.keys("\n")
        terminal.pick("Episode", [r], ui.release_label, warning="P2P warning")
        text = [c.args[2] for c in win.addstr.call_args_list]
        self.assertIn("P2P warning", text)
        self.assertIn("PACK", text)
        self.assertTrue(any("Seeds" in line and "GiB" in line for line in text))


class Next(u.TestCase):
    def setUp(self):
        self.enterContext(patch("ser_cli.playback.swarm.warm"))
        from ser_cli import history

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = history.open_database(Path(tmp.name) / "test.db")
        self.addCleanup(self.db.close)

    def test_cross_season(self):
        from ser_cli import history, ui

        episodes = [(1, 2, "Finale"), (2, 1, "Return")]
        r = Mock()
        with (
            patch("ser_cli.ui.sources.search", return_value=([r], [])) as search,
            patch("ser_cli.ui.pick", side_effect=[r, "Next S02E01", r]),
            patch("ser_cli.ui.playback.play", side_effect=[True, False]) as play,
        ):
            ui.screen(self.db, SHOW, episodes, 0)
            self.assertEqual(history.last_selection(self.db, SHOW["id"]), (2, 1))
            self.assertEqual(
                [c.args[1:] for c in search.call_args_list], [(1, 2), (2, 1)]
            )
            self.assertEqual(
                [c.kwargs["episode"] for c in play.call_args_list], ["Finale", "Return"]
            )

    def test_cancel_and_end(self):
        from ser_cli import ui

        with (
            patch("ser_cli.ui.sources.search", return_value=([Mock()], [])),
            patch("ser_cli.ui.pick", side_effect=[None, Mock()]) as pick,
            patch("ser_cli.ui.playback.play", return_value=True) as play,
        ):
            ui.screen(self.db, SHOW, [(1, 2, "End")], 0)
            play.assert_not_called()
            ui.screen(self.db, SHOW, [(1, 2, "End")], 0)
            self.assertEqual(pick.call_count, 2)

    def test_retry_by_choice_with_partial_outage(self):
        from ser_cli import ui

        rows = [Mock(), Mock()]
        with (
            patch("ser_cli.ui.sources.search", return_value=(rows, ["Bay"])),
            patch(
                "ser_cli.ui.pick", side_effect=[rows[0], "Try another source", rows[1]]
            ) as pick,
            patch(
                "ser_cli.ui.playback.play", side_effect=[RuntimeError("timeout"), False]
            ) as play,
        ):
            ui.screen(
                self.db,
                dict(SHOW, name="X" * 400),
                [(1, 2, "First"), (2, 1, "Second")],
                0,
            )
            self.assertIn("timeout", pick.call_args_list[1].kwargs["warning"])
            self.assertEqual([c.args[-1] for c in play.call_args_list], rows)
            self.assertEqual(pick.call_count, 3)
            for c in pick.call_args_list[::2]:
                header = ui.clean(c.kwargs["warning"])
                self.assertTrue(header.startswith("P2P shares your IP and uploads"))
                self.assertIn("unavailable: Bay", header)

    def test_provider_notices(self):
        from ser_cli import ui

        with (
            patch(
                "ser_cli.ui.sources.search",
                side_effect=[ValueError("disabled"), ([], ["Bay"]), ([], [])],
            ),
            patch("builtins.input") as notice,
            patch("ser_cli.ui.pick") as pick,
        ):
            for expected in (
                "disabled",
                "No verified matches · unavailable: Bay",
                "No verified matches",
            ):
                ui.screen(self.db, SHOW, [(1, 2, "First")], 0)
                self.assertEqual(
                    notice.call_args.args[0], expected + " · Enter to go back "
                )
            pick.assert_not_called()


class Navigation(u.TestCase):
    def test_continue_refreshes_caught_up_show(self):
        from contextlib import closing

        from ser_cli import history, ui

        eps = [(1, 2, "Finale"), (2, 1, "Return")]
        with (
            TemporaryDirectory() as tmp,
            closing(history.open_database(Path(tmp) / "db")) as db,
            patch("ser_cli.ui.catalog.episodes", return_value=eps),
            patch("ser_cli.ui.screen") as screen,
            patch("ser_cli.ui.pick", return_value=None) as pick,
        ):
            history.cache_episodes(db, 7, eps[:1])
            history.record(db, SHOW, 1, 2, 0, True)
            ui.open_recent(db, history.recent(db)[0])
            screen.assert_called_once_with(db, SHOW, eps, 1)
            history.record(db, SHOW, 2, 1, 0, True)
            ui.open_recent(db, history.recent(db)[0])
            self.assertEqual(pick.call_args.args[1], [1, 2])

    def test_saved_selection(self):
        from contextlib import closing

        from ser_cli import history, ui

        eps = [(1, 1, "Pilot"), (3, 2, "Two"), (3, 7, "Seven")]
        key = SHOW["id"]
        with (
            TemporaryDirectory() as tmp,
            patch("ser_cli.ui.catalog.episodes", return_value=eps),
            patch("ser_cli.ui.sources.search", return_value=([], [])),
            patch("ser_cli.ui.notice"),
        ):
            path = Path(tmp) / "test.db"
            with closing(history.open_database(path)) as db:
                history.save_selection(db, key + 1, 1, 1)
                with patch("ser_cli.ui.pick", side_effect=[3, 2, None, None]) as pick:
                    ui.browse(db, SHOW)
                    self.assertEqual(
                        [c.kwargs["initial"] for c in pick.call_args_list], [0, 0, 1, 1]
                    )
                self.assertEqual(history.season_progress(db, key, 3), {})
                self.assertEqual(history.recent(db), [])
            with closing(history.open_database(path)) as db:
                with patch("ser_cli.ui.pick", side_effect=[3, None, None]) as pick:
                    ui.browse(db, SHOW)
                    self.assertEqual(
                        [c.kwargs["initial"] for c in pick.call_args_list], [1, 1, 1]
                    )
                self.assertEqual(history.last_selection(db, key), (3, 7))
                self.assertEqual(history.last_selection(db, key + 1), (1, 1))
                eps.pop()
                with patch("ser_cli.ui.pick", side_effect=[3, None, None]) as pick:
                    ui.browse(db, SHOW)
                    self.assertEqual(pick.call_args_list[1].kwargs["initial"], 0)
                history.record(db, SHOW, 1, 1, 42, False)
                ui.browse(db, SHOW, (1, 1))
                self.assertEqual(history.last_selection(db, key), (1, 1))
                self.assertEqual(history.position(db, key, 1, 1), 42)

    def test_episode_markers_refresh_after_playback(self):
        from contextlib import closing

        from ser_cli import history, ui

        eps = [(2, 6, "Six"), (2, 7, "Seven", "<p>One &amp; two</p>"), (2, 8, "Eight")]
        menus = []
        choices = iter([2, 1, None, None])

        def pick(title, rows, label, *, initial):
            if rows == [0, 1, 2]:
                self.assertIn("Season 2", title)
                menus.append(list(map(label, rows)))
            else:
                self.assertIn(label(2).trailing, ("1/3 watched", "2/3 watched"))
                self.assertIn("North Pier", label(2).details)
            return next(choices)

        with (
            TemporaryDirectory() as tmp,
            closing(history.open_database(Path(tmp) / "test.db")) as db,
            patch("ser_cli.ui.catalog.episodes", return_value=eps),
            patch("ser_cli.ui.pick", pick),
            patch(
                "ser_cli.ui.screen",
                side_effect=lambda *_: history.record(db, SHOW, 2, 7, 100, True),
            ),
        ):
            history.record(db, SHOW, 2, 6, 0, True)
            history.record(db, SHOW, 2, 7, 42, False)
            history.record(db, SHOW, 1, 8, 100, True)
            history.record(db, dict(SHOW, id=8), 2, 8, 100, True)
            ui.browse(db, SHOW)
        self.assertEqual([r.status for r in menus[0]], ["✓", "◐", "○"])
        self.assertEqual(menus[0][1].trailing, "0:42")
        self.assertIn("One & two", menus[0][1].details)
        self.assertEqual(menus[1][1].status, "✓")

    @patch("ser_cli.ui.history.season_progress", return_value={})
    @patch("ser_cli.ui.history.last_selection", return_value=None)
    def test_levels(self, selection, progress):
        self.enterContext(patch("ser_cli.ui.history.cache_episodes"))
        from ser_cli import ui

        eps = [(1, 2, "First"), (2, 1, "Second")]
        with (
            patch("ser_cli.ui.catalog.episodes", return_value=eps),
            patch("ser_cli.ui.screen") as screen,
            patch("ser_cli.ui.pick", side_effect=[2, 1, None, None]) as pick,
        ):
            ui.browse(None, SHOW)
            screen.assert_called_once_with(None, SHOW, eps, 1)
            ui.browse(None, SHOW, (1, 2))
            screen.assert_called_with(None, SHOW, eps, 0)
            self.assertEqual(pick.call_count, 4)
            self.assertEqual(
                [c.args[1] for c in pick.call_args_list], [[1, 2], [1], [1], [1, 2]]
            )

    def test_missing_episodes(self):
        self.enterContext(patch("ser_cli.ui.history.cache_episodes"))
        from ser_cli import ui

        with (
            patch("ser_cli.ui.catalog.episodes", side_effect=[[], [(1, 1, "Pilot")]]),
            patch("ser_cli.ui.notice") as notice,
            patch("ser_cli.ui.screen") as screen,
        ):
            ui.browse(None, SHOW)
            notice.assert_called_once_with("No released numbered episodes")
            ui.browse(None, SHOW, (1, 2))
            notice.assert_called_with("Episode no longer listed")
            screen.assert_not_called()


class Entry(u.TestCase):
    def test_query(self):
        from ser_cli import ui

        with (
            patch("ser_cli.ui.catalog.shows", return_value=[SHOW]) as shows,
            patch("ser_cli.ui.pick", side_effect=[SHOW, None, None]) as pick,
            patch("ser_cli.ui.history.recent", return_value=[]),
            patch("ser_cli.ui.browse") as browse,
        ):
            ui.home(None, "North Pier")
            label = pick.call_args_list[0].args[2]
            self.assertEqual(
                label(SHOW).details, ("North Pier", "2020", "No synopsis available.")
            )
            shows.assert_called_once_with("North Pier")
            browse.assert_called_once_with(None, SHOW)

    def test_help(self):
        import subprocess

        result = subprocess.run(
            ["./ser-cli", "--help"], check=False, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("P2P", result.stdout)

    def test_home_choices(self):
        from ser_cli import ui

        row = (SHOW, 1, 2, 42)
        choices = [
            "Search",
            "Search movies",
            "Continue watching",
            "Watchlist",
            "Airing today",
            "Settings",
            "Manage data",
        ]
        with (
            patch(
                "ser_cli.ui.pick",
                side_effect=[
                    "Search",
                    "Continue watching",
                    row,
                    None,
                    "Airing today",
                    None,
                    None,
                ],
            ) as pick,
            patch("ser_cli.ui.prompt", return_value=""),
            patch("ser_cli.ui.history.searches", return_value=[]),
            patch("ser_cli.ui.history.recent", return_value=[row]),
            patch("ser_cli.ui.catalog.shows", return_value=[SHOW]) as shows,
            patch("ser_cli.ui.browse") as browse,
        ):
            ui.home(None)
            self.assertEqual(pick.call_args_list[0].args[1], choices + [row])
            self.assertIn("S01E02 · 0:42", str(pick.call_args_list[0].args[2](row)))
            browse.assert_called_once_with(None, SHOW, True)
            shows.assert_called_once_with(None)

    def test_menu_exit_codes(self):
        with (
            TemporaryDirectory() as tmp,
            patch.dict(
                "os.environ", XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp, clear=True
            ),
            patch("ser_cli.settings.current"),
            patch("sys.argv", ["ser-cli"]),
            patch("ser_cli.history.open_database") as history,
            patch("ser_cli.ui.pick", side_effect=[None, KeyboardInterrupt, EOFError]),
        ):
            for status in (0, 130, 130):
                self.assertEqual(cli.main(), status)
            self.assertEqual(history.return_value.close.call_count, 3)


class Launch(u.TestCase):
    def test_launchers(self):
        import subprocess
        import sys

        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as tmp:
            script = subprocess.check_output([root / "ser-cli", "--help"], cwd=tmp)
            module = subprocess.check_output(
                [sys.executable, "-B", "-m", "ser_cli", "--help"], cwd=root
            )
            self.assertEqual(script, module)
