import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import history, ui
from ser_cli.sources import Release
from tests.helpers import SHOW


class Recovery(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "history.db"
        self.db = history.open_database(path)
        self.addCleanup(self.db.close)
        self.rows = [
            Release("Bay", "QA.S01E01", "a", 2, 4, 720, "episode"),
            Release("Bay", "QA.S01E01", "b", 5, 7, 1080, "episode"),
        ]
        self.eps = [(1, 1, "First"), (1, 2, "Second")]
        self.enterContext(patch.object(ui.playback, "require_player"))
        self.enterContext(
            patch.object(ui.sources, "search", return_value=(self.rows, []))
        )
        self.play = self.enterContext(patch.object(ui.playback, "play"))
        self.pick = self.enterContext(patch.object(ui, "pick"))

    def test_retry_stays_on_failed_source_and_can_read_diagnostics(self):
        self.play.side_effect = [RuntimeError("bad"), False]
        self.pick.side_effect = [self.rows[1], "View diagnostics", "Retry this source"]
        with patch.object(ui.actions, "diagnostics_screen") as logs:
            ui.screen(self.db, SHOW, self.eps, 0)
        logs.assert_called_once()
        self.assertEqual(
            [call.args[-1] for call in self.play.call_args_list], [self.rows[1]] * 2
        )

    def test_cancel_returns_to_sources_without_marking_failure(self):
        from ser_cli import transport_ui

        self.play.side_effect = transport_ui.Cancelled(retry=False)
        self.pick.side_effect = [self.rows[1], None]
        ui.screen(self.db, SHOW, self.eps, 0)
        self.assertEqual(self.pick.call_count, 2)
        self.assertNotIn("Failed", self.pick.call_args.args[2](self.rows[1]).text)
        self.assertEqual(history.recent(self.db), [])

    def test_countdown_only_on_natural_end(self):
        from dataclasses import replace

        from ser_cli import settings, transport_ui

        self.pick.side_effect = [self.rows[1], self.rows[1], self.rows[1]]
        self.play.side_effect = [True, True, True, False]
        with (
            patch.object(settings, "current", replace(settings.current, autoplay=True)),
            patch.object(transport_ui, "natural_end", side_effect=[False, True, True]),
            patch.object(transport_ui, "countdown", side_effect=[False, True]) as timer,
        ):
            ui.screen(self.db, SHOW, self.eps, 0)
            self.assertEqual(self.play.call_count, 1)
            timer.assert_not_called()
            ui.screen(self.db, SHOW, self.eps, 0)
            self.assertEqual(self.play.call_count, 2)
            ui.screen(self.db, SHOW, self.eps, 0)
        self.assertEqual([c.args[3] for c in self.play.call_args_list], [1, 1, 1, 2])
        self.assertEqual(self.pick.call_count, 3)
