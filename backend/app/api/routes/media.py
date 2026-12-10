"""Secure media upload + serving. Admin-only upload; strict validation.

No arbitrary-URL download (SSRF protection): uploads are file bytes only,
stored under media_dir with a safe generated filename; external video URLs are
stored as strings for the frontend provider, never fetched server-side.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile
from sqlalchemy import select

from app.api.deps import ContentManager, DbDep, client_ip
from app.config import get_settings
from app.models import MediaAsset
from app.services.audit import audit
from app.timeutil import utcnow

router = APIRouter(prefix="/admin/media", tags=["media"])

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")


@router.post("/upload")
async def upload_media(
    kind: str,
    file: UploadFile,
    user: ContentManager,
    session: DbDep,
    request: Request,
    source: str = "original",
    license: str = "original-for-project",
) -> dict:
    settings = get_settings()
    allowed = {
        "video": settings.allowed_video_mimes.split(","),
        "image": settings.allowed_image_mimes.split(","),
        "audio": settings.allowed_audio_mimes.split(","),
        "subtitle": ["text/vtt", "application/x-subrip", "text/plain"],
    }.get(kind)
    if allowed is None:
        raise HTTPException(400, "unknown kind")
    mime = (file.content_type or "").lower().strip()
    if mime not in [a.strip() for a in allowed]:
        raise HTTPException(415, f"mime type not allowed: {mime}")

    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "file too large")

    media_dir = Path(settings.media_dir) / kind
    media_dir.mkdir(parents=True, exist_ok=True)
    orig = _SAFE_NAME.sub("", (file.filename or "upload").rsplit("/", 1)[-1].rsplit("\\", 1)[-1])[-64:] or "upload"
    safe_name = f"{secrets.token_hex(8)}_{orig}"
    dest = media_dir / safe_name
    dest.write_bytes(data)

    rel = dest.as_posix()
    asset = MediaAsset(kind=kind, storage_backend="local", path_or_url=rel, mime_type=mime, size_bytes=len(data), source=source, license=license, owner_user_id=user.id, created_at=utcnow())
    # store path relative to media root for serving
    try:
        asset.path_or_url = dest.resolve().relative_to(Path(settings.media_dir).resolve()).as_posix()  # noqa: ASYNC240
    except ValueError:
        asset.path_or_url = dest.as_posix()
    session.add(asset)
    await session.flush()
    await audit(session, user, "media.upload", entity_type="media", entity_id=asset.id, detail={"kind": kind, "size": len(data)}, ip_address=client_ip(request))
    await session.commit()
    # public path served at /media/... ; path stored relative to media_dir
    url_path = "/media/" + kind + "/" + safe_name
    return {"id": asset.id, "url": url_path, "size_bytes": len(data), "mime_type": mime}


@router.get("/list")
async def list_media(user: ContentManager, session: DbDep, kind: str | None = None) -> list[dict]:
    stmt = select(MediaAsset)
    if kind:
        stmt = stmt.where(MediaAsset.kind == kind)
    res = await session.execute(stmt.order_by(MediaAsset.created_at.desc()).limit(200))
    return [{"id": m.id, "kind": m.kind, "url": "/media/" + m.kind + "/" + Path(m.path_or_url).name, "mime_type": m.mime_type, "size_bytes": m.size_bytes, "source": m.source, "license": m.license} for m in res.scalars().all()]

