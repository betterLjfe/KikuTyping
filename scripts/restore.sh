#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
src=${1:?Specify backup directory}
test -f "$src/complete"
test -f "$src/database/kikutyping.sqlite"
test -d "$src/media"
mkdir -p data/backups
stage=$(mktemp -d data/backups/stage-XXXXXXXX)
cp -R "$src/database" "$src/media" "$stage/"
python3 - "$stage" <<'PY'
import sqlite3,sys,pathlib
root=pathlib.Path(sys.argv[1])
db=sqlite3.connect(root/'database/kikutyping.sqlite')
if db.execute('pragma integrity_check').fetchone()!=('ok',) or any(not (root/'media'/h).is_file() for h, in db.execute('select digest from media')):
    sys.exit('Invalid backup')
db.execute('delete from logins')
db.commit()
PY
docker compose stop kikutyping
if test -f data/database/kikutyping.sqlite; then sh scripts/backup.sh; fi
old=$(mktemp -d data/backups/original-XXXXXXXX)
for name in database media; do
  if test -d "data/$name"; then mv "data/$name" "$old/"; fi
  mv "$stage/$name" data/
done
docker compose up -d
