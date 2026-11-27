"""@ 入库。冷启动不建历史任务，同一条评论只保留一行。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.bili.mentions import parse_at_item
from app.poller import poll_once
from app.store.db import connect
from app.store.repo import HIGHWATER, Repo

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "at_item.json"
BOT_MID = 7
BOT_NAME = "袁_野"


def _item(**overrides: object) -> dict:
    item = json.loads(FIXTURE.read_text(encoding="utf-8"))
    item.update({key: value for key, value in overrides.items() if key in item})
    user = dict(item["user"])
    body = dict(item["item"])
    for key, value in overrides.items():
        if key in user:
            user[key] = value
        if key in body:
            body[key] = value
    item["user"] = user
    item["item"] = body
    return item


class ParseAtItemTest(unittest.TestCase):
    def test_video_uri_provides_bvid_and_page(self) -> None:
        mention = parse_at_item(json.loads(FIXTURE.read_text(encoding="utf-8")))
        self.assertIsNotNone(mention)
        assert mention is not None
        self.assertEqual(mention.bvid, "BV1bqyUz7EPx")
        self.assertEqual(mention.uri_page, 3)
        self.assertEqual(mention.business_id, 1)
        self.assertEqual(mention.source_rpid, 77)


class PollOnceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.db = await connect(Path(self.directory.name) / "bot.sqlite3")
        self.repo = Repo(self.db)

    async def asyncTearDown(self) -> None:
        await self.db.close()
        self.directory.cleanup()

    async def test_cold_start_records_highwater_without_jobs(self) -> None:
        inserted = await poll_once(
            self.repo,
            bot_mid=BOT_MID,
            bot_name=BOT_NAME,
            fetch=lambda: _async([_item(id=50), _item(id=80, source_id=81)]),
        )
        self.assertEqual(inserted, 0)
        self.assertEqual(await self.repo.count_jobs(), 0)
        self.assertEqual(await self.repo.get_cursor(HIGHWATER), "80")

    async def test_new_mention_is_inserted_once_across_reopen(self) -> None:
        await poll_once(
            self.repo,
            bot_mid=BOT_MID,
            bot_name=BOT_NAME,
            fetch=lambda: _async([_item(id=10)]),
        )
        fresh = _item(id=11, source_id=88, source_content="@袁_野 详细 P2")
        inserted = await poll_once(
            self.repo,
            bot_mid=BOT_MID,
            bot_name=BOT_NAME,
            fetch=lambda: _async([fresh]),
        )
        self.assertEqual(inserted, 1)
        again = await poll_once(
            self.repo,
            bot_mid=BOT_MID,
            bot_name=BOT_NAME,
            fetch=lambda: _async([fresh, _item(id=12, source_id=88)]),
        )
        self.assertEqual(again, 0)
        self.assertEqual(await self.repo.count_jobs(), 1)

        await self.db.close()
        reopened = await connect(Path(self.directory.name) / "bot.sqlite3")
        try:
            kept = await poll_once(
                Repo(reopened),
                bot_mid=BOT_MID,
                bot_name=BOT_NAME,
                fetch=lambda: _async([fresh]),
            )
            self.assertEqual(kept, 0)
            self.assertEqual(await Repo(reopened).count_jobs(), 1)
            cursor = await reopened.execute(
                "SELECT style, page, bvid, status FROM jobs WHERE source_rpid = 88"
            )
            row = await cursor.fetchone()
            await cursor.close()
        finally:
            await reopened.close()
        self.assertEqual(row, ("detailed", 2, "BV1bqyUz7EPx", "pending"))

    async def test_own_comment_and_non_video_are_dropped(self) -> None:
        await poll_once(
            self.repo,
            bot_mid=BOT_MID,
            bot_name=BOT_NAME,
            fetch=lambda: _async([_item(id=1)]),
        )
        inserted = await poll_once(
            self.repo,
            bot_mid=BOT_MID,
            bot_name=BOT_NAME,
            fetch=lambda: _async(
                [
                    _item(id=2, mid=BOT_MID, source_id=20),
                    _item(id=3, business_id=17, source_id=21),
                ]
            ),
        )
        self.assertEqual(inserted, 0)
        self.assertEqual(await self.repo.count_jobs(), 0)
        self.assertEqual(await self.repo.get_cursor(HIGHWATER), "3")


async def _async(items: list[dict]) -> list[dict]:
    return items


if __name__ == "__main__":
    unittest.main()
