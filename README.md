# ser-cli

**Browse TV shows from your terminal. Watch them in mpv.**

Search TVmaze, pick an episode, and stream it over BitTorrent while it downloads. ser-cli tracks your progress locally. No Stremio, debrid account, or background service required.

`Linux x86-64` · `mpv for playback`

![ser-cli Home with Search series selected above Continue watching and Airing today](docs/ser-cli.png)

[Quick start](#quick-start) · [Controls](#controls) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting)

## Features

- **Search** by title or open **Airing today** to see the US schedule.
- **Continue watching** keeps one entry per show, including caught-up shows. Enter resumes or opens the next released episode. Press S for seasons. [Screenshots and details](docs/watching.md)
- **Watched status** is saved at the end or when you quit at 85% or later.
- **Home shortcuts** open the latest unfinished episode for up to three different shows. Use ↑ / ↓ to recall saved searches. Set the history limit to zero to turn off saving. Remove individual entries or clear the list in **Manage data**.
- **Previews** show series information, season context and episode summaries from the TVmaze responses already used for browsing.
- **Episode memory** highlights the last season and episode you selected for each show, even after a restart. Browsing alone never changes watch progress.
- **Watchlist** saves favorites without starting playback. Press F5 on a favorite to refresh its release information. See [library and caching](docs/library.md).
- **Settings** controls [playback and source ranking](docs/preferences.md). Autoplay is off by default. When enabled, the next episode starts after a countdown only on natural completion, never on quit. It can start another P2P transfer automatically.
- **Playback status** shows startup activity. Cancel startup without quitting the application, or retry after a failure. [Playback controls](docs/transport.md)
- **Your mpv setup** works by default, including custom key bindings and scripts.

## Installation

### Standalone executable

Download **ser-cli-linux-x86_64** and **SHA256SUMS** from [GitHub Releases](https://github.com/Lysvere/ser-cli/releases). Until the first binary release, use the source instructions below. The executable includes Python, curses and libtorrent. It targets Linux x86-64 with glibc 2.36 or newer.

To install or update from the latest release, run this in Bash or Zsh.

```sh
(
  set -e
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  cd "$tmp"
  base=https://github.com/Lysvere/ser-cli/releases/latest/download
  curl -fLO "$base/ser-cli-linux-x86_64"
  curl -fLO "$base/SHA256SUMS"
  sha256sum -c SHA256SUMS
  install -Dm755 ser-cli-linux-x86_64 "$HOME/.local/bin/ser-cli"
)
```

Run `ser-cli` or `~/.local/bin/ser-cli` if that directory is outside your PATH. To try the download directly, run `chmod +x ser-cli-linux-x86_64 && ./ser-cli-linux-x86_64`. To uninstall, delete the executable. Your configuration and history stay in place.

For playback, install mpv with `sudo pacman -S --needed mpv` on Arch, `sudo apt install mpv` on Debian or Ubuntu, or `sudo dnf install mpv` on Fedora. Run `ser-cli --check-playback` to test with a silent local sample.

### Run from source

Use Linux with /usr/bin/python3 (3.11+ with curses). For playback, install mpv and the system Python bindings for libtorrent. On Arch Linux run

```sh
sudo pacman -S --needed git python libtorrent-rasterbar mpv
git clone https://github.com/Lysvere/ser-cli.git
cd ser-cli
./ser-cli
```

Use `./ser-cli` in place of `ser-cli` below. See [build and release instructions](docs/installation.md) for packaging details.

## Quick start

Choose **Search**, type a title, then select a show, season, and episode. To skip the home menu, pass a title directly:

```sh
ser-cli twin peaks
```

**You can browse without a provider.** Release searches are off by default. A TVmaze listing doesn't guarantee a playable release.

### Enable playback

> [!WARNING]
> Selecting a release joins a public BitTorrent swarm. Peers can see your IP address and your client may upload data. Only use indexes you may access and media you may receive and redistribute.

Enable EZTV, Bay, or both for one run. Choose one command:

```sh
SER_CLI_PROVIDERS=eztv ser-cli
SER_CLI_PROVIDERS=bay ser-cli
SER_CLI_PROVIDERS=eztv,bay,knaben,torrentscsv ser-cli
```

To save your choice, set `providers = ["eztv", "bay", "knaben", "torrentscsv"]` in your [configuration](#configuration), removing any unwanted provider.

Pick a release after selecting an episode. Sizes for packs cover the entire pack. Once ser-cli identifies the episode file, mpv opens while the first pieces download.

## Controls

**Terminal menus**

Use a UTF-8 terminal. At 16 rows or more, TVmaze details appear alongside the list at 100 columns or wider and below it otherwise. On shorter screens the preview starts hidden. Episodes use ✓ for watched, ◐ for in progress (minutes:seconds), and ○ for unwatched.

| Key | Action |
| --- | --- |
| ? / F1 | Show controls for this list. Use F1 while typing. |
| F | Save or remove the selected series in Watchlist |
| F5 | Refresh the selected favorite or recent show, or reload the search / schedule |
| D | Hide a recent show from Continue watching without losing its progress |
| W / U on a season | Confirm marking the season watched / clearing season progress |
| R / I on an episode | Reset after confirmation / read the full episode summary |
| Type | Filter the current list |
| Tab | Toggle the selected item's preview |
| S | In Sources, cycle through ranked order, most seeds, and smallest size while keeping the same release selected |
| W | Toggle watched or unwatched on the highlighted episode. Undoing a manual mark restores partial progress. |
| S | Open seasons for a show on Home or Continue watching. |
| / | Filter episodes, shows on Home or Continue watching, or sources, including queries beginning with a shortcut letter. Filters match full filenames, not just the shortened release labels. |
| ↑ / ↓ | Move the selection |
| Enter | Select an item or submit a search. An empty search returns home. |
| ← / →, Backspace, Delete | Edit a search or filter |
| PgUp / PgDn | Page through a list, or read a long selected release filename |
| Esc | Clear a filter, go back, or quit from the home menu |
| Ctrl+C | Quit ser-cli |

**mpv** (default bindings)

| Key | Action |
| --- | --- |
| ← / → | Seek backward or forward |
| v | Toggle subtitle visibility |
| q | Return to ser-cli and keep your progress |

## Configuration

Open **Settings** from Home or edit `~/.config/ser-cli/config.toml` (or `$XDG_CONFIG_HOME/ser-cli/config.toml` when XDG_CONFIG_HOME is absolute). The file is optional. These are the defaults:

```toml
providers = []
tcp_only = true
mpv_fullscreen = false
mpv_clean = false
```

Restart ser-cli after editing the file manually. Menu changes take effect without a restart. Environment variables override individual settings for one run.

| Setting | Environment variable | Behavior |
| --- | --- | --- |
| `providers` | `SER_CLI_PROVIDERS` | Use `["eztv", "bay", "knaben", "torrentscsv"]` or any authorized subset. A comma-separated override replaces the list. An empty override disables all providers. |
| `tcp_only` | `SER_CLI_TCP_ONLY` | Use TCP for peer transfers. Set to `false` to also allow µTP. DHT discovery still uses UDP. |
| `mpv_fullscreen` | `SER_CLI_MPV_FULLSCREEN` | Set to `true` to force fullscreen. Otherwise mpv decides. |
| `mpv_clean` | `SER_CLI_MPV_CLEAN` | Set to `true` to skip user configuration, bindings, and scripts while keeping progress tracking. |

For boolean overrides, use `1` or `0`. An empty value keeps the configured setting.

<details>
<summary>Which mpv settings does ser-cli override?</summary>


By default mpv loads your usual `mpv.conf`, `input.conf` and scripts. ser-cli supplies the resume position and its own progress script. It disables mpv’s automatic resume and position saving, looping, idle mode and keep-open so playback returns to ser-cli. It also limits terminal output, disables terminal input and yt-dlp, and restricts stream formats and external references. Only use scripts you trust, as they can change playback at runtime.

</details>

## Privacy and storage

| Data | Default location | Cleanup |
| --- | --- | --- |
| Watch history | `~/.local/state/ser-cli/history.db` | Use **Manage data** to clear watch progress separately from saved searches and favorites. |
| Temporary media | `~/.cache/ser-cli/` | Allow space for the selected file. Normal exit removes it, but a forced stop may leave files behind. |
| Session logs | `~/.local/state/ser-cli/` | Logs rotate at 2 MiB. ser-cli keeps the 10 newest closed logs plus active ones. |

`XDG_STATE_HOME` replaces `~/.local/state` and `XDG_CACHE_HOME` replaces `~/.cache`. Local history does not make BitTorrent anonymous.

## Maintenance

**Manage data** also lists recent diagnostic logs and has separate controls for the catalog cache and the streaming metadata cache. Clearing metadata does not remove videos outside the app. Session navigation state is in memory only. Removing a saved query does not necessarily remove cached API results; clear the catalog cache separately when needed.

Run `ser-cli --doctor` for [installation checks](docs/checks.md). No public swarm is needed for the local playback self-test.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| No releases or HTTP 403 | Check that a provider is enabled. A previous source check returned 403 (Forbidden). Index availability varies. |
| Wrong file or no peers | Choose another release. For more peer connections, try `SER_CLI_TCP_ONLY=0 ser-cli`. |
| mpv exits or behaves unexpectedly | Try `SER_CLI_MPV_CLEAN=1 ser-cli` to rule out custom settings and scripts. |
| Startup fails | Correct the reported variable, unknown key, invalid value, or unreadable file. Rename the config file to try defaults. |

If an error includes a log path, check the events just before the failure. A piece timeout can cause mpv to exit. Logs include provider errors, peer counts, download rates sampled every 10 seconds during streaming, and mpv exit status. If logging fails, ser-cli continues without a log path.

Logs are owner-only and omit search terms, titles, torrent hashes, stream tokens, peer addresses, and raw player output. Review timestamps and playback positions before sharing.

<details>
<summary>Diagnose slow playback startup</summary>

For slow starts, compare these log events (milliseconds):

- `swarm.peer`: time to the first known peer, not necessarily connected. `swarm.metadata` reports `retrieval_ms` from that observation, or `unknown` if metadata arrived before a peer was observed. Sampling is every 50 ms.
- `swarm.first_piece`: `buffer_ms` from metadata to the first piece delivered to the bridge. This overlaps mpv startup; do not add the two.
- `mpv.window` and `mpv.first_frame`: `ms` from player startup and `total_ms` from release selection. These use video output configuration and the first video playback restart as proxies, not compositor timestamps.

Fresh starts skip the seek to zero. Resuming seeks to the saved position.

</details>

## Development

The launcher calls `ser_cli/__main__.py`, which loads settings, opens the history database and starts the UI.

- `ui.py` handles navigation. `terminal.py` manages fullscreen mode and curses sessions. `menu.py` handles drawing and input; `layout.py` formats rows and previews.
- `catalog.py` loads TVmaze data. `sources/` queries providers, matches releases and ranks results.
- `playback/` selects files, manages torrents, serves local HTTP requests and runs mpv with `progress.lua`.
- `history.py`, `settings.py` and `diagnostics.py` manage local state, preferences and logs.

Install `ffmpeg` for the offline tests. Run the full suite from the repository root with either command below. To focus on one subsystem, use its module name, for example `/usr/bin/python3 -B -m unittest -v tests.test_bridge`.

```sh
/usr/bin/python3 -B -m unittest discover -v
/usr/bin/python3 -B -m unittest -v test_ser test_settings
```

## Credits

The simple, keyboard-driven interface of [ani-cli](https://github.com/pystardust/ani-cli) inspired ser-cli.

Search results, schedules, and episode metadata come from [TVmaze](https://www.tvmaze.com/) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

### Torrent discovery

DHT starts when the source menu opens. Public torrent metadata is cached for
seven days (32 MiB) alongside DHT routes. See [cache and privacy](docs/discovery.md).
To supplement DHT, set `trackers = ["udp://tracker.example:6969/announce"]`
in config.toml using your own trusted public tracker URLs. The default is `[]`.
