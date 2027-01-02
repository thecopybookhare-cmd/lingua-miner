import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from . import sqlshare

# The connection is shared between the uvicorn threadpool, the job threads and
# the second server of share mode. A connection can't take two queries at once
# (InterfaceError), nor can deferred autocommit: one thread's commit() would
# commit another's half-done transaction. This lock serialises each query
# (sqlshare does that) and each complete write (execute+commit, with
# `with LOCK`). RLock: the helpers can nest.
LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, source_type TEXT NOT NULL,
  media_path TEXT NOT NULL, srt_source TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'ca', model_size TEXT NOT NULL,
  duration_secs REAL, transcript_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards (
  id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
  segment_index INTEGER NOT NULL,
  paraula TEXT NOT NULL, lema TEXT NOT NULL, pos TEXT,
  paraula_es TEXT, frase TEXT NOT NULL, frase_es TEXT,
  freq_rank TEXT, audio_file TEXT, image_file TEXT, font TEXT,
  anki_note_id INTEGER, status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS word_status (
  lemma TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'ca',
  status TEXT NOT NULL,          -- learning | known | ignored | tracking
  updated_at TEXT NOT NULL,      -- absent row = unknown (Migaku default)
  PRIMARY KEY (lemma, language));
-- palabras cuyo estado puso la persona: la sincronización con Anki no las toca.
-- Aparte de word_status para que una versión anterior siga abriendo la base.
CREATE TABLE IF NOT EXISTS word_by_hand (
  lemma TEXT NOT NULL, language TEXT NOT NULL,
  PRIMARY KEY (lemma, language));
-- what an AI model explained, so as not to pay for it twice (app/explain.py)
CREATE TABLE IF NOT EXISTS explanations (
  key TEXT PRIMARY KEY, session_id TEXT NOT NULL, text TEXT NOT NULL);
-- what the cards already in Anki said before the app changed it (app/old_cards.py), to put
-- it back. Nothing is deleted from here, not even with the card's session.
-- state: made | undone | left (edited in Anki since) | failed
CREATE TABLE IF NOT EXISTS card_changes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, batch TEXT NOT NULL, language TEXT NOT NULL,
  card_id TEXT NOT NULL, note_id INTEGER NOT NULL, what TEXT NOT NULL, field TEXT NOT NULL,
  old TEXT NOT NULL, new TEXT NOT NULL, before TEXT NOT NULL, after TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'made', at TEXT NOT NULL);
