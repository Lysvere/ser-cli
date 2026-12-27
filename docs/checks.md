# Checks and endurance testing

## Installation checks

Run `ser-cli --doctor` to check Python, the terminal, mpv, libtorrent, preferences, SQLite integrity, storage, HTTP ranges and TVmaze. Add `--offline` to skip the public API. Warnings include piped input and pending database journals. A failure returns nonzero. Doctor does not repair history.

`ser-cli --check-playback` plays a silent local sample without joining a public swarm. It checks mpv and progress reporting, not video output or peer availability. From a source checkout, use `./ser-cli` instead of `ser-cli`.

## Reading session logs

Follow the log path in the error or open **Manage data → Diagnostic logs**.
Logs live in `~/.local/state/ser-cli/` (or `$XDG_STATE_HOME/ser-cli/`).
They rotate at 2 MiB. ser-cli keeps the ten newest closed logs plus active ones.
If logging fails, ser-cli continues without a log path.

Read the events just before the failure. For example, a piece timeout can cause
mpv to exit even when the player is working correctly.

- `provider.failure` means an index request failed. Check `status` for an HTTP
  code such as 403 (Forbidden). `provider.partial` means some results survived.
- `swarm.timeout` means metadata did not arrive in time. Compare `known` with
  `peers` (connected). A known peer may never connect.
- `swarm.sample` reports connected peers and download payload rate in
  `bytes_per_sec` about once a second for the first 30 seconds after metadata,
  then every ten seconds. `swarm.stall` identifies a piece that timed out.
- `mpv.exit` records the process status. If `mpv.error` reports
  `missing_result=True`, ser-cli did not receive a progress file. Try
  [clean mode](transport.md#mpv-overrides) to rule out user settings and scripts.

## Playback startup timing

Compare these milestones within one playback attempt. All times below are in
milliseconds. Check `playback.resume` and `swarm.layout` first: a resume seeks
to a saved position, and `cached=True` means metadata was already available.

| Event | What the timing measures |
| --- | --- |
| `swarm.peer` / `swarm.connected` | `ms` from swarm startup to the first known / connected peer observed while waiting for metadata. ser-cli polls about every 50 ms. |
| `swarm.metadata` | `ms` from swarm startup to metadata. `retrieval_ms` starts at the first known peer and is `unknown` if none was observed before metadata arrived. |
| `swarm.first_piece` | `buffer_ms` from metadata to the first piece delivered to the local HTTP bridge. This overlaps mpv startup; don't add the two times. |
| `mpv.window` / `mpv.first_frame` | `ms` from player startup and `total_ms` from release selection. These mark video output configuration and the first playback restart with video, not when the compositor displayed a frame. |

## Sharing diagnostics

Session logs are owner-only. They omit search terms, titles, torrent hashes,
stream tokens, peer addresses and raw player output. Share only the relevant
events. Review timestamps and playback positions first, and check any terminal
output or screenshots separately for personal details.

## Manual checks

With one saved search, lower the history limit to one. No deletion prompt should appear. Set it to zero and verify the prompt names one search. Cancel and check that the term and limit are unchanged.

Press `/` then F1 in Episodes or Sources. Help should explain how to clear the filter and hide row commands and sorting. Close help, clear the filter, then press F1 again to see those shortcuts.

Move to another episode, type `/zzz` (or any filter with no matches), then press Esc. The episode highlighted before filtering should still be selected.

In Search, type `ac`, move left, recall a saved search with Down, then press Up and type `b`. The prompt should show `abc`, with the draft and cursor restored.

During playback startup or the autoplay countdown, press Esc twice quickly. The first press should cancel, not restart playback or start the next episode. Arrow and function keys should not cancel.

## Regression and endurance tests

Use `/usr/bin/python3 -B -m unittest discover -v` for regression tests. CI targets Debian 12 and Ubuntu 24.04, runs Ruff and the offline suite with an 85% combined line/branch coverage gate, then builds and checks the standalone binary in a pseudo-terminal.

The movie workflow test exercises the CLI, a temporary library, the local HTTP bridge and real mpv. Run it with `/usr/bin/python3 -B -m unittest -v tests.test_movie_workflow`. It saves the film and series *Fargo*, quits partway through a generated clip, reopens the database and resumes on another mock release. After the film finishes, it checks that the series still opens at its saved episode and position. All catalog and provider responses are local fixtures.

The offline libtorrent tests load local metadata for a season pack and a movie with a sample. They verify the selected file, the streamed bytes and cleanup after playback.

The standalone smoke check verifies both search entries on Home and the `--movie` option in help without contacting a catalog.

On Linux run `/usr/bin/python3 -B packaging/soak.py --seconds 7200` with ffmpeg, mpv and libtorrent. Each isolated cycle checks cancellation, natural completion, SQLite reopen, media cleanup, child processes, file descriptors, RSS and cache size. Look for the final PASS, not just the first cycle. This uses local generated media, not a public swarm.

## Development version

Run `./ser-cli --version` to check the checkout version. Source runs and
`packaging/build.sh` default to `ser_cli/VERSION`.
An explicit build version takes precedence. Pushing a `v*` tag triggers
publication, so push only the branch when preparing a version.
