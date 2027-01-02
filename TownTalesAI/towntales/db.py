"""SQLite storage shared by the web server and the worker process."""
from __future__ import annotations

import json
import secrets
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY, created REAL, updated REAL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assets(
  project_id TEXT, key TEXT, file TEXT, hash TEXT, meta TEXT, updated REAL,
  PRIMARY KEY(project_id, key));
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, project_id TEXT, type TEXT, params TEXT,
  status TEXT, stage TEXT DEFAULT '', progress REAL DEFAULT 0, message TEXT DEFAULT '',
  error TEXT, attempts INTEGER DEFAULT 0, cancel INTEGER DEFAULT 0, notified INTEGER DEFAULT 0,
  created REAL, started REAL, finished REAL, updated REAL);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, created);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS devices(
  id TEXT PRIMARY KEY, name TEXT, token_hash TEXT UNIQUE, created REAL, last_seen REAL);
CREATE TABLE IF NOT EXISTS pairing(code_hash TEXT PRIMARY KEY, expires REAL);
CREATE TABLE IF NOT EXISTS push_subs(endpoint TEXT PRIMARY KEY, device_id TEXT, sub TEXT, created REAL);
CREATE TABLE IF NOT EXISTS used_ideas(id INTEGER PRIMARY KEY, title TEXT, premise TEXT, created REAL);
"""

ACTIVE = ("queued", "running")


@contextmanager
def connect():
    con = sqlite3.connect(config.DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init() -> None:
    config.ensure_dirs()
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)


def new_id() -> str:
    return secrets.token_hex(6)


# settings -----------------------------------------------------------------
def get_settings() -> dict:
    with connect() as c:
        rows = {r["key"]: json.loads(r["value"]) for r in c.execute("SELECT * FROM settings WHERE key NOT LIKE '\\_%' ESCAPE '\\'")}
    return {**config.DEFAULT_SETTINGS, **rows}


def setting_is_set(key: str) -> bool:
    with connect() as c:
        return c.execute("SELECT 1 FROM settings WHERE key=?", (key,)).fetchone() is not None


def update_settings(values: dict) -> dict:
    with connect() as c:
        for k, v in values.items():
            c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v)))
    return get_settings()


def get_private(key: str):
    with connect() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", ("_" + key,)).fetchone()
    return json.loads(r["value"]) if r else None


def set_private(key: str, value) -> None:
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", ("_" + key, json.dumps(value)))


# projects -----------------------------------------------------------------
def create_project(doc: dict) -> str:
    pid, now = new_id(), time.time()
    with connect() as c:
        c.execute("INSERT INTO projects VALUES(?,?,?,?)", (pid, now, now, json.dumps({**doc, "rev": 1})))
    return pid


def get_project(pid: str) -> dict | None:
    with connect() as c:
        r = c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    return {**json.loads(r["doc"]), "id": r["id"], "created": r["created"], "updated": r["updated"]} if r else None


def list_projects() -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM projects ORDER BY created DESC").fetchall()
    return [{**json.loads(r["doc"]), "id": r["id"], "created": r["created"], "updated": r["updated"]} for r in rows]


class Conflict(Exception):
    pass


def save_project(pid: str, doc: dict, expected_rev: int | None = None) -> dict:
    """Write the whole document. Raises Conflict if someone else saved first."""
    doc = {k: v for k, v in doc.items() if k not in ("id", "created", "updated")}
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT doc FROM projects WHERE id=?", (pid,)).fetchone()
        if not r:
            raise KeyError(pid)
        rev = json.loads(r["doc"]).get("rev", 1)
        if expected_rev is not None and expected_rev != rev:
            raise Conflict
        doc["rev"] = rev + 1
        c.execute("UPDATE projects SET doc=?, updated=? WHERE id=?", (json.dumps(doc), time.time(), pid))
    return get_project(pid)


def delete_project(pid: str) -> None:
    with connect() as c:
        for t in ("assets", "jobs"):
            c.execute(f"DELETE FROM {t} WHERE project_id=?", (pid,))
        c.execute("DELETE FROM projects WHERE id=?", (pid,))


# assets -------------------------------------------------------------------
def get_assets(pid: str) -> dict[str, dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM assets WHERE project_id=?", (pid,)).fetchall()
    return {r["key"]: {"file": r["file"], "hash": r["hash"], "meta": json.loads(r["meta"] or "{}"),
                       "updated": r["updated"]} for r in rows}


def set_asset(pid: str, key: str, file: str, hash_: str, meta: dict | None = None) -> None:
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO assets VALUES(?,?,?,?,?,?)",
                  (pid, key, file, hash_, json.dumps(meta or {}), time.time()))


# jobs ---------------------------------------------------------------------
def _job(r: sqlite3.Row) -> dict:
    return {**dict(r), "params": json.loads(r["params"] or "{}")}


def create_job(type_: str, project_id: str | None = None, params: dict | None = None) -> dict:
    jid, now, params = new_id(), time.time(), dict(params or {})
    if project_id and (p := get_project(project_id)):
        params["animated"] = p["options"].get("image_style") == "stage"  # the apps show different steps for it
    with connect() as c:
        c.execute("INSERT INTO jobs(id,project_id,type,params,status,created,updated) VALUES(?,?,?,?,?,?,?)",
                  (jid, project_id, type_, json.dumps(params), "queued", now, now))
    return get_job(jid)


def get_job(jid: str) -> dict | None:
    with connect() as c:
        r = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    return _job(r) if r else None


def list_jobs(limit: int = 100) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT * FROM jobs ORDER BY (status IN ('running','queued')) DESC, "
                         "CASE WHEN status IN ('running','queued') THEN created END ASC, updated DESC LIMIT ?", (limit,)).fetchall()
    return [_job(r) for r in rows]


def jobs_since(ts: float) -> list[dict]:
    with connect() as c:
        return [_job(r) for r in c.execute("SELECT * FROM jobs WHERE updated>? ORDER BY updated", (ts,))]


def active_job(project_id: str) -> dict | None:
    with connect() as c:
        r = c.execute("SELECT * FROM jobs WHERE project_id=? AND status IN ('queued','running') ORDER BY created", (project_id,)).fetchone()
    return _job(r) if r else None


def update_job(jid: str, **fields) -> None:
    fields["updated"] = time.time()
    sets = ", ".join(f"{k}=?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE jobs SET {sets} WHERE id=?", (*fields.values(), jid))


def claim_next_job() -> dict | None:
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not r:
            return None
        now = time.time()
        c.execute("UPDATE jobs SET status='running', started=COALESCE(started,?), updated=?, attempts=attempts+1, error=NULL WHERE id=?",
                  (now, now, r["id"]))
    return get_job(r["id"])


def requeue_interrupted() -> None:
    """After a crash or PC restart, unfinished jobs go back in line; finished steps are reused."""
    now = time.time()
    with connect() as c:
        c.execute("UPDATE jobs SET status='failed', finished=?, updated=?, error='The PC stopped three times during this job. Retry to run it again.' "
                  "WHERE status='running' AND attempts>=3", (now, now))
        c.execute("UPDATE jobs SET status='queued', message='Resuming after a restart', updated=? WHERE status='running'", (now,))


def remember_idea(title: str, premise: str) -> None:
    with connect() as c:
        c.execute("INSERT INTO used_ideas(title,premise,created) VALUES(?,?,?)", (title, premise, time.time()))


def recent_ideas(n: int = 25) -> list[dict]:
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT title,premise FROM used_ideas ORDER BY id DESC LIMIT ?", (n,))]
