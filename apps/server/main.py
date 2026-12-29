import json
from sqlalchemy import text
import html
import random
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import quote, unquote

from fastapi import Request, Depends, FastAPI, HTTPException, Query, Response
import storage
import hosted
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker
from audio_tracks import SOUND_FIELD_PATTERN, media_url, sound_names
from hint_display import HintBlock, hint_blocks
from video_display import VideoDisplay, video_display, clean_field, subtitle_lines


SESSION_SIZE = 20
engine = create_engine(
    f"sqlite:///{storage.DB.as_posix()}",
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class PracticeSession(Base):
    __tablename__ = "practice_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    deck_name: Mapped[str] = mapped_column(String(255), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=SESSION_SIZE)
    answers: Mapped[list["PracticeAnswer"]] = relationship(
        back_populates="practice_session",
        cascade="all, delete-orphan",
    )


class PracticeAnswer(Base):
    __tablename__ = "practice_answers"
    __table_args__ = (UniqueConstraint("session_id", "question_index"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("practice_sessions.id"), nullable=False)
    question_index: Mapped[int] = mapped_column(Integer, nullable=False)
    note_id: Mapped[str] = mapped_column(String(32), nullable=False)
    matching_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    submitted_text: Mapped[str] = mapped_column(String, nullable=False)
    expected_text: Mapped[str] = mapped_column(String, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    practice_session: Mapped[PracticeSession] = relationship(back_populates="answers")


Base.metadata.create_all(bind=engine)
app = FastAPI(title="KikuTyping API", version="1.0.0")


class CreateSessionRequest(BaseModel):
    selection: Literal["random", "newest", "oldest", "unseen", "wrong", "review"] = "random"
    limit: int = Field(default=SESSION_SIZE, ge=1, le=SESSION_SIZE)
    test: bool = False
    deck_name: str = Field(min_length=1, max_length=255)


class CardResponse(BaseModel):
    hint: list[HintBlock] | None = None
    display: VideoDisplay | None = None
    image_url: str | None = None
    note_id: str
    expression: str
    reading: str
    meaning: str
    sentence: str
    audio_url: str | None
    audio_urls: list[str] = Field(default_factory=list)


class SessionResponse(BaseModel):
    id: str
    deck_name: str
    cards: list[CardResponse]


class SubmitAnswerRequest(BaseModel):
    revision: int = 0
    question_index: int = Field(ge=1, le=SESSION_SIZE)
    note_id: str
    matching_mode: Literal["hiragana", "kanji", "sentence"]
    submitted_text: str
    expected_text: str
    is_correct: bool


class AnswerResponse(BaseModel):
    saved: bool
    completed: bool


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    deck_name: str
    started_at: datetime
    finished_at: datetime | None
    total_questions: int
    answered_count: int
    correct_count: int
    accuracy: int


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def normalized_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def extract_card_fields(note: dict) -> dict | None:
    fields = note.get("fields") or {}
    values = {
        normalized_name(name): clean_field(field.get("value", ""))
        for name, field in fields.items()
    }

    def pick(*aliases: str) -> str:
        for alias in aliases:
            value = values.get(normalized_name(alias), "")
            if value:
                return value
        return ""

    expression = pick("Expression", "Japanese", "Kanji", "Word", "Vocabulary", "Vocab", "Front")
    reading = pick("Reading", "ExpressionReading", "Hiragana", "Kana", "Pronunciation", "Furigana")
    meaning = pick("Meaning", "Definition", "MainDefinition", "English", "Gloss", "Glossary", "Translation", "Back")
    sentence = pick("Sentence", "Example Sentence", "Japanese Sentence", "Example")

    if note.get("modelName") == "VideoBasic":
        if "Sentence" in fields and ("（" in sentence or "(" in sentence):
            lines, labels = subtitle_lines(fields["Sentence"]["value"])
            if labels:
                dialogue = " ".join("".join(part.text for part in line) for line in lines)
                sentence = " ".join(dialogue.split())
        expression = sentence
        reading = ""
        if meaning == pick("Hint"):
            meaning = ""
        if not sentence:
            return None
    elif not expression or not reading:
        return None

    audio_names = []
    for name, field in fields.items():
        raw_value = field.get("value", "")
        audio_names = sound_names(raw_value)
        if audio_names:
            break
        if normalized_name(name) in {"audio", "sound", "audiofile", "soundfile"}:
            candidate = clean_field(raw_value)
            if SOUND_FIELD_PATTERN.fullmatch(candidate):
                audio_names = [candidate]
                break

    if not reading and not audio_names:
        return None

    return {
        "expression": expression,
        "reading": reading,
        "meaning": meaning,
        "sentence": sentence,
        "audio_names": audio_names,
    }


def video_image_url(note: dict) -> str | None:
    if note.get("modelName") != "VideoBasic":
        return None
    markup = note["fields"].get("Image", {}).get("value", "")
    match = re.search(r"""<img\b[^>]*?\s+src\s*=\s*["']([^"']+)["']""", markup, re.I)
    if match:
        name = unquote(html.unescape(match[1]))
        if (Path(name).name == name and "\x00" not in name and ":" not in name
                and Path(name).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"}):
            return f"/api/media/{quote(name, safe='')}"
    return None


def require_deck(deck_name: str) -> None:
    decks = storage.provider("deckNames", {})
    if deck_name not in decks:
        raise HTTPException(status_code=404, detail="The selected deck no longer exists.")


@app.get("/api/health")
def health():
    return {"status": "ok", "provider": "sqlite"}


@app.get("/api/decks")
def list_decks():
    decks = storage.provider("deckNames", {})
    return {"decks": decks or []}


def order_notes(note_ids: list[int], selection: str, db: Session) -> list[int]:
    if selection == "random":
        random.shuffle(note_ids)
        return note_ids
    if selection in ("newest", "oldest"):
        # Anki note IDs are creation timestamps in milliseconds.
        return sorted(note_ids, reverse=selection == "newest")

    # A retry updates the same answer. Rank by answer time, not session start.
    ranked = select(
        PracticeAnswer.note_id, PracticeAnswer.is_correct, PracticeAnswer.answered_at,
        func.row_number().over(
            partition_by=PracticeAnswer.note_id,
            order_by=(PracticeAnswer.answered_at.desc(), PracticeAnswer.id.desc()),
        ).label("position"),
    ).subquery()
    latest = {note_id: (correct, at) for note_id, correct, at in db.execute(
        select(ranked.c.note_id, ranked.c.is_correct, ranked.c.answered_at)
        .where(ranked.c.position == 1)
    )}
    if selection == "unseen":
        return sorted(i for i in note_ids if str(i) not in latest)
    studied = [i for i in note_ids if str(i) in latest]
    if selection == "wrong":
        studied = [i for i in studied if not latest[str(i)][0]]
    return sorted(studied, key=lambda i: (latest[str(i)][1], i))


@app.post("/api/sessions", response_model=SessionResponse)
def create_session(payload: CreateSessionRequest, db: Session = Depends(get_db)):
    require_deck(payload.deck_name)
    note_ids = storage.provider("findNotes", {"deck": payload.deck_name}) or []
    note_ids = order_notes(note_ids, payload.selection, db)
    if not note_ids:
        message = {
            "wrong": "Không có câu sai ở lần trả lời gần nhất trong bộ thẻ này.",
            "unseen": "Bạn đã trả lời tất cả câu trong bộ thẻ này.",
            "review": "Chưa có câu đã học. Hãy bắt đầu với câu mới hoặc ngẫu nhiên.",
        }.get(payload.selection, "Bộ thẻ này chưa có câu nào.")
        raise HTTPException(status_code=422, detail=message)
    selected_cards: list[dict] = []
    for offset in range(0, len(note_ids), 40):
        note_batch = storage.provider("notesInfo", {"notes": note_ids[offset : offset + 40]}) or []
        # SQLite IN does not guarantee the requested order.
        by_id = {str(note["noteId"]): note for note in note_batch}
        for note_id in note_ids[offset : offset + 40]:
            note = by_id.get(str(note_id))
            if not note:
                continue
            extracted = extract_card_fields(note)
            if not extracted:
                continue
            audio_urls = [media_url(name) for name in extracted.pop("audio_names")]
            selected_cards.append({
                "note_id": str(note["noteId"]),
                **extracted,
                "audio_url": audio_urls[0] if audio_urls else None,
                "audio_urls": audio_urls,
                "image_url": video_image_url(note),
                "hint": hint_blocks(note),
                "display": video_display(note, clean_field),
            })
            if len(selected_cards) == payload.limit:
                break
        if len(selected_cards) == payload.limit:
            break

    if not selected_cards:
        raise HTTPException(status_code=422, detail="Không có câu đủ dữ liệu để luyện. Hãy thử cách chọn khác.")

    cards = selected_cards
    practice_session = PracticeSession(
        id=str(uuid.uuid4()),
        deck_name=payload.deck_name,
        started_at=datetime.now(timezone.utc),
        total_questions=len(cards),
    )
    body = SessionResponse(id=practice_session.id, deck_name=payload.deck_name, cards=cards).model_dump()
    db.execute(text("insert into snapshots(sid,body) values(:sid,:body)"),
               dict(sid=practice_session.id, body=json.dumps(dict(body,test=payload.test))))
    db.add(practice_session)
    db.commit()
    return {"id": practice_session.id, "deck_name": payload.deck_name, "cards": cards}


@app.post("/api/sessions/{session_id}/answers", response_model=AnswerResponse)
def save_answer(
    session_id: str,
    payload: SubmitAnswerRequest,
    db: Session = Depends(get_db),
):
    row = db.execute(text("update snapshots set revision=revision+1 where sid=:sid and revision=:rev returning body"),
                     dict(sid=session_id, rev=payload.revision)).scalar()
    if not row:
        raise HTTPException(409, "Phiên đã thay đổi. Tải lại để tiếp tục.")
    snapshot=json.loads(row)
    if payload.question_index > len(snapshot["cards"]) or snapshot["cards"][payload.question_index-1]["note_id"] != payload.note_id:
        raise HTTPException(409, "Invalid card")
    practice_session = db.get(PracticeSession, session_id)
    if practice_session is None:
        raise HTTPException(status_code=404, detail="Practice session not found.")
    if payload.question_index > practice_session.total_questions:
        raise HTTPException(status_code=422, detail="Invalid question number.")
    answer = db.scalar(select(PracticeAnswer).where(
        PracticeAnswer.session_id == session_id,
        PracticeAnswer.question_index == payload.question_index,
    ))
    if answer is None:
        answer = PracticeAnswer(session_id=session_id, question_index=payload.question_index,
                                note_id=payload.note_id)
        db.add(answer)
    elif snapshot["test"] or answer.note_id != payload.note_id:
        raise HTTPException(status_code=409, detail="Different note at this question number.")
    answer.matching_mode = payload.matching_mode
    answer.submitted_text = payload.submitted_text
    answer.expected_text = payload.expected_text
    answer.is_correct = payload.is_correct
    answer.answered_at = datetime.now(timezone.utc)
    db.flush()
    completed = db.scalar(select(func.count()).select_from(PracticeAnswer).where(
        PracticeAnswer.session_id == session_id
    )) == practice_session.total_questions
    if completed and practice_session.finished_at is None:
        practice_session.finished_at = datetime.now(timezone.utc)
    db.commit()
    return {"saved": True, "completed": completed}


@app.get("/api/history", response_model=list[HistoryItem])
def practice_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    sessions = db.scalars(
        select(PracticeSession)
        .order_by(PracticeSession.started_at.desc(), PracticeSession.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    history = []
    for item in sessions:
        answered = len(item.answers)
        correct = sum(answer.is_correct for answer in item.answers)
        history.append({
            "id": item.id,
            "deck_name": item.deck_name,
            "started_at": item.started_at,
            "finished_at": item.finished_at,
            "total_questions": item.total_questions,
            "answered_count": answered,
            "correct_count": correct,
            "accuracy": round(correct / answered * 100) if answered else 0,
        })
    return history


@app.get("/api/media/{filename:path}")
def get_anki_media(filename: str, request: Request, mp3: bool = False):
    if request.state.role == "viewer":
        with storage.connect() as c:
            if not c.execute(
                "select 1 from refs join cards using(nid) where refs.name=? and missing=0 "
                "and nid not in (select nid from question_trash) limit 1", (filename,)
            ).fetchone():
                raise HTTPException(404)
    return hosted.media_response(filename, mp3)


hosted.install(app)
