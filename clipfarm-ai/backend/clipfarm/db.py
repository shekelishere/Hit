from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS recordings(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL, channel TEXT,
  created_at REAL NOT NULL, started_at REAL, ended_at REAL, status TEXT NOT NULL DEFAULT 'ready',
  duration REAL DEFAULT 0, info TEXT DEFAULT '{}', stages TEXT DEFAULT '{}', notes TEXT DEFAULT '[]', error TEXT);
CREATE TABLE IF NOT EXISTS parts(
  id INTEGER PRIMARY KEY, recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL, path TEXT NOT NULL, duration REAL NOT NULL, wall_start REAL, UNIQUE(recording_id, idx));
CREATE TABLE IF NOT EXISTS segments(
  id INTEGER PRIMARY KEY, recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  start REAL NOT NULL, end REAL NOT NULL, text TEXT NOT NULL, prob REAL, words TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS seg_i ON segments(recording_id, start);
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY, recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  t REAL NOT NULL, user TEXT, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS chat_i ON chat(recording_id, t);
CREATE TABLE IF NOT EXISTS clips(
  id INTEGER PRIMARY KEY, recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  start REAL NOT NULL, end REAL NOT NULL, auto_start REAL, auto_end REAL, reaction REAL NOT NULL,
  score REAL NOT NULL, base_score REAL NOT NULL, category TEXT NOT NULL, tags TEXT DEFAULT '[]', title TEXT,
  quote TEXT, components TEXT DEFAULT '{}', reasons TEXT DEFAULT '[]', features TEXT DEFAULT '{}',
  confidence REAL DEFAULT 0, favorite INTEGER DEFAULT 0, status TEXT DEFAULT 'new', feedback TEXT,
  edited INTEGER DEFAULT 0, thumb TEXT, export_path TEXT, exported_at REAL, created_at REAL NOT NULL,
  manual INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS clip_i ON clips(recording_id);
CREATE TABLE IF NOT EXISTS markers(
  id INTEGER PRIMARY KEY, recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  t REAL NOT NULL, strength REAL NOT NULL, label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY, recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  state TEXT NOT NULL, stage TEXT DEFAULT '', progress REAL DEFAULT 0, message TEXT DEFAULT '', error TEXT,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY, clip_id INTEGER, label TEXT NOT NULL, features TEXT NOT NULL, created_at REAL NOT NULL);
"""

JSON_COLS = {"info", "stages", "notes", "words", "tags", "components", "reasons", "features"}


def dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=lambda o: o.item())  # numpy numbers


class DB:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self.c = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA foreign_keys=ON")
        self.c.executescript(SCHEMA)
        self.c.commit()

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in d.keys() & JSON_COLS:
            if isinstance(d[k], str):
                d[k] = json.loads(d[k])
        return d

    def all(self, sql: str, *a: Any) -> list[dict]:
        with self._lock:
            return [self._row(r) for r in self.c.execute(sql, a).fetchall()]

    def one(self, sql: str, *a: Any) -> dict | None:
        with self._lock:
            r = self.c.execute(sql, a).fetchone()
            return self._row(r) if r else None

    def run(self, sql: str, *a: Any) -> int:
        with self._lock:
            cur = self.c.execute(sql, a)
            self.c.commit()
            return cur.lastrowid or 0

    def many(self, sql: str, rows: list[tuple]) -> None:
        with self._lock:
            self.c.executemany(sql, rows)
            self.c.commit()

    def insert(self, table: str, **kw: Any) -> int:
        cols = ",".join(kw)
        vals = [dumps(v) if k in JSON_COLS else v for k, v in kw.items()]
        return self.run(f"INSERT INTO {table}({cols}) VALUES({','.join('?' * len(kw))})", *vals)

    def update(self, table: str, id: int, **kw: Any) -> None:
        if not kw:
            return
        vals = [dumps(v) if k in JSON_COLS else v for k, v in kw.items()]
        self.run(f"UPDATE {table} SET {','.join(k + '=?' for k in kw)} WHERE id=?", *vals, id)

    def note(self, recording_id: int, text: str) -> None:
        with self._lock:
            r = self.one("SELECT notes FROM recordings WHERE id=?", recording_id)
            if r and text not in [n["text"] for n in r["notes"]]:
                self.update("recordings", recording_id, notes=(r["notes"] + [{"t": time.time(), "text": text}])[-50:])

    def close(self) -> None:
        with self._lock:
            self.c.close()
