import unittest
from unittest.mock import Mock, patch

from ser_cli import settings, sources
from ser_cli.sources import knaben as sources_knaben
from tests.helpers import H, SHOW, TITLE

HIT = dict(title=TITLE, hash=H, seeders=5, bytes=123)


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
