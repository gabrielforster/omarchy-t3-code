#!/bin/bash
# Native Omarchy installs load QML directly. Keep this probe usable without
# Python, Node, jq, or a running T3 server. Only fixed values cross into QML.
set -u
paired=false
[[ -s "${XDG_CONFIG_HOME:-$HOME/.config}/omarchy-t3-code/peers.json" ]] && paired=true
python=false
live=ok
notify=false
links=false
launcher=''
data=false
home=${T3CODE_HOME:-"$HOME/.t3"}/userdata

python3 -c 'import sqlite3, sys; sys.exit(sqlite3.sqlite_version_info < (3,38))' 2>/dev/null && python=true
[[ -r "$home/statev2.sqlite" && -r "$home/environment-id" ]] && data=true
if ! node --input-type=module -e 'if (typeof import.meta.main !== "boolean" || typeof WebSocket !== "function") process.exit(1)' >/dev/null 2>&1; then
  live=node
elif ! command -v t3 >/dev/null; then
  live=cli
fi
command -v notify-send >/dev/null && notify=true
if command -v xdg-open >/dev/null && [[ -n $(xdg-mime query default x-scheme-handler/t3code 2>/dev/null) ]]; then
  links=true
fi
if command -v gtk-launch >/dev/null; then
  for id in t3code com.t3tools.T3Code; do
    for dir in "${XDG_DATA_HOME:-$HOME/.local/share}" /usr/local/share /usr/share; do
      if [[ -r "$dir/applications/$id.desktop" ]]; then
        launcher=$id
        break 2
      fi
    done
  done
fi
printf '{"paired":%s,"python":%s,"data":%s,"live":"%s","notify":%s,"links":%s,"launcher":"%s"}\n' \
  "$paired" "$python" "$data" "$live" "$notify" "$links" "$launcher"
