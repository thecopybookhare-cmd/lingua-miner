"""A sqlite connection shared by the server's threads, one at a time.

FastAPI serves synchronous routes on several threads at once, and the app's
connections (the database and the dictionaries) are opened only once with
check_same_thread=False. But a sqlite3 connection can't take two queries at
once: with the popup and the card asking at the same time, a read failed with
"InterfaceError: bad parameter or other API misuse" and the popup returned
error 500 (it happened twice in a user's log; with 8 threads it reproduces
thousands of times per second).

Locked wraps the connection: each execute takes the lock, reads all the rows
and releases it. What it returns is used like a cursor (fetchone, fetchall,
iteration), without touching the connection any more.
"""
import sqlite3
import threading


class Rows:
    """The rows of a query, already read."""

    def __init__(self, rows: list, cur: sqlite3.Cursor):
        self._rows = rows
        self.lastrowid = cur.lastrowid
        self.rowcount = cur.rowcount
        self.description = cur.description

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self) -> list:
        rows, self._rows = self._rows, []
        return rows

    def __iter__(self):
        return iter(self.fetchall())


class Locked:
    def __init__(self, con: sqlite3.Connection, lock=None):
        self._con = con
        self._lock = lock or threading.RLock()

    def execute(self, sql: str, params=()) -> Rows:
        with self._lock:
            cur = self._con.execute(sql, params)
            return Rows(cur.fetchall(), cur)

    def executemany(self, sql: str, seq) -> Rows:
        with self._lock:
            cur = self._con.executemany(sql, seq)
            return Rows([], cur)

    def executescript(self, script: str) -> Rows:
        with self._lock:
            cur = self._con.executescript(script)
            return Rows([], cur)

    def commit(self):
        with self._lock:
            self._con.commit()

    def rollback(self):
        with self._lock:
            self._con.rollback()

    def backup(self, target, **kw):
        with self._lock:
            self._con.backup(target, **kw)

    def close(self):
        with self._lock:
            self._con.close()

    def __getattr__(self, name):
        # row_factory, in_transaction, total_changes…
        return getattr(self._con, name)


def connect(path, lock=None, **kw) -> Locked:
    """sqlite3.connect for a connection that several threads are going to share."""
    return Locked(sqlite3.connect(str(path), check_same_thread=False, **kw), lock)
