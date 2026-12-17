# Repository Guidelines

## Project structure

The executable `ser-cli` calls `ser_cli/__main__.py`. Keep the launcher beside the package.

- Put navigation in `ui.py`, curses session management in `terminal.py`, drawing and input in `menu.py`, and row formatting in `layout.py`.
- Use `catalog.py` for TVmaze metadata and `sources/` for provider queries, release matching, and ranking.
- Keep torrent management, the local HTTP bridge, and mpv integration in `playback/`. Its `progress.lua` script tracks playback.
- Find the README screenshot in `docs/ser-cli.png` and design notes in `docs/superpowers/`.

## Local development

Run from the repository root on Linux. No build step is required. Use Python 3.11+ with curses and libtorrent available to `/usr/bin/python3`. Install mpv for playback and ffmpeg for offline tests.

- `./ser-cli` opens the home screen.
- `./ser-cli twin peaks` starts a search.
- `SER_CLI_MPV_CLEAN=1 ./ser-cli` isolates playback problems from personal mpv settings.

## Python style

Use four spaces per indentation level, `snake_case` for functions and variables, `PascalCase` for classes, and `UPPER_CASE` for constants. Run `ruff format --check ser_cli tests` to check formatting and `ruff check ser_cli tests` to lint.

## Testing

Add `unittest` cases in `tests/test_<subsystem>.py`. Name methods `test_<behavior>` and reuse fixtures from `tests/helpers.py`. Mock external providers and use temporary directories for history and configuration. The root files `test_ser.py` and `test_settings.py` support explicit suite invocation.

- `/usr/bin/python3 -B -m unittest -v tests.test_bridge` runs bridge tests.
- `/usr/bin/python3 -B -m unittest discover -v` runs the full offline suite.

## Commits and pull requests

Commit each working change with its tests and a record in `docs/`. Use imperative Conventional Commit subjects such as `fix(ui): bound filename pagination`. Keep subjects lowercase, within 72 characters, without a trailing period. Omit the scope for cross-cutting changes.

Explain what changed and why in the body. Include before-and-after measurements for performance changes. Mark breaking changes with `!` and a `BREAKING CHANGE:` footer explaining migration.

In pull requests, describe user-visible effects, link relevant issues, report test results, and include terminal screenshots for layout changes. Check `git status --short` before handoff.
