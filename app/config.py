"""读取环境变量，启动时校验必填项。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"

BILI_REQUIRED = (
    "BILI_SESSDATA",
    "BILI_JCT",
    "BILI_BUVID3",
    "BILI_DEDEUSERID",
)
LLM_REQUIRED = (
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_MODEL",
)
STARTUP_REQUIRED = BILI_REQUIRED + LLM_REQUIRED


@dataclass(frozen=True)
class Settings:
    bili_sessdata: str
    bili_jct: str
    bili_buvid3: str
    bili_dedeuserid: str
    bili_bot_name: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    dry_run: bool
    db_path: Path
    poll_interval_sec: int
    reply_min_interval_sec: int
    user_cooldown_sec: int
    max_replies_per_hour: int
    prompt_version: int

    def secret_values(self) -> tuple[str, ...]:
        values = (
            self.bili_sessdata,
            self.bili_jct,
            self.bili_buvid3,
            self.llm_api_key,
        )
        return tuple(value for value in values if value)


def load_dotenv(path: Path = ENV_PATH) -> None:
    """把 .env 填进环境变量。已经存在的变量保持不变。"""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = _unquote(value.strip())


def load_settings(*, require: tuple[str, ...] = STARTUP_REQUIRED) -> Settings:
    load_dotenv()
    missing = [name for name in require if not os.environ.get(name, "").strip()]
    if missing:
        raise SystemExit("缺少环境变量：" + ", ".join(missing))
    return Settings(
        bili_sessdata=os.environ.get("BILI_SESSDATA", "").strip(),
        bili_jct=os.environ.get("BILI_JCT", "").strip(),
        bili_buvid3=os.environ.get("BILI_BUVID3", "").strip(),
        bili_dedeuserid=os.environ.get("BILI_DEDEUSERID", "").strip(),
        bili_bot_name=os.environ.get("BILI_BOT_NAME", "").strip() or "总结助手",
        llm_base_url=os.environ.get("LLM_BASE_URL", "").strip(),
        llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
        llm_model=os.environ.get("LLM_MODEL", "").strip(),
        dry_run=_bool("DRY_RUN", True),
        db_path=_path("DB_PATH", "./data/bot.sqlite3"),
        poll_interval_sec=_int("POLL_INTERVAL_SEC", 30),
        reply_min_interval_sec=_int("REPLY_MIN_INTERVAL_SEC", 20),
        user_cooldown_sec=_int("USER_COOLDOWN_SEC", 60),
        max_replies_per_hour=_int("MAX_REPLIES_PER_HOUR", 30),
        prompt_version=_int("PROMPT_VERSION", 1),
    )


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise SystemExit(f"环境变量 {name} 必须是 true 或 false")


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise SystemExit(f"环境变量 {name} 必须是整数") from None


def _path(name: str, default: str) -> Path:
    raw = os.environ.get(name, "").strip() or default
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    return path
