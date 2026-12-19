import unittest as u
from unittest.mock import Mock, patch

from tests.helpers import SHOW


class Catalog(u.TestCase):
    def test_identity(self):
        from ser_cli import catalog as c

        get = Mock(return_value=[{"show": SHOW}, {"show": SHOW}])
        self.assertEqual(c.shows("A & B", get), [SHOW])
        self.assertTrue(get.call_args.args[0].endswith("?q=A+%26+B"))
        c.shows(None, get)
        self.assertTrue(get.call_args.args[0].endswith("/schedule?country=US"))

    def test_limit(self):
        from ser_cli import catalog as c

        with patch("ser_cli.catalog.urlopen") as op:
            op.return_value.__enter__.return_value.read.return_value = b"x" * 4000001
            with self.assertRaisesRegex(ValueError, "too large"):
                c.fetch("https://example.invalid")
            op.return_value.__enter__.return_value.read.assert_called_once_with(4000001)


class Episodes(u.TestCase):
    def test_invalid_episode_payload_is_not_an_empty_season(self):
        from ser_cli import catalog

        for payload in (None, 42, {"error": "offline"}, "not a list"):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                catalog.episodes(7, Mock(return_value=payload))
        self.assertEqual(catalog.episodes(7, Mock(return_value=[])), [])

    def test_order(self):
        from ser_cli import catalog as c

        rows = [
            {
                "season": s,
                "number": e,
                "airstamp": t,
                "name": "Pilot",
                "summary": "<p>Story</p>",
            }
            for s, e, t in [
                (2, 1, "2020-01-02T00:00:00Z"),
                (1, None, None),
                (1, 2, "2020-01-01T00:00:00Z"),
                (1, 3, "2099-01-01T00:00:00Z"),
                (1, 4, "bad"),
            ]
        ]
        get = Mock(return_value=rows)
        self.assertEqual(
            c.episodes(7, get, 1700000000),
            [(1, 2, "Pilot", "<p>Story</p>"), (2, 1, "Pilot", "<p>Story</p>")],
        )
        get.assert_called_once_with("https://api.tvmaze.com/shows/7/episodes")