"""

# Indexes created after the migrations (word_status may be recreated). They
# speed up the vocabulary panel and the stats in large libraries.
INDICES = """
CREATE INDEX IF NOT EXISTS ix_cards_session ON cards(session_id);
CREATE INDEX IF NOT EXISTS ix_cards_status ON cards(status);
CREATE INDEX IF NOT EXISTS ix_ws_lang_status ON word_status(language, status);
"""

WORD_STATUSES = {"unknown", "learning", "known", "ignored", "tracking"}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def connect(path: Path) -> "sqlshare.Locked":
    """The app's connection, shared by all the server threads (see sqlshare:
    without a lock, two reads at once trampled each other)."""
    con = sqlshare.connect(path, lock=LOCK)
    con._con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")   # safe with WAL, fewer fsyncs
    con.execute("PRAGMA temp_store=MEMORY")
    con.executescript(SCHEMA)
    # migration: tokenizer version the transcript was saved with
    cols = {r["name"] for r in con.execute("PRAGMA table_info(sessions)")}
    if "tok_version" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN tok_version "
                    "INTEGER NOT NULL DEFAULT 0")
    # multi-language migration: word_status moves to PK (lemma, language)
    # streaming migration: page URL + height to resolve again
    if "page_url" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN page_url TEXT NOT NULL "
                    "DEFAULT ''")
    if "stream_height" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN stream_height INTEGER "
                    "NOT NULL DEFAULT 0")
    # resume migration: seconds where the video was last left
    if "resume_pos" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN resume_pos REAL "
                    "NOT NULL DEFAULT 0")
    # when it was last followed (for «Seguir leyendo»): not updated_at, which also
    # changes when subtitles are loaded
    if "resumed_at" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN resumed_at TEXT")
    # the second a film was left at on its page, and when. Apart from resume_pos: in these
    # sessions that is the line their lines were read up to, for older versions too
    if "film_pos" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN film_pos REAL NOT NULL DEFAULT 0")
    if "film_at" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN film_at TEXT")
    # the page it was being watched on. page_url is the address of the video itself: with
    # a player of another site, the player's
    if "film_page" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN film_page TEXT NOT NULL DEFAULT ''")
    # windowed Whisper migration: spans [[from, to], …] already transcribed
    if "whisper_done" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN whisper_done TEXT NOT NULL "
                    "DEFAULT '[]'")
    # subtitles off their time: a line at `s` is said at s * sub_rate + sub_offset
    if "sub_offset" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN sub_offset REAL NOT NULL DEFAULT 0")
    if "sub_rate" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN sub_rate REAL NOT NULL DEFAULT 1")
    # what Whisper wrote, while the film is watched with other lines (keep_whisper)
    if "whisper_kept" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN whisper_kept TEXT NOT NULL DEFAULT ''")
    # its lines seemed to be in another language, and the person said to leave it
    if "lang_fine" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN lang_fine INTEGER NOT NULL DEFAULT 0")
    # what the page calls the language of its subtitles, when it isn't the one they are in
    if "lang_label" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN lang_label TEXT NOT NULL DEFAULT ''")
    card_cols = {r["name"] for r in con.execute("PRAGMA table_info(cards)")}
    if "language" not in card_cols:
        con.execute("ALTER TABLE cards ADD COLUMN language TEXT NOT NULL "
                    "DEFAULT 'ca'")
    for col in ("definicio", "exemples", "notes"):
        if col not in card_cols:
            con.execute(f"ALTER TABLE cards ADD COLUMN {col} TEXT NOT NULL "
                        "DEFAULT ''")
    # what the card asks: the word, or the whole sentence
    if "kind" not in card_cols:
        con.execute("ALTER TABLE cards ADD COLUMN kind TEXT NOT NULL DEFAULT 'word'")
    ws_cols = {r["name"] for r in con.execute("PRAGMA table_info(word_status)")}
    if "language" not in ws_cols:
        con.executescript("""
        CREATE TABLE word_status_v2 (
          lemma TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'ca',
          status TEXT NOT NULL, updated_at TEXT NOT NULL,
          PRIMARY KEY (lemma, language));
        INSERT INTO word_status_v2
          SELECT lemma, 'ca', status, updated_at FROM word_status;
        DROP TABLE word_status;
        ALTER TABLE word_status_v2 RENAME TO word_status;
        """)
    # backfill: lemmas mined before word_status existed become 'learning'
    # (except those the person left as new)
    hand = {tuple(r) for r in con.execute("SELECT lemma, language FROM word_by_hand")}
    mined = {(r["lema"].strip().lower(), r["language"]) for r in con.execute(
        "SELECT DISTINCT lema, language FROM cards")} - hand
    con.executemany(
        "INSERT OR IGNORE INTO word_status VALUES (?,?,'learning',?)",
        [(lemma, lang, _now()) for lemma, lang in sorted(mined) if lemma])
    con.executescript(INDICES)             # after migrations (see INDICES)
    con.commit()
    return con


def create_session(con, *, title, source_type, media_path, srt_source,
                   model_size, duration_secs, transcript_json,
                   page_url="", stream_height=0, language="ca", tok_version=0) -> str:
    """`tok_version`: nlp.TOK_VERSION if the text comes already analysed; without
    it, the first opening analyses it all again."""
    sid = uuid.uuid4().hex[:12]
    with LOCK:
        con.execute(
            "INSERT INTO sessions (id, title, source_type, media_path, srt_source,"
            " language, model_size, duration_secs, transcript_json, created_at,"
            " updated_at, page_url, stream_height, tok_version) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, title, source_type, media_path, srt_source, language,
             model_size, duration_secs, transcript_json, _now(), _now(),
             page_url, stream_height, tok_version))
        con.commit()
    return sid


def update_transcript(con, sid, transcript_json, model_size, srt_source,
                      tok_version=0):
    with LOCK:
        con.execute(
            "UPDATE sessions SET transcript_json=?, model_size=?, srt_source=?, "
            "tok_version=?, updated_at=? WHERE id=?",
            (transcript_json, model_size, srt_source, tok_version, _now(), sid))
        con.commit()


def split_again(con, lang: str) -> None:
    """The lines of that language are split into words again when they are opened: its
    spaCy model has just arrived, and they were split without it."""
    with LOCK:
        con.execute("UPDATE sessions SET tok_version=0 WHERE language=?", (lang,))
        con.commit()


_TRANSLATED = ("text_es", "es_b", "es_v", "es_by")


def leave_language(con, sid) -> None:
    with LOCK:
        con.execute("UPDATE sessions SET lang_fine=1 WHERE id=?", (sid,))
        con.commit()


def change_language(con, sid, lang: str) -> None:
    """The video is in another language than the one it was opened with: its lines are split
    into words again when it is opened, and their translations, made as if they were in
    the other one, are forgotten. Its cards stay as they are."""
    def forget(lines):
        return [{k: v for k, v in x.items() if k not in _TRANSLATED} for x in lines]
    with LOCK:
        s = get_session(con, sid)
        kept = json.loads(s["whisper_kept"] or "null")
        if kept:
            kept = {**kept, "lines": forget(kept["lines"]), "tok": 0}
        # «web:k3v9x», with the lines of that page
        theirs = s["source_type"] == "asbplayer" and s["srt_source"] == s["media_path"].partition(":")[0]
        label = (s["lang_label"] or s["language"]) if theirs else ""
        con.execute("UPDATE sessions SET language=?, transcript_json=?, tok_version=0, whisper_kept=?, "
                    "lang_fine=0, lang_label=?, updated_at=? WHERE id=?",
                    (lang, json.dumps(forget(json.loads(s["transcript_json"]))), json.dumps(kept) if kept else "",
                     "" if label == lang else label, _now(), sid))
        con.commit()


def save_whisper(con, sid, transcript_json, model_size, done_json, tok_version=0):
    """Saves a Whisper transcript and the spans of the video it covers. Its lines come on
    their time: how far the ones before were (sub_offset) is forgotten."""
    with LOCK:
        con.execute(
            "UPDATE sessions SET transcript_json=?, model_size=?, srt_source='whisper', "
            "sub_offset=CASE srt_source WHEN 'whisper' THEN sub_offset ELSE 0 END, "
            "sub_rate=CASE srt_source WHEN 'whisper' THEN sub_rate ELSE 1 END, "
            "whisper_done=?, tok_version=?, updated_at=? WHERE id=?",
            (transcript_json, model_size, done_json, tok_version, _now(), sid))
        con.commit()


def keep_whisper(con, sid):
    """Other lines are about to replace those of Whisper, which may have taken it an
    hour: they are kept, for whoever wants them again (whisper_back)."""
    with LOCK:
        s = get_session(con, sid)
        if s["srt_source"] != "whisper" or s["transcript_json"] == "[]":
            return
        lines = [{k: v for k, v in x.items() if k not in ("audio_file", "image_file")}
                 for x in json.loads(s["transcript_json"])]
        con.execute("UPDATE sessions SET whisper_kept=? WHERE id=?", (json.dumps(
            {"lines": lines, "model": s["model_size"], "done": s["whisper_done"], "tok": s["tok_version"]}), sid))
        con.commit()


def whisper_back(con, sid) -> bool:
    """Puts back what keep_whisper kept. False: there was nothing."""
    with LOCK:
        kept = json.loads((get_session(con, sid) or {}).get("whisper_kept") or "null")
        if not kept:
            return False
        save_whisper(con, sid, json.dumps(kept["lines"]), kept["model"], kept["done"], kept["tok"])
        con.execute("UPDATE sessions SET whisper_kept='' WHERE id=?", (sid,))
        con.commit()
        return True


def find_session_by_media(con, media_path: str, source_type: str, lang: str):
    """The session for that video (e.g. asbplayer's Netflix episode, by its
    subtitle file) in that language, or None."""
    r = con.execute("SELECT * FROM sessions WHERE media_path=? AND source_type=? "
                    "AND language=? ORDER BY created_at DESC LIMIT 1",
                    (media_path, source_type, lang)).fetchone()
    return dict(r) if r else None


def get_session(con, sid):
    r = con.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
    return dict(r) if r else None


def delete_session(con, sid):
    """Deletes the session and its cards. Leaves word_status alone: vocabulary
    progress is global, not per session (deleting a video must not forget
    words). The cards FK has no ON DELETE CASCADE (SQLite doesn't enforce FKs
    by default), so we delete the cards explicitly."""
    with LOCK:
        con.execute("DELETE FROM cards WHERE session_id=?", (sid,))
        con.execute("DELETE FROM explanations WHERE session_id=?", (sid,))
        con.execute("DELETE FROM sessions WHERE id=?", (sid,))
        con.commit()


def explanation(con, key: str) -> str:
    r = con.execute("SELECT text FROM explanations WHERE key=?", (key,)).fetchone()
    return r["text"] if r else ""


def keep_explanation(con, key: str, sid: str, text: str):
    with LOCK:
        con.execute("INSERT OR REPLACE INTO explanations (key, session_id, text) VALUES (?,?,?)",
                    (key, sid, text))
        con.commit()


def set_stream_height(con, sid, height):
    with LOCK:
        con.execute("UPDATE sessions SET stream_height=?, updated_at=? WHERE id=?",
                    (height, _now(), sid))
        con.commit()


def set_title(con, sid, title: str):
    with LOCK:
        con.execute("UPDATE sessions SET title=? WHERE id=?", (title, sid))
        con.commit()


def set_resume_pos(con, sid, pos: float):
    # leaves updated_at alone: resuming must not reorder the library
    with LOCK:
        con.execute("UPDATE sessions SET resume_pos=?, resumed_at=? WHERE id=?",
                    (max(0.0, float(pos)), _now(), sid))
        con.commit()


def set_film_pos(con, sid, pos: float, page: str = ""):
    # leaves updated_at alone, like the position
    with LOCK:
        con.execute("UPDATE sessions SET film_pos=?, film_at=?, "
                    "film_page=COALESCE(NULLIF(?, ''), film_page) WHERE id=?",
                    (max(0.0, float(pos)), _now(), page, sid))
        con.commit()


def set_sync(con, sid, offset: float, rate: float = 1.0):
    # leaves updated_at alone, like the position
    with LOCK:
        con.execute("UPDATE sessions SET sub_offset=?, sub_rate=? WHERE id=?",
                    (float(offset), float(rate), sid))
        con.commit()


def list_sessions(con, lang: str | None = None):
    q = ("SELECT id,title,source_type,srt_source,model_size,duration_secs,"
         "created_at,updated_at,page_url,language,resume_pos,resumed_at,film_pos,film_at,film_page "
         "FROM sessions")
    args: tuple = ()
    if lang:
        q += " WHERE language=?"
        args = (lang,)
    rs = con.execute(q + " ORDER BY created_at DESC", args).fetchall()
    return [dict(r) for r in rs]


def count_sessions(con, source_type: str) -> int:
    return con.execute("SELECT COUNT(*) FROM sessions WHERE source_type=?",
                       (source_type,)).fetchone()[0]


def has_media(con, kinds: list[str]) -> bool:
    """Is there a session with any of these kinds of address ("netflix:…", "web:…")?"""
    return any(con.execute("SELECT 1 FROM sessions WHERE media_path LIKE ? LIMIT 1", (f"{k}:%",)).fetchone()
               for k in kinds)


def create_card(con, *, session_id, segment_index, paraula, lema, pos,
                paraula_es, frase, frase_es, freq_rank, audio_file,
                image_file, font, language="ca", definicio="", exemples="",
                notes="", kind="word", anki_note_id=None) -> str:
    """Card in the send queue. With anki_note_id it is already in Anki (asbplayer
    sent it): it is saved straight as sent. Pending first and sent afterwards
    left a gap in which the queue sender could send it again."""
    cid = uuid.uuid4().hex[:12]
    status = "pending" if anki_note_id is None else "sent"
    with LOCK:
        con.execute(
            "INSERT INTO cards (id, session_id, segment_index, paraula, lema,"
            " pos, paraula_es, frase, frase_es, freq_rank, audio_file,"
            " image_file, font, anki_note_id, status, created_at, language,"
            " definicio, exemples, notes, kind) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, session_id, segment_index, paraula, lema, pos, paraula_es,
             frase, frase_es, freq_rank, audio_file, image_file, font,
             anki_note_id, status, _now(), language, definicio, exemples, notes, kind))
        con.commit()
    return cid


def has_cards(con, sent: bool = False) -> bool:
    """Is there any card? With `sent`, has any reached Anki?"""
    q = "SELECT 1 FROM cards" + (" WHERE anki_note_id IS NOT NULL" if sent else "") + " LIMIT 1"
    return con.execute(q).fetchone() is not None


# a card and the kind of session it comes from ("": sent by asbplayer, no session)
_CARDS = ("SELECT c.*, COALESCE(s.source_type,'') source_type FROM cards c "
          "LEFT JOIN sessions s ON s.id=c.session_id WHERE ")


def get_card(con, cid) -> dict | None:
    r = con.execute(_CARDS + "c.id=?", (cid,)).fetchone()
    return dict(r) if r else None


def twin_cards(con, card: dict) -> list[dict]:
    """The others of the same word in the same line, and of the same kind."""
    return [dict(r) for r in con.execute(
        _CARDS + "c.session_id=? AND c.segment_index=? AND c.paraula=? AND c.kind=? AND c.id!=?",
        (card["session_id"], card["segment_index"], card["paraula"], card["kind"], card["id"])).fetchall()]


def set_card_media(con, cid, audio_file: str, image_file: str):
    with LOCK:
        con.execute("UPDATE cards SET audio_file=?, image_file=? WHERE id=?",
                    (audio_file, image_file, cid))
        con.commit()


def cards_without_notes(con, sid: str, segment_index: int, paraula: str) -> list[dict]:
    """The cards of a word in a line that say nothing in their notes."""
    return [dict(r) for r in con.execute(
        _CARDS + "c.session_id=? AND c.segment_index=? AND c.paraula=? AND c.notes='' AND c.status!='duplicate'",
        (sid, segment_index, paraula)).fetchall()]


def set_card_notes(con, cid, notes: str):
    with LOCK:
        con.execute("UPDATE cards SET notes=? WHERE id=?", (notes, cid))
        con.commit()


def cards_in_anki(con, lang: str) -> list[dict]:
    """The ones of a word that the app sent, those of the same sentence together."""
    return [dict(r) for r in con.execute(
        _CARDS + "c.language=? AND c.status='sent' AND c.anki_note_id IS NOT NULL AND c.lema!='' "
        "ORDER BY c.frase, c.created_at", (lang,)).fetchall()]


_MEANINGS = ("paraula_es", "definicio")


def set_card_meaning(con, cid, what: str, text: str, instead: str) -> bool:
    """Only if it still says `instead`."""
    if what not in _MEANINGS:
        raise ValueError(what)
    with LOCK:
        done = con.execute(f"UPDATE cards SET {what}=? WHERE id=? AND COALESCE({what},'')=?", (text, cid, instead))
        con.commit()
    return done.rowcount > 0


def add_card_change(con, **change) -> int:
    """What a card is about to stop saying. Before writing in Anki: if it is cut short
    there, the old value is already here."""
    names = ("batch", "language", "card_id", "note_id", "what", "field", "old", "new", "before", "after")
    with LOCK:
        done = con.execute(f"INSERT INTO card_changes ({', '.join(names)}, at) VALUES ({'?,' * len(names)}?)",
                           (*(change[n] for n in names), _now()))
        con.commit()
    return done.lastrowid


def set_card_change(con, change_id: int, state: str):
    with LOCK:
        con.execute("UPDATE card_changes SET state=? WHERE id=?", (state, change_id))
        con.commit()


def last_card_changes(con, lang: str) -> list[dict]:
    """The ones made in one go the last time, and not undone. The last one goes first."""
    return [dict(r) for r in con.execute(
        "SELECT * FROM card_changes WHERE language=? AND state='made' AND batch=(SELECT batch FROM card_changes "
        "WHERE language=? AND state='made' ORDER BY id DESC LIMIT 1) ORDER BY id DESC", (lang, lang)).fetchall()]


def delete_card(con, cid):
    with LOCK:
        con.execute("DELETE FROM cards WHERE id=?", (cid,))
        con.commit()


def mark_card_sent(con, cid, anki_note_id):
    with LOCK:
        con.execute("UPDATE cards SET status='sent', anki_note_id=? WHERE id=?",
                    (anki_note_id, cid))
        con.commit()


def card_note_id(con, cid) -> int | None:
    r = con.execute("SELECT anki_note_id FROM cards WHERE id=?", (cid,)).fetchone()
    return r["anki_note_id"] if r else None


def card_of_note(con, note_id: int) -> dict | None:
    r = con.execute("SELECT * FROM cards WHERE anki_note_id=?", (note_id,)).fetchone()
    return dict(r) if r else None


def card_status(con, cid) -> str:
    r = con.execute("SELECT status FROM cards WHERE id=?", (cid,)).fetchone()
    return r["status"] if r else ""


def mark_card_duplicate(con, cid):
    """Anki refused it as duplicate — drop from queue, don't retry forever."""
    with LOCK:
        con.execute("UPDATE cards SET status='duplicate' WHERE id=?", (cid,))
        con.commit()


