"""Credential 与 B 站调用薄封装。"""

from __future__ import annotations

from dataclasses import dataclass

from bilibili_api import Api, Credential, get_client, request_log
from bilibili_api.utils.utils import get_api

from app.config import Settings

NAV_API = get_api("credential")["info"]["valid"]


@dataclass(frozen=True)
class NavIdentity:
    code: int
    is_login: bool
    mid: str
    uname: str


def build_credential(settings: Settings) -> Credential:
    return Credential(
        sessdata=settings.bili_sessdata,
        bili_jct=settings.bili_jct,
        buvid3=settings.bili_buvid3,
        dedeuserid=settings.bili_dedeuserid,
    )


async def fetch_nav(credential: Credential) -> NavIdentity:
    """请求 /x/web-interface/nav，保留 code，不只取 data。"""
    request_log.set_on(False)
    payload = await Api(**NAV_API, credential=credential).request(raw=True)
    if not isinstance(payload, dict):
        raise RuntimeError("nav 返回不是 JSON 对象")
    data = payload.get("data")
    if not isinstance(data, dict):
        data = {}
    mid = data.get("mid")
    uname = data.get("uname")
    return NavIdentity(
        code=int(payload.get("code", -1)),
        is_login=bool(data.get("isLogin")),
        mid="" if mid is None else str(mid),
        uname="" if uname is None else str(uname),
    )


def login_failure_reason(nav: NavIdentity, expected_mid: str) -> str | None:
    if nav.code != 0 or not nav.is_login:
        reason = f"登录未通过：code={nav.code} isLogin={str(nav.is_login).lower()}"
        if nav.code == -101:
            reason += "。Cookie 不完整或已退出登录，请重新登录后同时复制 SESSDATA 和 bili_jct"
        return reason
    if nav.mid != expected_mid:
        return (
            "登录成功，但 mid 与 BILI_DEDEUSERID 不一致："
            f"接口 {nav.mid}，配置 {expected_mid}"
        )
    return None


async def close_client() -> None:
    await get_client().close()
