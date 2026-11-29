"""Company Data, Canonical Organization Unification, and 3-Tier Team Governance API.

Hierarchy (strictly enforced):
  - 1 Company OWNER (`org_role == "OWNER"`): Registers the company first, approves/rejects
    recruiters, promotes/demotes ADMINs, and monitors all company recruiters.
  - Multiple Company ADMINS (`org_role == "ADMIN"`): Promoted by the Owner. Have the exact
    same dashboard sections as the Owner, can approve/reject pending recruiters, and monitor
    all recruiters' activity and performance.
  - Normal RECRUITERS (`org_role == "RECRUITER"`): Approved members of the company. Their
    personal pipeline (jobs, candidates, assessments, interviews) is completely isolated
    from other recruiters, while shared company-wide data and analytics are visible in the
    dedicated Company Data section.
"""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.auth import canonicalize_company_identity
from app.api.v1.ws import broadcast_ws_event
from app.core.access import require_recruiter
from app.core.guards import ApiError, origin_allowed
from app.core.state_machines import MEMBERSHIP_STATUS_FSM
from app.serializers import serialize_candidate, serialize_job
from app.services import auth_service, mailer
from app.services.pipeline import notify_recruiters
from app.services.stats_service import get_stats, job_pipelines

router = APIRouter(prefix="/company", tags=["company"])


class RoleUpdateIn(BaseModel):
    org_role: str  # "ADMIN", "RECRUITER", or "HIRING_MANAGER" (strictly 1 OWNER per company)


class TeamInviteIn(BaseModel):
    email: EmailStr
    name: Optional[str] = Field(default=None, max_length=100)
    org_role: str = Field(default="RECRUITER", max_length=30)
    role: Optional[str] = Field(default=None, max_length=30)


async def _current_recruiter_and_company(db, claims: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any]]:
    require_recruiter(claims)
    user_id = str(claims.get("sub") or "")
    user = await db.users.find_one({"id": user_id})
    if not user:
        raise ApiError(401, "Account not found")

    comp_id = user.get("company_id")
    if not comp_id:
        raise ApiError(
            403,
            "Your staff account is not linked to any company workspace.",
            code="NO_COMPANY",
        )

    comp_doc = await db.companies.find_one({"company_id": comp_id})
    if not comp_doc:
        # Backfill canonical company document if missing
        owner_user = (
            await db.users.find_one({"company_id": comp_id, "org_role": "OWNER"})
            or await db.users.find_one({"company_id": comp_id, "role": "RECRUITER"})
            or user
        )
        now = datetime.now(timezone.utc)
        comp_doc = {
            "company_id": comp_id,
            "canonical_brand": user.get("canonical_brand") or comp_id.replace("comp-", ""),
            "company_name": owner_user.get("company_name") or "Evalix Organization",
            "company_domain": owner_user.get("company_domain") or "",
            "website": owner_user.get("website") or "",
            "company_description": owner_user.get("company_description") or "",
            "company_logo_url": owner_user.get("company_logo_url") or "",
            "owner_id": owner_user.get("id"),
            "owner_email": owner_user.get("email"),
            "owner_name": owner_user.get("name"),
            "created_at": owner_user.get("created_at") or now,
            "updated_at": now,
        }
        await db.companies.update_one({"company_id": comp_id}, {"$set": comp_doc}, upsert=True)

    return user, comp_doc


def _require_owner_or_admin(user: Dict[str, Any]) -> None:
    org_role = str(user.get("org_role") or "RECRUITER").upper()
    if org_role not in ("OWNER", "ADMIN"):
        raise ApiError(
            403,
            "Company Owner or Admin privileges are required to access Team & Recruiter Monitoring.",
            code="ADMIN_OR_OWNER_ONLY",
        )


def _require_owner(user: Dict[str, Any]) -> None:
    org_role = str(user.get("org_role") or "RECRUITER").upper()
    if org_role != "OWNER":
        raise ApiError(
            403,
            "Only the sole Company Owner can promote or demote Admins.",
            code="OWNER_ONLY",
        )


