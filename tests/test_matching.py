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


class MovieMatch(u.TestCase):
    def test_title_boundary_year_and_episode_conflicts(self):
        from ser_cli.sources.matching import movie_match
        from tests.helpers import MOVIE

        film = dict(MOVIE, name="Dune", premiered="2021", aliases=["Dune: Part One"])
        for title in (
            "Dune.2021.1080p",
            "Dune (2021) 1920x1080 x265",
            "Dune.Part.One.2021.4K",
        ):
            self.assertEqual(movie_match(title, film), "verified", title)
        for title in (
            "Dune",
            "Dune.1080p.WEB-DL",
            "Dune.Extended.Cut.720p",
            "Dune HDR10 x265",
        ):
            self.assertEqual(movie_match(title, film), "uncertain", title)
        for title in (
            "Dune.1984.1080p",
            "Dune II 2021",
            "Dune.Part.Two.2024",
            "Dune.Part.Two.1080p",
            "Dune 2",
            "Dune World 2021",
            "Dune.2021.S01E02",
            "Dune.2021.Sample",
            "Dune.2021.1080p.Trailer",
            "Dune 2021 1984",
            "Dune.2021.Collection",
            "Dune.S01",
            "Dune.1x02",
            "Other.2021",
        ):
            self.assertIsNone(movie_match(title, film), title)

    def test_file_extensions_and_metadata_inside_aliases(self):
        from ser_cli.sources.matching import movie_match
        from tests.helpers import MOVIE

        movie = dict(
            MOVIE,
            aliases=[
                "North Pier (2020)",
                "North Pier 1998",
                "Pier 1998",
                "North Pier S01E01",
            ],
        )
        for title in (
            "North.Pier.2020.mkv",
            "North Pier (2020) 720p",
            "North Pier.2020.MP4",
        ):
            self.assertEqual(movie_match(title, movie), "verified", title)
        self.assertEqual(movie_match("North.Pier.webm", movie), "uncertain")
        for title in (
            "North Pier 1998",
            "Pier 1998",
            "North Pier 1998 2020",
            "North Pier S01E01 2020",
            "North Pier 2020 1080p Behind the Scenes",
            "North Pier 2020 1080p Part 2",
            "North Pier 2020 1080p Deleted Scenes",
        ):
            self.assertIsNone(movie_match(title, movie), title)
        self.assertEqual(
            movie_match(
                "1917.2019.1080p",
                dict(MOVIE, name="1917", aliases=["1917 (2019)"], premiered="2019"),
            ),
            "verified",
        )
        self.assertEqual(
            movie_match(
                "Blade.Runner.2049.2017.mp4",
                dict(MOVIE, name="Blade Runner 2049", premiered="2017"),
            ),
            "verified",
        )

    def test_numeric_title_and_missing_catalog_year(self):
        from ser_cli.sources.matching import movie_match
        from tests.helpers import MOVIE

        movie = dict(MOVIE, name="1917", premiered="2019")
        self.assertEqual(movie_match("1917.2019.1080p", movie), "verified")
        self.assertEqual(movie_match("1917.1080p", movie), "uncertain")
        self.assertIsNone(movie_match("1917.2023.HD", movie))
        self.assertEqual(
            movie_match("1917.2019.1080p", dict(movie, premiered="")), "uncertain"
        )


class MovieFiles(u.TestCase):
    def test_movie_feature_with_companions(self):
        from ser_cli.playback.files import choose_movie
        from tests.helpers import MOVIE

        for name in ("North.Pier.2020.1080p.mp4", "North Pier.mkv", "video.mkv"):
            files = [
                "North Pier 2020/Extras/Interview.mkv",
                "North Pier 2020/" + name,
                "North Pier 2020/North Pier.trailer.mp4",
                "sample.mp4",
                "english.srt",
            ]
            self.assertEqual(choose_movie(files, MOVIE), 1)
        self.assertEqual(
            choose_movie(
                ["1917.2019/1917.2019.1080p.mkv"],
                dict(MOVIE, name="1917", premiered="2019"),
            ),
            0,
        )

    def test_extras_only_and_archives_explain_missing_feature(self):
        from ser_cli.playback.files import choose_movie
        from tests.helpers import MOVIE

        for paths in (
            ["North.Pier.2020.rar", "North.srt"],
            ["sample.mkv"],
            ["North Pier 2020.1080p.Behind.the.Scenes.mp4"],
        ):
            with (
                self.subTest(paths=paths),
                self.assertRaisesRegex(ValueError, "no supported movie"),
            ):
                choose_movie(paths, MOVIE)
        with self.assertRaisesRegex(ValueError, "multiple"):
            choose_movie(["North Pier 2020.mp4", "North Pier 2020.Extended.mkv"], MOVIE)

    def test_ambiguous_unsafe_or_conflicting_paths(self):
        from ser_cli.playback.files import choose_movie
        from tests.helpers import MOVIE

        for paths in (
            ["North Pier.2020.mkv", "North Pier 2020 Extended.mkv"],
            ["North Pier.2020.mkv", "../bad.nfo"],
            ["North Pier.2020/North.Pier.1998.mp4"],
            ["North Pier.1998/North.Pier.mp4"],
            ["North Pier 2020/Other Film.2020.mp4"],
            ["Season 2/North Pier.2020.mp4"],
            ["North Pier.S01E02.mkv"],
            ["North Pier 2020/sample.mkv"],
            ["North Pier 2020.rar"],
            ["/North Pier.2020.mp4"],
        ):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                choose_movie(paths, MOVIE)
