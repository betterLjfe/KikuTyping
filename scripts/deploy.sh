#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec 9>.deploy.lock
flock -n 9 || exit 0
image=ghcr.io/betterljfe/kikutyping:main
export KIKU_IMAGE="$image"
compose() { docker compose -f docker-compose.yml -f compose.registry.yml "$@"; }
docker pull "$image"
new=$(docker image inspect -f '{{.Id}}' "$image")
id=$(compose ps -aq kikutyping)
old=
if [[ -n "$id" ]]; then
  old=$(docker inspect -f '{{.Image}}' "$id")
  if [[ "$old" == "$new" && $(docker inspect -f '{{.State.Health.Status}}' "$id") == healthy ]]; then exit 0; fi
fi
if [[ -f .failed-image && $(cat .failed-image) == "$new" ]]; then exit 1; fi
if [[ -f data/database/kikutyping.sqlite ]]; then
  bash scripts/backup.sh
fi
if compose up -d --no-build --pull never --wait --wait-timeout 150 kikutyping; then
  : > .failed-image
  exit 0
fi
echo "$new" > .failed-image
if [[ -n "$old" && "$old" != "$new" ]]; then
  docker tag "$old" kikutyping-local:rollback
  export KIKU_IMAGE=kikutyping-local:rollback
  compose up -d --no-build --pull never --wait --wait-timeout 150 kikutyping
fi
exit 1
