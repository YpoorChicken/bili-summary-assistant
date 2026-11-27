"""view 详情、分 P、选择 cid。"""

from __future__ import annotations

from dataclasses import dataclass

from bilibili_api import Credential, request_log, video


@dataclass(frozen=True)
class Page:
    page: int
    cid: int
    part: str
    duration: int


@dataclass(frozen=True)
class VideoMeta:
    aid: int
    bvid: str
    title: str
    desc: str
    duration: int
    owner_mid: int
    owner_name: str
    pages: tuple[Page, ...]

    @property
    def cid(self) -> int:
        return self.pages[0].cid


def parse_video_info(payload: dict) -> VideoMeta:
    """把 /x/web-interface/view 的 data 转成 VideoMeta。不读取播放量。"""
    if not isinstance(payload, dict):
        raise ValueError("稿件详情不是 JSON 对象")
    pages_raw = payload.get("pages") or []
    pages: list[Page] = []
    for item in pages_raw:
        if not isinstance(item, dict) or item.get("cid") is None:
            continue
        pages.append(
            Page(
                page=int(item.get("page") or len(pages) + 1),
                cid=int(item["cid"]),
                part=str(item.get("part") or ""),
                duration=int(item.get("duration") or 0),
            )
        )
    if not pages and payload.get("cid") is not None:
        pages.append(
            Page(
                page=1,
                cid=int(payload["cid"]),
                part=str(payload.get("title") or ""),
                duration=int(payload.get("duration") or 0),
            )
        )
    if not pages:
        raise ValueError("稿件详情缺少分 P")
    owner = payload.get("owner") if isinstance(payload.get("owner"), dict) else {}
    aid = payload.get("aid")
    bvid = payload.get("bvid")
    if aid is None or not bvid:
        raise ValueError("稿件详情缺少 aid 或 bvid")
    return VideoMeta(
        aid=int(aid),
        bvid=str(bvid),
        title=str(payload.get("title") or ""),
        desc=str(payload.get("desc") or ""),
        duration=int(payload.get("duration") or 0),
        owner_mid=int(owner.get("mid") or 0),
        owner_name=str(owner.get("name") or ""),
        pages=tuple(pages),
    )


async def get_video(bvid: str, credential: Credential) -> VideoMeta:
    request_log.set_on(False)
    info = await video.Video(bvid=bvid, credential=credential).get_info()
    if not isinstance(info, dict):
        raise RuntimeError("稿件详情返回不是 JSON 对象")
    return parse_video_info(info)
