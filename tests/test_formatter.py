"""排版不访问网络。超长内容要裁到 900 字以内。"""

from __future__ import annotations

import unittest

from app.summary.formatter import format_comments


def _payload(points: int, timeline: int, one_liner: str = "唯一结论") -> dict:
    return {
        "one_liner": one_liner,
        "points": [f"要点{index:02d}" + "字" * 30 for index in range(points)],
        "timeline": [
            {"t": f"{index // 60:02d}:{index % 60:02d}", "text": f"事件{index:02d}" + "字" * 20}
            for index in range(timeline)
        ],
    }


class FormatCommentsTest(unittest.TestCase):
    def test_standard_is_trimmed_to_one_message(self) -> None:
        messages = format_comments(_payload(8, 40), "标题", style="standard", source="subtitle")
        self.assertEqual(len(messages), 1)
        self.assertLessEqual(len(messages[0]), 900)
        self.assertIn("一句话：唯一结论", messages[0])
        self.assertTrue(messages[0].endswith("依据：字幕 · 由 AI 生成，可能有遗漏或误读"))
        self.assertLess(messages[0].count("事件"), 40)

    def test_detailed_splits_into_at_most_three_and_keeps_basis(self) -> None:
        messages = format_comments(_payload(30, 30), "标题", style="detailed", source="subtitle")
        self.assertGreater(len(messages), 1)
        self.assertLessEqual(len(messages), 3)
        self.assertTrue(all(len(message) <= 900 for message in messages))
        self.assertTrue(all(message.endswith("依据：字幕 · 由 AI 生成，可能有遗漏或误读") for message in messages))
        self.assertIn("（1/", messages[0])
        self.assertNotIn("一句话：唯一结论", messages[1])

    def test_metadata_only_basis(self) -> None:
        messages = format_comments(_payload(3, 0), "标题", style="standard", source="metadata_only")
        self.assertIn("依据：仅简介", messages[0])


if __name__ == "__main__":
    unittest.main()
