"""Read-only question catalogue and reversible local removal."""
import csv
import io
import json
import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from video_display import clean_field, video_display
from audio_tracks import media_url, sound_names, SOUND_FIELD_PATTERN
from hint_display import hint_blocks
from storage import connect
from audio_duration import durations

router = APIRouter()
PAGE_SIZE = 12


def vocabulary(values, note):
    words = [clean_field(word) for word in re.split(
        r"<br\s*/?>|\r?\n|</div>", values.get("Word", ""), flags=re.I)]
    words = list(dict.fromkeys(filter(None, words)))
    display = video_display(note, clean_field) if values.get("Sentence") else None
    lines = display.lines if display else []
    statuses = {}
    if display:
        for entry in display.words:
            statuses[entry.word.split("【")[0]] = "new"
        for line in lines:
            for part in line:
                word = part.text.strip()
                if word and part.status:
                    if part.status == "underline":
                        statuses.setdefault(word, part.status)
                    else:
                        statuses[word] = part.status
        if not words:
            words = list(statuses)
    definitions = {entry.word.split("【")[0]: entry.definition for entry in display.words} if display else {}
    return words, lines, statuses, definitions


def source_day(source):
    for match in re.finditer(r"(?<![0-9])((?:19|20)[0-9]{2})[-./_年 ]?([0-9]{1,2})[-./_月 ]?([0-9]{1,2})(?![0-9])", source):
        try:
            return date(*map(int, match.groups())).isoformat()
        except ValueError:
            continue
    return ""


@router.get("/api/listening")
def listening():
    lessons = []
    with connect() as db:
        rows = db.execute("""
            SELECT c.id,n.fields,date(n.id/1000,'unixepoch')
            FROM cards c JOIN notes n ON n.id=c.nid
            LEFT JOIN question_trash t ON t.nid=n.id
            WHERE c.missing=0 AND t.nid IS NULL ORDER BY n.id DESC,c.ord,c.id
        """)
        for cid, raw, created in rows:
            fields = json.loads(raw)
            tracks = []
            for key, value in fields.items():
                tracks.extend(sound_names(value))
                if re.sub(r"[^a-z]", "", key.lower()) in {"audio", "sound", "audiofile", "soundfile"}:
                    filename = clean_field(value)
                    if SOUND_FIELD_PATTERN.fullmatch(filename):
                        tracks.append(filename)
            if not tracks:
                continue
            source = fields.get("Source", "")
            label = re.sub(r"\s*\(?\d{1,2}[:h]\d{2}[:m]\d{2}(?:\.\d+)?s?\)?$", "", clean_field(source)).strip()
            day = source_day(source) or source_day(fields.get("CreatedAt", ""))
            if not day and created and "2000" <= created < "2100":
                day = created
            lessons.append(dict(id=str(cid), source=label, day=day,
                                tracks=[media_url(name) for name in tracks]))
    return lessons


@router.get("/api/listening/durations")
def listening_durations():
    tracks = {url for lesson in listening() for url in lesson["tracks"]}
    with connect() as db:
        files = {url: sha for name, sha in db.execute("SELECT name,digest FROM media")
                 if (url := media_url(name)) in tracks}
    return durations(files)


def csv_cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


@router.get("/api/vocabulary.csv")
def export_vocabulary(request: Request, deck: str = "",
                      status: list[Literal["all", "new", "learning", "remembered"]] = Query(["all"]),
                      fields: list[Literal["word", "status", "meaning", "day", "sentence", "source"]] = Query(None),
                      period: str = Query("", pattern=r"^(?:[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?)?$")):
    if request.state.role != "admin":
        raise HTTPException(403)
    output = io.StringIO()
    writer = csv.writer(output)
    headers = {"word": "Từ", "status": "Trạng thái", "meaning": "Nghĩa",
               "day": "Ngày nguồn", "sentence": "Câu", "source": "Nguồn"}
    columns = [key for key in headers if fields is None or key in fields]
    writer.writerow(headers[key] for key in columns)
    labels = {"new": "Chưa biết", "remembered": "Đã biết", "learning": "Đang học", "ignored": "Bỏ qua"}
    count = 0
    with connect() as db:
        rows = db.execute("""
            SELECT m.name,n.fields FROM notes n JOIN models m ON m.id=n.mid
            LEFT JOIN question_trash t ON t.nid=n.id WHERE t.nid IS NULL
            AND EXISTS (SELECT 1 FROM cards c JOIN decks d ON d.id=c.did
                        WHERE c.nid=n.id AND c.missing=0 AND
                        (:deck='' OR d.name=:deck OR instr(d.name,:deck||'::')=1))
            ORDER BY n.id DESC
        """, {"deck": deck})
        for model, raw in rows:
            values = json.loads(raw)
            source = values.get("Source", "")
            day = source_day(source)
            if not day.startswith(period):
                continue
            note = {"modelName": model, "fields": {k: {"value": v} for k, v in values.items()}}
            words, _, statuses, definitions = vocabulary(values, note)
            entries = {word.split("【")[0]: word for word in words}
            for key in statuses:
                entries.setdefault(key, key)
            if not entries and model != "VideoBasic":
                for field in ("Expression", "Japanese", "Kanji", "Vocabulary", "Vocab", "Front"):
                    word = clean_field(values.get(field))
                    if word:
                        entries[word] = word
                        break
            for key, word in entries.items():
                state = statuses.get(key)
                if "all" not in status and state not in status:
                    continue
                meaning = definitions.get(key) or (clean_field(values.get("Definition") or values.get("Meaning"))
                                                    if len(entries) == 1 else "")
                row = {"word": word, "status": labels.get(state, "Chưa phân loại"), "meaning": meaning,
                       "day": day, "sentence": clean_field(values.get("Sentence")), "source": clean_field(source)}
                writer.writerow(csv_cell(row[key]) for key in columns)
                count += 1
    if not count:
        return Response(status_code=204)
    return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=vocabulary.csv"})


