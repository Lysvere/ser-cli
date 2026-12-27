import unittest
from unittest.mock import Mock, patch

from ser_cli import settings, sources
from ser_cli.sources import knaben as sources_knaben
from tests.helpers import SHOW, TITLE, H

HIT = {"title": TITLE, "hash": H, "seeders": 5, "bytes": 123}


class IndexTests(unittest.TestCase):
    def test_knaben_pages_and_partial_timeout(self):
        get = Mock(side_effect=[{"hits": [HIT] * 150}, TimeoutError()])
        with (
            patch.object(settings, "current", settings.Settings(("knaben",))),
            patch.object(
                sources,
                "knaben",
                side_effect=lambda *args: sources_knaben(*args, get=get),
            ),
        ):
            rows, errors = sources.search(SHOW, 1, 2)
        self.assertEqual(errors, ["Knaben"])
        self.assertEqual([r.key for r in rows], [H])
        self.assertIn("f=150", get.call_args.args[0])

    def test_knaben_invalid_and_empty(self):
        for data in [None, {}, {"hits": [dict(HIT, hash="bad")]}]:
            with self.assertRaises(ValueError):
                list(sources.knaben(SHOW, 1, 2, Mock(return_value=data)))
        self.assertEqual(
            list(sources.knaben(SHOW, 1, 2, Mock(return_value={"hits": []}))), []
        )

    def test_csv_cursor_and_duplicates_across_indexes(self):
        row = {"name": TITLE, "infohash": H, "seeders": 10, "size_bytes": 123}
        get = Mock(side_effect=[{"torrents": [row], "next": 42}, {"torrents": []}])
        rows, errors = sources.search(
            SHOW,
            1,
            2,
            {
                "Knaben": lambda *args: sources.knaben(
                    *args, Mock(return_value={"hits": [HIT]})
                ),
                "Torrents.csv": lambda *args: sources.torrentscsv(*args, get),
                "Bay": Mock(side_effect=TimeoutError()),
            },
        )
        self.assertEqual(errors, ["Bay"])
        self.assertEqual([(r.source, r.seeds) for r in rows], [("Torrents.csv", 10)])
        self.assertIn("after=42", get.call_args.args[0])

    def test_csv_invalid_pages(self):
        for data in [None, {}, {"torrents": [{}]}]:
            with self.assertRaises(ValueError):
                list(sources.torrentscsv(SHOW, 1, 2, Mock(return_value=data)))


class MovieIndexes(unittest.TestCase):
    def test_movies_use_only_enabled_movie_providers(self):
        from tests.helpers import MOVIE

        with (
            patch("ser_cli.sources.eztv") as ez,
            patch("ser_cli.sources.bay", return_value=[]) as bay,
        ):
            for enabled in ((), ("eztv",)):
                with (
                    patch.object(settings, "current", settings.Settings(enabled)),
                    self.assertRaisesRegex(ValueError, "Settings"),
                ):
                    sources.search(MOVIE)
            bay.assert_not_called()
            with patch.object(settings, "current", settings.Settings(("eztv", "bay"))):
                self.assertEqual(sources.search(MOVIE), ([], []))
            bay.assert_called_once_with(MOVIE, None, None)
            ez.assert_not_called()

    def test_movie_queries_dedup_and_confidence(self):
        from urllib.parse import parse_qs, urlsplit

        from tests.helpers import BAY, MOVIE

        missing = "North.Pier.1080p"
        dated = "North.Pier.2020.720p"
        uncertain = dict(BAY, name=missing, info_hash="b" * 40, seeders=60)
        bay = Mock(
            return_value=[
                dict(BAY, name=missing),
                uncertain,
                dict(uncertain, episode=1, info_hash="c" * 40),
                dict(uncertain, name="North.Pier.2019", info_hash="d" * 40),
            ]
        )
        knaben = Mock(return_value={"hits": [dict(HIT, title=dated)]})
        csv = Mock(
            side_effect=[
                {
                    "torrents": [
                        {"name": dated, "infohash": H, "seeders": 2, "size_bytes": 123}
                    ],
                    "next": 42,
                },
                TimeoutError(),
            ]
        )
        rows, failed = sources.search(
            MOVIE,
            providers={
                "Bay": lambda *a: sources.bay(*a, get=bay),
                "Knaben": lambda *a: sources.knaben(*a, get=knaben),
                "Torrents.csv": lambda *a: sources.torrentscsv(*a, get=csv),
            },
        )
        self.assertEqual(failed, ["Torrents.csv"])
        self.assertEqual(
            [(r.source, r.kind, r.uncertain, r.seeds) for r in rows],
            [("Knaben", "movie", False, 5), ("Bay", "movie", True, 60)],
        )
        for get in (bay, knaben, csv):
            self.assertEqual(
                parse_qs(urlsplit(get.call_args.args[0]).query)["q"], ["North Pier"]
            )

    def test_uncertain_remains_last_under_preferences_and_each_sort(self):
        from dataclasses import replace

        from ser_cli import menu, preferences, ui

        verified = sources.Release("Bay", "North Pier 2020", H, 1, 2000, 720, "movie")
        unknown = replace(
            verified,
            key="b" * 40,
            title="North Pier 1080p",
            height=1080,
            seeds=60,
            size=10,
            uncertain=True,
        )
        with patch.object(
            settings, "current", settings.Settings(quality=1080, min_seeds=40)
        ):
            self.assertEqual(preferences.rank([unknown, verified]), [verified, unknown])
        labels = list(map(ui.release_label, [verified, unknown]))
        self.assertIn("Uncertain", labels[1].text)
        self.assertEqual(labels[1].filename, unknown.title)
        for mode in range(3):
            self.assertEqual([i for i, _ in menu.ordered(labels, mode)], [0, 1])
