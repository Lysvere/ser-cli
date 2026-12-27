# Playback controls

While waiting for peers, metadata or player startup, press Esc or S to return to releases, R to restart the release, or Ctrl+C to quit. Startup reports elapsed time, timeout, peers, throughput and measured delivery as available. Bytes sent to mpv are not a download percentage. Buffered seconds come from mpv. After playback starts, use the player controls.

On failure, choose another release, retry, inspect logs or return to the movie or episode list. Failed releases are marked in the list during the session. S on the list cycles sort order. Use ? for controls or F1 while typing.

If a movie release ends before the saved position, choose another source or start from the beginning. The [resume position](movies.md#playback-and-completion) stays available until playback succeeds. Movies always return to the list they were opened from.

Autoplay defaults to off. When enabled, natural EOF starts a ten-second countdown if another released episode exists. Enter starts immediately; Esc cancels. This can initiate another P2P transfer and upload without prompting for a source. Quitting, failure and cancellation do not trigger autoplay.

## mpv overrides

By default, mpv loads your `mpv.conf`, `input.conf` and scripts. If playback
behaves unexpectedly, try `SER_CLI_MPV_CLEAN=1 ser-cli`. This skips user
configuration, bindings and scripts, enables mpv's cache and keeps ser-cli's
progress script. Only load scripts you trust: they can change settings at runtime.

In both modes, ser-cli passes these options to mpv:

- **Progress:** `progress.lua` reports playback position and completion. ser-cli
  disables mpv's automatic resume and position saving. It seeks to the saved
  position on resume and skips the seek to zero on a fresh start.
- **Window and exit:** ser-cli requests a window immediately and sets the movie
  title and year or the series and episode title. `mpv_fullscreen = true`
  forces fullscreen. Otherwise mpv decides. File and playlist looping, idle
  mode and keep-open are off so control returns to ser-cli when playback ends.
- **Terminal:** mpv ignores terminal input and limits messages to errors without
  color. Use the player window for playback controls.
- **Stream:** ser-cli disables yt-dlp and external references and restricts the
  libavformat demuxer to `mov`, `matroska` and `wav`.
