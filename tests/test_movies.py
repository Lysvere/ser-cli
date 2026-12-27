import json
import unittest
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from ser_cli import catalog, movies


def results(*ids):
    return {"query": {"search": [{"title": key} for key in ids]}}


def claim(value):
    return {"mainsnak": {"datavalue": {"value": value}}}


def film(key="Q1", title="Dune", year=2021, kind="Q11424"):
    return {
        "id": key,
        "labels": {"mul": {"value": title}},
        "descriptions": {"en": {"value": "A film"}},
        "claims": {
            "P31": [claim({"id": kind})],
            "P577": [claim({"time": f"+{year}-12-01T00:00:00Z", "precision": 11})],
            "P345": [claim("tt1234567")],
        },
        "sitelinks": {"enwiki": {"title": f"{title} ({year} film)"}},
    }


def preview(key="Q1", title="Dune (2021 film)"):
    return {
        "query": {
            "pages": [
                {
                    "title": title,
                    "pageprops": {"wikibase_item": key},
                    "extract": "A desert story.",
                }
            ]
        }
    }


class Movies(unittest.TestCase):
    def test_films_only_exact_titles_first_and_verified_article(self):
        other = film("Q3", "Dune World")
        old = film("Q2", year=1984)
        old["labels"] = {"en": {"value": "Dune"}}
        item = film()
        item["aliases"] = {"en": [{"value": "Dune: Part One"}]}
        entities = {
            "Q1": item,
            "Q2": old,
            "Q3": other,
            "Q4": film("Q4", kind="Q5398426"),
        }
        get = Mock(
            side_effect=[
                results("Q3", "Q2", "Q1", "Q4", "Q1"),
                {"entities": entities},
                preview(),
            ]
        )
        rows = movies.search("dune", get)
        self.assertEqual([r["id"] for r in rows], ["Q1", "Q2", "Q3"])
        self.assertEqual([r["premiered"] for r in rows], ["2021", "1984", "2021"])
        self.assertEqual(rows[0]["summary"], "A desert story.")
        self.assertIn("Dune_(2021_film)", rows[0]["article"])
        self.assertEqual(rows[0]["aliases"], ["Dune: Part One"])
        self.assertEqual(rows[0]["externals"]["imdb"], "tt1234567")
        self.assertEqual(rows[1]["summary"], "A film")
        self.assertTrue(movies.is_movie(rows[0]))
        self.assertEqual(get.call_count, 3)
        request = parse_qs(urlsplit(get.call_args_list[0].args[0]).query)
        self.assertIn("P31=Q20650540", request["srsearch"][0])

    def test_missing_mismatched_and_failed_previews(self):
        for reply in (preview("Q2"), preview(title="Wrong"), OSError(), {"error": {}}):
            anime = film(kind="Q20650540")
            anime["claims"]["P577"] = [{}, claim({"time": "unknown"})]
            del anime["claims"]["P345"]
            get = Mock(side_effect=[results("Q1"), {"entities": {"Q1": anime}}, reply])
            row = movies.search("Spirited Away", get)[0]
            self.assertEqual(row["summary"], "A film")
            self.assertNotIn("article", row)
            self.assertFalse(row.get("premiered"))

    def test_refresh_by_id_with_no_article(self):
        data = film()
        data.pop("sitelinks")
        data["claims"]["P577"] += [claim({"time": "+1984-01-01T00:00:00Z"})]
        get = Mock(return_value={"entities": {"Q1": data}})
        row = movies.details("Q1", get)
        self.assertEqual(row["premiered"], "1984")
        get.assert_called_once()
        self.assertIn("ids=Q1", get.call_args.args[0])
        with self.assertRaises(ValueError):
            movies.details("Q2", get)

    def test_empty_throttled_and_invalid(self):
        for payload in (
            None,
            [],
            {"error": {"code": "ratelimited"}},
            {"query": {"search": None}},
        ):
            with self.assertRaises(ValueError):
                movies.search("x", Mock(return_value=payload))
        self.assertEqual(movies.search("x", Mock(return_value=results())), [])
        self.assertEqual(movies.search("   ", Mock(side_effect=AssertionError())), [])
        with self.assertRaises(ValueError):
            movies.search("x", Mock(side_effect=[results("Q1"), {"entities": None}]))

    def test_movie_cache_and_tvmaze_do_not_mix(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict("os.environ", XDG_CACHE_HOME=root))
        replies = [results("Q1"), {"entities": {"Q1": film()}}, preview(), []]
        with patch.object(
            catalog,
            "urlopen",
            side_effect=[
                *(BytesIO(json.dumps(x).encode()) for x in replies),
                OSError(),
                OSError(),
                OSError(),
            ],
        ) as op:
            with patch.object(catalog, "time", return_value=100):
                first = movies.search("Dune")
                self.assertIn(
                    "github.com", op.call_args.args[0].get_header("User-agent")
                )
                self.assertEqual(movies.search("Dune"), first)
                self.assertEqual(catalog.shows("Dune"), [])
                catalog.refresh()
                self.assertEqual(movies.search("Dune"), first)
                self.assertTrue(catalog.stale())
            with (
                patch.object(catalog, "time", return_value=1000000),
                self.assertRaises(OSError),
            ):
                movies.search("Dune")
            catalog.clear()
            with self.assertRaises(OSError):
                movies.search("Dune")
