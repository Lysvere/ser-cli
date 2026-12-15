import unittest as u

from tests.helpers import SHOW


class Match(u.TestCase):
    def test_release_and_file_conflicts(self):
        from ser_cli.playback.files import choose
        from ser_cli.sources.matching import match

        for tags in (
            "S01E02 to 03",
            "S01E02.through.03",
            "S01E02 and 03",
            "S01E02 Episode 03",
            "S01E02.Ep03",
            "S01E02 Season 2",
            "S01 Episode 03",
            "S01E02.Sample1",
            "S01E02.Samples",
            "S01E02.1920x1080.1x03",
        ):
            label = "North Pier " + tags
            with self.subTest(release=label):
                self.assertIsNone(match(label, SHOW, 1, 2))
            with self.subTest(file=label), self.assertRaises(ValueError):
                choose([label + ".mkv"], 1, 2, "episode")

    def test_dimensions_and_codecs_are_not_episode_tags(self):
        from ser_cli.playback.files import choose
        from ser_cli.sources.matching import match

        for suffix in ("1920x1080", "HDR10.x265", "1080p.WEB-DL"):
            label = "North Pier S01E02." + suffix
            with self.subTest(release=label):
                self.assertEqual(match(label, SHOW, 1, 2), "episode")
            with self.subTest(file=label):
                self.assertEqual(choose([label + ".mkv"], 1, 2, "pack"), 0)

    def test_exact(self):
        from ser_cli.sources.matching import match

        for label in ["North.Pier.S01E02.1080p", "North Pier 2020 S1E2"]:
            self.assertEqual(match(label, SHOW, 1, 2), "episode")
        self.assertEqual(match("North.Pier.S01.COMPLETE", SHOW, 1, 2), "pack")
        for label in [
            "North.Pier.S01E020",
            "North.Pier.S02E02",
            "North.Pier.UK.S01E02",
            "North.Pier.2018.S01E02",
            "North.Pier.S01E02E03",
            "North.Pier.S01E02-03",
            "North.Pier.S01E02.sample",
            "North.Pier.S01.E03",
        ]:
            self.assertIsNone(match(label, SHOW, 1, 2), label)

    def test_range_before_underscore(self):
        from ser_cli.sources.matching import match

        self.assertIsNone(match("North.Pier.S01E02-03_1080p", SHOW, 1, 2))
        self.assertEqual(match("North.Pier.S01E02_1080p", SHOW, 1, 2), "episode")

    def test_conflicts(self):
        from ser_cli.sources.matching import match

        for tags in [
            "S01E02.S02E03",
            "S01-S02",
            "S01E02.S02",
            "S01.S01E03",
            "S01E02.1x03",
            "S01E02.E03E04",
            "S01-03",
            "S01E02-03",
            "S" + "9" * 5000,
        ]:
            self.assertIsNone(match("North Pier " + tags, SHOW, 1, 2), tags)
        self.assertEqual(match("North Pier S01E02-1080p", SHOW, 1, 2), "episode")
