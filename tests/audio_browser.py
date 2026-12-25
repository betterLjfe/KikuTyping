"""Play the longest multi-clip note from a disposable copy of the local DB."""
import os
import re
import secrets
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote

import uvicorn
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "apps/server"))
original = root / "apps/kikusync/local-data"

with tempfile.TemporaryDirectory() as tmp:
    os.environ["KIKU_DATA"] = tmp
    import hosted, storage

    src = sqlite3.connect((original / "database/kikutyping.sqlite").as_uri() + "?mode=ro", uri=True)
    with storage.connect() as db:
        src.backup(db)
        note, audio = max(db.execute("select id,json_extract(fields,'$.Audio') from notes"),
                          key=lambda row: (row[1] or "").count("[sound:"))
        expected = re.findall(r"\[sound:([^\]]+)\]", audio)
        assert len(expected) > 1
        db.execute("update cards set missing=(nid!=?)", (note,))
        for name in expected:
            sha = db.execute("select digest from media where name=?", (name,)).fetchone()[0]
            shutil.copyfile(original / "media" / sha, storage.MEDIA / sha)
    src.close()
    password = secrets.token_hex()
    os.environ.update(PASSWORD_HASH="salt." + hosted.password_hash(password, "salt"),
                      TOKEN_HASH=secrets.token_hex(32))
    import main

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(main.app, log_level="error"))
    worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            page.add_init_script("""window.clips = [];
                document.addEventListener('ended', e => {
                  if (e.target.tagName === 'AUDIO') clips.push([e.target.currentSrc, e.target.playbackRate])
                }, true)""")
            page.goto("http://localhost:" + str(sock.getsockname()[1]))
            page.locator("form input[type=password]").fill(password)
            page.locator("form button").click()
            page.locator(".primary-button").click()
            page.locator(".speed-select select").select_option("1.5")
            for cycle in (1, 2):
                if cycle == 2:
                    page.locator(".replay-button").click()
                for _ in range(360):
                    played = page.evaluate("window.clips")
                    if len(played) >= len(expected) * cycle:
                        break
                    page.wait_for_timeout(250)
                assert [unquote(url.split("/")[-1]) for url, _ in played] == expected * cycle, len(played)
                assert all(rate == 1.5 for _, rate in played)
                print("Playback", cycle, len(expected), "clips in order at 1.5x", flush=True)
            browser.close()
    finally:
        server.should_exit = True
        worker.join(5)
        main.engine.dispose()
