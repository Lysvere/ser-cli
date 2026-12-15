from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.helpers import MpvTest


class Player(MpvTest):
    def test_excessive_mpv_output_keeps_only_pipe_tail(self):
        import os
        import sys

        from ser_cli.playback.mpv import player

        with TemporaryDirectory() as tmp:
            mpv = Path(tmp) / "mpv"
            mpv.write_text(
                f"#!{sys.executable}\n"
                + r"""
import os
import stat
import sys
if not stat.S_ISFIFO(os.fstat(1).st_mode):
    sys.exit('expected a pipe')
sys.stdout.buffer.write(b'x' * (2**20))
sys.stdout.flush()
sys.stderr.buffer.write(b'final'.ljust(4096))
sys.exit(7)
"""
            )
            mpv.chmod(0o700)
            with (
                patch.dict(os.environ, PATH=tmp),
                self.assertRaises(RuntimeError) as error,
            ):
                player("http://localhost/stream", 0)
            self.assertEqual(str(error.exception), "mpv exit 7: final")

    def test_stream_error_survives_mpv_exit(self):
        from threading import Event

        from ser_cli.playback.bridge import serve
        from ser_cli.playback.mpv import player

        def stalled(a, b):
            raise TimeoutError("piece stalled")

        with (
            self.assertRaisesRegex(TimeoutError, "piece stalled"),
            serve(512, stalled, Event()) as url,
        ):
            player(url, 0, ["--ao=null", "--vo=null"])

    def test_player_error_detail_without_url(self):
        from threading import Event

        from ser_cli.playback.bridge import serve
        from ser_cli.playback.mpv import player

        with serve(512, lambda a, b: [bytes(b - a + 1)], Event()) as url:
            with self.assertRaisesRegex(RuntimeError, "mpv.*exit .*format") as error:
                player(url, 0, ["--ao=null", "--vo=null"])
            self.assertNotIn(url, str(error.exception))
            self.assertNotIn("try another release", str(error.exception))

    def test_events(self):
        import wave

        from ser_cli.playback.mpv import player

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.wav"
            with wave.open(str(path), "wb") as f:
                f.setparams((1, 2, 8000, 0, "NONE", "none"))
                f.writeframes(bytes(32000))
            flags = ["--ao=null", "--vo=null"]
            from ser_cli import settings

            (self.profile / "mpv.conf").write_text(
                "volume=37\nkeep-open=yes\nidle=yes\nloop-file=inf\n"
            )
            (self.profile / "input.conf").write_text("F9 show-text ser-test\n")
            scripts = self.profile / "scripts"
            scripts.mkdir()
            marker = self.profile / "loaded"
            (scripts / "probe.lua").write_text("""
mp.register_event('file-loaded', function()
    for _, binding in ipairs(mp.get_property_native('input-bindings')) do
        if binding.key == 'F9' and binding.cmd == 'show-text ser-test' then
            local f = assert(io.open(os.getenv('MPV_HOME') .. '/loaded', 'w'))
            f:write(mp.get_property_number('volume'))
            f:close()
        end
    end
end)
""")
            probe = Path(tmp) / "title.lua"
            probe.write_text(r"""
mp.register_event('file-loaded', function()
    local f = assert(io.open(os.getenv('MPV_HOME') .. '/title', 'w'))
    f:write(mp.get_property('media-title'), '\n', mp.command_native({'expand-text', mp.get_property('options/title')}))
    f:close()
end)
""")
            for clean in (True, False):
                with (
                    self.subTest(clean=clean),
                    patch.object(
                        settings, "current", settings.Settings(mpv_clean=clean)
                    ),
                ):
                    title = f"North Pier — S01E02 — Café & ${{filename}} {clean}"
                    self.assertTrue(
                        player(
                            str(path), 0, flags + [f"--script={probe}"], title=title
                        )[1]
                    )
                    self.assertEqual(
                        (self.profile / "title").read_text().splitlines(),
                        [title, title],
                    )
                    if clean:
                        self.assertFalse(marker.exists())
                    else:
                        self.assertEqual(float(marker.read_text()), 37)
                    pos, done = player(str(path), 1, flags + [self.quit_after(0.6)])
                    self.assertFalse(done)
                    self.assertGreaterEqual(pos, 1)
                    with self.assertRaises(RuntimeError):
                        player(str(path) + "missing", 0, flags)

    def test_no_playlist_requests(self):
        from threading import Event

        from ser_cli.playback.bridge import serve
        from ser_cli.playback.mpv import player

        requests = []

        def target(a, b):
            requests.append((a, b))
            yield bytes(b - a + 1)

        with serve(512, target, Event()) as other:
            data = f"#EXTM3U\n{other}\n".encode()
            with serve(len(data), lambda a, b: [data[a : b + 1]], Event()) as url:
                from ser_cli import settings

                for clean in (False, True):
                    with (
                        patch.object(
                            settings, "current", settings.Settings(mpv_clean=clean)
                        ),
                        self.assertRaises(RuntimeError),
                    ):
                        player(url, 0, ["--ao=null", "--vo=null"])
        self.assertEqual(requests, [])
