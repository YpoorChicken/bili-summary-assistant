"""root/parent 计算。一级评论与楼中楼。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bilibili_api import Credential

from app.bili.reply import ReplyLedger, build_target, send_reply


class BuildTargetTest(unittest.TestCase):
    def test_top_level_comment_uses_its_own_rpid_as_root(self) -> None:
        root, parent = build_target(0, 100)
        self.assertEqual((root, parent), (100, 100))
        self.assertNotEqual(root, 0)

    def test_nested_comment_keeps_the_thread_root(self) -> None:
        self.assertEqual(build_target(50, 100), (50, 100))


class ReplyLedgerTest(unittest.IsolatedAsyncioTestCase):
    async def test_recorded_source_rpid_is_not_sent_again(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            ledger = ReplyLedger(Path(directory) / "sent_replies.json")
            ledger.record(100, 900)

            result = await send_reply(
                text="联调回复，请忽略",
                oid=1,
                root_id=0,
                source_rpid=100,
                credential=Credential(),
                dry_run=False,
                ledger=ledger,
            )

        self.assertTrue(result.skipped)
        self.assertFalse(result.sent)
        self.assertEqual(result.rpid, 900)
        self.assertEqual((result.root, result.parent), (100, 100))


if __name__ == "__main__":
    unittest.main()
