#!/bin/sh
set -eu
cd "$(dirname "$0")/../dist"
sha256sum -c SHA256SUMS
export bin=$PWD/ser-cli-linux-x86_64
chmod +x "$bin"
HOME=$(mktemp -d)
export HOME
trap 'rm -rf "$HOME"' EXIT
unset XDG_CONFIG_HOME XDG_STATE_HOME XDG_CACHE_HOME XDG_DATA_HOME
cd "$HOME"
test "$("$bin" --version)" = "ser-cli $1"
"$bin" --help >help
cat help
grep -Fq -- "--movie" help
(sleep 1; printf "\033") | TERM=xterm LANG=C.UTF-8 timeout 15 script -qec '"$bin"' /dev/null >screen
grep -q "Search series" screen
grep -q "Search movies" screen
"$bin" --check-playback
