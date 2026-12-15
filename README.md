# ser-cli

If playback stalls after metadata arrives, retry with `SER_CLI_TCP_ONLY=1` in front of your usual command. This disables µTP for peer transfers, not UDP for DHT discovery. TCP-only mode can reduce the number of reachable peers. A piece timeout reports the current connected peer count and download rate; player errors include the mpv exit status.

Linux series browser. Search and episode metadata by [TVmaze](https://www.tvmaze.com/) under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/). Searches EZTV and Bay directly; no Stremio or debrid required. Sources can be unavailable or incomplete. Use only media you may receive and redistribute. Choosing a release joins a public BitTorrent swarm: peers can see your IP and your client may upload. No anonymity is provided.

**Release providers are disabled by default.** The source check returned HTTP 403 (Forbidden), so live availability is unverified. You can browse TVmaze without enabling a provider. Confirm that you are authorized to access each index and share the material before opting in. For one provider, run `SER_CLI_PROVIDERS=eztv ./ser-cli` or `SER_CLI_PROVIDERS=bay ./ser-cli`. If authorized for both, run `SER_CLI_PROVIDERS=eztv,bay ./ser-cli`.

On Arch install `python libtorrent-rasterbar fzf mpv` and `ffmpeg` for tests. Run from this checkout with `./ser-cli` or `./ser-cli north pier`. To use from anywhere, put the checkout directory on PATH. Do not copy only the launcher. Use `/usr/bin/python3 -B -m unittest -v test_ser` to test offline.

Type to filter, arrows to move, Enter to select, Esc to go back in menus. Empty search returns home. In mpv use q to quit and save position, arrows to seek, v for embedded subtitles. Continue watching lists partially watched episodes. Natural completion offers the next released episode. Release sizes include the whole pack. Match failures and missing peers: choose another release. Catalog data is separate from stream availability.

History lives at `$XDG_STATE_HOME/ser-cli/history.db` (default `~/.local/state/ser-cli/history.db`). Remove that database with ser-cli closed to forget history. Temporary media lives under `$XDG_CACHE_HOME/ser-cli` (default `~/.cache/ser-cli`). Allow space for the selected file. Normal exit cleans it up; a hard kill may leave data. No background service.