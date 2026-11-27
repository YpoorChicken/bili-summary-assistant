"""长字幕分块。按整句切开，块与块重叠尾部约 200 字。"""

from __future__ import annotations

from dataclasses import dataclass

from app.media.subtitle import Segment

DIRECT_LIMIT = 12000
CHUNK_SIZE = 6000
OVERLAP = 200


@dataclass(frozen=True)
class Chunk:
    text: str
    start_label: str
    end_label: str


def format_clock(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, remain = divmod(total, 3600)
    minutes, secs = divmod(remain, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def merge_segments(segments: list[Segment]) -> list[Segment]:
    """相邻、间隔小于 1 秒、合并后仍短于 80 字的片段拼成一行。"""
    merged: list[Segment] = []
    for segment in segments:
        if not merged:
            merged.append(segment)
            continue
        previous = merged[-1]
        combined = previous.text + segment.text
        if segment.start - previous.end < 1 and len(combined) < 80:
            merged[-1] = Segment(previous.start, segment.end, combined)
        else:
            merged.append(segment)
    return merged


def transcript_lines(segments: list[Segment]) -> list[str]:
    return [f"[{format_clock(segment.start)}] {segment.text}" for segment in merge_segments(segments)]


def chunk_lines(lines: list[str]) -> list[Chunk]:
    if not lines:
        return []
    if _length(lines) <= DIRECT_LIMIT:
        return [_chunk(lines)]
    chunks: list[Chunk] = []
    start = 0
    while start < len(lines):
        end = start
        while end < len(lines) and _length(lines[start : end + 1]) <= CHUNK_SIZE:
            end += 1
        if end == start:
            end = start + 1
        chunks.append(_chunk(lines[start:end]))
        if end >= len(lines):
            break
        next_start = _overlap_start(lines, end)
        if next_start <= start:
            next_start = end
        start = next_start
    return chunks


def _chunk(lines: list[str]) -> Chunk:
    return Chunk(text="\n".join(lines), start_label=_label(lines[0]), end_label=_label(lines[-1]))


def _label(line: str) -> str:
    if line.startswith("[") and "]" in line:
        return line[1 : line.index("]")]
    return ""


def _length(lines: list[str]) -> int:
    if not lines:
        return 0
    return sum(len(line) for line in lines) + len(lines) - 1


def _overlap_start(lines: list[str], end: int) -> int:
    start = end
    covered = 0
    while start > 0 and covered < OVERLAP:
        start -= 1
        covered += len(lines[start]) + 1
    return start
