import os
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/server"))
import secrets
import tempfile
from fastapi.testclient import TestClient

temp = tempfile.TemporaryDirectory()
os.environ["KIKU_DATA"] = temp.name
import hosted, storage
password = secrets.token_hex()
os.environ.update(PASSWORD_HASH="test." + hosted.password_hash(password, "test"),
                  TOKEN_HASH=secrets.token_hex(32))
from main import app, engine, clean_field, extract_card_fields


def tearDownModule():
    engine.dispose()
    temp.cleanup()


from video_display import video_display


class CardFieldTests(unittest.TestCase):
    def test_subtitle_labels_are_not_dialogue(self):
        note = {"modelName": "VideoBasic", "fields": {
            "Sentence": {"value": "[sound:clip.mp3]（<span data-status='new'>蓮水</span>）<br>"
                         "(東京) <ruby>雨<rt>あめ</rt></ruby>だ（多分）"},
            "UnknownWords": {"value": "<strong>蓮水</strong>"},
            "Audio": {"value": "[sound:clip.mp3]"},
        }}
        self.assertEqual(extract_card_fields(note)["expression"], "雨だ（多分）")
        display = video_display(note, clean_field)
        self.assertEqual(len(display.lines), 1)
        self.assertEqual(display.lines[0][0].reading, "あめ")
        self.assertEqual(display.words, [])
        note["fields"]["Sentence"]["value"] = "（蓮水）"
        self.assertIsNone(extract_card_fields(note))

    def test_ignored_is_distinct_from_unmarked_and_underline(self):
        display = video_display({"modelName":"VideoBasic","fields":{"Sentence":{"value":
            '<span data-status="ignored">私</span>は<span style="text-decoration:underline">猫</span>'
        }}}, clean_field)
        self.assertEqual([part.status for part in display.lines[0]], ["ignored", "", "underline"])

    def test_video_display_preserves_lines_and_word_status(self):
        display = video_display({"modelName": "VideoBasic", "fields": {
            "Sentence": {"value": (
                "<table><tr><td><span data-status='new'><ruby>信<rt>しん<br></rt></ruby>"
                "</span>じる<br><span style='color:#ffd75b'>道</span></td></tr>"
                "<tr><td><span data-status='remembered'>いい</span></td></tr></table>"
            )},
            "UnknownWords": {"value": "<strong>信【しん】</strong><div>trust</div>"},
        }}, clean_field)
        self.assertEqual([line[0].status for line in display.lines], ["new", "learning", "remembered"])
        self.assertEqual(display.lines[0][0].reading, "しん")
        self.assertEqual(len(display.words), 1)
        self.assertEqual(display.words[0].definition, "trust")

    def test_video_keeps_okurigana_and_removes_ruby_readings(self):
        sentence = (
            "<table><tr><td>君は君の<span><ruby>信<rt>しん</rt></ruby>じる</span>"
            "道を<ruby>貫<rt>つらぬ<br></rt></ruby>けばいい</td></tr>"
            "<tr><td>そのつもりです</td></tr></table>"
        )
        card = extract_card_fields({"modelName": "VideoBasic", "fields": {
            "Sentence": {"value": sentence}, "Audio": {"value": "[sound:clip.mp3]"},
        }})
        self.assertEqual(card["expression"], "君は君の信じる道を貫けばいい そのつもりです")
        self.assertEqual(card["sentence"], card["expression"])

    def test_ruby_parentheses_and_nested_markup(self):
        card = extract_card_fields({"fields": {
            "Expression": {"value": "<ruby>食<rp>(</rp><rt class='kana'>\n<b>た</b></rt><rp>)</rp></ruby>べる"},
            "Reading": {"value": "たべる"},
        }})
        self.assertEqual(card["expression"], "食べる")
        self.assertEqual(card["reading"], "たべる")

    def test_video_uses_subtitles_instead_of_word_list(self):
        fields = {
            "Sentence": {"value": "今日は<br>晴れ"},
            "Word": {"value": "晴れ"},
            "Audio": {"value": "[sound:clip.mp3]"},
        }
        note = {"modelName": "VideoBasic", "fields": fields}
        card = extract_card_fields(note)
        self.assertEqual(card["expression"], "今日は 晴れ")
        self.assertEqual(card["reading"], "")
        self.assertEqual(card["audio_names"], ["clip.mp3"])
        del fields["Audio"]
        self.assertIsNone(extract_card_fields(note))

    def test_extracts_japanese_fields_and_sound_tag(self):
        card = extract_card_fields({
            "fields": {
                "Expression": {"value": "<b>食べる</b>"},
                "Reading": {"value": "たべる"},
                "Meaning": {"value": "to eat"},
                "Sentence": {"value": "毎朝パンを食べる。"},
                "Audio": {"value": "[sound:taberu.mp3]"},
            },
        })

        self.assertEqual(card, {
            "expression": "食べる",
            "reading": "たべる",
            "meaning": "to eat",
            "sentence": "毎朝パンを食べる。",
            "audio_names": ["taberu.mp3"],
        })

    def test_notes_without_reading_are_excluded(self):
        card = extract_card_fields({
            "fields": {
                "Expression": {"value": "食べる"},
                "Meaning": {"value": "to eat"},
            },
        })

        self.assertIsNone(card)

    def test_multiple_sounds_keep_order_and_repeated_clips(self):
        card = extract_card_fields({"modelName": "VideoBasic", "fields": {
            "Sentence": {"value": "例"},
            "Audio": {"value": "[sound:声2.mp3]<br>[sound:../bad.mp3][sound:声1.mp3][sound:声2.mp3]"},
        }})
        self.assertEqual(card["audio_names"], ["声2.mp3", "声1.mp3", "声2.mp3"])

    def test_rejects_audio_paths(self):
        card = extract_card_fields({
            "fields": {
                "Expression": {"value": "食べる"},
                "Reading": {"value": "たべる"},
                "Audio": {"value": "[sound:../outside.mp3]"},
            },
        })

        self.assertEqual(card["audio_names"], [])

    def test_server_uses_sqlite(self):
        with TestClient(app, base_url="https://testserver", headers={"X-Kiku":"1"}) as client:
            self.assertEqual(client.get("/api/decks").status_code, 401)
            client.post("/login", json={"password":password})
            self.assertEqual(client.get("/api/health").json()["provider"], "sqlite")


