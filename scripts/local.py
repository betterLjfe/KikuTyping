"""Sync Anki into a dedicated development DB or serve it on loopback."""
import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "apps/kikusync/local-data"
sys.path[:0] = [str(ROOT / "apps/server"), str(ROOT / "apps/kikusync")]


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("sync", "serve", "check"))
    parser.add_argument("--deck", default="Video")
    args = parser.parse_args()
    os.environ["KIKU_DATA"] = str(DATA)
    import hosted
    from common import digest

    token = secrets.token_urlsafe(32)
    os.environ["TOKEN_HASH"] = digest(token.encode())
    credentials = DATA / "password.hash"
    if credentials.exists():
        password_hash = credentials.read_text(encoding="ascii")
    else:
        salt = secrets.token_hex(16)
        password = secrets.token_urlsafe(32)
        if args.action == "serve":
            password = getpass.getpass("Create local password (14+ characters): ")
            if len(password) < 14 or password != getpass.getpass("Repeat password: "):
                raise SystemExit("Password too short or mismatch.")
        password_hash = salt + "." + hosted.password_hash(password, salt)
        if args.action == "serve":
            with credentials.open("x", encoding="ascii") as f:
                f.write(password_hash)
    os.environ["PASSWORD_HASH"] = password_hash
    from main import app
    from storage import connect, MEDIA

    if args.action == "serve":
        import uvicorn
        print("Open http://localhost:5174")
        uvicorn.run(app, host="127.0.0.1", port=5174, access_log=False)
        return

    if args.action == "sync":
        from fastapi.testclient import TestClient
        from KikuSync import Client

        class LocalClient(Client):
            def server(self, action, **payload):
                response = api.post("/api/sync/" + action, json=payload,
                                    headers={"Authorization": "Bearer " + self.token})
                response.raise_for_status()
                return response.json()

        with TestClient(app, base_url="https://local.test") as api:
            client = LocalClient("", token, print)
            try:
                client.sync([args.deck], full=True)
            finally:
                client.http.close()

    with connect() as db:
        if db.execute("pragma quick_check").fetchone() != ("ok",):
            raise SystemExit("SQLite integrity check failed")
        print("Active cards, notes:", db.execute(
            "select count(*), count(distinct nid) from cards where missing=0"
        ).fetchone())
        files = db.execute("select distinct refs.name,media.digest from refs "
                           "join cards on cards.nid=refs.nid left join media "
                           "on refs.name=media.name where cards.missing=0").fetchall()
        missing = sum(not sha or not (MEDIA / sha).is_file() for _, sha in files)
        print("Media:", len(files), "missing:", missing)
        if missing:
            raise SystemExit(1)


if __name__ == "__main__":
    run()
