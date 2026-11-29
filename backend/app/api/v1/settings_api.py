"""Workspace preferences for the signed-in recruiter.

Only settings that change behaviour live here:
  - screening_threshold   default resume match the autopilot uses to advance
  - interview_depth       how many questions an interview has
  - interview_modality    text, audio or video answers
  - interview_share_feedback  whether candidates see their scorecard
  - notifications_email   email me when an assessment or interview finishes
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import db_from, get_payload
from app.api.v1.ws import broadcast_ws_event
from app.core.access import require_recruiter
from app.core.config import get_settings as get_app_settings
from app.core.guards import ApiError, origin_allowed
from app.core.tenancy import staff_company
from app.services import mailer

router = APIRouter(prefix="/settings", tags=["settings"])

DEFAULT_SETTINGS: Dict[str, Any] = {
    "organization_name": "",
    "company_logo_url": "",
    "screening_threshold": 75,
    "interview_depth": "deep",
    "interview_modality": "video",
    "interview_share_feedback": True,
    "notifications_email": True,
    "stage_change_emails": True,
    "require_mfa_for_staff": False,
    "retention_days_recordings": 90,
    "retention_days_submissions": 180,
}


class SettingsUpdateSchema(BaseModel):
    organization_name: Optional[str] = Field(None, max_length=100)
    company_logo_url: Optional[str] = None
    company_logo_key: Optional[str] = None
    screening_threshold: Optional[int] = Field(None, ge=10, le=100)
    interview_depth: Optional[str] = Field(None, pattern="^(standard|deep|comprehensive)$")
    interview_modality: Optional[str] = Field(None, pattern="^(text|audio|video)$")
    interview_share_feedback: Optional[bool] = None
    notifications_email: Optional[bool] = None
    stage_change_emails: Optional[bool] = None
    require_mfa_for_staff: Optional[bool] = None
    retention_days_recordings: Optional[int] = Field(None, ge=1, le=3650)
    retention_days_submissions: Optional[int] = Field(None, ge=1, le=3650)


def _merge(doc: Optional[Dict[str, Any]], user_doc: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    merged = dict(DEFAULT_SETTINGS)
    if user_doc:
        if user_doc.get("company_name"):
            merged["organization_name"] = user_doc["company_name"]
        if user_doc.get("company_logo_url"):
            merged["company_logo_url"] = user_doc["company_logo_url"]
    if doc:
        for key in DEFAULT_SETTINGS:
            if key in doc and doc[key] is not None:
                if key == "organization_name" and not str(doc[key]).strip() and merged.get("organization_name"):
                    continue
                merged[key] = doc[key]
    return merged


@router.get("")
async def get_settings(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    db = db_from(request)
    user_id = str(claims.get("sub") or "")
    doc = await db.settings.find_one({"user_id": user_id})
    user_doc = await db.users.find_one({"id": user_id})
    return {
        "status": "ok",
        "settings": _merge(doc, user_doc),
        "defaults": DEFAULT_SETTINGS,
        "email_delivery": mailer.mail_enabled(),
    }


@router.patch("")
async def update_settings(
    payload: SettingsUpdateSchema, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    user_id = str(claims.get("sub") or "")
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if updates:
        await db.settings.update_one({"user_id": user_id}, {"$set": {**updates, "user_id": user_id}}, upsert=True)
        user_updates: Dict[str, Any] = {}
        if "organization_name" in updates and str(updates["organization_name"]).strip():
            user_updates["company_name"] = str(updates["organization_name"]).strip()
        if "company_logo_url" in updates:
            user_updates["company_logo_url"] = updates["company_logo_url"]
        if "company_logo_key" in updates:
            user_updates["company_logo_key"] = updates["company_logo_key"]
        if user_updates:
            await db.users.update_one({"id": user_id}, {"$set": user_updates})
            user_doc_curr = await db.users.find_one({"id": user_id})
            if user_doc_curr and user_doc_curr.get("company_id"):
                comp_updates = {}
                if "company_name" in user_updates:
                    comp_updates["company_name"] = user_updates["company_name"]
                if "company_logo_url" in user_updates:
                    comp_updates["company_logo_url"] = user_updates["company_logo_url"]
                if comp_updates:
                    await db.companies.update_one({"company_id": user_doc_curr["company_id"]}, {"$set": comp_updates})
            await broadcast_ws_event("user:updated", {"userId": user_id, **user_updates})
        await broadcast_ws_event("settings:updated", {"userId": user_id, **updates})

    doc = await db.settings.find_one({"user_id": user_id})
    user_doc = await db.users.find_one({"id": user_id})
    if user_doc and user_doc.get("company_id") and updates:
        await db.settings.update_one(
            {"user_id": user_id},
            {"$set": {"company_id": user_doc["company_id"]}},
        )
    return {"status": "ok", "settings": _merge(doc, user_doc), "email_delivery": mailer.mail_enabled()}


@router.post("/retention/purge")
async def run_retention_purge(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Execute data-retention purge of expired interview recordings and code submissions for the caller's company (SRS 5.3)."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    staff = await staff_company(db, claims)
    comp_id = staff["company_id"]
    user_id = staff["user_id"]

    prefs_doc = await db.settings.find_one({"$or": [{"company_id": comp_id}, {"user_id": user_id}]}) or {}
    rec_days = int(prefs_doc.get("retention_days_recordings", DEFAULT_SETTINGS["retention_days_recordings"]))
    sub_days = int(prefs_doc.get("retention_days_submissions", DEFAULT_SETTINGS["retention_days_submissions"]))

    now = datetime.now(timezone.utc)
    rec_cutoff = now - timedelta(days=rec_days)
    sub_cutoff = now - timedelta(days=sub_days)

    rec_res = await db.interview_sessions.update_many(
        {"company_id": comp_id, "updated_at": {"$lt": rec_cutoff}, "recording_url": {"$ne": None}},
        {"$set": {"recording_url": None, "recording_purged_at": now}},
    )
    sub_res = await db.assessments.update_many(
        {"company_id": comp_id, "updated_at": {"$lt": sub_cutoff}, "submitted_code": {"$nin": [None, ""]}},
        {"$set": {"submitted_code": "", "code_purged_at": now}},
    )
    return {
        "status": "ok",
        "company_id": comp_id,
        "retention_days_recordings": rec_days,
        "retention_days_submissions": sub_days,
        "purged_recordings": rec_res.modified_count,
        "purged_submissions": sub_res.modified_count,
    }

