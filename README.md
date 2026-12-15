# ser-cli

Peer transfers default to TCP only. DHT discovery still uses UDP. If too few peers are reachable, try `SER_CLI_TCP_ONLY=0 ./ser-cli` to allow µTP alongside TCP. Piece timeouts report peer count and download rate; player errors include mpv exit status.

Linux series browser. Search and episode metadata by [TVmaze](https://www.tvmaze.com/) under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/). Searches EZTV and Bay directly; no Stremio or debrid required. Sources can be unavailable or incomplete. Use only media you may receive and redistribute. Choosing a release joins a public BitTorrent swarm: peers can see your IP and your client may upload. No anonymity is provided.

**Release providers are disabled by default.** The source check returned HTTP 403 (Forbidden), so live availability is unverified. You can browse TVmaze without enabling a provider. Confirm that you are authorized to access each index and share the material before opting in. For one provider, run `SER_CLI_PROVIDERS=eztv ./ser-cli` or `SER_CLI_PROVIDERS=bay ./ser-cli`. If authorized for both, run `SER_CLI_PROVIDERS=eztv,bay ./ser-cli`.

On Arch install `python libtorrent-rasterbar fzf mpv` (Python 3.11 or newer is required) and `ffmpeg` for tests. Run from this checkout with `./ser-cli` or `./ser-cli north pier`. To use from anywhere, put the checkout directory on PATH. Do not copy only the launcher. Use `/usr/bin/python3 -B -m unittest -v test_ser test_settings` to test offline.

ser-cli fills the current terminal and restores the previous screen on exit. Press Esc at the home menu or Ctrl+C to quit.

Type to filter, arrows to move, Enter to select, Esc to go back in menus. Empty search returns home. With default mpv bindings use q to quit and save position, arrows to seek, v for embedded subtitles. Continue watching lists partially watched episodes. Natural completion offers the next released episode. Release sizes include the whole pack. Match failures and missing peers: choose another release. Catalog data is separate from stream availability.

ser-cli remembers the last episode selected for each series across restarts. It highlights the season first, then the episode. Choosing an episode, including through Continue watching or Next, leaves watched status and playback progress unchanged until playback.

History lives at `$XDG_STATE_HOME/ser-cli/history.db` (default `~/.local/state/ser-cli/history.db`). Remove that database with ser-cli closed to forget history. Temporary media lives under `$XDG_CACHE_HOME/ser-cli` (default `~/.cache/ser-cli`). Allow space for the selected file. Normal exit cleans it up; a hard kill may leave data. No background service.

## Preferences

To save preferences, create `~/.config/ser-cli/config.toml` (or `$XDG_CONFIG_HOME/ser-cli/config.toml` when XDG_CONFIG_HOME is absolute). The file is optional. These are the defaults:

```toml
providers = []
tcp_only = true
mpv_fullscreen = false
mpv_clean = false
```

Only if authorized, set `providers = ["eztv", "bay"]` or list just one. Set `tcp_only = false` to allow µTP or `mpv_fullscreen = true` to start fullscreen. When false, mpv decides whether to start fullscreen. Restart ser-cli after editing; it never rewrites this file.

Environment variables override the file for one run. `SER_CLI_PROVIDERS` replaces the list (comma-separated; an empty value disables all). `SER_CLI_TCP_ONLY`, `SER_CLI_MPV_FULLSCREEN` and `SER_CLI_MPV_CLEAN` accept `1` or `0`; empty means inherit. Unknown settings, invalid values or unreadable files stop startup. Fix the reported file or variable, or rename the file to restore defaults.
### mpv configuration

By default mpv loads your usual `mpv.conf`, `input.conf` and scripts. ser-cli supplies the resume position and its own progress script. It disables mpv’s automatic resume and position saving, looping, idle mode and keep-open so playback returns to ser-cli. It also limits terminal output, disables terminal input and yt-dlp, and restricts stream formats and external references. Only use scripts you trust, as they can change playback at runtime.

For troubleshooting, run `SER_CLI_MPV_CLEAN=1 ./ser-cli` to skip user configuration, bindings and scripts while keeping progress tracking. Set `mpv_clean = true` to persist this mode.

## Diagnostic logs

mpv opens once the episode file is identified, while the first pieces are still downloading. Fresh starts skip the seek to zero; resuming still seeks to the saved position.

For slow starts, compare these log events (milliseconds):

- `swarm.peer`: time to the first known peer, not necessarily connected. `swarm.metadata` reports `retrieval_ms` from that observation, or `unknown` if metadata arrived before a peer was observed. Sampling is every 50 ms.
- `swarm.first_piece`: `buffer_ms` from metadata to the first piece delivered to the bridge. This overlaps mpv startup; do not add the two.
- `mpv.window` and `mpv.first_frame`: `ms` from player startup and `total_ms` from release selection. These use video output configuration and the first video playback restart as proxies, not compositor timestamps.

When startup, search or playback fails, look for the log path in the error message. Each run writes timestamped files under `$XDG_STATE_HOME/ser-cli/` (default `~/.local/state/ser-cli/`). Files rotate at 2 MiB. The 10 newest closed logs are kept alongside any active logs. If logging fails, ser-cli continues without a log path.

Check startup and metadata times in milliseconds, provider errors, connected peers and download rates sampled every 10 seconds during streaming, stalled pieces and mpv exit status. A player failure can follow a piece timeout, so check the preceding events too.

Logs use owner-only file permissions. They omit search terms, titles, torrent hashes, stream tokens, peer addresses and raw player output. Review timestamps and playback positions before sharing a log.
