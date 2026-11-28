"""Link context and notifications.

`GET /links/{kind}/{id}` is public on purpose: when someone opens an
assessment or interview link while signed out, the sign-in page needs to
tell them which account the link belongs to. It reveals only a masked email
hint and whether the link is still usable, and it is rate limited.
"""

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from app.api.deps import db_from, get_payload, redis_from
from app.core.access import mask_email, require_recruiter
from app.core.config import get_settings
from app.core.guards import ApiError, client_ip
from app.core.rate_limit import parse_rule, rate_limit
from app.core.tenancy import staff_company
from app.services.pipeline import as_utc, utcnow

settings = get_settings()
router = APIRouter(tags=["links"])


@router.get("/links/{kind}/{link_id}")
async def link_context(kind: str, link_id: str, request: Request):
    if kind not in ("assessment", "interview"):
        raise ApiError(404, "Unknown link")
    limit, window = parse_rule(settings.link_lookup_rate)
    ok, _, retry_after = await rate_limit(redis_from(request), f"link:{client_ip(request)}", limit, window)
    if not ok:
        raise ApiError(429, "Too many requests. Try again shortly.", retryAfter=retry_after)

    db = db_from(request)
    if kind == "assessment":
        doc = await db.assessments.find_one({"assessment_id": link_id}, {"invited_email": 1, "status": 1, "expires_at": 1, "candidate_id": 1})
        usable = {"SCHEDULED", "IN_PROGRESS"}
    else:
        doc = await db.interview_sessions.find_one({"session_id": link_id}, {"invited_email": 1, "status": 1, "expires_at": 1, "candidate_id": 1})
        usable = {"READY", "IN_PROGRESS"}
    if not doc:
        raise ApiError(404, "This link is not valid.", code="NOT_FOUND")

    email = doc.get("invited_email")
    if not email and doc.get("candidate_id"):
        cand = await db.candidates.find_one({"slug": doc["candidate_id"]}, {"email": 1})
        email = (cand or {}).get("email")
    expires = as_utc(doc.get("expires_at"))
    expired = bool(expires and expires < utcnow() and doc.get("status") in ("SCHEDULED", "READY"))
    return {
        "kind": kind,
        "email_hint": mask_email(email),
        "status": doc.get("status"),
        "usable": doc.get("status") in usable and not expired,
        "expired": expired,
    }


@router.get("/notifications")
async def list_notifications(request: Request, limit: int = 50, claims: Dict[str, Any] = Depends(get_payload)):
    """Recent tenant-scoped recruiter notifications, so the bell survives a page reload."""
    require_recruiter(claims)
    db = db_from(request)
    staff = await staff_company(db, claims)
    rows = [
        {k: v for k, v in n.items() if k not in ("_id", "created_at")}
        async for n in db.notifications.find({"company_id": staff["company_id"]})
        .sort("created_at", -1)
        .limit(max(1, min(limit, 100)))
    ]
    return {"notifications": rows}
