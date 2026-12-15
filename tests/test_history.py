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
            self.assertEqual(recent(db), [])
            self.assertEqual(position(db, 7, 1, 2), 0)
            db.close()
