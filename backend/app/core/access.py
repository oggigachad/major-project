"""Identity binding for candidate-facing links.

Every assessment and interview link is issued for exactly one candidate
record. The room only opens for the account that owns that record: the
account whose id is stored on the candidate, or - for candidates a recruiter
added before the person registered - the account registered with the same
email address. Anyone else receives a structured ACCOUNT_MISMATCH error that
carries a masked hint of the expected email so the UI can ask the visitor to
sign in with the right credentials.
"""

from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.guards import ApiError


def mask_email(email: Optional[str]) -> str:
    """j***@example.com - enough for a person to recognise their own address."""
    if not email or "@" not in email:
        return ""
    local, _, domain = email.partition("@")
    visible = local[:1]
    return f"{visible}{'*' * max(2, min(6, len(local) - 1))}@{domain}"


def role_of(claims: Optional[Dict[str, Any]]) -> str:
    return str((claims or {}).get("role") or "").upper()


def is_candidate(claims: Optional[Dict[str, Any]]) -> bool:
    return role_of(claims) == "CANDIDATE"


def require_recruiter(claims: Dict[str, Any]) -> None:
    if is_candidate(claims):
        raise ApiError(403, "Recruiter access required", code="RECRUITER_ONLY")


async def find_candidate(db: AsyncIOMotorDatabase, ident: str) -> Optional[Dict[str, Any]]:
    if not ident:
        return None
    return await db.candidates.find_one({"$or": [{"slug": ident}, {"id": ident}]})


def owns_candidate(cand: Dict[str, Any], claims: Dict[str, Any]) -> bool:
    sub = str(claims.get("sub") or "")
    cand_user = str(cand.get("user_id") or "")
    if cand_user and sub and cand_user == sub:
        return True
    # A record created by a recruiter has no user yet: match on email.
    if not cand_user:
        claim_email = str(claims.get("email") or "").strip().lower()
        cand_email = str(cand.get("email") or "").strip().lower()
        return bool(claim_email and claim_email == cand_email)
    return False


def _mismatch(cand: Dict[str, Any], action: str) -> ApiError:
    return ApiError(
        403,
        f"This {action.lower()} link was issued for a different account. "
        "Sign in with the credentials it was sent to.",
        code="ACCOUNT_MISMATCH",
        email_hint=mask_email(cand.get("email")),
    )


def _closed(action: str) -> ApiError:
    return ApiError(
        403,
        f"This application is closed. {action} access is no longer available.",
        code="CANDIDATE_REJECTED",
    )


async def authorize_candidate_view(
    db: AsyncIOMotorDatabase,
    cand: Dict[str, Any],
    claims: Optional[Dict[str, Any]],
    action: str = "Assessment",
) -> None:
    """Recruiters may read any record. Candidates only their own."""
    """Recruiters may read records within their company workspace. Candidates only their own."""
    if not claims:
        raise ApiError(401, "Sign in to continue", code="unauthenticated")
    if is_candidate(claims):
        if not owns_candidate(cand, claims):
            raise _mismatch(cand, action)
        await _backfill_user(db, cand, claims)
        if str(cand.get("stage") or "").upper() == "REJECTED":
            raise _closed(action)
    else:
        # Recruiter: verify multi-tenant organization boundary
        recruiter = await db.users.find_one({"id": claims.get("sub")}) or {}
        rec_comp_id = recruiter.get("company_id") or claims.get("company_id")
        rec_domain = recruiter.get("company_domain")
        cand_comp_id = cand.get("company_id")
        cand_domain = cand.get("company_domain")

        if not cand_comp_id and cand.get("job_id"):
            job = await db.jobs.find_one({"slug": cand["job_id"]})
            if job:
                cand_comp_id = job.get("company_id")
                cand_domain = job.get("company_domain")

        if rec_comp_id and cand_comp_id:
            if rec_comp_id != cand_comp_id and (not rec_domain or not cand_domain or rec_domain != cand_domain):
                raise ApiError(403, "Access denied: Candidate belongs to another company workspace", code="CROSS_TENANT_FORBIDDEN")


async def authorize_candidate_owner(
    db: AsyncIOMotorDatabase,
    cand: Dict[str, Any],
    claims: Optional[Dict[str, Any]],
    action: str = "Assessment",
) -> None:
    """Only the owning candidate account may act inside the room."""
    if not claims:
        raise ApiError(401, "Sign in to continue", code="unauthenticated")
    if not is_candidate(claims):
        raise ApiError(
            403,
            f"This {action.lower()} room is for the candidate. Recruiters review results from the dashboard.",
            code="RECRUITER_VIEW_ONLY",
        )
    if not owns_candidate(cand, claims):
        raise _mismatch(cand, action)
    await _backfill_user(db, cand, claims)
    if str(cand.get("stage") or "").upper() == "REJECTED":
        raise _closed(action)


async def _backfill_user(db: AsyncIOMotorDatabase, cand: Dict[str, Any], claims: Dict[str, Any]) -> None:
    """First time the registered account opens a recruiter-created record."""
    if cand.get("user_id") or not claims.get("sub"):
        return
    await db.candidates.update_one(
        {"slug": cand["slug"], "user_id": {"$in": [None, ""]}},
        {"$set": {"user_id": claims["sub"]}},
    )
    cand["user_id"] = claims["sub"]
