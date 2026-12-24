import sqlite3
import threading
import time
import uuid
from pathlib import Path

from . import sqlshare

# La conexión se comparte entre el threadpool de uvicorn, los hilos de jobs y
# el segundo servidor del modo compartir. Una conexión no aguanta dos
# consultas a la vez (InterfaceError), y el autocommit diferido tampoco: un
# commit() de un hilo confirmaría la transacción a medias de otro. Este lock
# serializa cada consulta (lo hace sqlshare) y cada escritura completa
# (execute+commit, con `with LOCK`). RLock: los helpers pueden anidarse.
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
"""

# Índices creados tras las migraciones (word_status puede recrearse). Aceleran
# el panel de vocabulario y las stats en bibliotecas grandes.
INDICES = """
CREATE INDEX IF NOT EXISTS ix_cards_session ON cards(session_id);
CREATE INDEX IF NOT EXISTS ix_cards_status ON cards(status);
CREATE INDEX IF NOT EXISTS ix_ws_lang_status ON word_status(language, status);
"""

WORD_STATUSES = {"unknown", "learning", "known", "ignored", "tracking"}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def connect(path: Path) -> "sqlshare.Locked":
    """La conexión de la app, compartida por todos los hilos del servidor
    (ver sqlshare: sin candado, dos lecturas a la vez se pisaban)."""
    con = sqlshare.connect(path, lock=LOCK)
    con._con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")   # seguro con WAL, menos fsync
    con.execute("PRAGMA temp_store=MEMORY")
    con.executescript(SCHEMA)
    # migración: versión del tokenizador con que se guardó la transcripción
    cols = {r["name"] for r in con.execute("PRAGMA table_info(sessions)")}
    if "tok_version" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN tok_version "
                    "INTEGER NOT NULL DEFAULT 0")
    # migración multi-idioma: word_status pasa a PK (lemma, language)
    # migración streaming: URL de página + altura para re-resolver
    if "page_url" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN page_url TEXT NOT NULL "
                    "DEFAULT ''")
    if "stream_height" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN stream_height INTEGER "
                    "NOT NULL DEFAULT 0")
    # migración reanudar: segundos donde se dejó el video la última vez
    if "resume_pos" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN resume_pos REAL "
                    "NOT NULL DEFAULT 0")
    # cuándo se siguió por última vez (para «Seguir leyendo»): no es updated_at,
    # que también cambia al cargar subtítulos
    if "resumed_at" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN resumed_at TEXT")
    # migración Whisper por ventanas: tramos [[desde, hasta], …] ya transcritos
    if "whisper_done" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN whisper_done TEXT NOT NULL "
                    "DEFAULT '[]'")
    card_cols = {r["name"] for r in con.execute("PRAGMA table_info(cards)")}
    if "language" not in card_cols:
        con.execute("ALTER TABLE cards ADD COLUMN language TEXT NOT NULL "
                    "DEFAULT 'ca'")
    for col in ("definicio", "exemples", "notes"):
        if col not in card_cols:
            con.execute(f"ALTER TABLE cards ADD COLUMN {col} TEXT NOT NULL "
                        "DEFAULT ''")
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
    # (menos las que la persona dejó como nuevas)
    hand = {tuple(r) for r in con.execute("SELECT lemma, language FROM word_by_hand")}
    mined = {(r["lema"].strip().lower(), r["language"]) for r in con.execute(
        "SELECT DISTINCT lema, language FROM cards")} - hand
    con.executemany(
        "INSERT OR IGNORE INTO word_status VALUES (?,?,'learning',?)",
        [(lemma, lang, _now()) for lemma, lang in sorted(mined) if lemma])
    con.executescript(INDICES)             # tras migraciones (ver INDICES)
    con.commit()
    return con


def create_session(con, *, title, source_type, media_path, srt_source,
                   model_size, duration_secs, transcript_json,
                   page_url="", stream_height=0, language="ca") -> str:
    sid = uuid.uuid4().hex[:12]
    with LOCK:
        con.execute(
            "INSERT INTO sessions (id, title, source_type, media_path, srt_source,"
            " language, model_size, duration_secs, transcript_json, created_at,"
            " updated_at, page_url, stream_height) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, title, source_type, media_path, srt_source, language,
             model_size, duration_secs, transcript_json, _now(), _now(),
             page_url, stream_height))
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


def save_whisper(con, sid, transcript_json, model_size, done_json, tok_version=0):
    """Guarda una transcripción de Whisper y los tramos del vídeo que cubre."""
    with LOCK:
        con.execute(
            "UPDATE sessions SET transcript_json=?, model_size=?, srt_source='whisper', "
            "whisper_done=?, tok_version=?, updated_at=? WHERE id=?",
            (transcript_json, model_size, done_json, tok_version, _now(), sid))
        con.commit()


def find_session_by_media(con, media_path: str, source_type: str, lang: str):
    """La sesión de ese vídeo (p. ej. el episodio de Netflix de asbplayer, por
    su archivo de subtítulos) en ese idioma, o None."""
    r = con.execute("SELECT * FROM sessions WHERE media_path=? AND source_type=? "
                    "AND language=? ORDER BY created_at DESC LIMIT 1",
                    (media_path, source_type, lang)).fetchone()
    return dict(r) if r else None


def get_session(con, sid):
    r = con.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
    return dict(r) if r else None


def delete_session(con, sid):
    """Borra la sesión y sus tarjetas. No toca word_status: el progreso de
    vocabulario es global, no por sesión (borrar un vídeo no debe olvidar
    palabras). La FK de cards no tiene ON DELETE CASCADE (SQLite no fuerza
    FKs por defecto), así que borramos las tarjetas explícitamente."""
    with LOCK:
        con.execute("DELETE FROM cards WHERE session_id=?", (sid,))
        con.execute("DELETE FROM sessions WHERE id=?", (sid,))
        con.commit()


def set_stream_height(con, sid, height):
    with LOCK:
        con.execute("UPDATE sessions SET stream_height=?, updated_at=? WHERE id=?",
                    (height, _now(), sid))
        con.commit()


def set_resume_pos(con, sid, pos: float):
    # no toca updated_at: reanudar no debe reordenar la biblioteca
    with LOCK:
        con.execute("UPDATE sessions SET resume_pos=?, resumed_at=? WHERE id=?",
                    (max(0.0, float(pos)), _now(), sid))
        con.commit()


def list_sessions(con, lang: str | None = None):
    q = ("SELECT id,title,source_type,srt_source,model_size,duration_secs,"
         "created_at,updated_at,page_url,language,resume_pos,resumed_at "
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


def create_card(con, *, session_id, segment_index, paraula, lema, pos,
                paraula_es, frase, frase_es, freq_rank, audio_file,
                image_file, font, language="ca", definicio="", exemples="",
                notes="", anki_note_id=None) -> str:
    """Tarjeta en la cola de envío. Con anki_note_id ya está en Anki (la
    mandó asbplayer): se guarda directamente como enviada. Primero pendiente
    y luego enviada dejaba un hueco en el que el envío de la cola la podía
    mandar otra vez."""
    cid = uuid.uuid4().hex[:12]
    status = "pending" if anki_note_id is None else "sent"
    with LOCK:
        con.execute(
            "INSERT INTO cards (id, session_id, segment_index, paraula, lema,"
            " pos, paraula_es, frase, frase_es, freq_rank, audio_file,"
            " image_file, font, anki_note_id, status, created_at, language,"
            " definicio, exemples, notes) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, session_id, segment_index, paraula, lema, pos, paraula_es,
             frase, frase_es, freq_rank, audio_file, image_file, font,
             anki_note_id, status, _now(), language, definicio, exemples, notes))
        con.commit()
    return cid


def has_cards(con, sent: bool = False) -> bool:
    """¿Hay alguna tarjeta? Con `sent`, ¿ha llegado alguna a Anki?"""
    q = "SELECT 1 FROM cards" + (" WHERE anki_note_id IS NOT NULL" if sent else "") + " LIMIT 1"
    return con.execute(q).fetchone() is not None


def mark_card_sent(con, cid, anki_note_id):
    with LOCK:
        con.execute("UPDATE cards SET status='sent', anki_note_id=? WHERE id=?",
                    (anki_note_id, cid))
        con.commit()


def card_note_id(con, cid) -> int | None:
    r = con.execute("SELECT anki_note_id FROM cards WHERE id=?", (cid,)).fetchone()
    return r["anki_note_id"] if r else None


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
    """Para el .apkg: las que aún no están en Anki, o todas menos las que
    Anki rechazó por duplicadas."""
    where = "status='pending'" if only_pending else "status!='duplicate'"
    rs = con.execute(f"SELECT * FROM cards WHERE {where} ORDER BY created_at").fetchall()
    return [dict(r) for r in rs]


def known_lemmas(con) -> set[str]:
    rs = con.execute("SELECT DISTINCT lema FROM cards").fetchall()
    return {r["lema"] for r in rs}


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
    """Lo mismo con miles de palabras, en una sola escritura."""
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
    """El estado vuelve a depender de Anki. No toca la fecha del estado."""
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


def backup_daily(con, app_dir: Path, keep: int = 7):
    """Copia diaria de la DB (API backup de sqlite, segura con WAL);
    conserva las `keep` más recientes."""
    bdir = app_dir / "backups"
    bdir.mkdir(exist_ok=True)
    dest = bdir / time.strftime("app-%Y%m%d.db")
    if not dest.exists():
        out = sqlite3.connect(str(dest))
        with out:
            con.backup(out)
        out.close()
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
