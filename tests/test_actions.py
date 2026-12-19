import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import diagnostics, history, ui
from tests.helpers import SHOW


class Actions(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.db = history.open_database(self.tmp / "test.db")
        self.addCleanup(self.db.close)

    def test_log_reader_skips_links_and_redacts(self):
        from ser_cli import actions

        path = self.tmp / "ser-cli-20260101-123456-123456-123.log"
        path.write_text("playback stopped http://private.example/secret 192.0.2.1")
        (self.tmp / "ser-cli-20260101-123456-123456-124.log").symlink_to(path)
        (self.tmp / "other.log").write_text("unrelated")
        with patch.object(diagnostics, "state_dir", return_value=self.tmp):
            self.assertEqual(actions.logs(), [path])
            self.assertEqual(
                actions.log_lines(path), ["playback stopped <redacted> <redacted>"]
            )

    def test_destructive_confirmation_defaults_to_cancel(self):
        from ser_cli import actions

        with patch.object(
            actions, "pick", side_effect=["Cancel", None, "Confirm"]
        ) as pick:
            self.assertFalse(actions.confirm("Clear?"))
            self.assertEqual(pick.call_args.args[1][0], "Cancel")
            self.assertFalse(actions.confirm("Clear?"))
            self.assertTrue(actions.confirm("Clear?"))

    def test_bulk_and_reset_target_selected_episodes_only(self):
        from ser_cli.terminal import Shortcut

        eps = [(1, 1, "Pilot"), (1, 2, "Winter"), (2, 1, "Spring")]
        history.record(self.db, SHOW, 2, 1, 25, False)
        with (
            patch.object(ui.catalog, "episodes", return_value=eps),
            patch.object(
                ui,
                "pick",
                side_effect=[Shortcut(1, "W"), 1, Shortcut(1, "R"), None, None],
            ),
            patch("ser_cli.actions.confirm", return_value=True),
        ):
            ui.browse(self.db, SHOW)
        self.assertEqual(history.season_progress(self.db, 7, 1), {1: 1})
        self.assertEqual(history.position(self.db, 7, 2, 1), 25)

    def test_hiding_is_confirmed(self):
        from ser_cli.terminal import Shortcut

        history.record(self.db, SHOW, 1, 1, 42, False)
        choice = Shortcut(history.recent(self.db)[0], "D")
        with patch("ser_cli.actions.confirm", side_effect=[False, True]):
            ui.open_recent(self.db, choice)
            self.assertTrue(history.recent(self.db))
            ui.open_recent(self.db, choice)
            self.assertFalse(history.recent(self.db))
            self.assertEqual(history.position(self.db, 7, 1, 1), 42)

    def test_watchlist_is_available_without_playback(self):
        from ser_cli import library
        from ser_cli.terminal import Shortcut

        with (
            patch.object(ui.catalog, "shows", return_value=[SHOW]),
            patch.object(ui, "pick", side_effect=[Shortcut(SHOW, "F"), None, None]),
        ):
            ui.home(self.db, "North Pier")
        self.assertEqual(library.watchlist(self.db)[0]["id"], 7)
        self.assertFalse(history.recent(self.db))

    def test_watchlist_refresh_does_not_acknowledge_new_episodes(self):
        from ser_cli import library
        from ser_cli.terminal import Shortcut

        library.toggle(self.db, SHOW)
        with (
            patch.object(ui, "pick", side_effect=[Shortcut(SHOW, "F5"), None]),
            patch.object(library, "refresh") as refresh,
            patch.object(library, "observe") as observe,
        ):
            ui.watchlist(self.db)
        refresh.assert_called_once_with(self.db, SHOW)
        observe.assert_not_called()