@router.get("/overview")
async def get_company_overview(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Shared Company Data & Company Analytics endpoint accessible to all approved company members."""
    db = db_from(request)
    redis = redis_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    comp_id = comp_doc["company_id"]

    # Shared company-wide stats
    company_stats = await get_stats(
        db,
        redis,
        force=False,
        company_id=comp_id,
        scope="company",
    )

    # Personal stats for side-by-side comparison
    personal_stats = await get_stats(
        db,
        redis,
        force=False,
        user_id=user["id"],
        company_id=comp_id,
        scope="personal",
    )

    # Company jobs
    comp_jobs_raw = [
        j async for j in db.jobs.find({"company_id": comp_id}).sort("created_at", -1).limit(50)
    ]
    pipelines = await job_pipelines(db)
    comp_jobs = []
    for r in comp_jobs_raw:
        r_copy = dict(r)
        r_copy["pipeline"] = pipelines.get(r_copy.get("slug"), [0, 0, 0, 0, 0])
        ser_j = serialize_job(r_copy)
        ser_j["createdById"] = r.get("created_by_id")
        comp_jobs.append(ser_j)

    # Company members summary
    members_raw = [
        u async for u in db.users.find({"company_id": comp_id, "role": "RECRUITER"}).sort("created_at", 1)
    ]
    approved_members = []
    pending_count = 0
    admin_count = 0
    recruiter_count = 0
    owner_info: Optional[Dict[str, Any]] = None

    for m in members_raw:
        status = str(m.get("company_membership_status") or "APPROVED").upper()
        o_role = str(m.get("org_role") or "RECRUITER").upper()
        if status == "PENDING":
            pending_count += 1
        if status == "APPROVED":
            if o_role == "OWNER":
                owner_info = {
                    "id": m.get("id"),
                    "name": m.get("name"),
                    "email": m.get("email"),
                    "designation": m.get("designation") or "Company Owner",
                }
            elif o_role == "ADMIN":
                admin_count += 1
            else:
                recruiter_count += 1
            approved_members.append(
                {
                    "id": m.get("id"),
                    "name": m.get("name"),
                    "email": m.get("email"),
                    "designation": m.get("designation") or o_role.title(),
                    "org_role": o_role,
                    "location": m.get("location") or "Remote",
                    "joined_at": m.get("created_at").isoformat() if isinstance(m.get("created_at"), datetime) else None,
                }
            )

    return {
        "company": {
            "company_id": comp_id,
            "canonical_brand": comp_doc.get("canonical_brand") or comp_id.replace("comp-", ""),
            "company_name": comp_doc.get("company_name") or user.get("company_name") or "Organization",
            "company_domain": comp_doc.get("company_domain") or user.get("company_domain") or "",
            "website": comp_doc.get("website") or user.get("website") or "",
            "company_description": comp_doc.get("company_description") or user.get("company_description") or "",
            "company_logo_url": comp_doc.get("company_logo_url") or user.get("company_logo_url") or "",
            "owner": owner_info
            or {
                "id": comp_doc.get("owner_id"),
                "name": comp_doc.get("owner_name") or "Company Owner",
                "email": comp_doc.get("owner_email") or "",
                "designation": "Company Owner",
            },
            "hierarchy_counts": {
                "owner": 1,
                "admins": admin_count,
                "recruiters": recruiter_count,
                "pending_approvals": pending_count,
                "total_approved": len(approved_members),
            },
        },
        "viewer": {
            "id": user.get("id"),
            "org_role": user.get("org_role") or "RECRUITER",
            "company_membership_status": user.get("company_membership_status") or "APPROVED",
        },
        "company_stats": company_stats,
        "personal_stats": personal_stats,
        "company_jobs": comp_jobs,
        "members": approved_members,
    }


@router.get("/team")
async def get_company_team_governance(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Owner & Admin endpoint: list all company members, pending approval requests,
    and per-recruiter activity & pipeline monitoring metrics."""
    db = db_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner_or_admin(user)
    comp_id = comp_doc["company_id"]

    members_raw = [
        u async for u in db.users.find({"company_id": comp_id, "role": "RECRUITER"}).sort("created_at", 1)
    ]

    # Gather per-recruiter metrics across jobs, candidates, assessments, interviews, and activity log
    all_jobs = [j async for j in db.jobs.find({"company_id": comp_id})]
    all_cands = [c async for c in db.candidates.find({"company_id": comp_id})]

    team_rows: List[Dict[str, Any]] = []
    pending_requests: List[Dict[str, Any]] = []

    for m in members_raw:
        m_id = m.get("id")
        o_role = str(m.get("org_role") or "RECRUITER").upper()
        m_status = str(m.get("company_membership_status") or "APPROVED").upper()

        m_jobs = [j for j in all_jobs if j.get("created_by_id") == m_id]
        m_job_slugs = {j.get("slug") for j in m_jobs if j.get("slug")}
        m_cands = [
            c
            for c in all_cands
            if c.get("created_by_id") == m_id
            or c.get("created_by") == m_id
            or c.get("job_id") in m_job_slugs
        ]
        m_cand_slugs = [c.get("slug") for c in m_cands if c.get("slug")]

        assessments_count = await db.assessments.count_documents(
            {"$or": [{"created_by": m_id}, {"candidate_id": {"$in": m_cand_slugs}}]}
            if m_cand_slugs
            else {"created_by": m_id}
        )
        interviews_count = await db.interview_sessions.count_documents(
            {"$or": [{"created_by": m_id}, {"candidate_id": {"$in": m_cand_slugs}}]}
            if m_cand_slugs
            else {"created_by": m_id}
        )
        hired_count = sum(1 for c in m_cands if str(c.get("stage") or "").upper() == "HIRED")

        recent_acts = [
            {
                "action": a.get("action"),
                "detail": a.get("detail"),
                "at": a.get("created_at").isoformat() if isinstance(a.get("created_at"), datetime) else None,
            }
            async for a in db.activity_log.find({"user_id": m_id}).sort("created_at", -1).limit(3)
        ]

        row = {
            "id": m_id,
            "name": m.get("name"),
            "email": m.get("email"),
            "phone": m.get("phone"),
            "designation": m.get("designation") or o_role.title(),
            "org_role": o_role,
            "company_membership_status": m_status,
            "email_verified": bool(m.get("email_verified", False)),
            "location": m.get("location") or "Remote",
            "created_at": m.get("created_at").isoformat() if isinstance(m.get("created_at"), datetime) else None,
            "last_login_at": m.get("last_login_at").isoformat() if isinstance(m.get("last_login_at"), datetime) else None,
            "metrics": {
                "jobs_created": len(m_jobs),
                "open_jobs": sum(1 for j in m_jobs if str(j.get("status") or "").upper() == "OPEN"),
                "candidates_in_pipeline": len(m_cands),
                "assessments_issued": assessments_count,
                "interviews_conducted": interviews_count,
                "hired_count": hired_count,
            },
            "recent_activity": recent_acts,
        }
        team_rows.append(row)
        if m_status == "PENDING":
            pending_requests.append(row)

    return {
        "company_id": comp_id,
        "company_name": comp_doc.get("company_name"),
        "company_domain": comp_doc.get("company_domain"),
        "viewer_org_role": user.get("org_role") or "RECRUITER",
        "team": team_rows,
        "pending_requests": pending_requests,
    }


@router.post("/members/{member_id}/approve")
async def approve_company_member(
    member_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Owner or Admin accepts a recruiter's join request for the company."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner_or_admin(user)
    comp_id = comp_doc["company_id"]

    target = await db.users.find_one({"id": member_id, "company_id": comp_id})
    if not target:
        raise ApiError(404, "Recruiter account not found in this company")

    cur_status = str(target.get("company_membership_status") or "PENDING").upper()
    next_status = MEMBERSHIP_STATUS_FSM.transition(cur_status, "APPROVED")

    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"id": member_id},
        {
            "$set": {
                "company_membership_status": next_status,
                "approved_by_id": user["id"],
                "approved_at": now,
                "updated_at": now,
            }
        },
    )
    await auth_service.log_activity(
        db,
        user["id"],
        "member_approved",
        f"Approved {target.get('name')} ({target.get('email')}) to join {comp_doc.get('company_name')} ({comp_id})",
    )
    await notify_recruiters(
        db,
        comp_id,
        "Recruiter Approved",
        f"{target.get('name')} ({target.get('email')}) has been approved to join {comp_doc.get('company_name')}.",
        tone="olive",
    )
    await broadcast_ws_event(
        "company:member_updated",
        {
            "company_id": comp_id,
            "user_id": member_id,
            "company_membership_status": "APPROVED",
            "org_role": target.get("org_role") or "RECRUITER",
        },
    )
    return {
        "status": "ok",
        "user_id": member_id,
        "company_membership_status": "APPROVED",
        "message": f"{target.get('name')} is now an approved member of {comp_doc.get('company_name')} ({comp_id}).",
    }


