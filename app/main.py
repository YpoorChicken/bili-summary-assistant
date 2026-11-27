"""启动：建表、健康检查、拉起 Poller 和 Worker。"""

from __future__ import annotations

import asyncio
import logging

from app.bili.client import build_credential, close_client, fetch_nav, login_failure_reason
from app.config import STARTUP_REQUIRED, load_settings
from app.logging import configure_logging
from app.poller import run_poller
from app.store.db import connect
from app.store.repo import Repo
from app.worker import run_worker

logger = logging.getLogger("app.main")


async def _run() -> None:
    settings = load_settings(require=STARTUP_REQUIRED)
    configure_logging(settings.secret_values())
    credential = build_credential(settings)
    nav = await fetch_nav(credential)
    reason = login_failure_reason(nav, settings.bili_dedeuserid)
    if reason:
        logger.error("%s", reason)
        raise SystemExit(1)
    db = await connect(settings.db_path)
    repo = Repo(db)
    logger.info("polling bot=%s interval=%ss", settings.bili_bot_name, settings.poll_interval_sec)
    try:
        await asyncio.gather(
            run_poller(
                repo,
                credential,
                bot_mid=int(settings.bili_dedeuserid),
                bot_name=settings.bili_bot_name,
                interval_sec=settings.poll_interval_sec,
            ),
            run_worker(repo, credential, settings),
        )
    finally:
        await db.close()
        await close_client()


def main() -> None:
    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