def pending_cards(con):
    rs = con.execute("SELECT * FROM cards WHERE status='pending'").fetchall()
    return [dict(r) for r in rs]


def cards_for_export(con, only_pending: bool = True) -> list[dict]:
    """For the .apkg: the ones not yet in Anki, or all but those Anki rejected as
    duplicates."""
    where = "status='pending'" if only_pending else "status!='duplicate'"
    rs = con.execute(f"SELECT * FROM cards WHERE {where} ORDER BY created_at").fetchall()
    return [dict(r) for r in rs]


def known_lemmas(con) -> set[str]:
    rs = con.execute("SELECT DISTINCT lema FROM cards").fetchall()
    return {r["lema"] for r in rs}


def carded_words(con, lang: str = "ca") -> set[str]:
    """The words with a card, as they were said and in their dictionary form: with an
    expression or a verb in two pieces, the card's lemma isn't the one of the line."""
    rs = con.execute("SELECT DISTINCT lema, paraula FROM cards WHERE language=?", (lang,)).fetchall()
    return {w for r in rs for x in (r["lema"], r["paraula"]) if (w := x.strip().lower())}


def set_word_status(con, lemma: str, status: str, lang: str = "ca",
                    by_hand: bool = False):
    lemma = lemma.strip().lower()
    if not lemma:
        return
    with LOCK:
        con.execute("INSERT OR IGNORE INTO word_by_hand VALUES (?,?)" if by_hand else
                    "DELETE FROM word_by_hand WHERE lemma=? AND language=?",
                    (lemma, lang))
        if status == "unknown":
            con.execute("DELETE FROM word_status WHERE lemma=? AND language=?",
                        (lemma, lang))
        else:
            con.execute(
                "INSERT INTO word_status VALUES (?,?,?,?) "
                "ON CONFLICT(lemma, language) DO UPDATE SET "
                "status=excluded.status, updated_at=excluded.updated_at",
                (lemma, lang, status, _now()))
        con.commit()


