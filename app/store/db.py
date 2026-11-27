"""SQLite 连接、迁移。"""

from __future__ import annotations

from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    notify_id INTEGER NOT NULL,
    source_rpid INTEGER NOT NULL UNIQUE,
    root_rpid INTEGER NOT NULL,
    aid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    cid INTEGER,
    page INTEGER NOT NULL,
    requester_mid INTEGER NOT NULL,
    requester_name TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    style TEXT NOT NULL,
    status TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    reply_rpid INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS summaries (
    bvid TEXT NOT NULL,
    cid INTEGER NOT NULL,
    style TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    transcript_hash TEXT NOT NULL,
    source TEXT NOT NULL,
    model TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (bvid, cid, style, prompt_version, transcript_hash)
);

CREATE TABLE IF NOT EXISTS transcripts (
    bvid TEXT NOT NULL,
    cid INTEGER NOT NULL,
    lang TEXT NOT NULL,
    body_json TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (bvid, cid, lang)
);

CREATE TABLE IF NOT EXISTS cursors (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


async def connect(path: Path) -> aiosqlite.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(path, isolation_level=None)
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    await db.execute("PRAGMA busy_timeout=5000")
    await db.executescript(SCHEMA)
    await db.commit()
    return db
