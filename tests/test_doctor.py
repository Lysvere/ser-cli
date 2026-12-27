import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ser_cli import __main__ as cli
from ser_cli import settings


class Doctor(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory())) / "private-home"
        self.home.mkdir()
        self.enterContext(
            patch.dict(
                os.environ, HOME=str(self.home), PATH="/usr/bin:/bin", clear=True
            )
        )

    def check(self, *args):
        output = StringIO()
        with (
            redirect_stdout(output),
            redirect_stderr(output),
            patch.object(sys, "argv", ["ser-cli", "--doctor", *args]),
        ):
            try:
                result = cli.main()
            except SystemExit as exc:
                result = exc.code
        self.assertNotIn("private-home", output.getvalue())
        return result, output.getvalue()

    def test_offline_first_run_checks_without_initializing_state(self):
        os.environ["SER_CLI_TCP_ONLY"] = "0"
        with patch(
            "http.client.HTTPSConnection", side_effect=AssertionError("network")
        ):
            status, output = self.check("--offline")
        self.assertEqual(status, 0, output)
        for text in (
            "Python",
            "WARN terminal",
            "OK mpv",
            "OK libtorrent",
            "OK settings",
            "SER_CLI_TCP_ONLY",
            "OK database",
            "OK cache",
            "MiB free · allow room for the selected media file",
            "SKIP TVmaze",
            "OK local HTTP",
        ):
            self.assertIn(text, output)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_public_lookup_has_no_personal_request_data_or_error_details(self):
        from unittest.mock import MagicMock

        connection = MagicMock()
        response = connection.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"id":1,"name":"secret-title"}'
        with patch("http.client.HTTPSConnection", return_value=connection) as connect:
            status, output = self.check("secret-query")
            self.assertEqual(status, 0, output)
            self.assertIn("OK TVmaze", output)
            self.assertNotIn("secret", output)
            self.assertEqual(connect.call_args.args, ("api.tvmaze.com",))
            self.assertLessEqual(connect.call_args.kwargs["timeout"], 5)
            self.assertEqual(connection.request.call_args.args, ("GET", "/shows/1"))
            for error in (None, TimeoutError("secret")):
                response.read.side_effect = error
                response.read.return_value = b"secret"
                status, output = self.check()
                self.assertEqual(status, 1, output)
                self.assertIn("FAIL TVmaze", output)
                self.assertNotIn("secret", output)

    def test_bad_input_and_missing_dependencies_do_not_hide_other_checks(self):
        path = settings.config_path(os.environ)
        path.parent.mkdir(parents=True)
        path.write_text('trackers=["https://secret.example:bad/secret"]')
        os.environ.update(PATH="", SER_CLI_PROVIDERS="secret", SER_CLI_SECRET="secret")
        (self.home / ".cache").touch()
        import subprocess

        probe = subprocess.run(
            [
                sys.executable,
                "-BS",
                "-c",
                "import sys; sys.modules['libtorrent']=None; from ser_cli.__main__ import main; sys.exit(main())",
                "--doctor",
                "--offline",
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
            cwd=Path(__file__).resolve().parents[1],
        )
        output = probe.stdout + probe.stderr
        self.assertEqual(probe.returncode, 1, output)
        for item in (
            "FAIL mpv",
            "FAIL libtorrent",
            "FAIL settings",
            "config.toml",
            "FAIL overrides",
            "SER_CLI_PROVIDERS",
            "FAIL cache",
            "OK local HTTP",
        ):
            self.assertIn(item, output)
        self.assertNotIn("secret", output.lower())

    def test_missing_curses_still_reports_dependencies(self):
        import subprocess

        probe = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; sys.modules['curses']=None; from ser_cli.__main__ import main; sys.exit(main())",
                "--doctor",
                "--offline",
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
            cwd=Path(__file__).resolve().parents[1],
        )
        self.assertEqual(probe.returncode, 1)
        self.assertIn("FAIL terminal", probe.stdout)
        self.assertIn("OK libtorrent", probe.stdout)
        self.assertNotIn("Traceback", probe.stderr)

    def test_existing_database_not_changed_or_repaired(self):
        from contextlib import closing

        from ser_cli import diagnostics, history

        path = diagnostics.state_dir() / "history.db"
        with closing(history.open_database()) as db:
            db.execute("DROP TABLE released")
            db.commit()
        for status, data in ((0, path.read_bytes()), (1, b"secret-not-a-database")):
            path.write_bytes(data)
            before = path.stat().st_mtime_ns
            result, output = self.check("--offline")
            self.assertEqual(result, status, output)
            self.assertIn("FAIL database" if status else "OK database", output)
            self.assertNotIn("secret", output)
            self.assertEqual(path.stat().st_mtime_ns, before)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_range_failure_and_full_disk(self):
        from types import SimpleNamespace

        with (
            patch(
                "http.client.HTTPConnection.request", side_effect=TimeoutError("secret")
            ),
            patch("shutil.disk_usage", return_value=SimpleNamespace(free=0)),
        ):
            status, output = self.check("--offline")
        self.assertEqual(status, 1)
        self.assertIn("FAIL local HTTP", output)
        self.assertIn("FAIL cache", output)
        self.assertNotIn("secret", output)


class Endurance(unittest.TestCase):
    def test_short_run_cleans_up_isolated_state(self):
        import subprocess

        with TemporaryDirectory() as folder:
            env = dict(
                os.environ,
                HOME=folder,
                TMPDIR=folder,
                XDG_CACHE_HOME=folder,
                XDG_CONFIG_HOME=folder,
                XDG_STATE_HOME=folder,
                SER_CLI_TCP_ONLY="invalid",
            )
            probe = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve().parents[1] / "packaging/soak.py"),
                    "--seconds",
                    "1",
                ],
                env=env,
                cwd=folder,
                capture_output=True,
                check=False,
                text=True,
                timeout=35,
            )
            self.assertEqual(probe.returncode, 0, probe.stderr + probe.stdout)
            self.assertIn("PASS", probe.stdout)
            self.assertRegex(probe.stdout, r"completed=[1-9]")
            self.assertRegex(probe.stdout, r"cancelled=[1-9]")
            for text in ("sqlite=ok", "rss_kib=", "fds=", "children=0", "cache_bytes="):
                self.assertIn(text, probe.stdout)
            self.assertEqual(list(Path(folder).iterdir()), [])