def set_word_statuses(con, lemmas, status: str, lang: str = "ca", by_hand: bool = False):
    """The same with thousands of words, in a single write."""
    keys = [(w, lang) for w in dict.fromkeys(str(x).strip().lower() for x in lemmas) if w]
    if not keys:
        return
    with LOCK:
        con.executemany("INSERT OR IGNORE INTO word_by_hand VALUES (?,?)" if by_hand else
                        "DELETE FROM word_by_hand WHERE lemma=? AND language=?", keys)
        if status == "unknown":
            con.executemany("DELETE FROM word_status WHERE lemma=? AND language=?", keys)
        else:
            now = _now()
            con.executemany(
                "INSERT INTO word_status VALUES (?,?,?,?) "
                "ON CONFLICT(lemma, language) DO UPDATE SET "
                "status=excluded.status, updated_at=excluded.updated_at",
                [(*k, status, now) for k in keys])
        con.commit()


def word_statuses(con, lang: str = "ca") -> dict[str, str]:
    rs = con.execute("SELECT lemma, status FROM word_status "
                     "WHERE language=?", (lang,)).fetchall()
    return {r["lemma"]: r["status"] for r in rs}


def words_by_hand(con, lang: str = "ca") -> set[str]:
    return {r["lemma"] for r in con.execute(
        "SELECT lemma FROM word_by_hand WHERE language=?", (lang,)).fetchall()}