@router.get("/api/questions")
def questions(request: Request, deck: str = "", q: str = Query("", max_length=150),
              mode: Literal["newest", "oldest", "wrong", "unseen", "review", "trash"] = "newest",
              page: int = Query(1, ge=1, le=1000000)):
    from main import extract_card_fields, video_image_url

    admin = request.state.role == "admin"
    if mode == "trash" and not admin:
        raise HTTPException(403)
    condition, order = {
        "newest": ("1", "n.id DESC"),
        "oldest": ("1", "n.id"),
        "wrong": ("a.is_correct=0", "a.answered_at ASC, n.id"),
        "unseen": ("a.note_id IS NULL", "n.id DESC"),
        "review": ("a.note_id IS NOT NULL", "a.answered_at ASC, n.id"),
        "trash": ("1", "t.deleted_at DESC, n.id"),
    }[mode]
    visibility = "t.nid IS NOT NULL" if mode == "trash" else "t.nid IS NULL AND c.missing=0"
    # Match the practice selector's latest-answer semantics, including retries.
    sql = f"""
        FROM notes n JOIN models m ON m.id=n.mid
        LEFT JOIN question_trash t ON t.nid=n.id
        LEFT JOIN practice_answers a ON a.id=(
            SELECT id FROM practice_answers WHERE note_id=CAST(n.id AS TEXT)
            ORDER BY answered_at DESC,id DESC LIMIT 1
        )
        WHERE EXISTS (
            SELECT 1 FROM cards c JOIN decks d ON d.id=c.did
            WHERE c.nid=n.id AND {visibility}
            AND (:deck='' OR d.name=:deck OR instr(d.name,:deck||'::')=1)
        ) AND {condition}
        AND (:q='' OR instr(lower(n.fields),lower(:q))>0)
    """
    params = dict(deck=deck, q=q.strip())
    with connect() as db:
        db.execute("begin")
        decks = [r[0] for r in db.execute(f"""
            SELECT DISTINCT name FROM decks d JOIN cards c ON d.id=c.did
            LEFT JOIN question_trash t ON t.nid=c.nid WHERE {visibility} ORDER BY name
        """)]
        total = db.execute("SELECT count(*) " + sql, params).fetchone()[0]
        page = min(page, max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
        params.update(limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE)
        rows = db.execute(
            "SELECT n.id,m.name,n.fields,a.is_correct,a.answered_at " + sql +
            f" ORDER BY {order} LIMIT :limit OFFSET :offset", params)
        items = []
        for nid, model, raw, correct, at in rows:
            values = json.loads(raw)
            note = {"modelName": model, "fields": {k: {"value": v} for k, v in values.items()}}
            card = extract_card_fields(note) or {}
            meaning = card.get("meaning", "")
            words, lines, statuses, _ = vocabulary(values, note)
            items.append(dict(
                words=words, lines=lines,
                word_status=[statuses.get(word.split("【")[0], "") for word in words],
                id=str(nid), title=card.get("sentence") or card.get("expression") or
                clean_field(values.get("Sentence") or values.get("Front", "")) or str(nid),
                word=clean_field(values.get("Word", "")), meaning=meaning,
                hint=hint_blocks(note, meaning, clean_field), image=video_image_url(note),
                audio=[media_url(n) for n in card.get("audio_names", [])],
                correct=None if correct is None else bool(correct), last=at,
            ))
    return dict(admin=admin, decks=decks, items=items, total=total, page=page, size=PAGE_SIZE)


@router.post("/api/questions/{nid}/{action}")
def change_visibility(request: Request, nid: int, action: Literal["delete", "restore"]):
    if request.state.role != "admin":
        raise HTTPException(403)
    with connect() as db:
        db.execute("begin immediate")
        if not db.execute("select 1 from notes where id=?", (nid,)).fetchone():
            raise HTTPException(404)
        if action == "delete":
            db.execute("insert or ignore into question_trash values(?,unixepoch())", (nid,))
        else:
            db.execute("delete from question_trash where nid=?", (nid,))
    return {"ok": True}
