#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
test -f data/database/kikutyping.sqlite
mkdir -p data/backups
target=$(mktemp -d data/backups/backup-XXXXXXXX)
python3 - "$target" <<'PY'
import sqlite3,sys,pathlib,shutil
dest=pathlib.Path(sys.argv[1])
(dest/'database').mkdir()
db='database/kikutyping.sqlite'
src=sqlite3.connect('file:data/'+db+'?mode=ro',uri=True)
out=sqlite3.connect(dest/db)
src.backup(out)
if out.execute('pragma integrity_check').fetchone()!=('ok',):
    raise RuntimeError('Invalid database')
out.close()
shutil.copytree('data/media',dest/'media',ignore=shutil.ignore_patterns('*.part.mp3'))
(dest/'complete').touch()
print(dest)
PY
