# Peer discovery

## Network privacy

Opening **Sources** starts BitTorrent's distributed hash table (DHT) without
announcing a release. Going back discards the idle session. Selecting a release
or letting autoplay select one joins a public swarm. Peers can see your IP
address, and your client may upload data. Only use media you may receive and
redistribute. Local history and cache cleanup do not make BitTorrent anonymous.

While waiting for metadata, ser-cli retries DHT discovery on bootstrap and at
4, 16 and 36 seconds if no peers are connected and the timeout hasn't expired.
`tcp_only = true` limits peer transfers to TCP, not discovery: DHT still uses
UDP. Set `tcp_only = false` to allow µTP transfers too.

## Trackers

The default `trackers = []` leaves DHT enabled and adds no trackers. To
supplement DHT, use **Settings → Trackers** or add an array to `config.toml`.
Replace this example with a trusted public tracker before use:

```toml
trackers = ["udp://tracker.example:6969/announce"]
```

Use UDP, HTTP or HTTPS URLs without credentials. Keep the brackets even for
one URL. Trackers you contact can see your IP address and the selected torrent's
info hash. ser-cli rejects private torrents once it reads their metadata.

## Movie file selection

A [movie release](movies.md#sources) needs a single identifiable feature.
The player checks titles, years and episode markers inside the release,
skips extras and samples, and rejects ambiguous cuts. Choose **Try another
source** if the file cannot be identified.

## Episode file selection

ser-cli checks the paths inside a torrent for the requested episode. Starting
in 0.5.1, a folder can repeat the same episode tag as the video filename, as
in `Show.S01E02/Show.S01E02.mkv`. A conflicting episode tag in any parent
folder disqualifies the file.

For a single-episode release, ser-cli can also use a video filename with no
episode tag if the torrent contains exactly one supported, non-sample video
and its path has no conflicting tags. Since 0.5.1, this fallback ignores
companion files such as `.nfo` and subtitles.

Starting in 0.5.2, playback reports when the torrent contains no supported
video outside of samples. An index can advertise an episode even when its
torrent contains only an archive. Use **Try another source** to return to
the episode's release list.

## Cache and cleanup

The cache directory is `~/.cache/ser-cli/` or `$XDG_CACHE_HOME/ser-cli/`.

- `dht.bin` stores DHT routes for future sessions.
- `metadata/` stores public torrent info dictionaries. Filenames include torrent
  hashes, and the contents can reveal viewing activity. On access, ser-cli prunes
  entries older than seven days and limits this metadata to 32 MiB. Cached data
  must match the magnet hash and pass playback validation.
- Temporary media lives in a separate directory for each playback attempt.
  Allow space for the selected file. Normal exit removes the directory. After
  a forced stop, close all ser-cli instances before removing leftover media.

Use **Manage data → Clear streaming metadata** to remove saved DHT routes and
cached torrent info. This does not delete temporary media, the catalog cache,
watch history or [session logs](checks.md#reading-session-logs).
