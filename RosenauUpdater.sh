#!/bin/bash
# ROSENAU PRODUCTIONS UPDATER - brings the games on this box to the newest build, straight from the internet.  "RosenauUpdater.sh --auto [game ...]" works without a window.
DIR="$(dirname "$(readlink -f "$0")")/rosenauupdater"
LOG=/userdata/system/logs/rosenau-updater.log
mkdir -p /userdata/system/logs /userdata/system/rosenau-updater
[ -f "$LOG" ] && mv -f "$LOG" "${LOG%.log}.prev.log"
echo "=== the Updater $(date) ===" > "$LOG"
cd /
# one at a time; code 77 = the Updater has just updated itself
exec 9> /userdata/system/rosenau-updater/lock
flock -n 9 || { echo "already running" >> "$LOG"; exit 0; }
for i in 1 2; do
  PYTHONDONTWRITEBYTECODE=1 python3 "$DIR/main.py" "$@" >> "$LOG" 2>&1; rc=$?
  [ $rc -eq 77 ] || break
done
echo "=== exit code $rc ===" >> "$LOG"
exit $rc
