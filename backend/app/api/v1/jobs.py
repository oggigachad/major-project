"""Job requisitions: create, edit, publish/pause/close, public listing and
the AI screening run (SRS FR-1.1, FR-6.1, FR-6.2)."""

import secrets
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.core.access import require_recruiter
from app.core.config import get_settings
from app.core.guards import ApiError, origin_allowed
from app.core.tenancy import assert_job_in_company, staff_company
from app.schemas.requests import JobCreateIn, JobUpdateIn
from app.serializers import serialize_job
from app.services import auth_service, screen_service
from app.services.composite import normalise_weights
from app.services.pipeline import notify_recruiters, utcnow
from app.services.stats_service import get_stats, invalidate_stats_cache, job_pipelines

settings = get_settings()
router = APIRouter(prefix="/jobs", tags=["jobs"])

PUBLIC_FIELDS = ("slug", "title", "dept", "location", "employment_type", "description", "required_skills", "min_experience_years")


def _clean_skills(skills: Any) -> list:
    seen, out = set(), []
    for s in skills or []:
        s = str(s).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out[:30]


async def _with_pipeline(db, rows: list) -> list:
    pipelines = await job_pipelines(db)
    out = []
    for r in rows:
        r = dict(r)
        r["pipeline"] = pipelines.get(r.get("slug"), [0, 0, 0, 0, 0])
        out.append(serialize_job(r))
    return out


# ---- public career listing (no sign-in) ----

@router.get("/public")
async def public_jobs(request: Request, company_id: Optional[str] = None):
    db = db_from(request)
    query: Dict[str, Any] = {"status": "OPEN"}
    if company_id:
        query["company_id"] = company_id
    rows = [d async for d in db.jobs.find(query).sort("created_at", -1).limit(100)]
    jobs = []
    for r in rows:
        jobs.append(
            {
                "id": r["slug"],
                "title": r.get("title"),
                "dept": r.get("dept"),
                "location": r.get("location"),
                "type": r.get("employment_type"),
                "companyId": r.get("company_id") or "comp-evalix",
                "companyName": r.get("company_name") or "Evalix AI",
                "description": r.get("description") or "",
                "requiredSkills": r.get("required_skills") or [],
                "minExperience": r.get("min_experience_years"),
            }
        )
    return {"jobs": jobs, "total": len(jobs)}


@router.get("/public/{slug}")
async def public_job_detail(slug: str, request: Request):
    db = db_from(request)
    job = await db.jobs.find_one({"slug": slug, "status": "OPEN"})
    if not job:
        raise ApiError(404, "Job not found or no longer open")
    return {
        "job": {
            "id": job["slug"],
            "title": job.get("title"),
            "dept": job.get("dept"),
            "location": job.get("location"),
            "type": job.get("employment_type"),
            "companyId": job.get("company_id") or "comp-evalix",
            "companyName": job.get("company_name") or "Evalix AI",
            "description": job.get("description") or "",
            "requiredSkills": job.get("required_skills") or [],
            "minExperience": job.get("min_experience_years"),
        }
    }


@router.get("")
async def list_jobs(
    request: Request,
    scope: str = "personal",
    claims: Dict[str, Any] = Depends(get_payload),
):
    require_recruiter(claims)
    db = db_from(request)
    staff = await staff_company(db, claims)
    user_id = staff["user_id"]
    comp_id = staff["company_id"]
    comp_domain = staff["company_domain"]

    query: Dict[str, Any] = {}
    if str(scope).lower() == "company":
        or_clauses = [{"company_id": comp_id}]
        if comp_domain:
            or_clauses.append({"company_domain": comp_domain})
        query["$or"] = or_clauses
    else:
        # Personal scope: only jobs created by this recruiter within their company
        query["created_by_id"] = user_id
        query["company_id"] = comp_id

    rows = [d async for d in db.jobs.find(query).sort([("created_at", -1)])]
    jobs = await _with_pipeline(db, rows)
    return {"jobs": jobs, "total": len(jobs)}




