"""Playback order comes from the note, never the deduplicated media index."""
import json
import re
from urllib.parse import quote

MEDIA_PATTERN = re.compile(r"\[sound:([^\]]+)\]", re.I)
SOUND_FIELD_PATTERN = re.compile(r"[^/\\:\x00]+\.(?:mp3|wav|ogg|m4a|aac|flac|webm)", re.I)


def sound_names(value):
    return [name for raw in MEDIA_PATTERN.findall(value)
            if (name := raw.strip()) and name not in (".", "..")
            and not re.search(r"[/\\:\x00]", name)]


def media_url(name):
    return "/api/media/" + quote(name, safe="")


def restore_tracks(db, cards):
    """Enrich legacy snapshots only when the original first track still matches."""
    for card in cards:
        if not card.get("audio_url") or card.get("audio_urls"):
            continue
        row = db.execute("select fields from notes where id=?", (card["note_id"],)).fetchone()
        if row:
            for value in json.loads(row[0]).values():
                names = sound_names(value)
                if names and media_url(names[0]) == card["audio_url"]:
                    card["audio_urls"] = [media_url(name) for name in names]
                    break
