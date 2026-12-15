import unittest as u
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import __main__ as cli
from ser_cli import settings


class File(u.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = {"XDG_CONFIG_HOME": str(self.root)}
        self.path = self.root / "ser-cli/config.toml"

    def save(self, text):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text)

    def test_defaults(self):
        self.assertEqual(settings.load(self.env), settings.Settings((), True, False))
        self.assertFalse(self.path.parent.exists())
        with patch.object(Path, "home", return_value=self.root):
            for value in ("", "relative"):
                self.assertEqual(
                    settings.config_path({"XDG_CONFIG_HOME": value}),
                    self.root / ".config/ser-cli/config.toml",
                )

    def test_saved(self):
        self.save('providers=["Bay","bay"]\ntcp_only=false\nmpv_fullscreen=true')
        for _ in range(2):
            self.assertEqual(
                settings.load(self.env), settings.Settings(("bay",), False, True)
            )

    def test_clean(self):
        self.assertFalse(settings.load(self.env).mpv_clean)
        self.save("mpv_clean=true")
        for value, expected in (("", True), ("0", False), ("1", True)):
            self.assertEqual(
                settings.load(dict(self.env, SER_CLI_MPV_CLEAN=value)).mpv_clean,
                expected,
            )

    def test_bad_file(self):
        for text in (
            "[",
            "tcp_only=1",
            "mpv_clean=1",
            'mpv_fullscreen="yes"',
            'providers="bay"',
            "providers=[1]",
            'providers=["bay","oops"]',
            "tcp_onyl=false",
        ):
            self.save(text)
            with self.assertRaisesRegex(ValueError, "config.toml"):
                settings.load(self.env)
        self.path.unlink()
        self.path.mkdir()
        with self.assertRaisesRegex(ValueError, "config.toml"):
            settings.load(self.env)


class Startup(u.TestCase):
    def test_overrides(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ser-cli/config.toml"
            path.parent.mkdir()
            text = 'providers=["bay"]\ntcp_only=false\nmpv_fullscreen=true'
            path.write_text(text)
            env = {
                "XDG_STATE_HOME": tmp,
                "XDG_CONFIG_HOME": tmp,
                "SER_CLI_PROVIDERS": "",
                "SER_CLI_TCP_ONLY": "1",
                "SER_CLI_MPV_FULLSCREEN": "0",
            }
            with (
                patch.dict("os.environ", env, clear=True),
                patch("sys.argv", ["ser-cli"]),
                patch("ser_cli.history.open_database"),
                patch("ser_cli.ui.home"),
                patch.object(settings, "current"),
            ):
                self.assertEqual(cli.main(), 0)
                self.assertEqual(settings.current, settings.Settings((), True, False))
            self.assertEqual(path.read_text(), text)
            self.assertEqual(
                settings.load({"XDG_CONFIG_HOME": tmp}),
                settings.Settings(("bay",), False, True),
            )
            env.update(
                SER_CLI_PROVIDERS=" EZTV,eztv ",
                SER_CLI_TCP_ONLY="",
                SER_CLI_MPV_FULLSCREEN="",
            )
            self.assertEqual(
                settings.load(env), settings.Settings(("eztv",), False, True)
            )
            for key in (
                "SER_CLI_TCP_ONLY",
                "SER_CLI_MPV_FULLSCREEN",
                "SER_CLI_MPV_CLEAN",
                "SER_CLI_PROVIDERS",
            ):
                with self.assertRaisesRegex(ValueError, key):
                    settings.load({**env, key: "invalid"})

    def test_invalid_startup(self):
        from io import StringIO

        with (
            TemporaryDirectory() as tmp,
            patch("sys.argv", ["ser-cli"]),
            patch.dict(
                "os.environ",
                {"XDG_STATE_HOME": tmp, "XDG_CONFIG_HOME": tmp},
                clear=True,
            ),
            patch("sys.stderr", new_callable=StringIO) as err,
            patch("ser_cli.history.open_database") as history,
            patch("ser_cli.ui.home"),
        ):
            path = settings.config_path({"XDG_CONFIG_HOME": tmp})
            path.parent.mkdir()
            path.write_text("tcp_only=2")
            self.assertEqual(cli.main(), 1)
            history.assert_not_called()
            self.assertIn(str(path), err.getvalue())
            self.assertIn(
                "Log: " + str(next(path.parent.glob("*.log"))), err.getvalue()
            )


class Player(u.TestCase):
    def test_fresh_start_without_seek_and_split_timing_markers(self):
        from ser_cli import playback

        with (
            patch("ser_cli.playback.mpv.subprocess.Popen") as popen,
            patch("ser_cli.playback.diag.event") as log,
        ):
            proc = popen.return_value.__enter__.return_value
            proc.stdout.read.side_effect = [
                b"SER_WIN",
                b"DOW\nSER_FRAME\nSER_FRAME\n",
                b"",
            ]
            proc.wait.return_value = 7
            with self.assertRaises(RuntimeError):
                playback.player("local", 0)
        cmd = popen.call_args.args[0]
        self.assertIn("--start=none", cmd)
        self.assertIn("--force-window=immediate", cmd)
        self.assertNotIn("--pause", cmd)
        for name in ("mpv.window", "mpv.first_frame"):
            events = [c.kwargs for c in log.call_args_list if c.args[0] == name]
            self.assertEqual(len(events), 1)
            self.assertIn("total_ms", events[0])

    def test_fullscreen(self):
        from itertools import product

        from ser_cli import playback

        for enabled, clean in product((False, True), repeat=2):
            with (
                patch.object(
                    settings,
                    "current",
                    settings.Settings(mpv_fullscreen=enabled, mpv_clean=clean),
                ),
                patch("ser_cli.playback.mpv.subprocess.Popen") as popen,
            ):
                proc = popen.return_value.__enter__.return_value
                proc.stdout.read.return_value = b""
                proc.wait.return_value = 7
                with self.assertRaisesRegex(RuntimeError, "mpv exit 7"):
                    playback.player("http://127.0.0.1/example", 12)
                cmd = popen.call_args.args[0]
                self.assertEqual("--fullscreen" in cmd, enabled)
                for arg in ("--no-config", "--load-scripts=no"):
                    self.assertEqual(arg in cmd, clean)
                for arg in (
                    "--access-references=no",
                    "--ytdl=no",
                    "--no-resume-playback",
                    "--no-save-position-on-quit",
                    "--demuxer=lavf",
                    "--input-terminal=no",
                    "--start=12",
                ):
                    self.assertIn(arg, cmd)
                script = Path(
                    next(
                        x.removeprefix("--script=")
                        for x in cmd
                        if x.startswith("--script=")
                    )
                )
                self.assertTrue(script.is_absolute() and script.is_file())
                self.assertEqual(script.name, "progress.lua")
                self.assertEqual(cmd[-2:], ["--", "http://127.0.0.1/example"])
