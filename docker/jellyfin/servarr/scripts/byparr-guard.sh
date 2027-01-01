#!/bin/bash
# Byparr leak guard (owner 2027-01-02). Byparr can leave browsers running after failed requests (its issue #462) and
# still look healthy. Cron */5: when no request came in for 4 minutes, any browser still running, a full /tmp or high
# memory is a leak, so restart it. Also restarts it when it stops answering. The hard cap is in the compose file.
# A container stopped by hand is left alone. --dry: print only.
set -u
C=byparr; IDLE=4m; MAX_MB=700; TMP_MAX=60
[ "$(docker inspect -f '{{.State.Running}}' $C 2>/dev/null)" = true ] || exit 0
up=$(( $(date +%s) - $(date -d "$(docker inspect -f '{{.State.StartedAt}}' $C)" +%s) ))
[ $up -lt 240 ] && exit 0
why=""
if ! docker exec $C curl -sf -m 10 -o /dev/null http://127.0.0.1:8191/health; then
  why="not answering"
elif [ "$(docker logs --since $IDLE $C 2>&1 | grep -cE '/v1| From: ')" -eq 0 ]; then
  n=$(docker top $C -eo pid,comm 2>/dev/null | grep -ciE 'firefox|camoufox|Web Content|Isolated')
  mb=$(docker exec $C cat /sys/fs/cgroup/memory.stat | awk '$1=="anon"||$1=="shmem"{s+=$2} END{print int(s/1048576)}')
  t=$(docker exec $C df --output=pcent /tmp | tail -1 | tr -dc 0-9)
  [ "$n" -gt 0 ] && why="$n browser processes left while idle"
  [ "$mb" -gt $MAX_MB ] && why="$why; ${mb} MB while idle"
  [ "${t:-0}" -gt $TMP_MAX ] && why="$why; /tmp ${t}% full"
  [ "${1:-}" = --dry ] && echo "idle: browsers=$n mem=${mb}MB tmp=${t}%"
elif [ "${1:-}" = --dry ]; then echo busy; fi
[ -z "$why" ] && exit 0
echo "$(date '+%F %T') restart: ${why#; }"
[ "${1:-}" = --dry ] || docker restart -t 10 $C >/dev/null
