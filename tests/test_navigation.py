import curses
import unittest
from unittest.mock import Mock, patch

from ser_cli import terminal
from ser_cli.layout import Row
from ser_cli.sources import Release


class Navigation(unittest.TestCase):
    def keys(self, *keys):
        window = Mock()
        window.getmaxyx.return_value = (24, 100)
        window.get_wch.side_effect = keys
        self.enterContext(patch("curses.wrapper", lambda fn, *a: fn(window, *a)))
        self.enterContext(patch("curses.has_colors", return_value=False))
        return window

    def test_filter_preview_and_selection_survive_reorder(self):
        win = self.keys("o", curses.KEY_DOWN, "\t", "\n", "\n", "\n")
        rows = [Row(x, details=("Synopsis",)) for x in ("Zero", "One", "Three")]
        with terminal.session():
            with terminal.remember("A"):
                self.assertEqual(terminal.pick("Results", rows, lambda r: r), rows[1])
            win.addstr.reset_mock()
            with terminal.remember("A"):
                self.assertEqual(
                    terminal.pick("Results", rows[::-1], lambda r: r), rows[1]
                )
            labels = [c.args[2] for c in win.addstr.call_args_list]
            self.assertIn("Filter › o▏", labels)
            self.assertNotIn("Synopsis", labels)
            with terminal.remember("B"):
                self.assertEqual(terminal.pick("Results", rows, lambda r: r), rows[0])

    def test_source_identity_on_retry_and_sort(self):
        from ser_cli.ui import release_label

        rows = [
            Release("Bay", "Series.S01E01.720p", str(i), i, 400 - i, 720, "episode")
            for i in range(3)
        ]
        self.keys("s", curses.KEY_UP, "\n", curses.KEY_UP, "\n")
        with terminal.session(), terminal.remember((7, 1, 1)):
            self.assertIs(terminal.pick("Sources", rows, release_label), rows[1])
            self.assertIs(terminal.pick("Sources", rows, release_label), rows[2])

    def test_context_help_and_filter_escape(self):
        win = self.keys("?", "\x1b", "r")
        row = Row("Pilot", commands=(("R", "Reset progress"),))
        choice = terminal.pick("Episodes", [row], lambda r: r)
        self.assertEqual(choice, terminal.Shortcut(row, "R"))
        self.assertIn(
            "Reset progress", " ".join(c.args[2] for c in win.addstr.call_args_list)
        )
        self.keys("/", "r", "\n")
        self.assertEqual(
            terminal.pick("Episodes", [row, Row("Return")], lambda r: r).text, "Return"
        )

    def test_filter_help_hides_row_commands_but_keeps_preview(self):
        row = Row("Pilot", details=("Synopsis",), commands=(("W", "Watched"),))
        for key in ("/", "p"):
            with self.subTest(key=key):
                win = self.keys(key, curses.KEY_F1, "\x1b", "\x1b", "w")
                choice = terminal.pick("Episodes", [row], lambda r: r)
                self.assertEqual(choice, terminal.Shortcut(row, "W"))
                text = [c.args[2] for c in win.addstr.call_args_list]
                help_text = text[text.index("▶ Help / Episodes") : text.index("Close")]
                self.assertNotIn("Watched", help_text)
                self.assertIn("Toggle preview", help_text)
                self.assertIn("Clear filter to enable shortcuts", help_text)

    def test_filter_help_hides_source_sort_even_with_no_matches(self):
        release = Release("Bay", "Pilot", "a", 1, 400, 720, "episode")
        row = Row("Pilot", filename=release.title, release=release)
        for key in ("/", "z"):
            with self.subTest(key=key):
                win = self.keys(key, curses.KEY_F1, "\x1b", "\x1b", "\n")
                terminal.pick("Sources", [row], lambda r: r)
                text = [c.args[2] for c in win.addstr.call_args_list]
                self.assertNotIn("Cycle ranked / seeds / size", text)
                self.assertNotIn("Filter, including shortcut letters", text)
                if key == "z":
                    help_text = text[
                        text.index("▶ Help / Sources") : text.index("Close")
                    ]
                    self.assertNotIn("Enter", help_text)
                    self.assertNotIn("Move selection", help_text)

    def test_empty_filter_restores_selection_before_filtering(self):
        episodes = ["E13", "E14", "E15"]
        for query in ("/13z", "13z"):
            with self.subTest(query=query):
                self.keys(curses.KEY_DOWN, curses.KEY_DOWN, *query, "\x1b", "\n")
                self.assertEqual(terminal.pick("Episodes", episodes), "E15")

    def test_empty_filter_restores_original_row_after_reorder(self):
        self.keys(curses.KEY_DOWN, "/", "1", "3", "\n", "z", "\x1b", "\n")
        with terminal.session(), terminal.remember("episodes"):
            self.assertEqual(terminal.pick("Episodes", ["E13", "E14"]), "E13")
            self.assertEqual(terminal.pick("Episodes", ["E15", "E13", "E14"]), "E14")

    def test_search_recall_restores_draft_and_cursor(self):
        down, up = curses.KEY_DOWN, curses.KEY_UP
        for history, keys in [
            (["First"], [up]),
            ([], [down]),
            (["First", "Older"], [down, down, up, up]),
        ]:
            with self.subTest(keys=keys):
                self.keys("a", "c", curses.KEY_LEFT, *keys, "b", "\n")
                self.assertEqual(terminal.prompt(history), "abc")

    def test_search_recall_scrolls_past_first_page(self):
        win = self.keys(*([curses.KEY_DOWN] * 9), "\n")
        win.getmaxyx.return_value = (10, 70)
        self.assertEqual(terminal.prompt([f"Title {i}" for i in range(9)]), "Title 8")
        self.assertTrue(
            any(
                c.args[2] == "❯ Title 8" and c.args[0] < 8
                for c in win.addstr.call_args_list
            )
        )

    def test_number_prompt_does_not_say_search(self):
        win = self.keys("2", "\n")
        self.assertEqual(terminal.prompt(title="Timeout (1–3600)"), "2")
        text = " ".join(c.args[2] for c in win.addstr.call_args_list)
        self.assertIn("Timeout", text)
        self.assertNotIn("Search series", text)

    def test_clear_filter_keeps_shortcut_target(self):
        self.keys("/", "z", "\x1b", "f")
        rows = [Row(name, commands=(("F", "Favorite"),)) for name in ("One", "Zero")]
        choice = terminal.pick("Results", rows, lambda item: item)
        self.assertEqual(choice, terminal.Shortcut(rows[1], "F"))

    def test_leaving_settings_keeps_home_focus(self):
        from ser_cli import ui

        self.keys(*([curses.KEY_DOWN] * 4), "\n", "\n", "\x1b")
        with (
            patch("ser_cli.ui.history.recent", return_value=[]),
            patch("ser_cli.preferences.open_settings") as settings,
            patch("ser_cli.ui.history.searches", return_value=[]),
            patch("ser_cli.ui.prompt", return_value=""),
        ):
            ui.home(None)
        self.assertEqual(settings.call_count, 2)

    def test_help_preserves_search_edits(self):
        win = self.keys("a", curses.KEY_F1, "\x1b", "?", "\n")
        self.assertEqual(terminal.prompt(), "a?")
        self.assertTrue(any("Recall" in c.args[2] for c in win.addstr.call_args_list))
