"""拉 @ 消息，过滤，入库。"""

from __future__ import annotations

import logging
import random
from collections.abc import Awaitable, Callable

from bilibili_api import Api, Credential, request_log

from app.bili.mentions import parse_at_item, rejection_reason
from app.store.repo import HIGHWATER, Repo
from app.summary.command import parse_command, resolve_page

logger = logging.getLogger("app.poller")

AT_API = {
    "url": "https://api.bilibili.com/x/msgfeed/at",
    "method": "GET",
    "verify": True,
    "ignore_code": True,
}

FetchAt = Callable[[], Awaitable[list[dict]]]


def poll_delay(interval_sec: float, rng: random.Random | None = None) -> float:
    roll = random.random() if rng is None else rng.random()
    return interval_sec * (1 + roll * 0.3)


async def fetch_at_items(credential: Credential) -> list[dict]:
    request_log.set_on(False)
    payload = await (
        Api(**AT_API, credential=credential)
        .update_params(platform="web", build=0, mobi_app="web")
        .request(raw=True)
    )
    if not isinstance(payload, dict) or payload.get("code") != 0:
        code = payload.get("code") if isinstance(payload, dict) else "invalid"
        raise RuntimeError(f"拉取 @ 失败：code={code}")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    items = data.get("items") or []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


async def poll_once(
    repo: Repo,
    *,
    bot_mid: int,
    bot_name: str,
    fetch: FetchAt,
) -> int:
    """返回本次新插入的任务数。没有水位时只记录最新通知 id，不建任务。"""
    items = await fetch()
    notify_ids = [item.get("id") for item in items if isinstance(item.get("id"), int)]
    newest = max(notify_ids) if notify_ids else 0
    current = await repo.get_cursor(HIGHWATER)
    if current is None:
        await repo.set_cursor(HIGHWATER, str(newest))
        logger.info("cold_start highwater=%s skipped=%s", newest, len(items))
        return 0

    watermark = int(current)
    inserted = 0
    for item in items:
        mention = parse_at_item(item)
        if mention is None or mention.notify_id <= watermark:
            continue
        reason = rejection_reason(mention, bot_mid)
        if reason is not None:
            logger.info(
                "dropped notify_id=%s source_rpid=%s reason=%s",
                mention.notify_id,
                mention.source_rpid,
                reason,
            )
            continue
        command = parse_command(mention.raw_text, bot_name)
        page = resolve_page(command, mention.uri_page)
        job_id = await repo.insert_job(
            notify_id=mention.notify_id,
            source_rpid=mention.source_rpid,
            root_rpid=mention.root_rpid,
            aid=mention.aid,
            bvid=mention.bvid,
            page=page,
            requester_mid=mention.requester_mid,
            requester_name=mention.requester_name,
            raw_text=mention.raw_text,
            style=command.style,
        )
        if job_id is None:
            continue
        inserted += 1
        logger.info(
            "enqueued job_id=%s bvid=%s source_rpid=%s status=pending",
            job_id,
            mention.bvid,
            mention.source_rpid,
        )
    if newest > watermark:
        await repo.set_cursor(HIGHWATER, str(newest))
    return inserted


async def run_poller(
    repo: Repo,
    credential: Credential,
    *,
    bot_mid: int,
    bot_name: str,
    interval_sec: float,
) -> None:
    import asyncio

    while True:
        try:
            await poll_once(
                repo,
                bot_mid=bot_mid,
                bot_name=bot_name,
                fetch=lambda: fetch_at_items(credential),
            )
        except Exception as exc:
            logger.error("poll_failed error=%s", type(exc).__name__)
        await asyncio.sleep(poll_delay(interval_sec))