def follow_anki(con, lemma: str, lang: str = "ca"):
    """The status depends on Anki again. Leaves the status date alone."""
    with LOCK:
        con.execute("DELETE FROM word_by_hand WHERE lemma=? AND language=?",
                    (lemma.strip().lower(), lang))
        con.commit()


def mark_learning_if_new(con, lemma: str, lang: str = "ca"):
    """Card created -> lemma becomes 'learning' unless already known/ignored."""
    with LOCK:
        cur = con.execute(
            "SELECT status FROM word_status WHERE lemma=? AND language=?",
            (lemma.strip().lower(), lang)).fetchone()
        if cur is None or cur["status"] == "tracking":
            set_word_status(con, lemma, "learning", lang)
        elif cur["status"] == "learning":
            follow_anki(con, lemma, lang)


def follow_folder(con, app_dir: Path) -> list[str]:
    """The data folder changed its name (CatalaMiner) or its place, and the
    sessions still look for their video in the old one: they are pointed at the
    copy with the same name in today's. Returns the ones that changed.

    Only what is missing where it says, was in a folder of ours (CatalaMiner or
    LinguaMiner) and is in this one: your own files aren't touched."""
    changed = []
    with LOCK:
        for sid, old in con.execute("SELECT id, media_path FROM sessions WHERE source_type "
                                    "IN ('local','youtube','text')").fetchall():
            p = Path(old or "")
            if p.parent.parent.name not in ("CatalaMiner", "LinguaMiner") or p.exists():
                continue
            new = app_dir / p.parent.name / p.name
            if p.parent.name in ("downloads", "media") and new.is_file():
                con.execute("UPDATE sessions SET media_path=? WHERE id=?", (str(new), sid))
                changed.append(sid)
        con.commit()
    return changed


