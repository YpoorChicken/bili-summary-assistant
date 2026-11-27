"""给定 bvid，打印标题、分 P，以及 P1 字幕纯文本的前 500 字。"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.bili.client import build_credential, close_client
from app.config import BILI_REQUIRED, load_settings
from app.logging import configure_logging, redact
from app.media.subtitle import get_transcript, plain_text
from app.media.video import get_video


async def main() -> int:
    if len(sys.argv) != 2:
        print("用法：python scripts/print_video.py <bvid>")
        return 2
    bvid = sys.argv[1].strip()
    settings = load_settings(require=BILI_REQUIRED)
    configure_logging(settings.secret_values())
    credential = build_credential(settings)
    try:
        meta = await get_video(bvid, credential)
        print(f"标题：{meta.title}")
        print(f"bvid：{meta.bvid}  aid：{meta.aid}  时长：{meta.duration} 秒")
        print(f"UP：{meta.owner_name}")
        print(f"分 P：{len(meta.pages)}")
        for page in meta.pages:
            print(f"  P{page.page}  cid={page.cid}  {page.duration} 秒  {page.part}")
        segments = await get_transcript(meta.aid, meta.cid, credential)
        if not segments:
            print("字幕：空")
            return 0
        print(f"首句时间：{segments[0].start:.1f} 秒")
        print(plain_text(segments)[:500])
        return 0
    except Exception as exc:
        print(redact(f"读取失败：{type(exc).__name__}: {exc}", settings.secret_values()))
        return 1
    finally:
        try:
            await close_client()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
