"""Shared helpers that keep the recruiter dashboard and the candidate portal
in step: refresh derived data, then push the change to every connected
client that is allowed to see it."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1.ws import broadcast_ws_event
from app.serializers import serialize_candidate
from app.services.composite import refresh_composite
from app.services.stats_service import get_stats, invalidate_stats_cache


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


async def publish_candidate(
    db: AsyncIOMotorDatabase, redis: Any, slug: str, *, stage_event: bool = True
) -> Optional[Dict[str, Any]]:
    """Recompute the composite, then broadcast the candidate and fresh stats."""
    await refresh_composite(db, slug)
    updated = await db.candidates.find_one({"slug": slug})
    if not updated:
        return None
    ser = serialize_candidate(updated)
    comp_id = str(updated.get("company_id") or "").strip()
    if not comp_id and updated.get("job_id"):
        job_doc_c = await db.jobs.find_one({"slug": updated["job_id"]}, {"company_id": 1})
        comp_id = str((job_doc_c or {}).get("company_id") or "").strip()
    if comp_id:
        ser["company_id"] = comp_id
        ser["companyId"] = comp_id

    await invalidate_stats_cache(redis)
    owner_id = updated.get("created_by_id")
    if not owner_id and updated.get("job_id"):
        job_doc = await db.jobs.find_one({"slug": updated["job_id"]}, {"created_by_id": 1})
        owner_id = (job_doc or {}).get("created_by_id")
    stats = await get_stats(
        db,
        redis,
        force=True,
        user_id=owner_id,
        company_id=comp_id or None,
        scope="personal" if owner_id else "company",
    )
    if comp_id:
        stats["company_id"] = comp_id
    await broadcast_ws_event("candidate:updated", ser)
    if stage_event:
        stage_payload: Dict[str, Any] = {
            "id": ser["id"],
            "candidate_id": ser["id"],
            "email": ser["email"],
            "stage": ser["stage"],
            "scores": ser["scores"],
        }
        if comp_id:
            stage_payload["company_id"] = comp_id
        await broadcast_ws_event("candidate:stage", stage_payload)
    if comp_id:
        await broadcast_ws_event("stats:updated", stats)
    return ser


async def notify_recruiters(
    db: Optional[AsyncIOMotorDatabase],
    company_id: str,
    title: str,
    message: str,
    tone: str = "olive",
    action: Optional[Dict[str, str]] = None,
) -> None:
    """Persist and broadcast a tenant-scoped recruiter notification (survives a page reload)."""
    comp_id = str(company_id or "").strip()
    if not comp_id:
        return
    payload: Dict[str, Any] = {
        "id": f"notif-{uuid.uuid4().hex[:8]}",
        "company_id": comp_id,
        "title": title,
        "message": message,
        "sent_at": utcnow().isoformat(),
        "tone": tone,
    }
    if action:
        payload["action"] = action
    if db is not None:
        try:
            await db.notifications.insert_one({**payload, "created_at": utcnow()})
        except Exception:
            pass
    await broadcast_ws_event("notification:new", payload)


async def email_recruiter(db: Optional[AsyncIOMotorDatabase], user_id: Optional[str], subject: str, body: str) -> None:
    """Email the recruiter who owns an item, if they asked for it and mail is configured."""
    if db is None or not user_id:
        return
    from app.services import mailer

    if not mailer.mail_enabled():
        return
    prefs = await db.settings.find_one({"user_id": user_id}) or {}
    if prefs.get("notifications_email") is False:
        return
    user = await db.users.find_one({"id": user_id}, {"email": 1})
    if user and user.get("email"):
        await mailer.send_email(user["email"], subject, body)
