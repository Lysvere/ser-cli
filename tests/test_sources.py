import unittest as u
from unittest.mock import Mock, patch

from tests.helpers import BAY, EZ, SHOW, TITLE, H


class Providers(u.TestCase):
    def test_eztv_short_page_without_matches(self):
        from ser_cli import sources as p

        page = {"torrents": [dict(EZ, episode="3")], "torrents_count": 101}
        with self.assertRaises(ValueError) as caught:
            p.eztv(SHOW, 1, 2, lambda _: page)
        self.assertNotIsInstance(caught.exception, p.PartialResults)

    def test_eztv_short_page_preserves_matches(self):
        from ser_cli import sources as p

        page = {"torrents": [EZ], "torrents_count": 101}
        with self.assertRaises(p.PartialResults) as caught:
            p.eztv(SHOW, 1, 2, lambda _: page)
        self.assertEqual([r.key for r in caught.exception.rows], [H])
        get = Mock(side_effect=[{"torrents": [EZ] * 100, "torrents_count": 101}, page])
        self.assertEqual(len(p.eztv(SHOW, 1, 2, get)), 101)

    def test_projection(self):
        from ser_cli import sources as p

        get = Mock(return_value={"torrents": [EZ, {}, None, dict(EZ, hash="bad")]})
        rows = p.eztv(SHOW, 1, 2, get)
        self.assertEqual([(x.key, x.height, x.seeds) for x in rows], [(H, 1080, 8)])
        self.assertIn("imdb_id=123&", get.call_args.args[0])
        get.return_value = [BAY, dict(BAY, info_hash="0" * 40), dict(BAY, seeders="?")]
        self.assertEqual([x.seeds for x in p.bay(SHOW, 1, 2, get)], [12])
        self.assertIn("North%20Pier%20S01", get.call_args.args[0])
        self.assertEqual(p.eztv(dict(SHOW, externals={}), 1, 2, get), [])
        with self.assertRaises(ValueError):
            p.bay(SHOW, 1, 2, lambda url: {"error": "denied"})

    def test_empty_vs_invalid(self):
        from ser_cli import sources as p

        sentinel = {"name": "No results returned", "info_hash": "0" * 40, "id": "0"}
        for rows in [[], [sentinel], [dict(BAY, name="Other.S01E02")]]:
            self.assertEqual(p.bay(SHOW, 1, 2, Mock(return_value=rows)), [])
        for rows in [
            [None, {}],
            [dict(BAY, name=TITLE + " " * 600)],
            [dict(BAY, size="9" * 400)],
            [dict(BAY, seeders=10**100)],
            [dict(BAY, size=True)],
            [dict(BAY, seeders=2.5)],
        ]:
            with self.assertRaises(ValueError):
                p.bay(SHOW, 1, 2, Mock(return_value=rows))
        self.assertEqual(p.eztv(SHOW, 1, 2, lambda _: {"torrents_count": 0}), [])
        with self.assertRaises(ValueError):
            p.eztv(SHOW, 1, 2, lambda _: {"torrents": [{}]})

    def test_metadata_conflicts(self):
        from ser_cli import sources as p

        get = Mock(
            return_value={"torrents": [dict(EZ, season="2"), dict(EZ, episode="20")]}
        )
        self.assertEqual(p.eztv(SHOW, 1, 2, get), [])

    def test_eztv_counts(self):
        from ser_cli import sources as p

        for rows, count in [
            ([], 5),
            ([EZ], 0),
            ([EZ], None),
            ([], False),
            ([EZ], -1),
            ([], "bad"),
        ]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                p.eztv(
                    SHOW,
                    1,
                    2,
                    Mock(return_value={"torrents": rows, "torrents_count": count}),
                )
        self.assertEqual(
            p.eztv(SHOW, 1, 2, lambda _: {"torrents": [], "torrents_count": "0"}), []
        )

    def test_eztv_empty_later_page(self):
        from ser_cli import sources as p

        page = {"torrents": [EZ] * 100}
        get = Mock(side_effect=[page, {"torrents": [], "torrents_count": 100}])
        self.assertEqual(len(p.eztv(SHOW, 1, 2, get)), 100)
        for first, second in [
            (page, {"torrents": [], "torrents_count": 101}),
            (dict(page, torrents_count=101), {"torrents": []}),
        ]:
            with self.assertRaises(p.PartialResults) as caught:
                p.eztv(SHOW, 1, 2, Mock(side_effect=[first, second]))
            self.assertEqual(len(caught.exception.rows), 100)

    def test_pages(self):
        from ser_cli import sources as p

        page = {"torrents": [EZ] * 100}
        get = Mock(return_value=page)
        self.assertEqual(len(p.eztv(SHOW, 1, 2, get)), 300)
        self.assertEqual(
            [c.args[0][-6:] for c in get.call_args_list], ["page=1", "page=2", "page=3"]
        )
        for failure in [TimeoutError(), {"torrents": [None]}]:
            with self.assertRaises(p.PartialResults) as caught:
                p.eztv(SHOW, 1, 2, Mock(side_effect=[page, failure]))
            self.assertEqual(len(caught.exception.rows), 100)


