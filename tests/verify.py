"""Run separately from the local suite. Uses a fresh temporary database."""

import base64, hashlib, json, os, sys, tempfile, zipfile, subprocess, sqlite3, io
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "apps/server"), str(root / "apps/kikusync")]
from fastapi.testclient import TestClient
from KikuSync import Client
from common import digest
import zstandard


def verify(data):
    token = os.urandom(32).hex()
    password = os.urandom(16).hex()
    os.environ.update(
        KIKU_DATA=data,
        TOKEN_HASH=digest(token.encode()),
        PASSWORD_HASH="test."
        + hashlib.scrypt(
            password.encode(), salt=b"test", n=32768, r=8, p=3, maxmem=128 << 20
        ).hex(),
    )
    import main, storage

    client = TestClient(
        main.app, base_url="https://testserver", headers={"X-Kiku": "1"}
    )
    for path in ["/api/decks", "/api/media/file.jpg", "/api/history"]:
        assert client.get(path).status_code == 401
    assert client.post("/api/sync/ping", json={}).status_code == 401
    assert client.post("/login", json={"password": password}).status_code == 200
    assert client.get("/").status_code == 200

    def post(path, **kw):
        res = client.post(path, json=kw)
        assert res.status_code == 200, (path, res.text)
        return res.json()

    assert (
        post("/api/preferences", revision=0, speed=1.25, mode="kanji")["revision"] == 1
    )
    assert client.post("/api/preferences", json={"revision": 0}).status_code == 409
    assert client.get("/api/preferences").json()["speed"] == 1.25
    sample = root / "docs/Selected Notes.apkg"
    from apkg_fixture import package
    assert client.post("/api/import/upload", content=b"x").status_code in (404,405)
    report = package(sample)
    assert report == dict(
        decks=["Video"],
        notes=1,
        media=2,
        models={
            "VideoBasic": "Sentence Word Definition Image Audio Source URL CreatedAt Hint UnknownWords".split()
        },
    )
    assert package(sample, True)["new"] == 1
    assert package(sample, True)["unchanged"] == 1
    viewer_password = os.urandom(18).hex()
    post("/api/admin/viewer", password=viewer_password)
    viewer = TestClient(main.app, base_url="https://testserver", headers={"X-Kiku": "1"})
    assert viewer.post("/login", json={"password":viewer_password}).json()["role"]=="viewer"
    for url in ["/admin", "/api/resume", "/api/questions?mode=trash", "/api/preferences"]:
        assert viewer.get(url).status_code == 403
    result = viewer.get("/api/questions?mode=unseen").json()
    assert not result["admin"] and result["total"] == 1
    item = result["items"][0]
    assert viewer.get(item["audio"][0]).status_code == 200
    base = "/api/questions/" + item["id"]
    for url in [base+"/delete", base+"/restore", "/api/admin/viewer", "/api/sessions", "/api/import/upload"]:
        assert viewer.post(url, json={}).status_code == 403
    assert viewer.post("/api/admin/export", json={}).status_code == 403
    exported = client.post("/api/admin/export", params={"deck":"Video"}, json={})
    assert exported.status_code == 200
    assert package(io.BytesIO(exported.content)) == report
    post(base+"/delete")
    assert client.post("/api/admin/export", json={}).status_code == 422
    assert viewer.get("/api/questions").json()["total"] == 0
    assert viewer.get(item["audio"][0]).status_code == 404
    assert client.get("/api/questions?mode=trash").json()["total"] == 1
    assert client.get("/api/decks").json()["decks"] == []
    package(sample, True)
    assert viewer.get("/api/questions").json()["total"] == 0
    post(base+"/restore")
    assert viewer.get("/api/questions").json()["total"] == 1
    post("/api/admin/viewer", disable=True)
    assert viewer.get("/api/questions").status_code == 401
    print("Viewer permissions, deletion, reimport, restore and revocation OK")
    print(report)
    with storage.connect() as c:
        nid, mid, mod, fields = c.execute(
            "select id,mid,modified,fields from notes"
        ).fetchone()
        fields = json.loads(fields)
        cid, did = c.execute("select id,did from cards").fetchone()
        assert c.execute("select count(*) from notes").fetchone() == (1,)
    with zipfile.ZipFile(sample) as z:

        def read(name):
            return zstandard.ZstdDecompressor().stream_reader(z.open(name)).read()

        b = read("collection.anki21b")
        src = sqlite3.connect(":memory:")
        src.deserialize(b[:18] + b"\1\1" + b[20:])
        assert list(fields.values()) == src.execute(
            "select flds from notes"
        ).fetchone()[0].split("\x1f")
        assert "面倒" in fields["Sentence"] and "<span" in fields["Sentence"]
        session = post("/api/sessions", deck_name="Video")
        assert client.get("/api/resume").json()["id"] == session["id"]
        card = session["cards"][0]
        assert client.get(card["image_url"]).content == read("0")
        url = card["audio_url"]
        assert client.get(url).content == read("1")
        res = client.get(url, headers={"Range": "bytes=0-3"})
        assert res.status_code == 206 and res.content == read("1")[:4]
        for audio in [read("1"), client.get(url + "?mp3=true").content]:
            subprocess.run(
                ["ffmpeg", "-v", "error", "-xerror", "-i", "pipe:0", "-f", "null", "-"],
                input=audio,
                check=True,
            )
        files = {
            name: (read("0") if name.endswith(".jpg") else read("1"))
            for name in storage.references(fields)
        }
    path = "/api/sessions/" + session["id"] + "/answers"
    ans = dict(
        note_id=str(nid),
        matching_mode="sentence",
        question_index=1,
        submitted_text="test",
        expected_text="abc",
        is_correct=False,
    )
    assert post(path, **ans)["completed"]
    assert client.post(path, json=ans).status_code == 409
    print("Auth, raw fields, session, conflict, JPG, Range, WebM/MP3 decode OK")
    fields["Hint"] += "<b>変更</b>"

    class Mock(Client):
        fail = True
        empty = False

        def anki(self, action, **p):
            if action == "retrieveMediaFile":
                return base64.b64encode(files[p["filename"]]).decode()
            return dict(
                version=6,
                deckNamesAndIds={"Video": did},
                modelNamesAndIds={"VideoBasic": mid},
                findCards=[] if self.empty else [cid],
                cardsInfo=[dict(cardId=cid, note=nid, deckName="Video", ord=0)],
                notesInfo=[
                    dict(
                        noteId=nid,
                        modelName="VideoBasic",
                        mod=mod + 1,
                        tags=["a"],
                        fields={k: dict(value=v) for k, v in fields.items()},
                    )
                ],
            )[action]

        def post(self, url, body, headers=None):
            if self.fail and url.endswith("/finish"):
                raise InterruptedError
            result = client.post(url, json=body, headers=headers)
            assert result.status_code == 200, result.text
            return result.json()

    sync = Mock("https://testserver", token, print)
    try:
        sync.sync(["Video"], True)
        raise AssertionError
    except InterruptedError:
        pass
    sync.fail = False
    sync.sync(["Video"], True)
    files[next(n for n in files if n.endswith(".jpg"))] += b"new"
    sync.sync(["Video"], False)
    assert client.get(card["image_url"]).content.endswith(b"new")
    sync.empty = True
    sync.sync(["Video"], False)
    assert client.get("/api/decks").json()["decks"] == ["Video"]
    sync.sync(["Video"], True)
    assert client.get("/api/decks").json()["decks"] == []
    sync.empty = False
    sync.sync(["Video"], True)
    main.engine.dispose()
    storage.migrate()
    with storage.connect() as c:
        assert c.execute("select count(*) from notes").fetchone() == (1,)
        assert json.loads(c.execute("select fields from notes").fetchone()[0]) == fields
    assert client.get("/api/history").json()[0]["answered_count"] == 1
    assert client.get("/api/questions?mode=wrong").json()["total"] == 1
    assert client.get("/api/questions?mode=review").json()["total"] == 1
    assert client.get("/api/questions?mode=unseen").json()["total"] == 0
    assert client.get("/api/decks").json()["decks"] == ["Video"]
    old = sqlite3.connect(":memory:")
    old.executescript("""create table col(decks,models);create table cards(id,nid,did,ord);
    create table notes(id,guid,mid,mod,tags,flds);
    insert into cards values(1,2,3,0);insert into notes values(2,'g',4,1,'','a');""")
    old.execute(
        "insert into col values(?,?)",
        (
            json.dumps({3: dict(name="Old")}),
            json.dumps({4: dict(name="Basic", flds=[dict(name="Front", ord=0)])}),
        ),
    )
    for db in ["collection.anki2", "collection.anki21"]:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(db, old.serialize())
            z.writestr("media", "{}")
        assert package(buf, True)["decks"] == ["Old"]
    print("Legacy packages, interrupted sync, update, archive, restore and history OK")
    main.engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        verify(folder)
