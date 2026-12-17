import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.helpers import SHOW


class History(u.TestCase):
    def test_resume(self):
        from ser_cli.history import open_database, position, recent, record

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.db"
            db = open_database(path)
            record(db, SHOW, 1, 2, 42, False)
            db.close()
            db = open_database(path)
            self.assertEqual(recent(db), [(SHOW, 1, 2, 42)])
            self.assertEqual(position(db, 7, 1, 2), 42)
            self.assertEqual(position(db, 7, 2, 2), 0)
            record(db, SHOW, 1, 2, 55, True)
            self.assertEqual(recent(db), [(SHOW, 1, 2, None)])
            self.assertEqual(position(db, 7, 1, 2), 0)
            db.close()

    def test_continue_across_seasons(self):
        from contextlib import closing

        from ser_cli import history

        with (
            TemporaryDirectory() as tmp,
            closing(history.open_database(Path(tmp) / "db")) as db,
        ):
            other = dict(SHOW, id=9)
            history.cache_episodes(db, 7, [(1, 1), (1, 2), (2, 1)])
            history.record(db, SHOW, 1, 1, 10, True)
            history.record(db, other, 1, 1, 30, False)
            history.record(db, SHOW, 1, 2, 0, True)
            self.assertEqual(history.recent(db), [(SHOW, 2, 1, 0), (other, 1, 1, 30)])
            history.record(db, SHOW, 2, 1, 0, True)
            self.assertEqual(history.recent(db, 7), [(SHOW, 2, 1, None)])
            history.record(db, SHOW, 2, 1, 0, False)
            self.assertEqual(history.recent(db, 7), [(SHOW, 2, 1, 0)])