@router.post("/members/{member_id}/reject")
async def reject_company_member(
    member_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Owner or Admin declines/revokes a recruiter's company membership."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner_or_admin(user)
    comp_id = comp_doc["company_id"]

    target = await db.users.find_one({"id": member_id, "company_id": comp_id})
    if not target:
        raise ApiError(404, "Recruiter account not found in this company")
    if str(target.get("org_role") or "").upper() == "OWNER":
        raise ApiError(403, "The Company Owner account cannot be rejected or revoked.")
    if str(user.get("org_role") or "").upper() == "ADMIN" and str(target.get("org_role") or "").upper() == "ADMIN":
        raise ApiError(403, "Only the Company Owner can modify another Admin account.")

    cur_status = str(target.get("company_membership_status") or "PENDING").upper()
    next_status = MEMBERSHIP_STATUS_FSM.transition(cur_status, "REJECTED")

    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"id": member_id},
        {"$set": {"company_membership_status": next_status, "updated_at": now}},
    )
    await auth_service.revoke_all_user_sessions(db, redis, member_id)
    await auth_service.log_activity(
        db,
        user["id"],
        "member_rejected",
        f"Declined/revoked {target.get('name')} ({target.get('email')}) in {comp_doc.get('company_name')}",
    )
    await broadcast_ws_event(
        "company:member_updated",
        {
            "company_id": comp_id,
            "user_id": member_id,
            "company_membership_status": "REJECTED",
            "org_role": target.get("org_role") or "RECRUITER",
        },
    )
    return {"status": "ok", "user_id": member_id, "company_membership_status": "REJECTED"}


