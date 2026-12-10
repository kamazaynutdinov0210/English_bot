"""VideoProvider abstraction + progress tracking.

Lessons are provider-agnostic. Providers:
- NONE: transcript-only lesson (still has quiz + completion via quiz).
- YOUTUBE: official YouTube IFrame Player API on the frontend; we only build
  the embed URL; `embed_allowed` flag; external-link fallback; we never
  download or re-host YouTube videos; respect owner restrictions.
- DIRECT/HLS: your own/licensed media on a CDN or local `/media`; adaptive
  streaming depends on player/provider; not verified across all Telegram
  clients (documented).

Watch progress is TECHNICAL playback coverage — it cannot prove attention.
Completion rule per lesson: watched_ratio >= min_watch_ratio (+quiz if required).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lesson, VideoAsset, VideoProgress, VideoProviderKind
from app.timeutil import utcnow

_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


@dataclass
class VideoSource:
    provider: str
    embed_url: str | None = None
    direct_url: str | None = None
    hls_url: str | None = None
    external_url: str | None = None  # fallback (e.g. youtube.com/watch?v=...)
    poster_url: str | None = None
    embed_allowed: bool = True
    captions: list[dict] | None = None
    duration_seconds: int | None = None
    note: str | None = None


def parse_youtube_id(url_or_id: str) -> str | None:
    s = url_or_id.strip()
    if _YT_ID.match(s):
        return s
    try:
        u = urlparse(s)
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if host in {"youtu.be"}:
        vid = u.path.lstrip("/").split("/")[0]
        return vid if _YT_ID.match(vid) else None
    if host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        if u.path == "/watch":
            vid = parse_qs(u.query).get("v", [""])[0]
            return vid if _YT_ID.match(vid) else None
        parts = [p for p in u.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"embed", "shorts", "v", "live"}:
            vid = parts[1]
            return vid if _YT_ID.match(vid) else None
    return None


def is_safe_http_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        u = urlparse(url)
    except ValueError:
        return False
    return u.scheme in {"http", "https"} and bool(u.hostname)


def build_video_source(asset: VideoAsset | None) -> VideoSource:
    if asset is None or asset.provider == VideoProviderKind.NONE:
        return VideoSource(provider="none", note="transcript-only lesson")
    if asset.provider == VideoProviderKind.YOUTUBE:
        vid = parse_youtube_id(asset.external_id or asset.url or "")
        if not vid:
            return VideoSource(provider="youtube", embed_allowed=False, note="invalid YouTube id", external_url=asset.url if is_safe_http_url(asset.url) else None)
        embed = f"https://www.youtube-nocookie.com/embed/{vid}"
        external = f"https://www.youtube.com/watch?v={vid}"
        captions = (asset.captions_json or {}).get("tracks")
        return VideoSource(
            provider="youtube",
            embed_url=embed,
            external_url=external,
            poster_url=asset.poster_url if is_safe_http_url(asset.poster_url) else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            embed_allowed=asset.embed_allowed,
            captions=captions,
            duration_seconds=asset.duration_seconds,
            note=None if asset.embed_allowed else "embedding disabled by owner; use external link",
        )
    # DIRECT / HLS
    direct = asset.url if is_safe_http_url(asset.url) else None
    hls = asset.hls_url if is_safe_http_url(asset.hls_url) else None
    return VideoSource(
        provider=asset.provider.value,
        direct_url=direct,
        hls_url=hls,
        external_url=direct or hls,
        poster_url=asset.poster_url if is_safe_http_url(asset.poster_url) else None,
        embed_allowed=asset.embed_allowed,
        captions=(asset.captions_json or {}).get("tracks"),
        duration_seconds=asset.duration_seconds,
    )


# --------------------------------------------------------------------------
# progress
# --------------------------------------------------------------------------


async def record_progress(
    session: AsyncSession,
    *,
    user_id: int,
    lesson_id: int,
    position_sec: float,
    duration_sec: float | None,
    watched_ratio_hint: float | None = None,
) -> VideoProgress:
    res = await session.execute(select(VideoProgress).where(VideoProgress.user_id == user_id, VideoProgress.lesson_id == lesson_id))
    vp = res.scalar_one_or_none()
    now = utcnow()
    if vp is None:
        vp = VideoProgress(user_id=user_id, lesson_id=lesson_id, started_at=now)
        session.add(vp)
    vp.last_position_sec = max(0.0, position_sec)
    vp.max_position_sec = max(vp.max_position_sec or 0.0, position_sec)
    vp.playback_events = (vp.playback_events or 0) + 1
    vp.updated_at = now
    # watched ratio: trust bounded client hint, else derive from max position/duration
    derived = (vp.max_position_sec / duration_sec) if duration_sec and duration_sec > 0 else 0.0
    hint = max(0.0, min(1.0, watched_ratio_hint)) if watched_ratio_hint is not None else 0.0
    vp.watched_ratio = max(vp.watched_ratio or 0.0, min(1.0, max(derived, hint)))

    lesson_res = await session.execute(select(Lesson).where(Lesson.id == lesson_id))
    lesson = lesson_res.scalar_one_or_none()
    threshold = lesson.min_watch_ratio if lesson else 0.8
    vp.watch_condition_met = vp.watched_ratio >= threshold
    await session.flush()
    return vp
