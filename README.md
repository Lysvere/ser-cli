# ser-cli

**Browse series and movies from your terminal. Watch them in mpv.**

[![Latest release](https://img.shields.io/github/v/release/Lysvere/ser-cli)](https://github.com/Lysvere/ser-cli/releases/latest)
[![Offline regression checks](https://github.com/Lysvere/ser-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/Lysvere/ser-cli/actions/workflows/ci.yml)
[![Linux x86-64](https://img.shields.io/badge/Linux-x86--64-blue)](#installation)
[![Python 3.11+ for source installs](https://img.shields.io/badge/Python-3.11%2B-blue)](#run-from-source)

Search TVmaze for series or Wikidata for movies. Pick a release and start watching while it downloads over BitTorrent. ser-cli keeps a shared watchlist and saves progress locally. You don't need an account or an API key to browse.

[Installation](#installation) · [Quick start](#quick-start) · [Controls](#controls) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [FAQ](#faq)

![Severance season 1 with three episodes watched, a resume time of 18:22 and an episode summary](docs/episodes.png)

<details>
<summary>Watch a short terminal demo</summary>

From Home, open Continue watching, press **S** for seasons, then **Enter** to browse episodes.

![Moving from Continue watching to season one and previewing two episodes](docs/demo.gif)

</details>

<details>
<summary>More screenshots of Home, movie search, Continue watching, Sources and Settings</summary>

Home shows shortcuts for the three most recent titles. The movie and series versions of *Fargo* have separate progress.

![Home with Search movies highlighted and three recent titles](docs/ser-cli.png)

![Continue watching with a movie, two series in progress and a completed series](docs/continue.png)

Check the release year and preview before choosing a film. This example uses sample titles and descriptions.

![Movie search with two versions of North Pier and a preview](docs/movies.png)

Compare resolution, seed count and size before choosing a release. This example uses demo releases, not live results.

![Sources with five sample releases and the selected filename](docs/sources.png)

Change playback preferences and turn providers on or off individually.

![Grouped settings with Fullscreen selected](docs/settings.png)

![Providers with all four switches off by default](docs/providers.png)

</details>

## Features

- Search series and movies separately. Preview films and episodes, or check the US series schedule in **Airing today**.
- Save favorites to your **Watchlist** and check for new episodes with **F5**.
- Resume a movie across releases. For series, resume an episode or skip to the next unwatched one, even across seasons.
- Search Bay, Knaben and Torrents.csv for either kind of title. EZTV supports series. Rank releases by resolution, codec, size and seed count.
- Keep your mpv key bindings and scripts. Turn on autoplay if you want the next episode to start after a countdown.

## Installation

[**Download the latest Linux x86-64 release**](https://github.com/Lysvere/ser-cli/releases/latest) · Requires glibc 2.36 or newer. The executable bundles Python, curses and libtorrent. Install mpv separately for playback:

| Distribution | Command |
| --- | --- |
| Arch Linux | `sudo pacman -S --needed mpv` |
| Debian / Ubuntu | `sudo apt install mpv` |
| Fedora | `sudo dnf install mpv` |

Download `ser-cli-linux-x86_64` and `SHA256SUMS` into the same empty directory. From there, run:

```sh
sha256sum -c SHA256SUMS && install -Dm755 ser-cli-linux-x86_64 "$HOME/.local/bin/ser-cli"
```

<details>
<summary>Install or update directly from the terminal (Bash or Zsh)</summary>

This downloads both files with curl, checks the executable and installs it for your user.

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

</details>

Run `~/.local/bin/ser-cli` if `~/.local/bin` isn't on your `PATH`. To uninstall, delete that executable. Your history and settings stay in place.

### Run from source

<details>
<summary>Linux with /usr/bin/python3 (3.11+ with curses)</summary>

Browsing needs only Python with curses. For playback, install mpv and the libtorrent bindings for the system Python. On Arch Linux:

```sh
sudo pacman -S --needed git python libtorrent-rasterbar mpv
```

On Debian 12 or Ubuntu 24.04:

```sh
sudo apt install git python3 python3-libtorrent mpv
```

Then clone and run:

```sh
git clone https://github.com/Lysvere/ser-cli.git
cd ser-cli
./ser-cli
```

</details>

From a checkout, use `./ser-cli` instead of `ser-cli` in the examples below.

## Quick start

Choose **Search series** or **Search movies** on Home. You can also go straight to a search from the command line.

```sh
ser-cli fargo                  # Search series
ser-cli --movie fargo          # Search movies
ser-cli --movie                # Open the movie prompt
```

Use **↑ / ↓** to highlight a title. **Enter** opens seasons for a series and goes straight to **Sources** for a movie. Check the year to distinguish remakes. Press **F** to save a favorite before playing it. **Esc** goes back or quits from Home.

Movie support requires ser-cli 0.6.0 or later. If `ser-cli --help` doesn't list `--movie`, [update ser-cli](#installation).

### Enable playback

Providers are off by default. You can still search, read previews and manage your watchlist.

> [!WARNING]
> Opening Sources starts peer discovery. Selecting a release joins a public BitTorrent swarm. Peers can see your IP address and your client may upload data. Only use indexes you may access and media you may receive and redistribute.

1. Open **Home → Settings → Providers**. Press **Enter** to toggle each provider you want. Changes save immediately.
2. Press **Esc** twice to return Home. Choose a movie or a series, season and episode.
3. Select a release. **? Uncertain** marks movies without a confirmed year. They stay below confirmed matches in every sort order. For season packs, the size shown covers the whole pack.
4. Press **q** in mpv to return to ser-cli. Open **Continue watching** next time to pick up where you left off.

Movies share one resume position across releases. Quitting at **95%** or later marks a movie watched. Episodes keep their **85%** threshold. See [movie playback and different cuts](docs/movies.md#playback-and-completion).

Autoplay applies only to series and is off by default. If enabled, finishing an episode naturally can start another P2P transfer after a ten-second countdown. Press **Esc** to cancel. Quitting mpv doesn't trigger autoplay.

## Controls

Press **?** for shortcuts on the current screen, or **F1** while typing. Use a UTF-8 terminal. Markers include ★ favorite, ✓ watched, ◐ in progress and ○ unwatched.

| Navigation | Action |
| --- | --- |
| ↑ / ↓ · Enter | Move · select or submit |
| Tab | Show or hide the preview |
| `/` | Start a filter, even if the first letter is a shortcut |
| Esc | Clear a filter, go back, or quit from Home |
| Ctrl+C | Quit ser-cli |

| Library | Action |
| --- | --- |
| F · F5 | Toggle a favorite · refresh a title, search or schedule |
| S on a recent series | Open seasons |
| D on a recent title | Hide it without losing progress |
| W · U on a season | Mark the season watched · clear its progress, after confirmation |
| W on a movie or episode | Toggle watched status |
| R · I on a movie or episode | Reset progress after confirmation · read information and credits |

| Sources and playback | Action |
| --- | --- |
| S in Sources | Cycle ranked, most seeds and smallest size |
| Esc · R during startup | Return to Sources · retry the release |
| ← / → in mpv | Seek backward / forward |
| v · q in mpv | Toggle subtitles · quit the player (default bindings) |

<details>
<summary>Search, filters and long filenames</summary>

In Search, **↑ / ↓** recalls saved queries. Use **← / →**, **Backspace** and **Delete** to edit. Submit an empty search to return Home. Type to filter a list, or use **/** to enter a shortcut letter as text. Source filters match full filenames. **PgUp / PgDn** page through lists or scroll a long selected filename.

At 16 rows or more, previews appear beside the list at 100 columns or wider and below it otherwise. On shorter screens they start hidden.

</details>

## Configuration

Use **Home → Settings** or edit `~/.config/ser-cli/config.toml` and restart. If `XDG_CONFIG_HOME` is an absolute path, the file is `$XDG_CONFIG_HOME/ser-cli/config.toml` instead.

For example, to favor 1080p HEVC releases up to 1,500 MiB with at least ten seeds, set these values in the file:

```toml
quality = 1080
codec = "h265"
max_size_mb = 1500
min_seeds = 10
```

In ranked order, each match adds a point. **Preferences change the order, not which releases appear.** See [all settings and defaults](docs/preferences.md) for trackers, timeouts, sorting and search history.

<details>
<summary>Override settings for one run</summary>

```sh
SER_CLI_PROVIDERS=eztv,bay,knaben,torrentscsv ser-cli
```

Use any subset of those names. The override replaces the saved list. An empty list disables providers for that run. Boolean overrides accept `1` or `0`; an empty value keeps the saved setting.

| Setting | Default | Environment variable |
| --- | --- | --- |
| `providers` | `[]` | `SER_CLI_PROVIDERS` |
| `tcp_only` | `true` | `SER_CLI_TCP_ONLY` |
| `mpv_fullscreen` | `false` | `SER_CLI_MPV_FULLSCREEN` |
| `mpv_clean` | `false` | `SER_CLI_MPV_CLEAN` |

</details>

## Privacy and storage

TVmaze receives series queries. Wikidata receives movie queries and English Wikipedia receives article titles for previews. Opening Sources sends release searches to enabled providers for that media type. **TCP only** applies to peer transfers. DHT discovery uses UDP. See [peer discovery and cached metadata](docs/discovery.md).

| Default location | Contents |
| --- | --- |
| `~/.local/state/ser-cli/history.db` | Watch progress, favorites and saved searches |
| `~/.local/state/ser-cli/` | Private diagnostic logs. Logs rotate at 2 MiB; ser-cli keeps the ten newest closed logs plus active ones. |
| `~/.cache/ser-cli/` | Temporary media, catalog responses and discovery data |

`XDG_STATE_HOME` and `XDG_CACHE_HOME` override the corresponding base directories. Use **Manage data** to clear progress, searches or caches separately. Removing a search doesn't erase cached results. Set the search history limit to zero to clear and disable saved searches.

## Troubleshooting

Run `ser-cli --doctor` to check your setup and TVmaze connectivity. Add `--offline` to skip TVmaze. `ser-cli --check-playback` plays a silent local sample without joining a public swarm.

| Symptom | What to try |
| --- | --- |
| No releases | Check **Settings → Providers** and any `SER_CLI_PROVIDERS` override. For movies, enable Bay, Knaben or Torrents.csv. |
| Saved movie position unavailable | Try another source or play from the beginning. A shorter cut can end before your saved time. |
| HTTP 403 | The index refused the request. Check whether you have access or choose another authorized provider. |
| Wrong file or no peers | Try another release. `SER_CLI_TCP_ONLY=0 ser-cli` also allows µTP connections. |
| mpv closes or behaves unexpectedly | Try `SER_CLI_MPV_CLEAN=1 ser-cli` to rule out personal settings and scripts. |
| Startup fails | Check the setting named in the error. Rename the config file to try defaults and unset invalid overrides. |

Open **Manage data → Diagnostic logs** for recent logs. Review timestamps and playback positions before sharing them. See [how to read the logs](docs/checks.md#reading-session-logs) and [diagnose slow startup](docs/checks.md#playback-startup-timing).

## FAQ

**Why can I find a title but not play it?** TVmaze and Wikidata provide catalog information. Playback needs an enabled provider, a matching release and peers who have the data.

**Does it download the whole file?** Playback can start before the download finishes. Allow space for the entire selected file in `~/.cache/ser-cli/`. Normal exit removes temporary media, but a forced stop can leave files behind.

**Can I use my mpv setup and external subtitles?** Yes. mpv loads your usual configuration, bindings and scripts by default. You can drop a local subtitle file onto the mpv window. ser-cli handles resume positions itself. See [mpv overrides](docs/transport.md#mpv-overrides).

**Do I need Stremio or a debrid account?** No. ser-cli uses libtorrent directly.

**Does it run on Windows or macOS?** Linux is the supported platform. The standalone download targets Linux x86-64.

## Documentation

- [Movies](docs/movies.md) · [Watch progress and completion rules](docs/watching.md) · [Watchlist and catalog cache](docs/library.md)
- [Settings and release ranking](docs/preferences.md) · [Playback controls and mpv overrides](docs/transport.md)
- [Peer discovery and trackers](docs/discovery.md) · [Diagnostics and testing](docs/checks.md) · [Building the executable](docs/installation.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the project layout, development setup and full offline test command.

## Credits

[ani-cli](https://github.com/pystardust/ani-cli) inspired the keyboard-driven interface. Show listings, schedules and episode descriptions, including those in the screenshots, come from [TVmaze](https://www.tvmaze.com/) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Movie metadata comes from [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) under CC0. Shortened introductions by Wikipedia contributors use [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Press **I** on a film to see its article link and credits.

## License

ser-cli is available under the [MIT License](LICENSE). Third-party software and catalog data retain their own licenses.
