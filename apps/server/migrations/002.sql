ALTER TABLE logins ADD COLUMN role TEXT NOT NULL DEFAULT 'admin' CHECK(role IN ('admin','viewer'));
CREATE TABLE question_trash(nid INTEGER PRIMARY KEY, deleted_at INTEGER NOT NULL);
CREATE INDEX answer_recency ON practice_answers(note_id,answered_at DESC,id DESC);
CREATE INDEX refs_by_name ON refs(name,nid);
PRAGMA user_version=2;
