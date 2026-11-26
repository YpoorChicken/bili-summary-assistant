"""请求 nav，打印 isLogin、mid、uname。不打印 Cookie。"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.bili.client import build_credential, close_client, fetch_nav, login_failure_reason
from app.config import BILI_REQUIRED, load_settings
from app.logging import configure_logging, redact


async def main() -> int:
    settings = load_settings(require=BILI_REQUIRED)
    configure_logging(settings.secret_values())
    try:
        nav = await fetch_nav(build_credential(settings))
    except Exception as exc:
        print(redact(f"请求 nav 失败：{type(exc).__name__}: {exc}", settings.secret_values()))
        return 1
    finally:
        try:
            await close_client()
        except Exception:
            pass

    print(f"isLogin: {str(nav.is_login).lower()}")
    print(f"mid: {nav.mid}")
    print(f"uname: {nav.uname}")
    reason = login_failure_reason(nav, settings.bili_dedeuserid)
    if reason:
        print(reason)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
