#!/bin/bash
# ROSENAU GAMES INSTALLER AND UPDATER - brings the games on this box to the newest build, straight from the internet.  "RosenauUpdater.sh --auto [game ...]" works without a window.
DATA="${UPDATER_DATA:-/userdata}"
DIR="$(dirname "$(readlink -f "$0")")/rosenauupdater"
LOG=$DATA/system/logs/rosenau-updater.log
mkdir -p $DATA/system/logs $DATA/system/rosenau-updater
[ -f "$LOG" ] && mv -f "$LOG" "${LOG%.log}.prev.log"
echo "=== the Updater $(date) ===" > "$LOG"
cd /
# one at a time; code 77 = the Updater has just updated itself
exec 9> $DATA/system/rosenau-updater/lock
flock -n 9 || { echo "already running" >> "$LOG"; exit 0; }
for i in 1 2; do
  PYTHONDONTWRITEBYTECODE=1 python3 "$DIR/main.py" "$@" >> "$LOG" 2>&1; rc=$?
  [ $rc -eq 77 ] || break
done
echo "=== exit code $rc ===" >> "$LOG"
if [ $rc -eq 78 ]; then   # a game closed itself to be updated: start it again, without holding the lock
  exec 9>&-
  exec bash "$(cat $DATA/system/rosenau-updater/back)"
fi
exit $rc
