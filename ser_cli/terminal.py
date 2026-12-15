import os
import subprocess
import sys
from contextlib import contextmanager


def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def redraw():
    if interactive():
        print("\033[2J\033[Hser-cli", flush=True)


@contextmanager
def fullscreen():
    if not interactive():
        yield
        return
    try:
        print("\033[?1049h", end="", flush=True)
        redraw()
        yield
    finally:
        print("\033[0m\033[?25h\033[?1049l", end="", flush=True)


def clean(value):
    return "".join(c if c.isprintable() else " " for c in str(value))[:240]


def pick(title, rows, label=str, *, initial=0):
    if not rows:
        return None
    data = "".join(f"{i}\t{clean(label(row))}\n" for i, row in enumerate(rows))
    redraw()
    # Reserve the title row. At 100% fzf switches alternate screens itself.
    cmd = [
        "fzf",
        "--layout=reverse",
        "--height=-1",
        "--min-height=1",
        "--border=rounded",
        "--no-multi",
        "--delimiter=\t",
        "--with-nth=2..",
        "--prompt=Filter > ",
        "--header=" + clean(title) + " | Enter select · Esc back",
        "--bind=ctrl-c:print(__QUIT__)+accept",
    ]
    if initial:
        cmd.extend(["--sync", f"--bind=load:pos({initial + 1})"])
    env = dict(os.environ, FZF_DEFAULT_OPTS="", FZF_DEFAULT_OPTS_FILE="")
    result = subprocess.run(cmd, input=data, text=True, stdout=subprocess.PIPE, env=env)
    redraw()
    if result.stdout.startswith("__QUIT__"):
        raise KeyboardInterrupt
    if result.returncode in (1, 130):
        return None
    if result.returncode:
        raise RuntimeError("fzf failed")
    return rows[int(result.stdout.split("\t", 1)[0])]
