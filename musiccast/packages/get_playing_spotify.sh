#!/bin/bash

# ================================================================
# MusicCast Get Playing Spotify
# ================================================================
# Reports what a Spotify account is playing, as a typed library key and a name.
# Uses the access token of HA's own Spotify integration: the account entity's config
# entry is found in the entity registry, its token in core.config_entries. HA refreshes
# that token while it polls the account, so it is read fresh on every call.
#
# The key is the playback context (playlist, album, artist) when there is one,
# otherwise the playing track. The name is fetched from the Web API; if that fails
# the name is empty and the caller picks one.
#
# Usage: ./get_playing_spotify.sh <account entity_id>
# Output: {"ok":true,"key":"spotify:<kind>:<id>","name":"..."} | {"ok":false,"reason":"..."}

ACCOUNT="${1}"

export PATH="/usr/bin:/bin:/usr/sbin:/sbin"

STORAGE="/config/.storage"
API="https://api.spotify.com/v1"

result_fail() {
  jq -n -c --arg r "$1" '{ok: false, reason: $r}'
  exit 0
}

[ -z "$ACCOUNT" ] && result_fail "no Spotify account set"

ENTRY=$(jq -r --arg e "$ACCOUNT" \
  '.data.entities[] | select(.entity_id == $e) | .config_entry_id // empty' \
  "$STORAGE/core.entity_registry" 2>/dev/null)
[ -z "$ENTRY" ] && result_fail "$ACCOUNT is not in the entity registry"

TOKEN=$(jq -r --arg id "$ENTRY" \
  '.data.entries[] | select(.entry_id == $id) | .data.token.access_token // empty' \
  "$STORAGE/core.config_entries" 2>/dev/null)
[ -z "$TOKEN" ] && result_fail "no Spotify token for $ACCOUNT"

api() {
  curl -s -m 5 --connect-timeout 3 -w '\n%{http_code}' -H "Authorization: Bearer $TOKEN" "$API/$1" 2>/dev/null
}

RESPONSE=$(api "me/player")
STATUS=$(echo "$RESPONSE" | tail -n 1)
BODY=$(echo "$RESPONSE" | sed '$d')

case "$STATUS" in
  200) ;;
  204) result_fail "Nothing is playing" ;;
  401) result_fail "the Spotify token has expired; HA renews it within a minute, try again" ;;
  000) result_fail "Spotify did not answer" ;;
  *)   result_fail "Spotify answered HTTP $STATUS" ;;
esac

KEY=$(echo "$BODY" | jq -r '.context.uri // .item.uri // empty' 2>/dev/null)
[ -z "$KEY" ] && result_fail "Nothing is playing"

KIND=$(echo "$KEY" | cut -d: -f2)
ID=$(echo "$KEY" | cut -d: -f3)
case "$KIND" in
  playlist|album|artist|track) ;;
  *) result_fail "Spotify plays a $KIND, which the library cannot hold" ;;
esac

if [ "$KIND" = "track" ]; then
  NAME=$(echo "$BODY" | jq -r '.item.name // empty' 2>/dev/null)
else
  QUERY=""
  [ "$KIND" = "playlist" ] && QUERY="?fields=name"
  NAME_RESPONSE=$(api "${KIND}s/$ID$QUERY")
  [ "$(echo "$NAME_RESPONSE" | tail -n 1)" = "200" ] \
    && NAME=$(echo "$NAME_RESPONSE" | sed '$d' | jq -r '.name // empty' 2>/dev/null)
fi

jq -n -c --arg k "$KEY" --arg n "${NAME:-}" '{ok: true, key: $k, name: $n}'
