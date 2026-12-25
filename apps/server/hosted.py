import sqlite3, hashlib, json, os, re, secrets, subprocess, time, threading
from pathlib import Path
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from storage import MEDIA, connect, migrate, put_media, save, record
from audio_tracks import restore_tracks
from common import digest
from apkg_export import export_router

HERE = Path(__file__).parent
MIME = dict(
    jpg="image/jpeg",
    jpeg="image/jpeg",
    png="image/png",
    gif="image/gif",
    webp="image/webp",
    webm="audio/webm",
    mp3="audio/mpeg",
    wav="audio/wav",
    ogg="audio/ogg",
    m4a="audio/mp4",
    aac="audio/aac",
    flac="audio/flac",
)
conversion = threading.Lock()
writing = threading.Lock()


def media_response(filename, mp3):
    ext = filename.split(".")[-1].lower()
    with connect() as c:
        row = c.execute("select digest from media where name=?", (filename,)).fetchone()
    if not row or ext not in MIME:
        raise HTTPException(404)
    path = MEDIA / row[0]
    if not path.is_file():
        raise HTTPException(404)
    if mp3 and ext == "webm":
        out = path.with_suffix(".mp3")
        with conversion:
            if not out.exists():
                temp = out.with_suffix(".part.mp3")
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-loglevel",
                        "error",
                        "-y",
                        "-protocol_whitelist",
                        "file",
                        "-f",
                        "matroska",
                        "-i",
                        str(path),
                        "-vn",
                        "-t",
                        "1800",
                        str(temp),
                    ],
                    timeout=90,
                    check=True,
                    stderr=subprocess.DEVNULL,
                )
                temp.replace(out)
        path, ext = out, "mp3"
    return FileResponse(path, media_type=MIME[ext])


def password_hash(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt.encode(), n=32768, r=8, p=3, maxmem=128 << 20
    ).hex()


def authorized(cookie):
    with connect() as c:
        row = c.execute(
            "select role from logins where hash=? and expires>unixepoch()",
            (digest(cookie.encode()),),
        ).fetchone()
        return row[0] if row else None


