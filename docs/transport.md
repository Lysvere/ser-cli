# Playback controls

While waiting for peers, metadata or player startup, press Esc or S to return to releases, R to restart the release, or Ctrl+C to quit. Startup reports elapsed time, timeout, peers, throughput and measured delivery as available. Bytes sent to mpv are not a download percentage. Buffered seconds come from mpv. After playback starts, use the player controls.

On failure, choose another release, retry, inspect logs or return to episodes. Failed releases are marked in the list during the session. S on the list cycles sort order. Use ? for controls or F1 while typing.

Autoplay defaults to off. When enabled, natural EOF starts a ten-second countdown if another released episode exists. Enter starts immediately; Esc cancels. This can initiate another P2P transfer and upload without prompting for a source. Quitting, failure and cancellation do not trigger autoplay.
