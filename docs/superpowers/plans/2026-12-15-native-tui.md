# Native TUI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace fzf and bare search with design B plus C's text preview.

**Architecture:** Keep navigation in ui.py. Separate pure layout from curses I/O, returning original row objects to callers.

**Tech Stack:** Python stdlib curses, html.parser, unicodedata, unittest, pty.

**Spec:** docs/superpowers/specs/2026-12-15-native-tui-design.md

## Global Constraints
No new third-party dependencies, poster fetches, playback, provider or database changes. Preserve keyboard flow, query arguments and resume behavior. Run `/usr/bin/python3 -B -m unittest -v test_ser test_settings` before each scoped commit.

## Review Focus
- Duplicate labels must select by identity.
- Empty matches clear preview and allow quit.
- Wide characters must not overwrite adjacent columns.
- Missing ratings and HTML entities must render safely.
- Interrupts and playback handoff must restore terminal modes.

### Task 1: Layout and metadata
Files: create `ser_cli/layout.py`; test in `tests/test_ui.py`.
- [ ] Add failing assertions `preview_width(100,16) == 40`, `preview_width(99,16) == preview_width(100,15) == 0`, `clip('界a',2) == '界'`, `preview({'summary':'<p>A &amp; B</p>', 'rating':None}) == ['A & B']`.
- [ ] Run `/usr/bin/python3 -B -m unittest tests.test_ui` and confirm missing helpers.
- [ ] Implement those pure functions and `Row` (primary text, leading/trailing metadata, status, details). Wrap sanitized synopsis by cell width, omit absent metadata, supply fallback for empty synopsis.
- [ ] Run suite; review and commit layout and tests.

### Task 2: Native picker and search
Files: `ser_cli/terminal.py`, `tests/test_ui.py`.
- [ ] Replace subprocess expectations with scripted key tests: duplicate labels + Down/Enter returns second object; unmatched query clears details; Esc clears then backs out; Ctrl-C raises KeyboardInterrupt. Run UI tests to confirm failure.
- [ ] Preserve `pick(title, rows, label=str, *, initial=0)` and accept Row labels. Add `prompt() -> str`. Use curses.wrapper per interaction, editable input, scrolling, resize, monochrome fallback and fixed footer. Recompute preview from selected Row only.
- [ ] Verify suite and pseudo-terminal restoration on selection and interrupt; review and commit.

### Task 3: Connect screens
Files: `ser_cli/ui.py`, `tests/test_ui.py`, `README.md`.
- [ ] Add failing menu tests asserting latest unfinished time, season counts, episode markers, source columns and warning, selected full filename and result details without extra catalog calls.
- [ ] Use prompt and Row across home, history, results, seasons, episodes and sources. Preserve saved selection, next episode, retry and cancellation. Use elapsed time when duration unavailable. Update installation and keys.
- [ ] Exercise offline fixture flow in a PTY at narrow and wide sizes including resize and mocked playback checking canonical mode. Run suite; review and commit integration and docs. Check git status.
