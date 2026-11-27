"""分块不从一句中间切开。"""

from __future__ import annotations

import unittest

from app.media.subtitle import Segment
from app.summary.chunker import chunk_lines, merge_segments, transcript_lines


class ChunkerTest(unittest.TestCase):
    def test_short_transcript_is_one_chunk(self) -> None:
        chunks = chunk_lines(["[00:01] 你好", "[00:05] 再见"])
        self.assertEqual(len(chunks), 1)
        self.assertIn("你好", chunks[0].text)

    def test_long_transcript_overlaps_without_splitting_a_line(self) -> None:
        lines = [f"[00:{index:02d}] " + "字" * 80 for index in range(200)]
        chunks = chunk_lines(lines)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            for line in chunk.text.splitlines():
                self.assertTrue(line.startswith("["))
                self.assertIn("字" * 80, line)

    def test_adjacent_short_segments_merge(self) -> None:
        segments = [
            Segment(0.0, 0.4, "今天讲"),
            Segment(0.5, 1.0, "三件事"),
            Segment(5.0, 6.0, "后面另说"),
        ]
        merged = merge_segments(segments)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0].text, "今天讲三件事")
        self.assertEqual(merged[0].start, 0.0)
        self.assertTrue(transcript_lines(merged)[0].startswith("[00:00] "))


if __name__ == "__main__":
    unittest.main()
