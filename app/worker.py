"""取任务，串起媒体、总结、回复。这一步只排版，干跑时不发评。"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable

from bilibili_api import Credential

from app.config import Settings
from app.media.subtitle import Segment, get_transcript
from app.media.video import VideoMeta, get_video
from app.store.repo import Job, Repo
from app.summary.chunker import transcript_lines
from app.summary.formatter import FormatterError, format_comments
from app.summary.llm import SummaryError, filter_timeline, summarize, transcript_hash

logger = logging.getLogger("app.worker")

Complete = Callable[..., Awaitable[dict]]
LoadVideo = Callable[[str], Awaitable[VideoMeta]]
LoadTranscript = Callable[[int, int], Awaitable[list[Segment]]]


async def run_worker(
    repo: Repo,
    credential: Credential,
    settings: Settings,
) -> None:
    import asyncio

    await repo.reset_running()

    async def load_video(bvid: str) -> VideoMeta:
        return await get_video(bvid, credential)

    async def load_transcript(aid: int, cid: int) -> list[Segment]:
        return await get_transcript(aid, cid, credential)

    async def complete(**kwargs: object) -> dict:
        return await summarize(settings=settings, **kwargs)  # type: ignore[arg-type]

    while True:
        job = await repo.claim_job()
        if job is None:
            await asyncio.sleep(1)
            continue
        try:
            await handle_job(
                job,
                repo=repo,
                settings=settings,
                load_video=load_video,
                load_transcript=load_transcript,
                complete=complete,
            )
        except Exception as exc:
            logger.error(
                "failed job_id=%s bvid=%s source_rpid=%s status=failed error=%s",
                job.id,
                job.bvid,
                job.source_rpid,
                type(exc).__name__,
            )
            await repo.finish_job(job.id, status="failed", error=type(exc).__name__)


async def handle_job(
    job: Job,
    *,
    repo: Repo,
    settings: Settings,
    load_video: LoadVideo,
    load_transcript: LoadTranscript,
    complete: Complete,
) -> None:
    if not job.bvid:
        await repo.finish_job(job.id, status="failed", error="missing_bvid")
        return
    meta = await load_video(job.bvid)
    if job.page < 1 or job.page > len(meta.pages):
        message = f"这个视频共 {len(meta.pages)} 个分 P，没有第 {job.page} 个"
        await _finish_dry_run(repo, settings, job, [message])
        return
    page = meta.pages[job.page - 1]
    await repo.set_cid(job.id, page.cid)
    segments = await load_transcript(meta.aid, page.cid)
    source = "subtitle" if segments else "metadata_only"
    lines = transcript_lines(segments)
    digest = transcript_hash(lines)
    cached = await repo.get_summary(
        bvid=meta.bvid,
        cid=page.cid,
        style=job.style,
        prompt_version=settings.prompt_version,
        transcript_hash=digest,
    )
    if cached is not None:
        payload = json.loads(cached)
        logger.info(
            "cache_hit job_id=%s bvid=%s source_rpid=%s status=running",
            job.id,
            job.bvid,
            job.source_rpid,
        )
    else:
        try:
            raw = await complete(
                title=meta.title,
                part=page.part,
                description=meta.desc,
                segments=segments,
                style=job.style,
            )
        except SummaryError as exc:
            await repo.finish_job(job.id, status="failed", error=str(exc)[:200])
            return
        payload = filter_timeline(raw, segments) if "timeline" in raw else raw
        logger.info(
            "llm_done job_id=%s bvid=%s source_rpid=%s status=running",
            job.id,
            job.bvid,
            job.source_rpid,
        )
        await repo.save_summary(
            bvid=meta.bvid,
            cid=page.cid,
            style=job.style,
            prompt_version=settings.prompt_version,
            transcript_hash=digest,
            source=source,
            model=settings.llm_model,
            payload_json=json.dumps(payload, ensure_ascii=False),
        )
    try:
        messages = format_comments(payload, meta.title, style=job.style, source=source)
    except FormatterError as exc:
        await repo.finish_job(job.id, status="failed", error=str(exc))
        return
    await _finish_dry_run(repo, settings, job, messages)


async def _finish_dry_run(repo: Repo, settings: Settings, job: Job, messages: list[str]) -> None:
    if not settings.dry_run:
        await repo.finish_job(job.id, status="failed", error="refusing_to_send")
        logger.error(
            "refusing_to_send job_id=%s bvid=%s source_rpid=%s status=failed",
            job.id,
            job.bvid,
            job.source_rpid,
        )
        return
    for index, message in enumerate(messages, start=1):
        logger.info(
            "dry_run job_id=%s bvid=%s source_rpid=%s status=succeeded part=%s/%s\n%s",
            job.id,
            job.bvid,
            job.source_rpid,
            index,
            len(messages),
            message,
        )
    await repo.finish_job(job.id, status="succeeded", error="dry_run")
