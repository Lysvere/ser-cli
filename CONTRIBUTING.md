# Contributing to ser-cli

## Run from source

Work from the repository root on Linux. No build step is required. Use `/usr/bin/python3` (3.11 or newer) with curses and the libtorrent Python bindings. Install mpv for playback, ffmpeg for offline tests and Ruff for linting and formatting.

```sh
./ser-cli                        # Open Home
./ser-cli twin peaks             # Search series
./ser-cli --movie fargo          # Search movies
SER_CLI_MPV_CLEAN=1 ./ser-cli    # Ignore personal mpv settings and scripts
```

## Where changes belong

Keep the `ser-cli` launcher beside [ser_cli/](ser_cli/). It calls `__main__.py`, which loads settings, opens the history database and starts the UI.

- `ui.py` handles navigation, `terminal.py` manages curses sessions, `menu.py` draws menus and reads input, and `layout.py` formats rows and previews.
- `catalog.py` loads TVmaze data and manages the catalog cache. `movies.py` finds films on Wikidata and verifies Wikipedia previews. `sources/` queries providers, matches releases and ranks results.
- `playback/` selects files, manages torrents, serves local HTTP requests and runs mpv. `progress.lua` tracks playback.
- `history.py`, `settings.py` and `diagnostics.py` manage local state, preferences and logs.

Use four spaces for indentation, `snake_case` for functions and variables, `PascalCase` for classes and `UPPER_CASE` for constants.

## Test and lint

Add `unittest` cases in `tests/test_<subsystem>.py` with methods named `test_<behavior>`. Reuse [test helpers](tests/helpers.py), mock external providers and use temporary directories for history and configuration.

Run one subsystem while iterating, for example:

```sh
/usr/bin/python3 -B -m unittest -v tests.test_bridge
```

Before submitting, run the full offline suite and Ruff checks:

```sh
/usr/bin/python3 -B -m unittest discover -v
ruff check ser_cli tests packaging/soak.py
ruff format --check ser_cli tests packaging/soak.py
```

Use discovery for the full suite. The root modules `test_ser` and `test_settings` cover only a subset. [CI](.github/workflows/ci.yml) also checks coverage, local playback and the [standalone build](docs/installation.md).

## Submit a change

Commit each working change with its tests and a record in `docs/`. Use an imperative, lowercase Conventional Commit subject of at most 72 characters without a trailing period, such as `fix(ui): bound filename pagination`. Omit the scope for cross-cutting changes.

Explain what changed and why in the body. Include before-and-after measurements for performance changes. Mark breaking changes with `!` and explain migration in a `BREAKING CHANGE:` footer.

In the pull request, describe user-visible effects, link relevant issues and report test results. Include terminal screenshots for layout changes.
