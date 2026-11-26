"""日志格式；禁止打印 Cookie 和密钥。"""

from __future__ import annotations

import logging
import re

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(sessdata|bili_jct|jct|api_key|cookie|buvid3|dedeuserid)"
    r"(\s*[=:]\s*)([^\s,;]+)"
)


def redact(text: str, secrets: tuple[str, ...] = ()) -> str:
    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, "***")
    return _SECRET_ASSIGNMENT.sub(r"\1\2***", redacted)


class RedactFilter(logging.Filter):
    def __init__(self, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self.secrets = secrets

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg, self.secrets)
        record.args = _redact_args(record.args, self.secrets)
        return True


def configure_logging(secrets: tuple[str, ...] = ()) -> None:
    redact_filter = RedactFilter(secrets)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    handler.addFilter(redact_filter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    library_logger = logging.getLogger("bilibili-api-request")
    library_logger.addFilter(redact_filter)
    for existing in library_logger.handlers:
        existing.addFilter(redact_filter)


def _redact_args(args: object, secrets: tuple[str, ...]) -> object:
    if isinstance(args, tuple):
        return tuple(redact(item, secrets) if isinstance(item, str) else item for item in args)
    if isinstance(args, dict):
        return {
            key: redact(value, secrets) if isinstance(value, str) else value
            for key, value in args.items()
        }
    return args