@router.post("/members/{member_id}/role")
async def update_member_org_role(
    member_id: str,
    body: RoleUpdateIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Owner-only endpoint: promote a Recruiter to Admin (`ADMIN`) or demote an Admin to Recruiter (`RECRUITER`).
    Strictly enforces 1 Owner per company."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner(user)
    comp_id = comp_doc["company_id"]

    new_role = (body.org_role or "").strip().upper()
    if new_role in ("HIRING_TEAM", "REVIEWER", "HIRING_TEAM_MEMBER"):
        new_role = "HIRING_MANAGER"
    if new_role not in ("ADMIN", "RECRUITER", "HIRING_MANAGER"):
        raise ApiError(
            400,
            "Invalid organization role. Members can be set to ADMIN, RECRUITER, or HIRING_MANAGER.",
        )

    target = await db.users.find_one({"id": member_id, "company_id": comp_id})
    if not target:
        raise ApiError(404, "Member not found in this company")
    if str(target.get("org_role") or "").upper() == "OWNER":
        raise ApiError(400, "The Company Owner's role cannot be changed.")

    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"id": member_id},
        {
            "$set": {
                "org_role": new_role,
                "company_membership_status": "APPROVED",
                "updated_at": now,
            }
        },
    )
    await auth_service.log_activity(
        db,
        user["id"],
        "member_role_updated",
        f"Changed {target.get('name')} ({target.get('email')}) role to {new_role}",
    )
    await notify_recruiters(
        db,
        comp_id,
        "Team Role Updated",
        f"{target.get('name')} is now a Company {new_role.title()} in {comp_doc.get('company_name')}.",
        tone="olive",
    )
    await broadcast_ws_event(
        "company:member_updated",
        {
            "company_id": comp_id,
            "user_id": member_id,
            "org_role": new_role,
            "company_membership_status": "APPROVED",
        },
    )
    return {
        "status": "ok",
        "user_id": member_id,
        "org_role": new_role,
        "message": f"{target.get('name')} updated to {new_role}.",
    }


