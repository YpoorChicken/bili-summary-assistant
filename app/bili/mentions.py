"""把 @ 通知解析成内部 Mention。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

_BVID = re.compile(r"BV[0-9A-Za-z]{10}")


@dataclass(frozen=True)
class Mention:
    notify_id: int
    requester_mid: int
    requester_name: str
    aid: int
    source_rpid: int
    root_rpid: int
    business_id: int
    raw_text: str
    uri: str
    at_time: int
    bvid: str
    uri_page: int | None


def parse_at_item(item: dict) -> Mention | None:
    if not isinstance(item, dict):
        return None
    user = item.get("user") if isinstance(item.get("user"), dict) else {}
    body = item.get("item") if isinstance(item.get("item"), dict) else {}
    notify_id = _int_or_none(item.get("id"))
    requester_mid = _int_or_none(user.get("mid"))
    aid = _int_or_none(body.get("subject_id"))
    source_rpid = _int_or_none(body.get("source_id"))
    root_rpid = _int_or_none(body.get("root_id"))
    business_id = _int_or_none(body.get("business_id"))
    at_time = _int_or_none(item.get("at_time"))
    if None in {notify_id, requester_mid, aid, source_rpid, root_rpid, business_id, at_time}:
        return None
    uri = str(body.get("uri") or "")
    return Mention(
        notify_id=notify_id,
        requester_mid=requester_mid,
        requester_name=str(user.get("nickname") or ""),
        aid=aid,
        source_rpid=source_rpid,
        root_rpid=root_rpid,
        business_id=business_id,
        raw_text=str(body.get("source_content") or ""),
        uri=uri,
        at_time=at_time,
        bvid=_bvid_from_uri(uri),
        uri_page=_page_from_uri(uri),
    )


def rejection_reason(mention: Mention, bot_mid: int) -> str | None:
    if mention.business_id != 1:
        return "not_video"
    if mention.requester_mid == bot_mid:
        return "self"
    return None


def _bvid_from_uri(uri: str) -> str:
    match = _BVID.search(uri)
    return "" if match is None else match.group(0)


def _page_from_uri(uri: str) -> int | None:
    values = parse_qs(urlparse(uri).query).get("p")
    if not values:
        return None
    try:
        page = int(values[0])
    except ValueError:
        return None
    if page <= 0:
        return None
    return page


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value)
    return None
