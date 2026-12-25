#!/bin/sh
set -eu

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
export TRACKR_SERVER_SHARE="$here/../../../config"

fail() {
  printf 'trackr-server test failed: %s\n' "$1" >&2
  exit 1
}

scenario() {
  export XDG_CONFIG_HOME="$work/$1/config" XDG_DATA_HOME="$work/$1/data"
  mkdir -p "$XDG_CONFIG_HOME/trackr"
}

token() {
  sed -n 's/^TRACKR_TOKEN=//p' "$XDG_CONFIG_HOME/trackr/$1"
}

run_setup() {
  sh "$here/trackr-server" setup >/dev/null
}

scenario fresh
run_setup
first=$(token server.env)
test "${#first}" -eq 64 || fail 'no token was generated'
test "$(token ui.env)" = "$first" || fail 'the app got another token'
test "$(stat -c %a "$XDG_CONFIG_HOME/trackr/server.env")" = 600 || fail 'server.env is not private'
run_setup
test "$(token server.env)" = "$first" || fail 'setup replaced the token'

scenario local
printf 'TRACKR_API_URL=http://127.0.0.1:8000\nTRACKR_TOKEN=kept-token\n' >"$XDG_CONFIG_HOME/trackr/ui.env"
run_setup
test "$(token server.env)" = kept-token || fail 'the local token was not reused'

scenario remote
printf 'TRACKR_API_URL=https://news.example\nTRACKR_TOKEN=remote-token\n' >"$XDG_CONFIG_HOME/trackr/ui.env"
run_setup
test "$(token server.env)" != remote-token || fail 'a remote token was reused'
test "$(token ui.env)" = remote-token || fail 'the remote settings were replaced'
printf '%s\n' 'trackr-server setup: ok'
