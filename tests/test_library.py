import json
import unittest as u
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import catalog, history, library
from tests.helpers import SHOW

EPS = [(1, 1, "Pilot", None), (1, 2, "Second", None)]


class History(u.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "db"
        self.db = self.enterContext(closing(history.open_database(self.path)))

    def test_season_preserves_partial_and_completion_unless_reset(self):
        db = self.db
        history.record(db, SHOW, 1, 1, 41, False)
        history.record(db, SHOW, 1, 2, 90, True)
        history.record(db, SHOW, 2, 1, 30, False)
        history.set_season(db, SHOW, EPS, True)
        self.assertEqual(history.season_progress(db, 7, 1), {1: True, 2: True})
        history.toggle_watched(db, SHOW, 1, 1)
        history.toggle_watched(db, SHOW, 1, 2)
        self.assertEqual(history.position(db, 7, 1, 1), 41)
        self.assertEqual(history.position(db, 7, 1, 2), 0)
        history.set_season(db, SHOW, EPS, True)
        history.set_season(db, SHOW, EPS, False)
        self.assertEqual(history.season_progress(db, 7, 1), {})
        self.assertEqual(history.recent(db), [(SHOW, 2, 1, 30)])
        history.reset_episode(db, 7, 2, 1)
        self.assertEqual(history.recent(db), [])

    def test_hide_only_removes_from_continue_until_next_watch(self):
        db = self.db
        history.record(db, SHOW, 1, 1, 40, False)
        history.hide(db, 7)
        with closing(history.open_database(self.path)) as reopened:
            history.save_selection(reopened, 7, 1, 2)
            self.assertEqual(history.recent(reopened), [])
            self.assertEqual(history.position(reopened, 7, 1, 1), 40)
            history.record(reopened, SHOW, 1, 1, 51, False)
        self.assertEqual(history.recent(db), [(SHOW, 1, 1, 51)])

    def test_search_mru_is_bounded_deduplicated_and_can_be_disabled(self):
        db = self.db
        for term in ("Lost", "Straße", "Dark", " STRASSE ", "  ", "Twin Peaks"):
            history.add_search(db, term, 3)
        with closing(history.open_database(self.path)) as reopened:
            self.assertEqual(
                history.searches(reopened, 10), ["Twin Peaks", "STRASSE", "Dark"]
            )
            self.assertEqual(history.searches(reopened, 1), ["Twin Peaks"])
            history.delete_search(reopened, "straße")
        self.assertEqual(history.searches(db, 3), ["Twin Peaks", "Dark"])
        history.trim_searches(db, 1)
        self.assertEqual(history.searches(db, 3), ["Twin Peaks"])
        history.add_search(db, "Off", 0)
        self.assertEqual(history.searches(db, 3), [])
        history.add_search(db, "Dark", 2)
        history.trim_searches(db, 0)
        self.assertEqual(history.searches(db, 2), [])

    def test_clear_history_keeps_watchlist_and_searches(self):
        db = self.db
        other = dict(SHOW, id=9, status="Running")
        self.assertTrue(library.toggle(db, SHOW))
        self.assertTrue(library.toggle(db, other))
        self.assertTrue(library.contains(db, 7))
        history.add_search(db, "Pier", 5)
        history.record(db, SHOW, 1, 1, 40, False)
        history.save_selection(db, 7, 1, 1)
        history.clear_history(db)
        with closing(history.open_database(self.path)) as reopened:
            self.assertEqual(history.recent(reopened), [])
            self.assertIsNone(history.last_selection(reopened, 7))
            self.assertEqual(history.searches(reopened, 5), ["Pier"])
            self.assertEqual(library.watchlist(reopened), [other, SHOW])
            self.assertFalse(library.toggle(reopened, SHOW))
        self.assertFalse(library.contains(db, 7))
        self.assertEqual(library.watchlist(db), [other])

    def test_describe_requires_every_episode_for_completion_and_never_fetches(self):
        db = self.db
        running = dict(SHOW, status="Running")
        ended = dict(SHOW, status="Ended")
        with patch.object(catalog, "urlopen", side_effect=AssertionError("network")):
            library.observe(db, running, EPS)
            self.assertIn("Running", library.describe(db, running))
            history.record(db, running, 1, 2, 20, True)
            self.assertNotIn("Caught up", library.describe(db, running))
            history.record(db, running, 1, 1, 41, False)
            self.assertNotIn("Caught up", library.describe(db, running))
            history.toggle_watched(db, running, 1, 1)
            self.assertIn("Caught up", library.describe(db, running))
            library.observe(db, ended, EPS)
            self.assertIn("Completed", library.describe(db, ended))
            history.reset_episode(db, 7, 1, 2)
            self.assertNotIn("Completed", library.describe(db, ended))
            self.assertEqual(library.describe(db, ended), "Ended")

    def test_refresh_tracks_new_across_sessions_without_acknowledging(self):
        db = self.db
        show = dict(SHOW, status="Running")
        library.toggle(db, show)
        old = [{"season": 1, "number": 1, "airstamp": "2020-01-01T00:00:00Z"}]
        updated = old + [
            {"season": 1, "number": 2, "airstamp": "2021-01-01T00:00:00Z"},
            {"season": 1, "number": 3, "airstamp": "2099-01-01T00:00:00Z"},
        ]
        with (
            patch.dict("os.environ", XDG_CACHE_HOME=str(self.path.parent)),
            patch.object(
                catalog,
                "urlopen",
                side_effect=[
                    BytesIO(json.dumps(old).encode()),
                    BytesIO(json.dumps(updated).encode()),
                    OSError("offline"),
                ],
            ),
        ):
            library.refresh(db, show)
            self.assertNotIn("NEW", library.describe(db, show))
            history.record(db, show, 1, 1, 90, True)
            with closing(history.open_database(self.path)) as reopened:
                library.refresh(reopened, show)
                self.assertEqual(history.recent(reopened), [(show, 1, 2, 0)])
            label = library.describe(db, show)
            self.assertIn("NEW", label)
            self.assertIn("2099-01-01", label)
            library.refresh(db, show)
            self.assertTrue(catalog.stale())
            self.assertEqual(library.describe(db, show), label)
            library.observe(db, show, catalog.episodes(7))
            self.assertNotIn("NEW", library.describe(db, show))
            self.assertIn("2099-01-01", library.describe(db, show))
            self.assertEqual(history.season_progress(db, 7, 1), {1: True})

    def test_refresh_compares_against_legacy_release_list_even_after_restart(self):
        history.cache_episodes(self.db, 7, EPS[:1])
        with closing(history.open_database(self.path)) as reopened:
            with patch.object(catalog, "episodes", return_value=EPS):
                library.refresh(reopened, SHOW)
            self.assertIn("NEW", library.describe(reopened, SHOW))
            library.observe(reopened, SHOW, EPS)
        self.assertNotIn("NEW", library.describe(self.db, SHOW))

    def test_manual_refresh_updates_ended_watchlist_status_with_one_lookup(self):
        db = self.db
        show = dict(SHOW, status="Running")
        library.toggle(db, show)
        history.record(db, show, 1, 1, 60, True)
        ended = dict(SHOW, status="Ended")
        embedded = dict(
            ended,
            _embedded={
                "episodes": [
                    {
                        "season": 1,
                        "number": 1,
                        "airstamp": "2020-01-01T00:00:00Z",
                        "name": "Pilot",
                    }
                ]
            },
        )
        with (
            patch.dict("os.environ", XDG_CACHE_HOME=str(self.path.parent)),
            patch.object(
                catalog, "urlopen", side_effect=[BytesIO(json.dumps(embedded).encode())]
            ) as op,
        ):
            library.refresh(db, show)
            self.assertEqual(
                op.call_args.args[0].full_url,
                "https://api.tvmaze.com/shows/7?embed=episodes",
            )
            self.assertEqual(library.watchlist(db), [ended])
            self.assertIn("Completed", library.describe(db, show))
            self.assertEqual(catalog.episodes(7), EPS[:1])


class Catalog(u.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", XDG_CACHE_HOME=str(self.root)))
        self.http = self.enterContext(patch.object(catalog, "urlopen"))

    def test_cache_manual_refresh_fallback_and_recovery(self):
        self.http.side_effect = [
            BytesIO(json.dumps([{"show": SHOW}]).encode()),
            OSError("offline"),
            BytesIO(b"[]"),
            OSError("offline"),
        ]
        marker = self.root / "ser-cli" / "metadata" / "keep.info"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(b"keep")
        self.assertEqual(catalog.shows("Pier"), [SHOW])
        self.assertEqual(catalog.shows("Pier"), [SHOW])
        self.assertFalse(catalog.stale())
        catalog.refresh()
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertEqual(catalog.shows("Pier"), [SHOW])
        self.assertTrue(catalog.stale())
        self.assertEqual(catalog.shows("Pier"), [])
        self.assertFalse(catalog.stale())
        with self.assertRaisesRegex(OSError, "offline"):
            catalog.shows("another")

    def test_cache_expires_and_rejects_malformed_responses(self):
        self.http.side_effect = [BytesIO(b"[]"), BytesIO(b"{}"), OSError("offline")]
        with patch.object(catalog, "time", return_value=100):
            self.assertEqual(catalog.episodes(7), [])
        with patch.object(catalog, "time", return_value=3700):
            self.assertEqual(catalog.episodes(7), [])
            self.assertTrue(catalog.stale())
        with patch.object(catalog, "time", return_value=1000000):
            with self.assertRaisesRegex(OSError, "offline"):
                catalog.episodes(7)
            self.assertFalse(catalog.stale())

    def test_cache_evicts_oldest_by_size_and_count(self):
        self.http.side_effect = [
            BytesIO(b"[]"),
            BytesIO(b"[]"),
            BytesIO(b"[]"),
            OSError("evicted"),
            BytesIO(b'["oversize"]'),
            OSError("uncached"),
        ]
        with (
            patch.object(catalog, "MAX_ENTRIES", 2),
            patch.object(catalog, "MAX_BYTES", 6),
        ):
            for query in ("a", "b", "c"):
                catalog.shows(query)
            with self.assertRaisesRegex(OSError, "evicted"):
                catalog.shows("a")
            self.assertEqual(catalog.shows("b"), [])
            catalog.shows("d")
            with self.assertRaisesRegex(OSError, "uncached"):
                catalog.shows("d")
            self.assertEqual(catalog.shows("c"), [])

    def test_injected_get_and_source_urls_do_not_use_disk(self):
        self.http.side_effect = [BytesIO(b"[]"), BytesIO(b"[1]")]
        for expected in ([], [1]):
            self.assertEqual(catalog.fetch("https://example.invalid"), expected)
        self.assertEqual(catalog.shows("Pier", lambda url: [{"show": SHOW}]), [SHOW])
        self.assertEqual(catalog.shows("Pier", lambda url: []), [])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_schedule_rechecks_airtime_on_cache_hits_and_keeps_local_date(self):
        rows = [
            {"season": 1, "number": 3, "airstamp": "2024-01-09T12:00:00Z"},
            {"season": 1, "number": 0, "airstamp": "2024-01-01T01:00:00Z"},
            {"season": 1, "number": 4, "airstamp": "2024-01-01T02:00:00"},
            {
                "season": 1,
                "number": 2,
                "airstamp": "2024-01-02T02:00:00Z",
                "airdate": "2024-01-01",
            },
            {
                "season": 1,
                "number": 1,
                "airstamp": "2024-01-01T00:00:00Z",
                "name": "Pilot",
            },
        ]
        self.http.side_effect = [BytesIO(json.dumps(rows).encode())]
        first = catalog.episodes(7, now=1704067200)
        self.assertEqual(first, EPS[:1])
        self.assertEqual(first.next_air, "2024-01-01")
        second = catalog.episodes(7, now=1704240000)
        self.assertEqual(second, [EPS[0], (1, 2, "Untitled", None)])
        self.assertEqual(second.next_air, "2024-01-09")

    def test_clear_removes_even_offline_copies_but_not_metadata(self):
        self.http.side_effect = [BytesIO(b"[]"), OSError("offline")]
        catalog.shows(None)
        route = self.root / "ser-cli" / "dht.bin"
        route.write_bytes(b"keep")
        catalog.clear()
        self.assertEqual(route.read_bytes(), b"keep")
        with self.assertRaisesRegex(OSError, "offline"):
            catalog.shows(None)


class MovieLibrary(u.TestCase):
    def setUp(self):
        import sqlite3

        from tests.helpers import MOVIE

        self.movie = MOVIE
        self.path = Path(self.enterContext(TemporaryDirectory())) / "old.db"
        with closing(sqlite3.connect(self.path)) as old, old:
            old.execute(
                "CREATE TABLE watch(id INTEGER, s INTEGER, e INTEGER, show TEXT, pos INTEGER, done INTEGER, UNIQUE(id,s,e))"
            )
            old.execute("CREATE TABLE watchlist(id INTEGER UNIQUE, show TEXT)")
            old.execute("INSERT INTO watch VALUES (7,1,2,?,35,0)", (json.dumps(SHOW),))
            old.execute("INSERT INTO watchlist VALUES (7,?)", (json.dumps(SHOW),))
        self.db = self.enterContext(closing(history.open_database(self.path)))

    def test_legacy_library_mixed_order_and_reopen(self):
        db = self.db
        other = dict(SHOW, id=9)
        self.assertTrue(library.toggle(db, self.movie))
        self.assertTrue(library.toggle(db, other))
        history.record_movie(db, self.movie, 42, False)
        history.record(db, SHOW, 1, 3, 10, False)
        history.record(db, other, 1, 1, 30, False)
        with closing(history.open_database(self.path)) as reopened:
            self.assertEqual(library.watchlist(reopened), [other, self.movie, SHOW])
            self.assertEqual(
                [row[0] for row in history.recent(reopened)], [other, SHOW, self.movie]
            )
            history.reset_episode(reopened, 7, 1, 3)
            self.assertEqual(
                history.recent(reopened),
                [(other, 1, 1, 30), (self.movie, None, None, 42), (SHOW, 1, 2, 35)],
            )
            self.assertEqual(history.recent(reopened, 7), [(SHOW, 1, 2, 35)])
            history.clear_history(reopened)
            self.assertEqual(history.recent(reopened), [])
            self.assertEqual(history.movie_status(reopened, "Q7"), (0, 0))
            self.assertEqual(library.watchlist(reopened), [other, self.movie, SHOW])
            self.assertFalse(library.toggle(reopened, self.movie))
            self.assertTrue(library.contains(reopened, 7))
            self.assertFalse(library.contains(reopened, "Q7"))

    def test_hide_mark_reset_and_rewatch(self):
        db = self.db
        history.record_movie(db, self.movie, 40, False)
        history.hide(db, "Q7")
        self.assertEqual(history.recent(db), [(SHOW, 1, 2, 35)])
        self.assertEqual(history.movie_status(db, "Q7"), (40, 0))
        history.record_movie(db, self.movie, 50, False)
        self.assertEqual(history.recent(db)[0][-1], 50)
        history.toggle_movie(db, self.movie)
        self.assertEqual(history.recent(db), [(SHOW, 1, 2, 35)])
        with closing(history.open_database(self.path)) as reopened:
            history.toggle_movie(reopened, self.movie)
            self.assertEqual(history.movie_status(reopened, "Q7"), (50, 0))
            history.record_movie(reopened, self.movie, 99, True)
            history.toggle_movie(reopened, self.movie)
            self.assertEqual(history.movie_status(reopened, "Q7"), (0, 0))
            history.record_movie(reopened, self.movie, 13, False)
            history.reset_movie(reopened, "Q7")
            self.assertEqual(history.recent(reopened), [(SHOW, 1, 2, 35)])

    def test_refresh_keeps_order_and_excerpt_out_of_history(self):
        db = self.db
        movie = dict(
            self.movie, article="https://en.wikipedia.org/wiki/X", summary="excerpt"
        )
        history.record_movie(db, movie, 35, False)
        library.toggle(db, movie)
        library.toggle(db, dict(SHOW, id=19))
        self.assertEqual(library.watchlist(db)[1], self.movie)
        self.assertEqual(history.recent(db)[0][0], self.movie)
        with patch(
            "ser_cli.movies.details", return_value=dict(movie, name="Updated")
        ) as get:
            library.refresh(db, movie)
        get.assert_called_once_with("Q7", force=True)
        self.assertEqual(library.watchlist(db)[1]["name"], "Updated")
        self.assertEqual(history.recent(db)[0][0]["name"], "Updated")
        self.assertEqual(history.movie_status(db, "Q7"), (35, 0))
