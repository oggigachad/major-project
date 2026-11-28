"""Multi-tenant workspace isolation helpers.

Every staff (Recruiter, Admin, Company Owner) action must execute strictly
within their company workspace boundary. Missing company identifiers on
either the caller or the target resource always fail closed (403).
"""

from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.access import is_candidate
from app.core.guards import ApiError


async def staff_company(db: AsyncIOMotorDatabase, claims: Dict[str, Any]) -> Dict[str, str]:
    """Load the signed-in staff user and return `{company_id, company_domain}`.
    Raises `ApiError(403, code="NO_COMPANY")` if the staff account has no company.
    """
    if not claims or not claims.get("sub"):
        raise ApiError(401, "Sign in to continue", code="unauthenticated")
    if is_candidate(claims):
        raise ApiError(403, "Recruiter access required", code="RECRUITER_ONLY")

    user = await db.users.find_one({"id": claims.get("sub")})
    if not user:
        raise ApiError(401, "Account no longer exists", code="unauthenticated")

    comp_id = str(user.get("company_id") or "").strip()
    comp_domain = str(user.get("company_domain") or "").strip().lower()

    if not comp_id:
        raise ApiError(
            403,
            "Your staff account is not linked to any company workspace.",
            code="NO_COMPANY",
        )

    return {
        "company_id": comp_id,
        "company_domain": comp_domain,
        "user_id": str(user.get("id") or claims.get("sub")),
        "org_role": str(user.get("org_role") or "RECRUITER").upper(),
    }


def _same_company(
    staff_comp_id: str,
    staff_domain: str,
    target_comp_id: str,
    target_domain: str,
) -> bool:
    if not staff_comp_id or not target_comp_id:
        return False
    if staff_comp_id == target_comp_id:
        return True
    if staff_domain and target_domain and staff_domain == target_domain:
        return True
    return False


async def resolve_candidate_company(
    db: AsyncIOMotorDatabase, cand: Dict[str, Any]
) -> Dict[str, str]:
    """Resolve `{company_id, company_domain}` for a candidate via its own fields or its job."""
    comp_id = str(cand.get("company_id") or "").strip()
    comp_domain = str(cand.get("company_domain") or "").strip().lower()

    if not comp_id and cand.get("job_id"):
        job = await db.jobs.find_one({"slug": cand["job_id"]})
        if job:
            comp_id = str(job.get("company_id") or "").strip()
            comp_domain = str(job.get("company_domain") or "").strip().lower()

    return {"company_id": comp_id, "company_domain": comp_domain}


async def assert_job_in_company(
    db: AsyncIOMotorDatabase, job: Optional[Dict[str, Any]], claims: Dict[str, Any]
) -> Dict[str, str]:
    """Ensure `job` belongs to the signed-in staff user's company.
    Raises `NO_COMPANY` if the caller has no company, or `CROSS_TENANT_FORBIDDEN`
    when the job's company is missing or belongs to another workspace.
    """
    staff = await staff_company(db, claims)
    if not job:
        raise ApiError(404, "Job not found", code="NOT_FOUND")

    job_comp_id = str(job.get("company_id") or "").strip()
    job_domain = str(job.get("company_domain") or "").strip().lower()

    if not _same_company(staff["company_id"], staff["company_domain"], job_comp_id, job_domain):
        raise ApiError(
            403,
            "Access denied: Job belongs to another company workspace",
            code="CROSS_TENANT_FORBIDDEN",
        )
    return staff


async def assert_candidate_in_company(
    db: AsyncIOMotorDatabase, cand: Optional[Dict[str, Any]], claims: Dict[str, Any]
) -> Dict[str, str]:
    """Ensure `cand` belongs to the signed-in staff user's company.
    Resolves candidate's company via its own `company_id` or its job;
    raises `CROSS_TENANT_FORBIDDEN` on mismatch or when either side is unknown.
    """
    staff = await staff_company(db, claims)
    if not cand:
        raise ApiError(404, "Candidate not found", code="NOT_FOUND")

    cand_comp = await resolve_candidate_company(db, cand)
    if not _same_company(
        staff["company_id"],
        staff["company_domain"],
        cand_comp["company_id"],
        cand_comp["company_domain"],
    ):
        raise ApiError(
            403,
            "Access denied: Candidate belongs to another company workspace",
            code="CROSS_TENANT_FORBIDDEN",
        )
    return staff
