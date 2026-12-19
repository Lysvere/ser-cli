# Playback and library implementation plan

**Goal:** Implement the accepted ser-cli roadmap except item 4 (public streaming tests).

**Architecture:** Keep curses input, navigation, data access and transport isolated. Use SQLite/XDG state, opt-in playback, and the existing Python + libtorrent + mpv stack. No GUI dependencies or new accounts.

## Review focus
- Escape and retry during startup must clean up; no public swarm tests.
- Never start the next release on quit or without opting in.
- Reordering and filtering must never change the identity of a destructive action.
- Preserve history on hiding a series and never auto-confirm destructive changes.
- Cache expiry, privacy, offline responses, tracker redaction and settings overrides.

### Task 1: Navigation and help
- [ ] Test per-list restore after filtering, sorting, preview and duplicate titles, then implement in terminal/menu/layout. Verify tests.test_navigation and tests.test_ui.
### Task 2: Playback
- [ ] Implement progress, cancellation, guarded retries and natural-end countdown in playback and transport_ui, integrate via ui.screen. Verify transport and playback tests with loopback media.
### Task 3: Preferences
- [ ] Implement safe persistent settings, user overrides, ranking without hiding and default sorting. Verify tests.test_preferences.
### Task 4: Library
- [ ] Implement history actions, watchlist, search and TVmaze cache in history/catalog/library. Wire menus with confirmation, preview, new/next badges and manual refresh. Verify library and navigation tests.
### Task 5: Engineering and acceptance
- [ ] Add --doctor, CI and offline soak. Run /usr/bin/python3 -B -m unittest discover, Ruff, standalone smoke, coverage and Hermes Screen acceptance, including restart, cancellation, autoplay and an isolated two-hour endurance run.