def rename_words(con, lang: str, lines: list, cards: dict[str, str], words: dict[str, str], tok_version: int):
    """Changes the base form some words are stored under, all or nothing. lines: [(session,
    the text it had, the one it will have)]; cards: {id: base}; words: {old: new}.

    Two that end up under the same one keep the status given by hand; if none was, that of
    the one already there, which is what the word would have had all along. And that one stops
    following Anki: a new card of «avais», now of avoir, would leave avoir as not known."""
    joined: dict[str, list[str]] = {}
    for old, new in words.items():
        joined.setdefault(new, []).append(old)
    with LOCK:
        try:
            for sid, had, will in lines:             # one that has changed meanwhile, another day
                con.execute("UPDATE sessions SET transcript_json=?, tok_version=? WHERE id=? AND transcript_json=?",
                            (will, tok_version, sid, had))
            con.executemany("UPDATE cards SET lema=? WHERE id=?", [(new, cid) for cid, new in cards.items()])
            known = {w for w, st in word_statuses(con, lang).items() if st in ("known", "ignored")}
            con.executemany("INSERT OR IGNORE INTO word_by_hand VALUES (?,?)",
                            [(w, lang) for w in sorted(known & set(cards.values()))])
            hand = words_by_hand(con, lang)
            for new, olds in joined.items():
                rows = {r["lemma"]: (r["status"], r["updated_at"]) for r in con.execute(
                    f"SELECT * FROM word_status WHERE language=? AND lemma IN ({','.join('?' * (len(olds) + 1))})",
                    (lang, new, *olds)).fetchall()}
                wins = max([w for w in (new, *olds) if w in rows or w in hand],
                           key=lambda w: (w in hand, w == new, rows.get(w, ("", ""))[1]))
                gone = [(w, lang) for w in (new, *olds)]
                con.executemany("DELETE FROM word_status WHERE lemma=? AND language=?", gone)
                con.executemany("DELETE FROM word_by_hand WHERE lemma=? AND language=?", gone)
                if wins in rows:
                    con.execute("INSERT INTO word_status VALUES (?,?,?,?)", (new, lang, *rows[wins]))
                if wins in hand:
                    con.execute("INSERT INTO word_by_hand VALUES (?,?)", (new, lang))
            con.commit()
        except Exception:
            con.rollback()
            raise


def copy_to(con, dest: Path):
    """A copy of the whole DB (sqlite backup API, safe with WAL). Half of one is no copy."""
    part = dest.with_name(dest.name + ".part")
    part.unlink(missing_ok=True)
    out = sqlite3.connect(str(part))
    try:
        with out:
            con.backup(out)
    finally:
        out.close()
    part.replace(dest)


def backup_daily(con, app_dir: Path, keep: int = 7):
    """Daily copy of the DB (sqlite backup API, safe with WAL);
    keeps the `keep` most recent ones."""
    bdir = app_dir / "backups"
    bdir.mkdir(exist_ok=True)
    dest = bdir / time.strftime("app-%Y%m%d.db")
    if not dest.exists():
        copy_to(con, dest)
    for p in sorted(bdir.glob("app-*.db"))[:-keep]:
        p.unlink()


def cards_with_notes(con, lang: str | None = None) -> list[dict]:
    q = "SELECT lema, anki_note_id FROM cards WHERE anki_note_id IS NOT NULL"
    args: tuple = ()
    if lang:
        q += " AND language=?"
        args = (lang,)
    rs = con.execute(q, args).fetchall()
    return [dict(r) for r in rs]
