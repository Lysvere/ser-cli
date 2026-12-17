import os
import unittest
from hashlib import sha1
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import settings
from ser_cli.playback import cache, swarm


class Discovery(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, XDG_CACHE_HOME=root, XDG_CONFIG_HOME=root)
        )

    def test_metadata(self):
        raw = cache.lt.bencode(
            {b"name": b"a", b"length": 1, b"piece length": 16384, b"pieces": bytes(20)}
        )
        key = sha1(raw).hexdigest()
        cache.metadata(key, raw)
        self.assertEqual(cache.metadata(key).info_section(), raw)
        path = cache.root() / "metadata" / (key + ".info")
        os.utime(path, (0, 0))
        self.assertIsNone(cache.metadata(key))
        cache.store(path, b"broken")
        self.assertIsNone(cache.metadata(key))

    def test_routes(self):
        path = cache.root() / "dht.bin"
        cache.store(path, b"broken")
        cache.restore()
        cache.store(
            path,
            cache.lt.write_session_params_buf(cache.lt.session_params(), cache.DHT),
        )
        with patch.object(cache.lt, "session") as create:
            swarm.warm()
            self.assertIs(swarm.acquire(), create.return_value)
            self.assertTrue(create.call_args.args[0].settings["enable_dht"])

    def test_trackers(self):
        path = settings.config_path(os.environ)
        path.parent.mkdir()
        path.write_text('trackers=["udp://example.org:1234/announce"]')
        with patch.object(settings, "current", settings.load()):
            self.assertEqual(
                swarm.params("a" * 40, ".").trackers, list(settings.current.trackers)
            )

    def test_invalid_tracker_list(self):
        path = settings.config_path(os.environ)
        path.parent.mkdir()
        path.write_text("trackers=[42]")
        with self.assertRaisesRegex(ValueError, "array of strings"):
            settings.load()
