"""Disposable, content-addressed duration cache, independent of practice data."""
import math
import re
import sqlite3
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from storage import MEDIA, ROOT

_lock = threading.Lock()


def probe(digest):
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
             "-format_whitelist", "mp3,wav,ogg,flac,aac,mov,matroska,webm",
             "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
             str(MEDIA / digest)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            check=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        seconds = float(result.stdout)
        if math.isfinite(seconds) and seconds > 0:
            return seconds
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def durations(files):
    """Resolve URLs to seconds, probing identical bytes only once per batch."""
    with _lock, closing(sqlite3.connect(ROOT / "audio-durations.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS durations (digest TEXT PRIMARY KEY, seconds REAL)")
        cached = dict(db.execute("SELECT digest,seconds FROM durations"))
        present = {sha for sha in files.values()
                   if re.fullmatch("[a-f0-9]{64}", sha) and (MEDIA / sha).is_file()}
        missing = sorted(present - cached.keys())
        if missing:
            with ThreadPoolExecutor(max_workers=2) as pool:
                measured = dict(zip(missing, pool.map(probe, missing)))
            valid = {sha: seconds for sha, seconds in measured.items() if seconds}
            with db:
                db.executemany("INSERT OR REPLACE INTO durations VALUES (?,?)", valid.items())
            cached.update(valid)
        return {url: cached[sha] for url, sha in files.items() if sha in present and sha in cached}
