"""从评论文本解析风格和分 P。只认白名单里的词。"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PAGE = re.compile(
    r"第\s*([1-9]\d*)\s*[Pp]|分\s*[Pp]\s*([1-9]\d*)|(?:^|[^0-9A-Za-z])[Pp]\s*([1-9]\d*)"
)


@dataclass(frozen=True)
class Command:
    style: str
    page: int | None


def parse_command(raw_text: str, bot_name: str) -> Command:
    text = _strip_bot_mention(raw_text or "", bot_name)
    detailed = "详细" in text or "展开" in text
    timeline = "时间轴" in text or "大纲" in text
    return Command(style=_style_name(detailed, timeline), page=_find_page(text))


def resolve_page(command: Command, uri_page: int | None) -> int:
    if command.page is not None:
        return command.page
    if uri_page is not None and uri_page > 0:
        return uri_page
    return 1


def _style_name(detailed: bool, timeline: bool) -> str:
    if detailed and timeline:
        return "detailed+timeline"
    if timeline:
        return "timeline"
    if detailed:
        return "detailed"
    return "standard"


def _strip_bot_mention(text: str, bot_name: str) -> str:
    if not bot_name:
        return text
    return re.sub(rf"[@＠]\s*{re.escape(bot_name)}", " ", text)


def _find_page(text: str) -> int | None:
    match = _PAGE.search(text)
    if match is None:
        return None
    raw = next(group for group in match.groups() if group)
    return int(raw)
