"""干跑或发送一条评论回复。默认不调用发评接口。"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.bili.client import build_credential, close_client
from app.bili.reply import ReplyError, ReplyLedger, send_reply
from app.config import BILI_REQUIRED, load_settings
from app.logging import configure_logging, redact


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="回复一条指定评论。DRY_RUN=true 时只写日志。")
    parser.add_argument("--aid", type=int, required=True, help="视频 aid，也是评论区 oid")
    parser.add_argument("--root-id", type=int, required=True, help="一级评论传 0，楼中楼传楼根 rpid")
    parser.add_argument("--source-rpid", type=int, required=True, help="被回复的那条评论 rpid")
    parser.add_argument("--message", default="联调回复，请忽略")
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    settings = load_settings(require=BILI_REQUIRED)
    configure_logging(settings.secret_values())
    message = f"{args.message} {datetime.now().strftime('%H:%M:%S')}"
    ledger = ReplyLedger(settings.db_path.with_name("sent_replies.json"))
    try:
        result = await send_reply(
            text=message,
            oid=args.aid,
            root_id=args.root_id,
            source_rpid=args.source_rpid,
            credential=build_credential(settings),
            dry_run=settings.dry_run,
            ledger=ledger,
        )
    except ReplyError as exc:
        print(f"发评失败：code={exc.code} {exc.message}")
        if exc.code == -111:
            print("bili_jct 和 SESSDATA 需要来自同一次登录")
        if exc.code == 12051:
            print("正文与刚发过的完全相同，换一句或等时间戳变化后再发")
        return 1
    except Exception as exc:
        print(redact(f"发评失败：{type(exc).__name__}: {exc}", settings.secret_values()))
        return 1
    finally:
        try:
            await close_client()
        except Exception:
            pass

    if result.skipped:
        print(f"已回复过 source_rpid={result.source_rpid}，reply_rpid={result.rpid}，不再发送")
        return 0
    if result.dry_run:
        print("干跑，未调用发评接口")
        print(f"message={message}")
        print(f"oid={result.oid} root={result.root} parent={result.parent}")
        return 0
    print(f"已发送 reply_rpid={result.rpid} oid={result.oid} root={result.root} parent={result.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
