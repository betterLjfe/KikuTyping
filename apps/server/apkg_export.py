"""Produce a portable Anki package from the active, synced cards."""
import itertools
import json
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path

import genanki
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from storage import MEDIA, connect

export_router = APIRouter()


def model_for(mid, name, fields, count):
    # The sync protocol supplies fields and ordinals, not the original templates.
    front = next((key for key in ("Sentence", "Expression", "Front") if key in fields), fields[0])
    visible = [front] + [key for key in ("Image", "Audio") if key in fields and key != front]
    def render(keys):
        return "".join("<div>{{" + key + "}}</div>" for key in keys)

    templates = [
        dict(name=f"Card {i+1}", qfmt=render(visible),
             afmt="{{FrontSide}}<hr id=answer>" + render(k for k in fields if k not in visible))
        for i in range(count)
    ]
    return genanki.Model(mid, name, fields=[{"name": k} for k in fields], templates=templates,
                         css=".card {font:20px/1.6 sans-serif;text-align:center} img{max-width:100%}")


def build_package(db, directory, deck):
    db.execute("begin")
    db.execute("""CREATE TEMP TABLE selected AS
        SELECT c.id,c.nid,c.did,c.ord FROM cards c JOIN decks d ON d.id=c.did
        WHERE c.missing=0 AND c.nid NOT IN (SELECT nid FROM question_trash)
        AND (?='' OR d.name=? OR instr(d.name,?||'::')=1)""", (deck, deck, deck))
    db.execute("CREATE INDEX selected_notes ON selected(nid)")
    decks = {i: genanki.Deck(i, name) for i, name in db.execute(
        "SELECT id,name FROM decks WHERE id IN (SELECT did FROM selected)")}
    if not decks:
        raise HTTPException(422, "Không có thẻ để xuất. Hãy đồng bộ bằng KikuSync.")
    models = {}
    for mid, name, count, did in db.execute("""
        SELECT m.id,m.name,max(s.ord)+1,min(s.did) FROM selected s
        JOIN notes n ON n.id=s.nid JOIN models m ON m.id=n.mid GROUP BY m.id"""):
        fields = {}
        for raw, in db.execute("SELECT fields FROM notes WHERE mid=? AND id IN (SELECT nid FROM selected) ORDER BY modified DESC", (mid,)):
            fields.update(dict.fromkeys(json.loads(raw)))
        if not fields or not 1 <= count <= 512:
            raise HTTPException(422, "Mẫu thẻ không hợp lệ.")
        models[mid] = list(fields)
        decks[did].add_model(model_for(mid, name, list(fields), count))

    collection = directory / "collection.anki2"
    now = int(time.time())
    with closing(sqlite3.connect(collection)) as out, out:
        cursor = out.cursor()
        genanki.Package(list(decks.values())).write_to_db(cursor, now, itertools.count())
        for nid, guid, mid, raw, tags, mod in db.execute(
            "SELECT id,guid,mid,fields,tags,modified FROM notes WHERE id IN (SELECT nid FROM selected)"
        ):
            values = json.loads(raw)
            fields = [values.get(key, "") for key in models[mid]]
            cursor.execute("INSERT INTO notes VALUES(?,?,?,?,?,?,?,?,0,0,'')",
                           (nid, guid or genanki.guid_for("KikuTyping", str(nid)), mid, mod, -1,
                            " " + " ".join(json.loads(tags)) + " ", "\x1f".join(fields), fields[0]))
        for due, (cid, nid, did, ordinal) in enumerate(db.execute(
                "SELECT id,nid,did,ord FROM selected ORDER BY id"), 1):
            genanki.Card(ordinal).write_to_db(cursor, now, did, nid, iter([cid]), due)

    archive = directory / "KikuTyping.apkg"
    with zipfile.ZipFile(archive, "w") as package:
        package.write(collection, "collection.anki2")
        names = {}
        for name, digest in db.execute("""
            SELECT DISTINCT r.name,m.digest FROM refs r LEFT JOIN media m ON m.name=r.name
            WHERE r.nid IN (SELECT nid FROM selected) ORDER BY r.name"""):
            if not digest or not (MEDIA / digest).is_file():
                raise HTTPException(409, "Thiếu media. Hãy đồng bộ lại bằng KikuSync.")
            key = str(len(names))
            names[key] = name
            package.write(MEDIA / digest, key)
        package.writestr("media", json.dumps(names, ensure_ascii=False))
    return archive


@export_router.post("/api/admin/export")
def export(request: Request, deck: str = ""):
    if request.state.role != "admin":
        raise HTTPException(403)
    work = tempfile.TemporaryDirectory()
    try:
        with connect() as db:
            path = build_package(db, Path(work.name), deck)
        return FileResponse(path, filename=f"KikuTyping-{date.today()}.apkg",
                            media_type="application/octet-stream",
                            background=BackgroundTask(work.cleanup))
    except Exception:
        work.cleanup()
        raise
