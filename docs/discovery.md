# Peer discovery

Opening the source picker starts DHT without announcing a release. Selecting a
row uses that session and retries discovery on bootstrap and at 4, 16 and 36
seconds when disconnected. Back discards the idle session.

Under the XDG cache directory, ser-cli stores DHT routes in dht.bin and public
info dictionaries in metadata/ for seven days (32 MiB, pruned on access).
These can reveal viewing activity. Delete both while idle to clear them.
Cached metadata must match the magnet hash and pass playback validation.

Optional TOML trackers are contacted for selected hashes and can see your IP.
Use an array of strings even when configuring just one tracker.
