"""稿件详情解析。

手工验收用的 bvid 只写在这里，不写进业务代码：

- BV1bqyUz7EPx：有 AI 中文字幕，约 13 分钟
- BV1QK4y1Z72Z：UP 主上传的 zh-CN 字幕，没有 AI 字幕，26 个分 P
- BV1t8yyziEZu：没有可用字幕
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.media.video import parse_video_info

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class ParseVideoInfoTest(unittest.TestCase):
    def test_multi_page_view_keeps_distinct_cids(self) -> None:
        payload = json.loads((FIXTURES / "view_multi_page.json").read_text(encoding="utf-8"))
        meta = parse_video_info(payload)

        self.assertEqual(meta.bvid, "BV1QK4y1Z72Z")
        self.assertEqual(meta.aid, 927795497)
        self.assertEqual(len(meta.pages), 26)
        self.assertEqual(meta.cid, meta.pages[0].cid)
        self.assertEqual(len({page.cid for page in meta.pages}), 26)
        self.assertEqual(meta.pages[0].page, 1)
        self.assertNotIn("stat", payload)


if __name__ == "__main__":
    unittest.main()
