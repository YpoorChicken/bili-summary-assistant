"""字幕语言选择、地址补全和正文解析。不访问网络。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.media.subtitle import (
    choose_subtitle,
    parse_subtitle_body,
    subtitle_url_from_player,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _player(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class SubtitleFixtureTest(unittest.TestCase):
    def test_ai_zh_is_preferred_and_url_gets_https(self) -> None:
        url = subtitle_url_from_player(_player("player_ai_zh.json"))
        self.assertEqual(
            url,
            "https://aisubtitle.hdslb.com/bfs/ai_subtitle/prod/11768175159017843938153235fd8a7e857f27d2b240015d8c1709f38a",
        )

    def test_uploaded_chinese_subtitle_is_used_when_there_is_no_ai(self) -> None:
        player = _player("player_cc_zh.json")
        chosen = choose_subtitle(player["subtitle"]["subtitles"])
        self.assertEqual(chosen["lan"], "zh-CN")
        self.assertTrue(subtitle_url_from_player(player).startswith("https://"))

    def test_missing_subtitle_has_no_url(self) -> None:
        self.assertIsNone(subtitle_url_from_player(_player("player_no_subtitle.json")))

    def test_body_starts_near_zero(self) -> None:
        segments = parse_subtitle_body(
            json.loads((FIXTURES / "subtitle_body.json").read_text(encoding="utf-8"))
        )
        self.assertGreaterEqual(len(segments), 1)
        self.assertLess(segments[0].start, 1)
        self.assertEqual(segments[0].text, "章鱼本来应该统治地球")

    def test_language_priority_falls_through_to_other_languages(self) -> None:
        chosen = choose_subtitle(
            [
                {"lan": "ja", "subtitle_url": "//example.com/ja.json"},
                {"lan": "zh-Hans", "subtitle_url": "//example.com/zh.json"},
                {"lan": "en", "subtitle_url": "//example.com/en.json"},
            ]
        )
        self.assertEqual(chosen["lan"], "zh-Hans")
        other = choose_subtitle([{"lan": "ja", "subtitle_url": "//example.com/ja.json"}])
        self.assertEqual(other["lan"], "ja")


if __name__ == "__main__":
    unittest.main()
