# Settings

Open **Home → Settings**. Use ↑/↓ to move and Enter to toggle a switch, choose
an option, or enter a number. Esc cancels the current prompt or returns to Home.
A blank input leaves the value unchanged. Each change saves immediately.
**Reset to defaults** asks for confirmation. It turns providers and autoplay off
and removes custom trackers. It does not reset watch progress.

Settings groups controls under Playback, Network, Storage, Source Preferences
and General. The arrow keys skip section headings. On smaller terminals the
list scrolls and uses tighter spacing.

**Use personal mpv configuration** is On when `mpv_clean = false`. Turn it
Off to skip personal mpv configuration and scripts.

Under **Storage**, use **Manage cache** to clear catalog data or streaming
metadata separately, **Manage watch history** to clear progress, or
**Diagnostic logs** to inspect recent sessions. Clearing data requires
confirmation. **Home → Manage data** still includes all three actions and
recent searches.

## What gets saved

The file is `$XDG_CONFIG_HOME/ser-cli/config.toml` when `XDG_CONFIG_HOME` is
absolute, otherwise `~/.config/ser-cli/config.toml`. Older files work unchanged;
missing keys take the defaults below. Opening Settings alone writes nothing.
Changing a value replaces the entire file atomically with an owner-only TOML
file, without preserving comments or formatting. For a symlinked config, edit
its target manually instead. Restart after manual edits.

```toml
providers = []
tcp_only = true
mpv_fullscreen = false
mpv_clean = false
trackers = []
autoplay = false
timeout = 60
search_limit = 10
quality = 0
max_size_mb = 0
min_seeds = 0
codec = ""
prefer_single = false
sort = "ranked"
```

A **SER_CLI_…** label shows an environment override and its active value.
The value marked **Saved** is what Enter edits. Saves and resets never copy
those overrides into the file. `SER_CLI_PROVIDERS` accepts a comma-separated
list or an empty value to disable all providers. `SER_CLI_TCP_ONLY`,
`SER_CLI_MPV_FULLSCREEN` and `SER_CLI_MPV_CLEAN` accept `1` or `0`; a blank
boolean override has no effect.

## Playback and discovery

- `providers`: press Enter to toggle EZTV, Bay, Knaben or Torrents.csv
  (`torrentscsv`) independently. Each change saves immediately. Esc returns
  to Settings. Turn every row off to disable all providers.
  Bay, Knaben and Torrents.csv search by movie title or by series title
  and season. Knaben and Torrents.csv search up to three pages each.
  EZTV handles series only. Only use
  authorized sources and media. **BitTorrent exposes your IP and can upload.**
- `trackers`: select **Add tracker URL** to enter one trusted public UDP, HTTP
  or HTTPS URL without credentials. For example,
  `trackers = ["udp://tracker.example:6969/announce"]`. The removal list shows
  the scheme and host, not the path or query. Full URLs are stored in plain text.
  Select a numbered entry and confirm to remove it.
- `tcp_only`: use TCP for peer connections. Turning it off allows µTP too.
  DHT discovery still uses UDP.
- `mpv_fullscreen`: force fullscreen instead of using mpv’s default.
- `mpv_clean`: skip personal mpv configuration and scripts, keeping progress tracking.
- `timeout`: allow 1–3600 seconds for playback startup.
- `autoplay`: after natural completion, start the next episode after a countdown.
  This can start another P2P transfer automatically. Quitting mpv does not trigger it.
- `search_limit`: keep the latest 0–1000 search terms locally. Lowering this
  limit in Settings asks before deleting older searches. **0 clears saved searches
  and disables persistence.** The same confirmation applies when a reset lowers the limit.

## Source order

`sort` sets the initial order: `"ranked"`, `"seeds"` (most first), or `"size"`
(smallest first). Press **S** in Sources to cycle the order without changing
this default.

For movies, every sort order keeps [uncertain matches](movies.md#sources)
below releases with a matching year. Each group uses your chosen sort order.

Ranked order adds one point for each matching preference. Ties keep the original
ranking. Nothing is filtered out, even when no release matches. For example,
`quality = 720` and `min_seeds = 10` promote a 720p release with 12 seeds over
one that matches only the resolution.

| Preference | Match |
| --- | --- |
| `quality` | Exact height: 480, 720, 1080 or 2160. `0` means any height. |
| `max_size_mb` | At most this many MiB, including the entire pack for a pack release. Range 0–1,000,000; `0` disables. |
| `min_seeds` | At least this many reported seeds. Range 0–1,000,000; `0` disables. |
| `codec` | `"h264"` (H.264, x264, AVC), `"h265"` (H.265, x265, HEVC) or `"av1"`, detected in the release name. `""` means any codec. |
| `prefer_single` | Prefer individual episodes to packs when `true`. |