# ------------------------------ Team Invitations (FR-7.5) ------------------------------

@router.post("/invites", status_code=201)
@router.post("/invitations", status_code=201)
async def create_company_invite(
    body: TeamInviteIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Owner or Admin invites a team member by email with a pre-approved role token (FR-7.5)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner_or_admin(user)
    comp_id = comp_doc["company_id"]
    comp_name = comp_doc.get("company_name") or "EvalixAI Organization"

    raw_role = (body.role or body.org_role or "RECRUITER").strip().upper()
    if raw_role in ("HIRING_TEAM", "REVIEWER", "HIRING_TEAM_MEMBER"):
        raw_role = "HIRING_MANAGER"
    if raw_role not in ("ADMIN", "RECRUITER", "HIRING_MANAGER"):
        raise ApiError(422, "Invited role must be ADMIN, RECRUITER, or HIRING_MANAGER")

    norm_email = body.email.strip().lower()
    now = datetime.now(timezone.utc)
    invite_id = f"inv-{uuid.uuid4().hex[:8]}"
    token = secrets.token_urlsafe(24)

    invite_doc = {
        "id": invite_id,
        "invite_id": invite_id,
        "token": token,
        "company_id": comp_id,
        "company_name": comp_name,
        "email": norm_email,
        "name": (body.name or "").strip() or norm_email.split("@")[0],
        "org_role": raw_role,
        "status": "PENDING",
        "invited_by_id": user["id"],
        "invited_by_name": user.get("name"),
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(days=7)).isoformat(),
    }
    await db.company_invites.insert_one(dict(invite_doc))

    invite_url = f"{mailer.public_base_url().rstrip('/')}/invite/{token}"
    await mailer.send_email(
        norm_email,
        f"You've been invited to join {comp_name} on EvalixAI",
        (
            f"Hello {invite_doc['name']},\n\n"
            f"{user.get('name')} invited you to join {comp_name} ({comp_id}) as {raw_role} on EvalixAI.\n\n"
            f"Accept your invitation here:\n{invite_url}\n\n"
            f"Invitation Token: {token}\n"
            "This invitation expires in 7 days."
        ),
    )
    await auth_service.log_activity(
        db, user["id"], "team_invite_sent", f"Invited {norm_email} as {raw_role} to {comp_id}"
    )
    return {"status": "ok", "invite": invite_doc, "invitation": invite_doc, "token": token, "invite_url": invite_url}


@router.get("/invites")
@router.get("/invitations")
async def list_company_invites(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """List pending and accepted team invitations for the company (FR-7.5)."""
    db = db_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner_or_admin(user)
    comp_id = comp_doc["company_id"]
    rows = [
        inv
        async for inv in db.company_invites.find({"company_id": comp_id}, {"_id": 0}).sort("created_at", -1)
    ]
    return {"invites": rows, "invitations": rows, "total": len(rows)}


@router.delete("/invites/{invite_id}")
@router.delete("/invitations/{invite_id}")
async def revoke_company_invite(invite_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Revoke a pending team invitation (FR-7.5)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    user, comp_doc = await _current_recruiter_and_company(db, claims)
    _require_owner_or_admin(user)
    comp_id = comp_doc["company_id"]
    res = await db.company_invites.delete_one(
        {"company_id": comp_id, "$or": [{"id": invite_id}, {"invite_id": invite_id}, {"token": invite_id}]}
    )
    if res.deleted_count == 0:
        raise ApiError(404, "Invitation not found")
    return {"status": "ok", "revoked": invite_id}

