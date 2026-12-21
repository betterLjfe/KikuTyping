import json, os, sqlite3, tempfile
from contextlib import contextmanager, closing
from pathlib import Path
from common import digest, fingerprint, references

ROOT = Path(os.environ["KIKU_DATA"]).resolve()
DB = ROOT / "database/kikutyping.sqlite"
MEDIA = ROOT / "media"
for folder in (DB.parent, MEDIA, ROOT / "backups"):
    folder.mkdir(parents=True, exist_ok=True)


@contextmanager
def connect():
    with closing(sqlite3.connect(DB, timeout=30)) as c, c:
        yield c


def migrate():
    with connect() as c:
        c.execute("pragma journal_mode=wal")
        for file in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if int(file.stem) > c.execute("pragma user_version").fetchone()[0]:
                c.executescript("BEGIN IMMEDIATE;\n" + file.read_text() + "\nCOMMIT;")


def provider(action, params):
    with connect() as c:
        if action == "version":
            return 6
        if action == "deckNames":
            return [
                r[0]
                for r in c.execute(
                    "select distinct name from decks join cards on did=decks.id where missing=0 and nid not in (select nid from question_trash) order by name"
                )
            ]
        if action == "findNotes":
            name = params["deck"]
            return [
                r[0]
                for r in c.execute(
                    "select distinct nid from cards join decks on did=decks.id where missing=0 and nid not in (select nid from question_trash) and (name=? or instr(name,?||'::')=1)",
                    (name, name),
                )
            ]
        if action == "notesInfo":
            ids = params["notes"]
            rows = c.execute(
                "select notes.id,name,fields from notes join models on mid=models.id where notes.id in ("
                + ",".join("?" * len(ids))
                + ")",
                ids,
            )
            return [
                {
                    "noteId": i,
                    "modelName": name,
                    "fields": {k: {"value": v} for k, v in json.loads(fields).items()},
                }
                for i, name, fields in rows
            ]
        raise ValueError(action)


def put_media(c, name, data):
    if not data or len(data) > 64 << 20 or not name:
        raise ValueError("media size")
    sha = digest(data)
    path = MEDIA / sha
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=MEDIA, delete=False) as f:
            f.write(data)
        os.replace(f.name, path)
    c.execute("replace into media values(?,?)", (name, sha))
    return sha


def save(c, n):
    i = n["id"]
    old = c.execute(
        "select guid,digest,modified from notes where id=?", (i,)
    ).fetchone()
    guid = n.get("guid")
    if old and guid and old[0] and guid != old[0]:
        raise ValueError("conflicting GUID")
    if old and n["mod"] < old[2]:
        raise ValueError("older note")
    sha = fingerprint(n)
    c.execute("replace into models values(?,?)", (n["mid"], n["model"]))
    c.execute(
        "replace into notes values(?,?,?,?,?,?,?,unixepoch())",
        (
            i,
            guid or (old and old[0]),
            n["mid"],
            json.dumps(n["fields"], ensure_ascii=False),
            json.dumps(n["tags"]),
            n["mod"],
            sha,
        ),
    )
    c.execute("delete from refs where nid=?", (i,))
    c.executemany(
        "insert into refs values(?,?)", ((i, name) for name in references(n["fields"]))
    )
    for cid, did, name, ord_ in n["cards"]:
        c.execute("replace into decks values(?,?)", (did, name))
        c.execute(
            "replace into cards(id,nid,did,ord) values(?,?,?,?)", (cid, i, did, ord_)
        )
    return "new" if not old else "unchanged" if old[1] == sha else "updated"


def record(c, report):
    c.execute("insert into sync_history values(unixepoch(),?)", (json.dumps(report),))
    return report
