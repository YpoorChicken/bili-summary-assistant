"""任务与缓存的读写。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import aiosqlite

HIGHWATER = "at_highwater"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Repo:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self.db = db

    async def get_cursor(self, name: str) -> str | None:
        cursor = await self.db.execute("SELECT value FROM cursors WHERE name = ?", (name,))
        row = await cursor.fetchone()
        await cursor.close()
        if row is None:
            return None
        return str(row[0])

    async def set_cursor(self, name: str, value: str) -> None:
        await self.db.execute(
            """
            INSERT INTO cursors (name, value) VALUES (?, ?)
            ON CONFLICT(name) DO UPDATE SET value = excluded.value
            """,
            (name, value),
        )
        await self.db.commit()

    async def count_jobs(self) -> int:
        cursor = await self.db.execute("SELECT COUNT(*) FROM jobs")
        row = await cursor.fetchone()
        await cursor.close()
        return int(row[0])

    async def insert_job(
        self,
        *,
        notify_id: int,
        source_rpid: int,
        root_rpid: int,
        aid: int,
        bvid: str,
        page: int,
        requester_mid: int,
        requester_name: str,
        raw_text: str,
        style: str,
        now: str | None = None,
    ) -> int | None:
        timestamp = now or utc_now()
        cursor = await self.db.execute(
            """
            INSERT OR IGNORE INTO jobs (
                notify_id, source_rpid, root_rpid, aid, bvid, cid, page,
                requester_mid, requester_name, raw_text, style, status, attempt,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, 'pending', 0, ?, ?)
            """,
            (
                notify_id,
                source_rpid,
                root_rpid,
                aid,
                bvid,
                page,
                requester_mid,
                requester_name,
                raw_text,
                style,
                timestamp,
                timestamp,
            ),
        )
        inserted = cursor.rowcount == 1
        await cursor.close()
        await self.db.commit()
        if not inserted:
            return None
        found = await self.db.execute("SELECT id FROM jobs WHERE source_rpid = ?", (source_rpid,))
        row = await found.fetchone()
        await found.close()
        return None if row is None else int(row[0])

    async def reset_running(self) -> None:
        await self.db.execute(
            "UPDATE jobs SET status = 'pending', updated_at = ? WHERE status = 'running'",
            (utc_now(),),
        )

    async def claim_job(self) -> "Job | None":
        await self.db.execute("BEGIN IMMEDIATE")
        try:
            cursor = await self.db.execute(
                """
                SELECT id, source_rpid, aid, bvid, page, style
                  FROM jobs
                 WHERE status = 'pending'
                 ORDER BY id
                 LIMIT 1
                """
            )
            row = await cursor.fetchone()
            await cursor.close()
            if row is None:
                await self.db.rollback()
                return None
            updated = await self.db.execute(
                """
                UPDATE jobs
                   SET status = 'running', attempt = attempt + 1, updated_at = ?
                 WHERE id = ? AND status = 'pending'
                """,
                (utc_now(), row[0]),
            )
            changed = updated.rowcount == 1
            await updated.close()
            if not changed:
                await self.db.rollback()
                return None
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return Job(
            id=int(row[0]),
            source_rpid=int(row[1]),
            aid=int(row[2]),
            bvid=str(row[3]),
            page=int(row[4]),
            style=str(row[5]),
        )

    async def set_cid(self, job_id: int, cid: int) -> None:
        await self.db.execute(
            "UPDATE jobs SET cid = ?, updated_at = ? WHERE id = ?",
            (cid, utc_now(), job_id),
        )

    async def finish_job(self, job_id: int, *, status: str, error: str | None) -> None:
        await self.db.execute(
            """
            UPDATE jobs
               SET status = ?, error = ?, reply_rpid = NULL, updated_at = ?
             WHERE id = ?
            """,
            (status, error, utc_now(), job_id),
        )

    async def get_summary(
        self,
        *,
        bvid: str,
        cid: int,
        style: str,
        prompt_version: int,
        transcript_hash: str,
    ) -> str | None:
        cursor = await self.db.execute(
            """
            SELECT payload_json FROM summaries
             WHERE bvid = ? AND cid = ? AND style = ? AND prompt_version = ? AND transcript_hash = ?
            """,
            (bvid, cid, style, prompt_version, transcript_hash),
        )
        row = await cursor.fetchone()
        await cursor.close()
        return None if row is None else str(row[0])

    async def save_summary(
        self,
        *,
        bvid: str,
        cid: int,
        style: str,
        prompt_version: int,
        transcript_hash: str,
        source: str,
        model: str,
        payload_json: str,
    ) -> None:
        await self.db.execute(
            """
            INSERT INTO summaries (
                bvid, cid, style, prompt_version, transcript_hash,
                source, model, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(bvid, cid, style, prompt_version, transcript_hash)
            DO UPDATE SET
                source = excluded.source,
                model = excluded.model,
                payload_json = excluded.payload_json,
                created_at = excluded.created_at
            """,
            (
                bvid,
                cid,
                style,
                prompt_version,
                transcript_hash,
                source,
                model,
                payload_json,
                utc_now(),
            ),
        )


@dataclass(frozen=True)
class Job:
    id: int
    source_rpid: int
    aid: int
    bvid: str
    page: int
    style: str