class PracticeApiTests(unittest.TestCase):
    def setUp(self):
        with storage.connect() as db:
            db.executescript("delete from practice_answers; delete from snapshots; delete from practice_sessions;")
            for i in range(20):
                storage.save(db, dict(id=i, mid=1, model="Basic", mod=1, tags=[],
                    fields={"Expression":f"単語{i}", "Reading":f"たんご{i}", "Meaning":"word"},
                    cards=[[i, 1, "Japanese", 0]]))
        self.client = TestClient(app, base_url="https://testserver", headers={"X-Kiku":"1"})
        self.addCleanup(self.client.close)
        self.client.post("/login", json={"password":password})

    def test_vocabulary_csv(self):
        import csv
        import io
        with storage.connect() as db:
            storage.save(db, dict(id=99, mid=2, model="VideoBasic", mod=1, tags=[],
                fields={"Sentence": "<span data-status='remembered'>猫</span>と<span data-status='new'>犬</span>"
                                    "と<span data-status='learning'>鳥</span>",
                        "Source": "<a href='/2026/03/09'>ニュース</a>",
                        "UnknownWords": "<strong>犬</strong><div>dog</div>"},
                cards=[[99, 2, "News", 0]]))
        url = "/api/vocabulary.csv?deck=News"
        def rows(params):
            response = self.client.get(url + params)
            return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))[1:]
        self.assertEqual(len(rows("")), 3)
        selected = self.client.get(url + "&status=new&status=learning&fields=word&fields=status")
        header, *items = csv.reader(io.StringIO(selected.content.decode("utf-8-sig")))
        self.assertEqual(header, ["Từ", "Trạng thái"])
        self.assertCountEqual(items, [["犬", "Chưa biết"], ["鳥", "Đang học"]])
        self.assertEqual(self.client.get(url + "&fields=invalid").status_code, 422)
        self.assertEqual(rows("&period=2026-03&status=new")[0][:4], ["犬", "Chưa biết", "dog", "2026-03-09"])
        self.assertEqual(rows("&period=2026-03-09&status=remembered")[0][0], "猫")
        self.assertEqual(self.client.get(url + "&period=2026-03-10").status_code, 204)

    def test_practice_selection_and_limit(self):
        def start(selection, limit=5):
            return self.client.post("/api/sessions", json={
                "deck_name": "Japanese", "selection": selection, "limit": limit,
            })

        def ids(selection):
            return [int(c["note_id"]) for c in start(selection).json()["cards"]]

        self.assertEqual(ids("newest"), [19, 18, 17, 16, 15])
        self.assertEqual(ids("oldest"), list(range(5)))
        self.assertEqual(len(set(ids("random"))), 5)
        self.assertEqual(start("review").status_code, 422)
        self.assertEqual(start("wrong").status_code, 422)
        self.assertEqual(start("random", 21).status_code, 422)
        session = start("unseen", 10).json()
        url = f"/api/sessions/{session['id']}/answers"
        for revision, (i, correct) in enumerate([(2, False), (0, True), (1, False)]):
            payload = dict(revision=revision, question_index=i + 1, note_id=str(i), matching_mode="kanji",
                           submitted_text="", expected_text="a", is_correct=correct)
            self.assertEqual(self.client.post(url, json=payload).status_code, 200)
        self.assertEqual(ids("unseen"), [3, 4, 5, 6, 7])
        self.assertEqual(ids("review"), [2, 0, 1])
        self.assertEqual(ids("wrong"), [2, 1])
        self.client.post(url, json=dict(payload, revision=3, is_correct=True))
        self.assertEqual(ids("wrong"), [2])

    def test_jump_and_retry_count_only_latest_answer(self):
        session = self.client.post("/api/sessions", json={"deck_name": "Japanese"}).json()
        card = session["cards"][-1]
        url = f"/api/sessions/{session['id']}/answers"
        for revision, correct in enumerate([False, True]):
            result = self.client.post(url, json={
                "revision": revision, "question_index": 20, "note_id": card["note_id"], "matching_mode": "sentence",
                "submitted_text": card["expression"] if correct else "",
                "expected_text": card["expression"], "is_correct": correct,
            })
            self.assertEqual(result.json(), {"saved": True, "completed": False})
        history = self.client.get("/api/history").json()[0]
        self.assertEqual(history["correct_count"], 1)
        self.assertEqual(history["accuracy"], 100)

    def test_creates_session_saves_answers_and_returns_history(self):
        created = self.client.post("/api/sessions", json={"deck_name": "Japanese"})
        self.assertEqual(created.status_code, 200)
        session = created.json()
        self.assertEqual(len(session["cards"]), 20)

        for index, card in enumerate(session["cards"], start=1):
            saved = self.client.post(
                f"/api/sessions/{session['id']}/answers",
                json={
                    "revision": index - 1, "question_index": index,
                    "note_id": card["note_id"],
                    "matching_mode": "hiragana",
                    "submitted_text": card["reading"],
                    "expected_text": card["reading"],
                    "is_correct": True,
                },
            )
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(saved.json()["completed"], index == 20)

        history = self.client.get("/api/history")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()[0]["correct_count"], 20)
        self.assertEqual(history.json()[0]["accuracy"], 100)


if __name__ == "__main__":
    unittest.main()
