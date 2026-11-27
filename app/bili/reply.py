"""计算 root/parent 并发评。"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from bilibili_api import Credential, comment, request_log
from bilibili_api.comment import CommentResourceType
from bilibili_api.exceptions import ResponseCodeException

logger = logging.getLogger("app.bili.reply")


@dataclass(frozen=True)
class ReplyResult:
    sent: bool
    dry_run: bool
    skipped: bool
    rpid: int | None
    oid: int
    root: int
    parent: int
    source_rpid: int


class ReplyError(Exception):
    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"发评失败：code={code} {message}")


def build_target(root_id: int, source_id: int) -> tuple[int, int]:
    """一级评论的 root_id 为 0，发送时 root 和 parent 都是这条评论自己的 rpid。"""
    if source_id <= 0:
        raise ValueError("source_id 必须是被回复评论的 rpid")
    if root_id < 0:
        raise ValueError("root_id 不能为负")
    if root_id == 0:
        return source_id, source_id
    return root_id, source_id


class ReplyLedger:
    """记下已成功发出的 source_rpid，避免同一条评论回复两次。"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def get(self, source_rpid: int) -> int | None:
        value = self._load().get(str(source_rpid))
        if value is None:
            return None
        return int(value)

    def record(self, source_rpid: int, rpid: int) -> None:
        data = self._load()
        data[str(source_rpid)] = rpid
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def _load(self) -> dict[str, int]:
        if not self.path.is_file():
            return {}
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"回复记录不是 JSON 对象：{self.path}")
        return {str(key): int(value) for key, value in payload.items()}


async def send_reply(
    *,
    text: str,
    oid: int,
    root_id: int,
    source_rpid: int,
    credential: Credential,
    dry_run: bool,
    ledger: ReplyLedger,
) -> ReplyResult:
    root, parent = build_target(root_id, source_rpid)
    existing = ledger.get(source_rpid)
    if existing is not None:
        logger.info(
            "已记录 source_rpid=%s reply_rpid=%s，不再发送",
            source_rpid,
            existing,
        )
        return ReplyResult(
            sent=False,
            dry_run=dry_run,
            skipped=True,
            rpid=existing,
            oid=oid,
            root=root,
            parent=parent,
            source_rpid=source_rpid,
        )
    if dry_run:
        logger.info(
            "dry_run message=%s oid=%s root=%s parent=%s",
            text,
            oid,
            root,
            parent,
        )
        return ReplyResult(
            sent=False,
            dry_run=True,
            skipped=False,
            rpid=None,
            oid=oid,
            root=root,
            parent=parent,
            source_rpid=source_rpid,
        )

    request_log.set_on(False)
    try:
        data = await comment.send_comment(
            text=text,
            oid=oid,
            type_=CommentResourceType.VIDEO,
            root=root,
            parent=parent,
            credential=credential,
        )
    except ResponseCodeException as exc:
        raise ReplyError(int(exc.code), str(exc.msg)) from None
    if not isinstance(data, dict) or data.get("rpid") is None:
        raise ReplyError(-1, "发评响应缺少 rpid")
    rpid = int(data["rpid"])
    ledger.record(source_rpid, rpid)
    logger.info(
        "replied source_rpid=%s reply_rpid=%s oid=%s root=%s parent=%s",
        source_rpid,
        rpid,
        oid,
        root,
        parent,
    )
    return ReplyResult(
        sent=True,
        dry_run=False,
        skipped=False,
        rpid=rpid,
        oid=oid,
        root=root,
        parent=parent,
        source_rpid=source_rpid,
    )
