"""JSON 转评论正文，强制每条不超过 900 字。"""

from __future__ import annotations

MAX_LENGTH = 900


class FormatterError(Exception):
    pass


def format_comments(payload: dict, title: str, *, style: str, source: str) -> list[str]:
    one_liner = str(payload.get("one_liner") or "").strip()
    points = [str(point).strip() for point in payload.get("points") or [] if str(point).strip()]
    timeline = [
        {"t": str(item.get("t") or "").strip(), "text": str(item.get("text") or "").strip()}
        for item in payload.get("timeline") or []
        if isinstance(item, dict) and str(item.get("t") or "").strip() and str(item.get("text") or "").strip()
    ]
    basis = _basis(source)
    multi = style in {"detailed", "detailed+timeline"}
    title_text = title.strip() or "未命名视频"
    for _ in range(500):
        messages, leftover = _pack(title_text, one_liner, points, timeline, basis, multi)
        if leftover == 0 and messages and all(len(message) <= MAX_LENGTH for message in messages):
            _assert_length(messages)
            return messages
        if timeline:
            timeline.pop()
            continue
        if points:
            points.pop()
            continue
        if len(one_liner) > 20:
            one_liner = one_liner[: max(20, len(one_liner) - 20)]
            continue
        if len(title_text) > 20:
            title_text = title_text[: max(20, len(title_text) - 20)]
            continue
        break
    raise FormatterError("排版后仍然超过 900 字")


def _basis(source: str) -> str:
    label = "字幕" if source == "subtitle" else "仅简介"
    return f"依据：{label} · 由 AI 生成，可能有遗漏或误读"


def _pack(
    title: str,
    one_liner: str,
    points: list[str],
    timeline: list[dict[str, str]],
    basis: str,
    multi: bool,
) -> tuple[list[str], int]:
    units = [("point", point) for point in points] + [("time", item) for item in timeline]
    if not multi:
        message = _render(title, one_liner, points, timeline, basis, "")
        return [message], 0 if len(message) <= MAX_LENGTH else 1
    if not units:
        marker = "（1/1）" if multi else ""
        return [_render(title, one_liner, [], [], basis, marker)], 0
    groups: list[list[tuple[str, object]]] = []
    index = 0
    while index < len(units) and len(groups) < 3:
        group: list[tuple[str, object]] = []
        while index < len(units):
            trial = group + [units[index]]
            message = _render_group(title, one_liner if not groups else "", trial, basis, "（1/3）" if multi else "")
            if len(message) <= MAX_LENGTH or not group:
                group.append(units[index])
                index += 1
                if len(message) > MAX_LENGTH:
                    break
                continue
            break
        groups.append(group)
    leftover = len(units) - index
    count = len(groups)
    messages = []
    for number, group in enumerate(groups, start=1):
        marker = f"（{number}/{count}）"
        messages.append(
            _render_group(
                title,
                one_liner if number == 1 else "",
                group,
                basis,
                marker,
            )
        )
    return messages, leftover


def _render_group(
    title: str,
    one_liner: str,
    group: list[tuple[str, object]],
    basis: str,
    marker: str,
) -> str:
    points = [text for kind, text in group if kind == "point"]
    timeline = [item for kind, item in group if kind == "time"]
    return _render(title, one_liner, points, timeline, basis, marker)  # type: ignore[arg-type]


def _render(
    title: str,
    one_liner: str,
    points: list[str],
    timeline: list[dict[str, str]],
    basis: str,
    marker: str,
) -> str:
    lines: list[str] = []
    if marker:
        lines.append(marker)
    lines.append(f"【视频总结】{title}")
    if one_liner:
        lines.append(f"一句话：{one_liner}")
    if points:
        lines.append("")
        lines.append("要点：")
        lines.extend(f"{index}. {point}" for index, point in enumerate(points, start=1))
    if timeline:
        lines.append("")
        lines.append("时间轴：")
        lines.extend(f"{item['t']} {item['text']}" for item in timeline)
    lines.append("")
    lines.append(basis)
    return "\n".join(lines)


def _assert_length(messages: list[str]) -> None:
    for message in messages:
        if len(message) > MAX_LENGTH:
            raise FormatterError("排版后仍然超过 900 字")
