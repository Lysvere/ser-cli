import os
import re
import select
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ser_cli import diagnostics as diag
from ser_cli import settings, transport_ui


def playback_title(show, s, e, episode=None):
    name = (episode or "").strip()
    title = f"{show['name']} — S{s:02d}E{e:02d}"
    if name and name != "Untitled":
        title += " — " + name
    return "".join(c if c.isprintable() else " " for c in title)


class ResumeUnavailable(RuntimeError):
    """The selected release cannot play from the saved position."""


def player(url, start, extra=(), *, title=None, selected=None, movie=False):
    began = diag.monotonic()
    try:
        return _player(
            url,
            start,
            extra,
            title,
            began,
            began if selected is None else selected,
            movie,
        )
    except BaseException as exc:
        diag.event("mpv.failure", error=exc, ms=diag.elapsed(began))
        raise


def _player(url, start, extra, title, began, selected, movie):
    with TemporaryDirectory() as tmp:
        result = Path(tmp) / "result"
        script = Path(__file__).with_name("progress.lua").resolve()
        display = ["--fullscreen"] if settings.current.mpv_fullscreen else []
        if title:
            display.extend([f"--force-media-title={title}", "--title=${media-title}"])
        config = (
            ["--no-config", "--load-scripts=no", "--cache=yes"]
            if settings.current.mpv_clean
            else []
        )
        cmd = [
            "mpv",
            *config,
            "--input-terminal=no",
            "--ytdl=no",
            "--msg-level=all=error",
            "--no-msg-color",
            "--no-resume-playback",
            "--no-save-position-on-quit",
            "--idle=no",
            "--keep-open=no",
            "--loop-file=no",
            "--loop-playlist=no",
            # Never follow a playlist disguised as the selected episode.
            "--access-references=no",
            "--demuxer=lavf",
            "--demuxer-lavf-o=format_whitelist=[mov,matroska,wav]",
            # An explicit seek to zero can fetch the remote MKV index at EOF.
            "--force-window=immediate",
            f"--script={script}",
            f"--start={start or 'none'}",
            *display,
            *extra,
            "--",
            url,
        ]
        env = dict(
            os.environ,
            SER_RESULT=str(result),
            NO_PROXY="localhost,127.0.0.1",
            no_proxy="localhost,127.0.0.1",
        )
        # Avoid loading bundled libraries into the system player.
        if getattr(sys, "frozen", False):
            if "LD_LIBRARY_PATH_ORIG" in env:
                env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
            else:
                env.pop("LD_LIBRARY_PATH", None)
        for key in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            env.pop(key, None)
        tail = b""
        progress = transport_ui.current.get()
        env["SER_LIVE"] = "1" if progress and progress.fd is not None else "0"
        live = re.compile(rb"SER_LIVE=(\d{1,12}) (\d{1,12}) ([01]) (-?\d{1,12})\n")
        markers = {
            b"SER_WINDOW\n": "mpv.window",
            b"SER_FRAME\n": "mpv.first_frame",
            b"SER_AUDIO\n": "mpv.audio_started",
        }
        with subprocess.Popen(
            cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0
        ) as proc:
            diag.event("mpv.launch", ms=diag.elapsed(began))
            try:
                assert proc.stdout is not None
                while True:
                    if progress and not progress.playing:
                        progress.wait_for_player()
                        if not select.select([proc.stdout], [], [], 0.1)[0]:
                            continue
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    tail += chunk
                    if progress and not progress.playing:
                        for sample in re.finditer(rb"SER_BUFFER_MS=(\d{1,12})\n", tail):
                            progress.buffer_ms = int(sample[1])
                    for marker in tuple(markers):
                        if marker in tail:
                            diag.event(
                                markers.pop(marker),
                                ms=diag.elapsed(began),
                                total_ms=diag.elapsed(selected),
                            )
                            tail = tail.replace(marker, b"")
                            if progress and marker != b"SER_WINDOW\n":
                                progress.ready()
                    if progress and progress.playing:
                        for match in live.finditer(tail):
                            progress.update(*map(int, match.groups()))
                        tail = live.sub(b"", tail)
                    tail = tail[-4096:]
                status = proc.wait()
            except BaseException:
                proc.kill()
                status = proc.wait()
                raise
            finally:
                diag.event(
                    "mpv.exit",
                    status=proc.returncode,
                    ms=diag.elapsed(began),
                    failed=bool(proc.returncode),
                )
            report = result.read_text().split() if result.exists() else []
            # A seek past a shorter cut can produce either EOF or an mpv load
            # error. Inspect the duration before treating either as definitive.
            if movie and start and len(report) == 3:
                _, reason, duration = report
                no_frame = b"SER_FRAME\n" in markers and b"SER_AUDIO\n" in markers
                if 0 < int(duration) <= start * 1000 or (no_frame and reason == "eof"):
                    raise ResumeUnavailable(
                        "Saved position unavailable in this release"
                    )
            if status or not report:
                lines = (
                    tail.decode(errors="replace").replace(url, "<stream>").splitlines()
                )
                detail = " · ".join(line.strip() for line in lines[-3:] if line.strip())
                detail = "".join(c for c in detail if c.isprintable())
                detail = diag.redact(detail)[:190]
                diag.event(
                    "mpv.error",
                    failed=True,
                    missing_result=not report,
                    category=next(
                        (
                            k
                            for k in (
                                "demux",
                                "decoder",
                                "audio",
                                "video",
                                "network",
                                "failed to open",
                            )
                            if k in detail.lower()
                        ),
                        "unknown",
                    ),
                )
                raise RuntimeError(
                    f"mpv exit {status}: {detail or 'no playback result'}"
                )
        pos, reason, duration = report
        done = completed(reason, int(pos), int(duration), movie=movie)
        seconds = int(pos) // 1000
        diag.event("mpv.result", reason=reason, position=seconds, watched=done)
        if progress:
            progress.eof = reason == "eof"
        return seconds, done


def completed(reason, position_ms, duration_ms, *, movie=False):
    if reason not in ("eof", "quit", "stop"):
        raise RuntimeError("playback interrupted")
    return reason == "eof" or (
        duration_ms > 0 and position_ms * 100 >= duration_ms * (95 if movie else 85)
    )
