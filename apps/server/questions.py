"""Read-only question catalogue and reversible local removal."""
import json
import re
from video_display import video_display
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from audio_tracks import media_url
from hint_display import hint_blocks
from storage import connect

router = APIRouter()
PAGE_SIZE = 12


@router.get("/api/questions")
def questions(request: Request, deck: str = "", q: str = Query("", max_length=150),
              mode: Literal["newest", "oldest", "wrong", "unseen", "review", "trash"] = "newest",
              page: int = Query(1, ge=1, le=1000000)):
    from main import clean_field, extract_card_fields, video_image_url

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
