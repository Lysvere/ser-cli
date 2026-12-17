# Streaming measurements

The single HTTP reader waits on libtorrent's alert descriptor and checks for
disconnects every 100 ms while blocked on pieces. Upcoming pieces receive
deadlines 250 ms apart within 16 MiB and 16 pieces. Discontinuous reads clear
the previous window. Diagnostics include resume status, range boundaries,
piece waits and one-second payload samples during the first 30 seconds.

## December 17, 2026

Arch Linux public ISO, libtorrent 2.1.3, TCP, DHT, no trackers. Selected file
zero directly and consumed the first 16 MiB. Seconds from session setup to
metadata / first piece / 16 MiB, rounded. No time in the source menu.
Five completed runs per version. A baseline batch hit its 150 s limit after
three completions and was supplemented with two runs.

| Run | Original | Updated |
| --- | --- | --- |
| 1 | 5.41 / 7.61 / 33.66 | 6.11 / 10.07 / 20.39 |
| 2 | 5.40 / 12.54 / 57.74 | 0.047 / 8.00 / 10.99 |
| 3 | 4.75 / 11.52 / 33.53 | 0.050 / 12.75 / 25.37 |
| 4 | 5.51 / 7.83 / 31.40 | 0.048 / 4.87 / 7.95 |
| 5 | 5.61 / 8.37 / 32.22 | 0.046 / 7.10 / 48.06 |

Only updated runs 2–5 reused metadata and routes. Median first piece moved
from 8.37 to 8.00 s and median 16 MiB from 33.53 to 20.39 s. Public peer
variation, possible overlap of benchmark batches and cache reuse prevent
attribution to scheduling alone. Cold discovery and sustained speeds need
more data. The cold metadata and first-piece targets were missed.

A separate loopback seeder delivered a generated five-second 320x240 MKV
with 16 KiB pieces via the bridge. Five runs per configuration and version,
mpv null output, lavf, one frame then exit. Median elapsed including exit
went from 1.712 to 1.613 s with --no-config and 1.762 to 1.562 s with user
settings. This does not reproduce a long remote resume or measure first
frame on a display.
