"""调用模型，要求 JSON，并丢掉对不上字幕的时间点。"""

from __future__ import annotations

import json

from openai import APIConnectionError, APITimeoutError, AsyncOpenAI

from app.config import ROOT, Settings
from app.media.subtitle import Segment
from app.summary.chunker import chunk_lines, format_clock, transcript_lines

PROMPT_PATH = ROOT / "prompts" / "summary.md"
TIME_TOLERANCE = 2.0


class SummaryError(Exception):
    pass


def parse_summary(text: str) -> dict:
    payload = json.loads(_strip_fence(text))
    if not isinstance(payload, dict):
        raise SummaryError("不是 JSON 对象")
    one_liner = payload.get("one_liner")
    points = payload.get("points")
    timeline = payload.get("timeline")
    if not isinstance(one_liner, str) or not one_liner.strip():
        raise SummaryError("缺少 one_liner")
    if not isinstance(points, list) or any(not isinstance(point, str) or not point.strip() for point in points):
        raise SummaryError("缺少 points")
    if not isinstance(timeline, list):
        raise SummaryError("缺少 timeline")
    for item in timeline:
        if not isinstance(item, dict):
            raise SummaryError("时间为空")
        if not str(item.get("t") or "").strip() or not str(item.get("text") or "").strip():
            raise SummaryError("时间为空")
    return payload


def filter_timeline(payload: dict, segments: list[Segment]) -> dict:
    kept = []
    for item in payload["timeline"]:
        seconds = parse_timestamp(str(item["t"]))
        snapped = None if seconds is None else _snap(seconds, segments)
        if snapped is None:
            continue
        kept.append({"t": snapped, "text": str(item["text"]).strip()})
    return {
        "one_liner": str(payload["one_liner"]).strip(),
        "points": [str(point).strip() for point in payload["points"]],
        "timeline": kept,
    }


def parse_timestamp(value: str) -> float | None:
    parts = value.strip().split(":")
    if len(parts) not in {2, 3} or any(not part.isdigit() for part in parts):
        return None
    if len(parts) == 2:
        minutes, seconds = (int(part) for part in parts)
        hours = 0
    else:
        hours, minutes, seconds = (int(part) for part in parts)
    if minutes > 59 or seconds > 59:
        return None
    return float(hours * 3600 + minutes * 60 + seconds)


def transcript_hash(lines: list[str]) -> str:
    import hashlib

    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


async def summarize(
    *,
    title: str,
    part: str,
    description: str,
    segments: list[Segment],
    style: str,
    settings: Settings,
) -> dict:
    lines = transcript_lines(segments)
    system = PROMPT_PATH.read_text(encoding="utf-8")
    client = AsyncOpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url, timeout=60.0, max_retries=0)
    chunks = chunk_lines(lines)
    try:
        if len(chunks) <= 1:
            raw = await _complete_validated(
                client,
                settings.llm_model,
                system,
                _final_user(title, part, description, style, lines),
            )
        else:
            partials = []
            for chunk in chunks:
                partial = await _complete_validated(
                    client,
                    settings.llm_model,
                    system,
                    _chunk_user(title, part, style, chunk.text, chunk.start_label, chunk.end_label),
                    partial=True,
                )
                partials.append({"points": partial["points"], "timeline": partial["timeline"]})
            raw = await _complete_validated(
                client,
                settings.llm_model,
                system,
                _merge_user(title, part, description, style, partials),
            )
    finally:
        await client.close()
    return filter_timeline(raw, segments)


async def _complete_validated(
    client: AsyncOpenAI,
    model: str,
    system: str,
    user: str,
    *,
    partial: bool = False,
) -> dict:
    text = await _complete(client, model, system, user)
    try:
        return _parse(text, partial)
    except (SummaryError, json.JSONDecodeError) as exc:
        correction = (
            f"{user}\n\n上次输出：\n{text}\n\n校验错误：{exc}\n"
            "请只重新输出一个 JSON 对象。"
        )
        retried = await _complete(client, model, system, correction)
        try:
            return _parse(retried, partial)
        except (SummaryError, json.JSONDecodeError) as retry_exc:
            raise SummaryError(str(retry_exc)) from None


def _parse(text: str, partial: bool) -> dict:
    if not partial:
        return parse_summary(text)
    payload = json.loads(_strip_fence(text))
    if not isinstance(payload, dict):
        raise SummaryError("不是 JSON 对象")
    points = payload.get("points") if isinstance(payload.get("points"), list) else []
    timeline = payload.get("timeline") if isinstance(payload.get("timeline"), list) else []
    if any(not isinstance(point, str) for point in points):
        raise SummaryError("缺少 points")
    for item in timeline:
        if not isinstance(item, dict) or not str(item.get("t") or "").strip():
            raise SummaryError("时间为空")
    return {"one_liner": str(payload.get("one_liner") or "局部"), "points": points, "timeline": timeline}


async def _complete(client: AsyncOpenAI, model: str, system: str, user: str) -> str:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={"type": "json_object"},
                timeout=60.0,
            )
            return response.choices[0].message.content or ""
        except (APIConnectionError, APITimeoutError) as exc:
            last_error = exc
            if attempt == 2:
                break
    raise SummaryError("模型连接失败") from last_error


def _final_user(title: str, part: str, description: str, style: str, lines: list[str]) -> str:
    body = "\n".join(lines) if lines else "（无）"
    return f"标题：{title}\n分P：{part}\n简介：{description}\n风格：{style}\n字幕：\n{body}"


def _chunk_user(title: str, part: str, style: str, text: str, start: str, end: str) -> str:
    return f"标题：{title}\n分P：{part}\n风格：{style}\n本段：{start}-{end}\n字幕：\n{text}"


def _merge_user(title: str, part: str, description: str, style: str, partials: list[dict]) -> str:
    return (
        f"标题：{title}\n分P：{part}\n简介：{description}\n风格：{style}\n"
        f"局部要点：\n{json.dumps(partials, ensure_ascii=False)}"
    )


def _strip_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        if stripped.endswith("```"):
            stripped = stripped[: stripped.rfind("```")]
    return stripped.strip()


def _snap(seconds: float, segments: list[Segment]) -> str | None:
    best: Segment | None = None
    best_gap = TIME_TOLERANCE + 1
    for segment in segments:
        gap = abs(seconds - segment.start)
        if gap <= TIME_TOLERANCE and gap < best_gap:
            best = segment
            best_gap = gap
    if best is None:
        return None
    return format_clock(best.start)
