#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
omarchy plugin validate .
bash check.sh
id=$(jq -r .id manifest.json)
target="$HOME/.config/omarchy/plugins/$id"
if [[ -d "$target/.git" || -L "$target" ]]; then
  echo "Existing managed plugin at $target. Update that checkout directly." >&2
  exit 1
fi
install -Dm644 -t "$target/i18n" i18n/*.json
install -Dm644 -t "$target" Tracker.qml Alerts.js notify.py check.sh machines.py tracker.py presence.mjs manifest.json
omarchy plugin validate "$target"
omarchy-shell shell reloadPlugins
if (( $# == 0 )); then set -- --section right; fi
omarchy bar put "$id" "$@"
