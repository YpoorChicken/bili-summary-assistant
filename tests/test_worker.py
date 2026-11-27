"""时间点对不上字幕时要丢掉，缓存命中不再调模型。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.config import Settings
from app.media.subtitle import Segment
from app.media.video import Page, VideoMeta
from app.store.db import connect
from app.store.repo import Job, Repo
from app.summary.chunker import transcript_lines
from app.summary.llm import filter_timeline, parse_summary, transcript_hash
from app.worker import handle_job


def _settings(dry_run: bool = True) -> Settings:
    return Settings(
        bili_sessdata="x",
        bili_jct="x",
        bili_buvid3="x",
        bili_dedeuserid="1",
        bili_bot_name="袁_野",
        llm_base_url="http://example.invalid",
        llm_api_key="test-key",
        llm_model="test-model",
        dry_run=dry_run,
        db_path=Path("data/bot.sqlite3"),
        poll_interval_sec=30,
        reply_min_interval_sec=20,
        user_cooldown_sec=60,
        max_replies_per_hour=30,
        prompt_version=1,
    )


class FilterTimelineTest(unittest.TestCase):
    def test_unknown_timestamp_is_dropped(self) -> None:
        payload = parse_summary(
            json.dumps(
                {
                    "one_liner": "一句话",
                    "points": ["甲", "乙", "丙"],
                    "timeline": [
                        {"t": "00:10", "text": "对得上"},
                        {"t": "09:00", "text": "编造的"},
                    ],
                }
            )
        )
        filtered = filter_timeline(payload, [Segment(9.5, 12.0, "对得上的句子")])
        self.assertEqual(filtered["timeline"], [{"t": "00:10", "text": "对得上"}])

    def test_missing_field_is_rejected(self) -> None:
        with self.assertRaises(Exception):
            parse_summary('{"one_liner": "只有一句"}')


class WorkerCacheTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.db = await connect(Path(self.directory.name) / "bot.sqlite3")
        self.repo = Repo(self.db)
        self.calls = 0

    async def asyncTearDown(self) -> None:
        await self.db.close()
        self.directory.cleanup()

    async def _video(self, bvid: str) -> VideoMeta:
        return VideoMeta(
            aid=1,
            bvid=bvid,
            title="标题",
            desc="简介",
            duration=60,
            owner_mid=1,
            owner_name="UP",
            pages=(Page(1, 9, "P1", 60),),
        )

    async def _transcript(self, aid: int, cid: int) -> list[Segment]:
        return [Segment(10.0, 12.0, "对得上的句子")]

    async def _complete(self, **kwargs: object) -> dict:
        self.calls += 1
        return {
            "one_liner": "一句话",
            "points": ["甲", "乙", "丙"],
            "timeline": [
                {"t": "00:10", "text": "对得上"},
                {"t": "09:00", "text": "编造的"},
            ],
        }

    async def test_second_run_hits_cache_and_drops_bad_time_before_save(self) -> None:
        job_id = await self.repo.insert_job(
            notify_id=1,
            source_rpid=5,
            root_rpid=0,
            aid=1,
            bvid="BV1test00001",
            page=1,
            requester_mid=2,
            requester_name="用户",
            raw_text="@袁_野",
            style="standard",
        )
        job = Job(id=job_id or 0, source_rpid=5, aid=1, bvid="BV1test00001", page=1, style="standard")
        for _ in range(2):
            await handle_job(
                job,
                repo=self.repo,
                settings=_settings(),
                load_video=self._video,
                load_transcript=self._transcript,
                complete=self._complete,
            )
        self.assertEqual(self.calls, 1)
        digest = transcript_hash(transcript_lines([Segment(10.0, 12.0, "对得上的句子")]))
        cached = await self.repo.get_summary(
            bvid="BV1test00001",
            cid=9,
            style="standard",
            prompt_version=1,
            transcript_hash=digest,
        )
        self.assertIsNotNone(cached)
        assert cached is not None
        self.assertNotIn("编造的", cached)

    async def test_missing_page_does_not_call_model(self) -> None:
        job_id = await self.repo.insert_job(
            notify_id=2,
            source_rpid=6,
            root_rpid=0,
            aid=1,
            bvid="BV1test00002",
            page=4,
            requester_mid=2,
            requester_name="用户",
            raw_text="@袁_野 P4",
            style="standard",
        )
        job = Job(id=job_id or 0, source_rpid=6, aid=1, bvid="BV1test00002", page=4, style="standard")
        await handle_job(
            job,
            repo=self.repo,
            settings=_settings(),
            load_video=self._video,
            load_transcript=self._transcript,
            complete=self._complete,
        )
        self.assertEqual(self.calls, 0)
        cursor = await self.db.execute("SELECT status, error FROM jobs WHERE id = ?", (job.id,))
        row = await cursor.fetchone()
        await cursor.close()
        self.assertEqual(row, ("succeeded", "dry_run"))


class ClaimJobTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.db = await connect(Path(self.directory.name) / "bot.sqlite3")
        self.repo = Repo(self.db)

    async def asyncTearDown(self) -> None:
        await self.db.close()
        self.directory.cleanup()

    async def test_claim_takes_one_pending_job(self) -> None:
        job_id = await self.repo.insert_job(
            notify_id=1,
            source_rpid=8,
            root_rpid=0,
            aid=1,
            bvid="BV1test00008",
            page=1,
            requester_mid=2,
            requester_name="用户",
            raw_text="@袁_野",
            style="standard",
        )
        claimed = await self.repo.claim_job()
        self.assertIsNotNone(claimed)
        assert claimed is not None
        self.assertEqual(claimed.id, job_id)
        self.assertIsNone(await self.repo.claim_job())
        await self.repo.reset_running()
        again = await self.repo.claim_job()
        self.assertIsNotNone(again)
        assert again is not None
        self.assertEqual(again.id, job_id)


if __name__ == "__main__":
    unittest.main()
