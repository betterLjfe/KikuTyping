"""Copy an offline legacy SQLite database to a new installation only."""

import sqlite3
import sys
from pathlib import Path

source = Path(sys.argv[1]).resolve(strict=True)
target = Path(__file__).resolve().parents[1] / "data/database/kikutyping.sqlite"
target.parent.mkdir(parents=True, exist_ok=True)
original = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
for table in ("practice_sessions", "practice_answers"):
    print(table, original.execute("SELECT count(*) FROM " + table).fetchone()[0])
if original.execute("PRAGMA integrity_check").fetchone() != ("ok",):
    sys.exit("Invalid database")
if original.execute("pragma user_version").fetchone()[0]:
    sys.exit("Expected original practice.db")
target.touch(exist_ok=False)
copy = sqlite3.connect(target)
original.backup(copy)
copy.close()
original.close()