@router.post("", status_code=201)
async def create_job(body: JobCreateIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    now = utcnow()

    staff = await staff_company(db, claims)
    recruiter = await db.users.find_one({"id": staff["user_id"]}) or {}
    comp_domain = staff["company_domain"]
    comp_id = staff["company_id"]
    if body.company_id and body.company_id.strip() != comp_id:
        raise ApiError(
            403,
            "Cannot create a job under another company workspace",
            code="CROSS_TENANT_FORBIDDEN",
        )
    comp_name = body.company_name or recruiter.get("company_name") or "Evalix AI"

    doc = {
        "slug": f"j-{secrets.token_hex(4)}",
        "title": body.title,
        "dept": body.dept,
        "location": body.location,
        "employment_type": body.type,
        "company_id": comp_id,
        "company_name": comp_name,
        "company_domain": comp_domain,
        "company_description": recruiter.get("company_description") or "",
        "company_logo_url": recruiter.get("company_logo_url") or "",
        "description": (body.description or "").strip(),
        "required_skills": _clean_skills(body.required_skills),
        "min_experience_years": body.min_experience_years,
        "weights": normalise_weights(body.weights),
        "cutoffs": body.cutoffs or {},
        "status": "OPEN",
        "created_by_id": claims["sub"],
        "created_at": now,
        "updated_at": now,
    }
    await db.jobs.insert_one(doc)
    await auth_service.log_activity(db, claims["sub"], "job_created", f"{doc['title']} ({doc['dept']})")
    await invalidate_stats_cache(redis)

    ser_job = (await _with_pipeline(db, [doc]))[0]
    await broadcast_ws_event("job:created", ser_job)
    await broadcast_ws_event(
        "stats:updated",
        await get_stats(db, redis, force=True, user_id=str(claims["sub"]), company_id=comp_id, scope="personal"),
    )
    await notify_recruiters(db, comp_id, "Job published", f"{doc['title']} ({doc['dept']}) is open for applications.", tone="olive")
    return {
        "job": ser_job,
        "job_id": ser_job.get("id", str(doc.get("_id", doc["slug"]))),
        "slug": doc["slug"],
        "status": ser_job.get("status", "open"),
    }


@router.patch("/{slug}")
async def update_job(slug: str, body: JobUpdateIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Edit a requisition, change its status, or archive it (status = closed)."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    job = await db.jobs.find_one({"slug": slug})
    if not job:
        raise ApiError(404, "Job not found")
    staff = await assert_job_in_company(db, job, claims)

    changes: Dict[str, Any] = {}
    data = body.model_dump(exclude_unset=True)
    mapping = {"type": "employment_type", "status": "status"}
    for key, value in data.items():
        if key == "required_skills":
            changes["required_skills"] = _clean_skills(value)
        elif key == "weights":
            changes["weights"] = normalise_weights(value)
        elif key == "company_id" and value:
            if str(value).strip() != staff["company_id"]:
                raise ApiError(403, "Cannot reassign job to another company", code="CROSS_TENANT_FORBIDDEN")
            changes["company_id"] = staff["company_id"]
        elif key == "company_name" and value:
            changes["company_name"] = value
        elif key == "status":
            changes["status"] = str(value).upper()
        elif key in mapping:
            changes[mapping[key]] = value
        elif value is not None or key in ("description",):
            changes[key] = value
    if not changes:
        return {"job": (await _with_pipeline(db, [job]))[0]}
    changes["updated_at"] = utcnow()
    await db.jobs.update_one({"slug": slug}, {"$set": changes})
    await auth_service.log_activity(db, claims["sub"], "job_updated", f"{job.get('title')}: {', '.join(k for k in changes if k != 'updated_at')}")
    await invalidate_stats_cache(redis)
    fresh = await db.jobs.find_one({"slug": slug})
    ser_job = (await _with_pipeline(db, [fresh]))[0]
    await broadcast_ws_event("job:updated", ser_job)
    await broadcast_ws_event(
        "stats:updated",
        await get_stats(
            db,
            redis,
            force=True,
            user_id=str(claims["sub"]),
            company_id=staff["company_id"],
            scope="personal",
        ),
    )
    return {
        "job": ser_job,
        "job_id": ser_job.get("id", str(fresh.get("_id", fresh["slug"]))),
        "slug": fresh["slug"],
        "status": ser_job.get("status", "open"),
    }


@router.post("/{slug}/screen")
async def screen_job(slug: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Rank this job's applicants with the screening pipeline."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    job = await db.jobs.find_one({"slug": slug})
    if not job:
        raise ApiError(404, "Job not found")
    staff = await assert_job_in_company(db, job, claims)

    qdrant = getattr(request.app.state, "qdrant", None)
    results = await screen_service.screen_job(db, qdrant, job, limit=10)
    await notify_recruiters(db, staff["company_id"], "Screening finished", f"Ranking generated for {job['title']}.", tone="olive")
    return results


@router.get("/{slug}/screen")
async def get_screened_job(slug: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Stored ranking for a job. Reading never re-runs the model."""
    require_recruiter(claims)
    db = db_from(request)
    job = await db.jobs.find_one({"slug": slug})
    if not job:
        raise ApiError(404, "Job not found")
    await assert_job_in_company(db, job, claims)
    rows = [r async for r in db.screening_results.find({"job_id": slug}, {"_id": 0}).sort("screening_score", -1).limit(50)]
    return {"job_id": slug, "candidates": rows}
