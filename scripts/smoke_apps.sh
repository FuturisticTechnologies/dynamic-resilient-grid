#!/usr/bin/env bash
# Post-deploy smoke test (DRG-170). Each URL must return HTTP 200 within the retry
# budget. Pass full URLs, for example:
#   scripts/smoke_apps.sh https://api/health https://dash/_stcore/health
set -uo pipefail

ATTEMPTS=${SMOKE_ATTEMPTS:-20}
DELAY=${SMOKE_DELAY_SECONDS:-15}
status=0

for url in "$@"; do
  healthy=0
  for attempt in $(seq 1 "$ATTEMPTS"); do
    if curl -fsS --max-time 10 -o /dev/null "$url"; then
      healthy=1
      break
    fi
    echo "  not healthy yet: $url ($attempt/$ATTEMPTS)"
    sleep "$DELAY"
  done
  if [[ $healthy -eq 1 ]]; then
    echo "OK   $url"
  else
    echo "FAIL $url"
    status=1
  fi
done
exit $status
