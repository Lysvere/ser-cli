# Playback dashboard

The terminal shows milestones timed from release selection. During startup, a moving bar indicates activity because mpv supplies no fixed buffering target. Esc or S returns to sources and R retries.

![Startup example](buffering.png)

After the first frame or audio starts, use mpv to pause and seek. The bar tracks playback position twice per second when duration is known. Peer counts show connected and known peers. Speed measures torrent payload downloads. Sent counts bytes delivered to mpv, while buffered time comes from mpv's cache.

![Playback example](playing.png)

These terminal captures use sample readings. Small terminals show a shorter layout. Redirected output still prints phase changes.
