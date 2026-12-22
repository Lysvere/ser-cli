import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import history, preferences, settings, terminal
from ser_cli.sources import Release
from tests.helpers import TITLE, H


class Preferences(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.env = {"XDG_CONFIG_HOME": root}
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.enterContext(patch.object(settings, "current", settings.Settings()))
        self.path = Path(root) / "ser-cli/config.toml"

    def test_new_keys_survive_legacy_overrides(self):
        self.path.parent.mkdir()
        self.path.write_text(
            'providers=["bay"]\ntcp_only=false\nmpv_fullscreen=true\nmpv_clean=true\n'
            'trackers=["udp://example.org:1234/announce"]\nautoplay=true\n'
            "timeout=90\nsearch_limit=0\nquality=720\nmax_size_mb=1500\nmin_seeds=5\n"
            'codec="h265"\nprefer_single=true\nsort="size"'
        )
        os.environ.update(SER_CLI_PROVIDERS="", SER_CLI_TCP_ONLY="1")
        saved = settings.load()
        self.assertEqual(
            saved,
            settings.Settings(
                (),
                True,
                True,
                True,
                ("udp://example.org:1234/announce",),
                True,
                90,
                0,
                720,
                1500,
                5,
                "h265",
                True,
                "size",
            ),
        )

    def test_invalid_types_ranges_choices_and_control_characters(self):
        self.path.parent.mkdir()
        for line in (
            "autoplay=1",
            "prefer_single=0",
            "timeout=0",
            "timeout=true",
            "timeout=999999999",
            "search_limit=-1",
            "search_limit=0.5",
            "max_size_mb=false",
            "min_seeds=-2",
            "quality=123",
            "quality=false",
            'codec="unknown"',
            'sort="title"',
            'trackers=["https://x/\\u001b"]',
        ):
            self.path.write_text(line)
            with (
                self.subTest(line=line),
                self.assertRaisesRegex(ValueError, "config.toml"),
            ):
                settings.load()

    def test_atomic_private_round_trip(self):
        saved = settings.Settings(
            ("bay",),
            False,
            True,
            False,
            ('https://example.org/announce?key="x"&lang=en',),
            autoplay=True,
            timeout=120,
            quality=2160,
            search_limit=0,
            min_seeds=15,
            max_size_mb=100,
            prefer_single=True,
            codec="av1",
            sort="seeds",
        )
        os.environ["SER_CLI_MPV_CLEAN"] = "1"
        settings.save(saved)
        self.assertEqual(settings.load(self.env), saved)
        self.assertTrue(settings.load().mpv_clean)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        before = self.path.read_bytes()
        with (
            patch("os.replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            settings.save(settings.Settings())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        with self.assertRaises(ValueError):
            settings.save(settings.Settings(trackers=("file:///etc/hosts",)))
        self.assertEqual(self.path.read_bytes(), before)

    def test_tracker_error_does_not_expose_port_or_query(self):
        self.path.parent.mkdir()
        self.path.write_text(
            'trackers=["https://example.org:secret/announce?key=secret"]'
        )
        with self.assertRaises(ValueError) as result:
            settings.load()
        self.assertNotIn("secret", str(result.exception))

    def test_save_does_not_replace_a_managed_config_symlink(self):
        self.path.parent.mkdir()
        original = self.path.with_name("managed.toml")
        original.write_text("mpv_clean=true")
        self.path.symlink_to(original)
        self.assertTrue(settings.load().mpv_clean)
        with self.assertRaisesRegex(ValueError, "symlink"):
            settings.save(settings.Settings())
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(original.read_text(), "mpv_clean=true")


class Ranked(unittest.TestCase):
    def test_each_preference_promotes_matches_and_keeps_non_matches(self):
        first = Release("Bay", TITLE + ".x264", H, 2, 600 * 2**20, 1080, "pack")
        second = Release(
            "Bay", "Show_S01E02_720p_HEVC", "b" * 40, 10, 500 * 2**20, 720, "episode"
        )
        rows = [first, second]
        for option in (
            {"quality": 720},
            {"codec": "h265"},
            {"max_size_mb": 500},
            {"min_seeds": 10},
            {"prefer_single": True},
        ):
            with (
                self.subTest(option=option),
                patch.object(settings, "current", settings.Settings(**option)),
            ):
                self.assertEqual(preferences.rank(rows), [second, first])
        self.assertEqual(rows, [first, second])
        for option in (
            {},
            {"quality": 2160, "min_seeds": 30},
            {"quality": 720, "codec": "h264"},
        ):
            with (
                self.subTest(option=option),
                patch.object(settings, "current", settings.Settings(**option)),
            ):
                self.assertEqual(preferences.rank(iter(rows)), rows)

    def test_more_matches_outrank_one_match_and_codec_requires_a_token(self):
        first = Release("Bay", "Show.notx265", H, 2, 30, 720, "pack")
        second = Release("Bay", "Show.H.265", "b" * 40, 6, 30, 1080, "episode")
        choices = settings.Settings(quality=720, codec="h265", min_seeds=5)
        with patch.object(settings, "current", choices):
            self.assertEqual(preferences.rank([first, second]), [second, first])


class Menu(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.env = {"XDG_CONFIG_HOME": root}
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.enterContext(patch.object(settings, "current", settings.Settings()))
        self.db = history.open_database(Path(root) / "history.db")
        self.addCleanup(self.db.close)

    def interact(self, *steps):
        actions = iter((*steps, None))
        screens = []

        def choose(title, labels, initial, warning="", searches=()):
            action = next(actions)
            if labels is None:
                self.assertFalse(searches)
                return action
            screens.append("\n".join([title, *map(str, labels), warning]))
            if action is None:
                return None
            for i, row in enumerate(labels):
                if row.text.startswith(action):
                    return i
            self.fail(f"Missing choice: {action} in {screens[-1]}")

        with patch.object(terminal, "_run", choose):
            preferences.open_settings(self.db)
        self.assertEqual(list(actions), [])
        return "\n".join(screens)

    def test_grouped_settings_and_personal_config(self):
        with patch.object(terminal, "_run", side_effect=[1, None]) as run:
            preferences.open_settings(self.db)
        rows = run.call_args_list[0].args[1]
        self.assertEqual(
            list(dict.fromkeys(r.section for r in rows)),
            ["PLAYBACK", "NETWORK", "STORAGE", "SOURCE PREFERENCES", "GENERAL"],
        )
        self.assertEqual(rows[1].trailing, "On")
        self.assertTrue(settings.load_saved().mpv_clean)
        self.assertEqual(run.call_args_list[1].args[1][1].trailing, "Off")
        self.assertEqual(rows[6].trailing, "60s")
        self.assertEqual(
            preferences._display("providers", ("eztv", "bay")), "EZTV, Bay"
        )

    def test_storage_shortcuts(self):
        with (
            patch("ser_cli.actions.catalog.clear") as clear,
            patch("ser_cli.actions.history.clear_history") as erase,
            patch("ser_cli.actions.diagnostics_screen") as logs,
        ):
            self.interact(
                "Manage cache",
                "Clear catalog",
                "Confirm",
                None,
                "Manage watch",
                "Clear watch",
                "Cancel",
                None,
                "Diagnostic logs",
            )
            clear.assert_called_once_with()
            erase.assert_not_called()
            logs.assert_called_once_with()
        self.assertFalse(settings.config_path(self.env).exists())

    def test_settings_viewport(self):
        from unittest.mock import Mock

        from ser_cli.menu import View

        with (
            patch.object(terminal, "_run", return_value=None) as run,
            patch("ser_cli.menu.palette", return_value={}),
        ):
            preferences.open_settings(self.db)
            rows = list(enumerate(run.call_args.args[1]))
            win = Mock()
            view = View(win, "Settings", "", ())
            for height, columns, index in [(38, 80, 0), (12, 36, 17), (24, 60, 8)]:
                win.getmaxyx.return_value = height, columns
                win.addstr.reset_mock()
                view.draw(rows, index, "", 0, 0)
                drawn = [c.args[:3] for c in win.addstr.call_args_list]
                y = next(y for y, x, t in drawn if t == "❯")
                self.assertLess(y, height - 2)
                self.assertIn((y, 3, rows[index][1].text), drawn)
                if height == 38:
                    self.assertEqual(
                        {x for _, x, t in drawn if t in ("Off", "On", "60s", "→")}, {43}
                    )
            win.addstr.reset_mock()
            view.draw([rows[5]], 0, "providers", 0, 0)
            self.assertIn("NETWORK", [c.args[2] for c in win.addstr.call_args_list])

    def test_cancel_does_not_create_config(self):
        self.interact()
        self.assertFalse(settings.config_path(self.env).exists())

    def test_toggle_refreshes_current_without_persisting_environment(self):
        settings.save(settings.Settings(("bay",), False, True))
        os.environ.update(
            SER_CLI_PROVIDERS="", SER_CLI_TCP_ONLY="1", SER_CLI_MPV_CLEAN="1"
        )
        settings.current = settings.load()
        text = self.interact("Autoplay", "Fullscreen")
        for variable in ("SER_CLI_PROVIDERS", "SER_CLI_TCP_ONLY", "SER_CLI_MPV_CLEAN"):
            self.assertIn(variable, text)
        self.assertEqual(
            settings.load(self.env), settings.Settings(("bay",), False, autoplay=True)
        )
        self.assertEqual(
            settings.current, settings.Settings(mpv_clean=True, autoplay=True)
        )

    def test_reset_requires_confirmation_and_keeps_override(self):
        saved = settings.Settings(("eztv",), mpv_clean=True, quality=1080)
        settings.save(saved)
        os.environ["SER_CLI_TCP_ONLY"] = "0"
        settings.current = settings.load()
        self.interact("Reset", None)
        self.assertEqual(settings.load(self.env), saved)
        self.interact("Reset", "Reset")
        self.assertEqual(settings.load(self.env), settings.Settings())
        self.assertEqual(settings.current, settings.Settings(tcp_only=False))

    def test_reset_and_lower_limit_without_deleting_searches(self):
        settings.save(settings.Settings(search_limit=15))
        history.add_search(self.db, "example", 15)
        screens = self.interact("Reset", "Reset", "Search history", "1")
        self.assertNotIn("Keep only", screens)
        self.assertEqual(settings.load().search_limit, 1)
        self.assertEqual(history.searches(self.db, 15), ["example"])

    def test_disable_empty_history_without_confirmation(self):
        self.interact("Search history", "0")
        self.assertEqual(settings.load().search_limit, 0)

    def test_unreadable_history_blocks_limit_change(self):
        self.db.close()
        screens = self.interact("Search history", "2")
        self.assertIn("Could not check search history", screens)
        self.assertEqual(settings.load().search_limit, 10)

    def test_failed_save_does_not_apply_or_trim(self):
        history.add_search(self.db, "example", 10)
        with patch("os.replace", side_effect=OSError("disk full")):
            screens = self.interact("Search history", "0", "Clear and disable")
        self.assertIn("save", screens.lower())
        self.assertEqual(history.searches(self.db, 10), ["example"])
        self.assertEqual(settings.current.search_limit, 10)
        self.assertFalse(settings.config_path(self.env).exists())

    def test_numeric_changes_only_trim_confirmed_search_history(self):
        for term in ("one", "two", "three"):
            history.add_search(self.db, term, 10)
        screens = self.interact("Search history", "0", None)
        self.assertIn("Delete 3 saved searches?", screens)
        self.assertEqual(settings.load().search_limit, 10)
        self.assertEqual(history.searches(self.db, 10), ["three", "two", "one"])
        screens = self.interact(
            "Search history",
            "2",
            "Keep only",
            "Connection timeout",
            "180",
            "Maximum size",
            "400",
            "Minimum seeds",
            "12",
        )
        self.assertIn("Delete 1 saved search?", screens)
        self.assertEqual(history.searches(self.db, 10), ["three", "two"])
        self.assertEqual(
            settings.load(),
            settings.Settings(
                timeout=180, search_limit=2, max_size_mb=400, min_seeds=12
            ),
        )
        self.interact("Search history", "0", "Clear and disable")
        self.assertEqual(history.searches(self.db, 10), [])
        self.assertEqual(settings.current.search_limit, 0)

    def test_provider_toggles_save_in_place_under_override(self):
        os.environ["SER_CLI_PROVIDERS"] = "eztv"
        settings.current = settings.load()
        index = list(preferences._LABELS).index("providers")
        with patch.object(
            terminal, "_run", side_effect=[index, 1, 1, None, None]
        ) as run:
            preferences.open_settings(self.db)
        first, enabled, disabled, parent = run.call_args_list[1:]
        self.assertEqual(
            [r.text for r in first.args[1]], list(settings.PROVIDERS.values())
        )
        self.assertEqual(
            [call.args[1][1].trailing for call in (first, enabled, disabled)],
            ["Off", "On", "Off"],
        )
        self.assertEqual(enabled.args[2], 1)
        self.assertEqual(
            parent.args[1][parent.args[2]].text.split(" ·")[0], "Providers"
        )
        self.assertEqual(settings.load_saved().providers, ())
        self.assertEqual(settings.current.providers, ("eztv",))

    def test_failed_provider_save_keeps_selection_unchanged(self):
        with patch.object(settings, "save", side_effect=OSError):
            screens = self.interact("Providers", "Bay", None)
        self.assertIn("Could not save settings", screens)
        self.assertEqual(settings.current.providers, ())
        self.assertFalse(settings.config_path(self.env).exists())

    def test_all_providers(self):
        self.interact("Providers", "EZTV", "Bay", "Knaben", "Torrents.csv", None)
        self.assertEqual(
            settings.load().providers, ("eztv", "bay", "knaben", "torrentscsv")
        )

    def test_provider_and_source_choices(self):
        self.interact(
            "Providers",
            "Bay",
            "EZTV",
            None,
            "TCP only",
            "Preferred quality",
            "1080p",
            "Preferred codec",
            "H.265",
            "Prefer single",
            "Source sort",
            "Size",
        )
        self.assertEqual(
            settings.load(),
            settings.Settings(
                ("eztv", "bay"),
                False,
                quality=1080,
                codec="h265",
                prefer_single=True,
                sort="size",
            ),
        )
        self.interact(
            "Providers",
            "EZTV",
            "Bay",
            None,
            "Preferred quality",
            "Any",
            "Preferred codec",
            "Any",
        )
        self.assertEqual(
            settings.current,
            settings.Settings((), False, prefer_single=True, sort="size"),
        )

    def test_reject_bad_numeric_inputs_without_writing(self):
        for text in ("-1", "1e3", "0", "9" * 5000, "123\n", "２"):
            with self.subTest(text=text[:10]):
                screens = self.interact("Connection timeout", text)
                self.assertIn("whole number", screens)
        self.interact("Connection timeout", "")
        self.assertFalse(settings.config_path(self.env).exists())

    def test_tracker_list_add_remove_and_redaction(self):
        url = "https://example.org/private/announce?token=secret"
        screens = self.interact(
            "Trackers",
            "Add",
            url,
            "Trackers",
            "Add",
            url,
            "Trackers",
            "Add",
            "udp://user@example.org:80",
        )
        self.assertIn("invalid tracker", screens.lower())
        self.assertNotIn("secret", screens)
        self.assertNotIn("private", screens)
        self.assertEqual(settings.load().trackers, (url,))
        self.interact("Trackers", "Remove", None)
        self.assertEqual(settings.current.trackers, (url,))
        self.interact("Trackers", "Remove", "Remove")
        self.assertEqual(settings.load().trackers, ())
