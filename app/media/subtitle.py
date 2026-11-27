"""选语言、下载、归一成 Segment 列表。"""

from __future__ import annotations

from dataclasses import dataclass

from bilibili_api import Credential, request_log, video
from bilibili_api.utils.network import HEADERS, get_client

AI_ZH = "ai-zh"
CHINESE_LANS = ("zh-CN", "zh-Hans", "zh")


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def ensure_https(url: str) -> str:
    if url.startswith("//"):
        return "https:" + url
    return url


def choose_subtitle(subtitles: list[dict]) -> dict | None:
    """优先级：ai-zh，其次简体中文，再次列表中的第一条。"""
    usable = [item for item in subtitles if isinstance(item, dict) and item.get("lan")]
    if not usable:
        return None
    for item in usable:
        if item.get("lan") == AI_ZH:
            return item
    for lan in CHINESE_LANS:
        for item in usable:
            if item.get("lan") == lan:
                return item
    return usable[0]


def subtitle_url_from_player(player: dict) -> str | None:
    subtitle = player.get("subtitle") if isinstance(player, dict) else None
    if not isinstance(subtitle, dict):
        return None
    subtitles = subtitle.get("subtitles") or []
    if not isinstance(subtitles, list):
        return None
    chosen = choose_subtitle(subtitles)
    if chosen is None:
        return None
    url = str(chosen.get("subtitle_url") or "").strip()
    if not url:
        return None
    return ensure_https(url)


def parse_subtitle_body(payload: dict) -> list[Segment]:
    if not isinstance(payload, dict):
        raise ValueError("字幕文件不是 JSON 对象")
    body = payload.get("body") or []
    if not isinstance(body, list):
        return []
    segments: list[Segment] = []
    for item in body:
        if not isinstance(item, dict):
            continue
        text = str(item.get("content") or "").strip()
        if not text or item.get("from") is None or item.get("to") is None:
            continue
        segments.append(Segment(start=float(item["from"]), end=float(item["to"]), text=text))
    return segments


def plain_text(segments: list[Segment]) -> str:
    return "\n".join(segment.text for segment in segments)


async def get_transcript(aid: int, cid: int, credential: Credential) -> list[Segment]:
    """没有可用字幕时返回空列表，不抛异常。"""
    request_log.set_on(False)
    player = await video.Video(aid=aid, credential=credential).get_player_info(cid=cid)
    if not isinstance(player, dict):
        raise RuntimeError("播放器信息返回不是 JSON 对象")
    url = subtitle_url_from_player(player)
    if url is None:
        return []
    response = await get_client().request(method="GET", url=url, headers=HEADERS.copy())
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("字幕文件不是 JSON 对象")
    return parse_subtitle_body(payload)