def install(app):
    salt, expected = os.environ["PASSWORD_HASH"].split(".")
    token = os.environ["TOKEN_HASH"]
    if not re.fullmatch("[a-f0-9]{64}", token) or len(expected) != 128 or not salt:
        raise RuntimeError("Generate credentials first")
    migrate()
    with connect() as c:
        version = digest(expected.encode())
        if c.execute(
            "select value from settings where key='credential'"
        ).fetchone() != (version,):
            c.execute("delete from logins")
            c.execute("replace into settings values('credential',?)", (version,))
    rates = {}

    @app.middleware("http")
    async def protect(req: Request, call_next):
        path = req.url.path
        sync = path.startswith("/api/sync/")
        group = (
            "login"
            if path == "/login"
            else "sync"
            if sync
            else "export"
            if path == "/api/admin/export"
            else "app"
        )
        now = int(time.monotonic() / 60)
        minute, count = rates.get(group, (now, 0))
        count = count + 1 if minute == now else 1
        rates[group] = (now, count)
        if count > dict(login=18, sync=12000, app=1200, export=10)[group]:
            return JSONResponse({}, 429)
        if req.method == "POST":
            size = req.headers.get("content-length", "")
            limit = 2 << 20 if path == "/api/dictation" else {"sync": 96 << 20}.get(group, 256 << 10)
            if not re.fullmatch("[0-9]{1,10}", size) or int(size) > limit:
                return JSONResponse({}, 413)
            if not sync and req.headers.get("x-kiku") != "1":
                return JSONResponse({}, 403)
        if sync:
            auth = req.headers.get("authorization", "")
            if not auth.startswith("Bearer ") or not secrets.compare_digest(
                digest(auth[7:].encode()), token
            ):
                return JSONResponse({}, 401)
        elif path not in ("/login", "/healthz", "/panel.js", "/favicon.svg"):
            role = await run_in_threadpool(authorized, req.cookies.get("__Host-kiku", ""))
            if not role:
                if path in ("/", "/admin", "/history", "/history/", "/learning", "/learning/", "/questions", "/questions/", "/listening", "/listening/"):
                    return RedirectResponse("/login", 303)
                return JSONResponse({}, 401)
            req.state.role = role
            if role == "viewer":
                if path in ("/", "/learning", "/learning/"):
                    return RedirectResponse("/questions", 303)
                readable = (path in ("/questions", "/questions/", "/api/questions", "/favicon.svg",
                                     "/listening", "/listening/", "/api/listening", "/api/listening/durations")
                            or path.startswith(("/assets/", "/api/media/")))
                if not ((req.method in ("GET", "HEAD") and readable)
                        or (req.method == "POST" and path == "/logout")):
                    return JSONResponse({"detail": "Chỉ quản trị viên được phép thực hiện."}, 403)
        response = await call_next(req)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.post("/api/dictation")
    async def dictation(req: Request):
        from dictation import transcribe
        audio = await req.body()
        if not audio or len(audio) > 2 << 20:
            raise HTTPException(413)
        return await run_in_threadpool(transcribe, audio)

    @app.get("/api/learned")
    def learned(offset: int = 0):
        with connect() as c:
            c.row_factory = sqlite3.Row
            return [
                dict(r)
                for r in c.execute(
                    "select * from learned order by last_seen desc limit 100 offset ?",
                    (max(0, offset),),
                )
            ]

    @app.get("/healthz")
    def health():
        return {"ok": True}

    @app.get("/login")
    def page():
        return FileResponse(HERE / "panel.html")

    @app.get("/panel.js")
    def script():
        return FileResponse(HERE / "panel.js", media_type="text/javascript")

    @app.post("/api/admin/viewer")
    def set_viewer(body: dict):
        password = body.get("password")
        if body.get("disable") is True:
            value = None
        else:
            if not isinstance(password, str) or not 14 <= len(password) <= 256:
                raise HTTPException(422, "Mật khẩu cần từ 14 đến 256 ký tự.")
            if secrets.compare_digest(password_hash(password, salt), expected):
                raise HTTPException(422, "Hãy chọn mật khẩu khác mật khẩu quản trị.")
            viewer_salt = secrets.token_hex(16)
            value = viewer_salt + "." + password_hash(password, viewer_salt)
        with connect() as c:
            c.execute("delete from logins where role='viewer'")
            c.execute("delete from settings where key='viewer_hash'")
            if value:
                c.execute("insert into settings values('viewer_hash',?)", (value,))
        return {"message": "Đã đặt mật khẩu chỉ xem." if value else "Đã tắt quyền chỉ xem."}

    @app.post("/login")
    def login(body: dict):
        password = body.get("password")
        if not isinstance(password, str):
            raise HTTPException(401)
        role = "admin"
        viewer = None
        if not secrets.compare_digest(password_hash(password, salt), expected):
            with connect() as c:
                viewer = c.execute("select value from settings where key='viewer_hash'").fetchone()
            if not viewer:
                raise HTTPException(401)
            vsalt, vhash = viewer[0].split(".")
            if not secrets.compare_digest(password_hash(password, vsalt), vhash):
                raise HTTPException(401)
            role = "viewer"
        key = secrets.token_urlsafe(32)
        with connect() as c:
            c.execute("delete from logins where expires<=unixepoch()")
            if viewer and viewer != c.execute("select value from settings where key='viewer_hash'").fetchone():
                raise HTTPException(401)
            c.execute(
                "insert into logins(hash,expires,role) values(?,unixepoch()+604800,?)",
                (digest(key.encode()), role),
            )
        response = JSONResponse({"role": role})
        response.set_cookie(
            "__Host-kiku",
            key,
            secure=True,
            httponly=True,
            samesite="lax",
            max_age=604800,
        )
        return response

    @app.post("/logout")
    def logout(req: Request):
        with connect() as c:
            c.execute(
                "delete from logins where hash=?",
                (digest(req.cookies["__Host-kiku"].encode()),),
            )
        return {}

    @app.get("/api/preferences")
    def preferences():
        with connect() as c:
            row = c.execute(
                "select value from settings where key='preferences'"
            ).fetchone()
            return json.loads(row[0]) if row else {"revision": 0}

    @app.post("/api/preferences")
    def change_preferences(body: dict):
        with connect() as c:
            c.execute("begin immediate")
            row = c.execute(
                "select value from settings where key='preferences'"
            ).fetchone()
            previous = json.loads(row[0]) if row else {"revision": 0}
            if body.get("revision") != previous["revision"]:
                raise HTTPException(409, "Tải lại để lấy cài đặt mới.")
            if body.get("speed") not in (0.75, 1, 1.25, 1.5) or body.get(
                "mode"
            ) not in ("hiragana", "kanji"):
                raise HTTPException(422)
            value = dict(
                speed=body["speed"],
                mode=body["mode"],
                revision=previous["revision"] + 1,
            )
            c.execute(
                "replace into settings values('preferences',?)", (json.dumps(value),)
            )
            return value

    @app.get("/api/resume")
    def resume():
        with connect() as c:
            row = c.execute(
                "select sid,body,revision from snapshots join practice_sessions on sid=id where finished_at is null order by started_at desc limit 1"
            ).fetchone()
            if not row:
                return None
            answers = c.execute(
                "select question_index,submitted_text,expected_text,is_correct,matching_mode from practice_answers where session_id=?",
                (row[0],),
            )
            snapshot = json.loads(row[1])
            restore_tracks(c, snapshot["cards"])
            return dict(snapshot, revision=row[2], answers=list(answers))

    app.include_router(export_router)

    @app.post("/api/sync/{action}")
    def sync(action: str, body: dict):
        with writing, connect() as c:
            c.execute("begin immediate")
            if action == "ping":
                return {"ok": True}
            if action == "manifest":
                return dict(
                    notes=dict(c.execute("select id,digest from notes")),
                    media={
                        n: h
                        for n, h in c.execute("select name,digest from media")
                        if (MEDIA / h).is_file()
                    },
                    inactive=[
                        i
                        for (i,) in c.execute(
                            "select distinct nid from cards where missing=1"
                        )
                    ],
                )
            if action == "batch":
                try:
                    return [save(c, n) for n in body["notes"]]
                except ValueError:
                    raise HTTPException(
                        409, "Check note ID, GUID and modification time"
                    ) from None
            if action == "media":
                import base64

                return put_media(
                    c, body["name"], base64.b64decode(body["data"], validate=True)
                )
            if action == "link":
                sha = body["sha"]
                if not re.fullmatch("[a-f0-9]{64}", sha) or not (MEDIA / sha).is_file():
                    raise HTTPException(404)
                c.execute("replace into media values(?,?)", (body["name"], sha))
                return sha
            if action == "finish":
                for table, items in [
                    ("notes", body["notes"]),
                    ("media", body["media"]),
                ]:
                    actual = dict(
                        c.execute(
                            "select "
                            + ("id" if table == "notes" else "name")
                            + ",digest from "
                            + table
                        )
                    )
                    if any(
                        actual.get(int(k) if table == "notes" else k) != v
                        for k, v in items.items()
                    ):
                        raise HTTPException(409, "Incomplete sync")
                if body["full"]:
                    c.execute("create temp table seen(id integer primary key)")
                    c.executemany(
                        "insert into seen values(?)", ((i,) for i in body["cards"])
                    )
                    for did in body["decks"]:
                        c.execute(
                            "update cards set missing=1 where did=? and id not in seen",
                            (did,),
                        )
                return record(
                    c,
                    dict(
                        notes=len(body["notes"]),
                        media=len(body["media"]),
                        full=body["full"],
                    ),
                )
            raise HTTPException(404)

    assets = HERE / "dist"
    if not assets.exists():
        assets = HERE.parent / "web/dist"
    @app.get("/")
    @app.get("/learning/")
    def home():
        return RedirectResponse("/learning", 303)

    @app.get("/admin")
    @app.get("/history")
    @app.get("/history/")
    @app.get("/questions")
    @app.get("/questions/")
    @app.get("/listening")
    @app.get("/listening/")
    @app.get("/learning")
    def learning():
        return FileResponse(assets / "index.html")

    from questions import router
    app.include_router(router)
    app.mount("/", StaticFiles(directory=assets, html=True, check_dir=False))
