# Checks and endurance testing

With one saved search, lower the history limit to one. No deletion prompt should appear. Set it to zero and verify the prompt names one search. Cancel and check that the term and limit are unchanged.

Press `/` then F1 in Episodes or Sources. Help should explain how to clear the filter and hide row commands and sorting. Close help, clear the filter, then press F1 again to see those shortcuts.

Move to another episode, type `/zzz` (or any filter with no matches), then press Esc. The episode highlighted before filtering should still be selected.

In Search, type `ac`, move left, recall a saved search with Down, then press Up and type `b`. The prompt should show `abc`, with the draft and cursor restored.

During playback startup or the autoplay countdown, press Esc twice quickly. The first press should cancel, not restart playback or start the next episode. Arrow and function keys should not cancel.

Run `./ser-cli --doctor` to check Python, the terminal, mpv, libtorrent, preferences, SQLite integrity, storage, HTTP ranges and TVmaze. Add `--offline` to skip the public API. Warnings include piped input and pending database journals. A failure returns nonzero. Doctor does not repair history. `./ser-cli --check-playback` plays a silent sample.

Use `/usr/bin/python3 -B -m unittest discover -v` for regression tests. CI targets Debian 12 and Ubuntu 24.04, runs Ruff and the offline suite with an 85% combined line/branch coverage gate, then builds and checks the standalone binary in a pseudo-terminal.

On Linux run `/usr/bin/python3 -B packaging/soak.py --seconds 7200` with ffmpeg, mpv and libtorrent. Each isolated cycle checks cancellation, natural completion, SQLite reopen, media cleanup, child processes, file descriptors, RSS and cache size. Look for the final PASS, not just the first cycle. This uses local generated media, not a public swarm.