class Ranking(u.TestCase):
    def test_quality_and_tie_breakers(self):
        from ser_cli.sources import Release, search

        def row(key, height=1080, seeds=8, size=1000, kind="episode"):
            return Release("A", TITLE, key * 40, seeds, size, height, kind)

        expected = [
            row("c", seeds=9),
            row("a"),
            row("b"),
            row("d", size=2000),
            row("e", kind="pack"),
            row("f", 720, 20),
            row("1", 2160),
            row("2", 480),
            row("3", 0),
            row("4", seeds=0),
        ]
        self.assertEqual(
            search(SHOW, 1, 2, {"A": lambda *_: expected[::-1]}), (expected, [])
        )

    def test_partial(self):
        from dataclasses import replace

        from ser_cli.sources import Release, search

        a = Release("A", TITLE, H, 8, 1000, 1080, "episode")
        b = replace(a, key="b" * 40, seeds=0, height=2160)
        bad = Mock(side_effect=TimeoutError())
        providers = {
            "A": lambda *_: [b, a],
            "B": lambda *_: [replace(a, seeds=12)],
            "C": bad,
        }
        rows, errors = search(SHOW, 1, 2, providers)
        self.assertEqual([r.seeds for r in rows], [12, 0])
        self.assertEqual(errors, ["C"])
        self.assertEqual(search(SHOW, 1, 2, {"C": bad}), ([], ["C"]))
        self.assertEqual(search(SHOW, 1, 2, {"A": lambda *_: []}), ([], []))

    def test_opt_in(self):
        from ser_cli import settings
        from ser_cli.sources import search

        with (
            patch("ser_cli.sources.eztv", return_value=[]) as ez,
            patch("ser_cli.sources.bay", return_value=[]) as bay,
            patch.dict("os.environ", SER_CLI_PROVIDERS=""),
            patch.object(settings, "current", settings.Settings()),
        ):
            with self.assertRaisesRegex(ValueError, "SER_CLI_PROVIDERS"):
                search(SHOW, 1, 2)
            self.assertEqual(search(SHOW, 1, 2, {}), ([], []))
            ez.assert_not_called()
            bay.assert_not_called()
            settings.current = settings.Settings(("bay",))
            self.assertEqual(search(SHOW, 1, 2), ([], []))
            ez.assert_not_called()
            bay.assert_called_once_with(SHOW, 1, 2)
            settings.current = settings.Settings(("eztv", "bay"))
            search(SHOW, 1, 2)
            ez.assert_called_once_with(SHOW, 1, 2)
            self.assertEqual(bay.call_count, 2)

    def test_iterable_outage(self):
        from ser_cli.sources import Release, search

        row = Release("A", TITLE, H, 8, 1000, 1080, "episode")

        def pages(*args):
            yield row
            raise TimeoutError()

        self.assertEqual(search(SHOW, 1, 2, {"A": pages}), ([row], ["A"]))

    def test_later_outage(self):
        from ser_cli.sources import eztv, search

        get = Mock(side_effect=[{"torrents": [EZ] * 100}, TimeoutError()])
        rows, errors = search(SHOW, 1, 2, {"EZTV": lambda *args: eztv(*args, get)})
        self.assertEqual([r.key for r in rows], [H])
        self.assertEqual(errors, ["EZTV"])
