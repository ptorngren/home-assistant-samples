#!/bin/bash
# ================================================================
# musiccast_presets_fetcher.sh
# Pre-fetch presets for all known MusicCast players
# ================================================================
# Reads media_players.csv, curls getPresetInfo for each player in
# parallel, outputs JSON keyed by entity_id.
#
# A player that does not answer gets one sequential retry with longer
# timeouts. If that fails too, its entry comes from the previous run's
# result (CACHE_FILE), so a briefly busy player keeps its presets. Only
# players listed in the CSV are filled from the cache. The cache lives in
# /tmp and is empty after an HA restart.
#
# Output: {"presets": {"media_player.kitchen": [...], ...}}
# Used by: command_line sensor.musiccast_media_player_presets

export PATH="/usr/bin:/bin:/usr/sbin:/sbin"

CSV_FILE="/config/packages/musiccast/data/media_players.csv"
CACHE_FILE="/tmp/musiccast_presets_cache.json"

if [ ! -f "$CSV_FILE" ]; then
  echo '{"presets":{}}'
  exit 0
fi

# ================================================================
# FETCH FUNCTION (exported for xargs subshells)
# ================================================================

# Arguments: $1=ip|entity (pipe-separated), $2=connect timeout (s, default 2),
#            $3=total timeout (s, default 3)
# Uses exported TEMP_DIR for result files
fetch_presets() {
  local ip="${1%%|*}"
  local entity="${1#*|}"
  local connect_timeout="${2:-2}"
  local max_time="${3:-3}"

  response=$(curl -s -m "$max_time" --connect-timeout "$connect_timeout" \
    -H "X-AppName: MusicCast/1.0" \
    "http://$ip/YamahaExtendedControl/v1/netusb/getPresetInfo" 2>/dev/null | tr -d '\0')

  preset_info=$(echo "$response" | jq -c 'select(.response_code == 0) | .preset_info | to_entries | map(select(.value.text != "")) | map({text: .value.text, input: .value.input, num: (.key + 1)})' 2>/dev/null)

  if [ -n "$preset_info" ] && [ "$preset_info" != "null" ]; then
    # Entity IDs (media_player.foo) are safe as filenames after replacing dots
    filename=$(echo "$entity" | tr '.' '_')
    echo "$entity|$preset_info" > "$TEMP_DIR/$filename"
  fi
}

export -f fetch_presets

# ================================================================
# PARALLEL FETCH
# ================================================================

TEMP_DIR=$(mktemp -d)
export TEMP_DIR

# Read CSV, skip comments / blank lines / unmatched (0.0.0.0) entries
# into ip|entity pairs, one per line
PLAYERS=$(while IFS='=' read -r ip entity; do
  case "$ip" in
    \#*|'') continue ;;   # comment or blank line
    0.0.0.0) continue ;;  # unmatched entity from network scan
  esac
  [ -z "$entity" ] && continue
  echo "$ip|$entity"
done < "$CSV_FILE")

# Parallel curl (-P 20)
[ -n "$PLAYERS" ] && printf '%s\n' "$PLAYERS" | xargs -P 20 -I {} bash -c 'fetch_presets "{}"'

# ================================================================
# RETRY
# ================================================================

# One sequential attempt with longer timeouts for each player that did not answer
while IFS= read -r pair; do
  [ -z "$pair" ] && continue
  entity="${pair#*|}"
  [ -f "$TEMP_DIR/$(echo "$entity" | tr '.' '_')" ] || fetch_presets "$pair" 5 8
done <<< "$PLAYERS"

# ================================================================
# ASSEMBLE RESULTS
# ================================================================

RESULT='{}'

for result_file in "$TEMP_DIR"/*; do
  [ -f "$result_file" ] || continue
  line=$(cat "$result_file")
  entity="${line%%|*}"
  preset_json="${line#*|}"
  RESULT=$(printf '%s' "$RESULT" | jq --arg e "$entity" --argjson p "$preset_json" '. + {($e): $p}')
done

# Players that failed both attempts keep their entry from the previous run
if [ -f "$CACHE_FILE" ]; then
  while IFS= read -r pair; do
    [ -z "$pair" ] && continue
    entity="${pair#*|}"
    [ -f "$TEMP_DIR/$(echo "$entity" | tr '.' '_')" ] && continue
    cached=$(jq -c --arg e "$entity" '.[$e] // empty' "$CACHE_FILE" 2>/dev/null)
    [ -n "$cached" ] || continue
    RESULT=$(printf '%s' "$RESULT" | jq --arg e "$entity" --argjson p "$cached" '. + {($e): $p}')
  done <<< "$PLAYERS"
fi

printf '%s' "$RESULT" > "$CACHE_FILE.tmp" && mv "$CACHE_FILE.tmp" "$CACHE_FILE"

printf '{"presets":%s}\n' "$RESULT"

rm -rf "$TEMP_DIR"