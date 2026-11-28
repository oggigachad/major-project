"""Evalix AI Screening API Endpoints (Step 7).

Endpoints:
- POST /api/v1/screening/resume/{candidate_id}
- POST /api/v1/screening/job/{job_id}
- POST /api/v1/screening/{job_id}/{candidate_id}
- GET /api/v1/screening/{job_id}/candidates
- GET /api/v1/screening/{job_id}/candidate/{candidate_id}
- POST /api/v1/screening/{job_id}/run
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.core.access import is_candidate, owns_candidate, require_recruiter
from app.core.guards import ApiError, origin_allowed
from app.core.tenancy import assert_candidate_in_company, assert_job_in_company
from app.serializers import serialize_candidate
from app.services import screen_service
from app.services.evalix_screening.profile_parser import parse_job_profile, parse_resume_profile
from app.services.evalix_screening.ranker import rank_screened_candidates
from app.services.stats_service import get_stats, invalidate_stats_cache

router = APIRouter(prefix="/screening", tags=["screening"])


class ResumeQueryIn(BaseModel):
    question: str


@router.post("/resume/{candidate_id}")
async def parse_candidate_resume(
    candidate_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Extract and parse structured candidate profile from resume/text."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db: AsyncIOMotorDatabase = db_from(request)
    candidate = await db.candidates.find_one({"slug": candidate_id})
    if not candidate:
        raise ApiError(404, "Candidate not found")
    await assert_candidate_in_company(db, candidate, claims)

    text = screen_service.candidate_text(candidate)
    profile = parse_resume_profile(text)

    # Merge skills into candidate doc
    all_skills = sorted(list(set((candidate.get("matched") or []) + profile["skills"])))
    await db.candidates.update_one(
        {"slug": candidate_id},
        {"$set": {"matched": all_skills, "parsed_profile": profile}},
    )

    return {
        "candidate_id": candidate_id,
        "profile": profile,
        "skills": all_skills,
    }


@router.post("/job/{job_id}")
async def parse_job_description(
    job_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Extract structured screening criteria from a job posting."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db: AsyncIOMotorDatabase = db_from(request)
    job = await db.jobs.find_one({"slug": job_id})
    if not job:
        raise ApiError(404, "Job not found")
    await assert_job_in_company(db, job, claims)

    profile = parse_job_profile(job)
    await db.jobs.update_one(
        {"slug": job_id},
        {"$set": {"screening_profile": profile}},
    )

    return {
        "job_id": job_id,
        "screening_profile": profile,
    }


@router.post("/{job_id}/{candidate_id}")
async def screen_candidate(
    job_id: str,
    candidate_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Run full Evalix screening for a single candidate against a job."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db: AsyncIOMotorDatabase = db_from(request)
    job = await db.jobs.find_one({"slug": job_id})
    if not job:
        raise ApiError(404, "Job not found")
    staff = await assert_job_in_company(db, job, claims)

    candidate = await db.candidates.find_one({"slug": candidate_id})
    if not candidate:
        raise ApiError(404, "Candidate not found")
    await assert_candidate_in_company(db, candidate, claims)

    qdrant = getattr(request.app.state, "qdrant", None)
    result = await screen_service.screen_single_candidate(db, qdrant, job, candidate)

    # Clean MongoDB _id before returning
    result.pop("_id", None)

    # Fetch updated candidate and broadcast to authorized company clients
    redis = redis_from(request)
    if redis:
        await invalidate_stats_cache(redis)
    updated_cand = await db.candidates.find_one({"slug": candidate_id})
    ser_cand = serialize_candidate(updated_cand) if updated_cand else None
    fresh_stats = await get_stats(
        db, redis, force=True, user_id=staff["user_id"], company_id=staff["company_id"], scope="personal"
    )

    if ser_cand:
        ser_cand["company_id"] = staff["company_id"]
        await broadcast_ws_event("candidate:updated", ser_cand)
    await broadcast_ws_event("stats:updated", fresh_stats)

    is_rejected = result.get("status") == "rejected" or not result.get("is_valid_resume", True)
    notif_title = "Document Rejected" if is_rejected else "Resume Screened (Evalix RAG)"
    notif_msg = (
        f"{candidate['name']} uploaded an invalid document: {result.get('reasoning')}"
        if is_rejected
        else f"{candidate['name']} scored {result['overall_score']}% for {job['title']}"
    )
    notif_tone = "amber" if is_rejected else ("olive" if result["overall_score"] >= 75 else "amber")

    await broadcast_ws_event(
        "notification:new",
        {
            "id": f"notif-{uuid.uuid4().hex[:6]}",
            "company_id": staff["company_id"],
            "title": notif_title,
            "message": notif_msg,
            "time": "just now",
            "tone": notif_tone,
        },
    )

    return result


@router.post("/query/{candidate_id}")
async def query_candidate_resume(
    candidate_id: str,
    body: ResumeQueryIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Semantic question answering on candidate resume using Qdrant top 3-5 chunks and Claude Haiku."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db: AsyncIOMotorDatabase = db_from(request)
    candidate = await db.candidates.find_one({"slug": candidate_id})
    if not candidate:
        raise ApiError(404, "Candidate not found")
    await assert_candidate_in_company(db, candidate, claims)

    qdrant = getattr(request.app.state, "qdrant", None)
    from app.services.evalix_screening.rag_service import answer_candidate_query_with_rag
    res = await answer_candidate_query_with_rag(
        candidate_id=candidate_id,
        user_question=body.question,
        qdrant=qdrant,
    )
    return {
        "candidate_id": candidate_id,
        "question": body.question,
        **res,
    }


@router.get("/{job_id}/candidates")
async def get_screened_candidates(
    job_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Retrieve all screened candidates for a job, ranked."""
    require_recruiter(claims)
    db: AsyncIOMotorDatabase = db_from(request)
    job = await db.jobs.find_one({"slug": job_id})
    if not job:
        raise ApiError(404, "Job not found")
    await assert_job_in_company(db, job, claims)

    cursor = db.screening_results.find({"job_id": job_id})
    raw_results = [r async for r in cursor]

    for r in raw_results:
        r.pop("_id", None)

    ranked = rank_screened_candidates(job_id=job_id, screened_items=raw_results)
    return ranked


@router.get("/{job_id}/candidate/{candidate_id}")
async def get_candidate_screening_detail(
    job_id: str,
    candidate_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Retrieve full screening breakdown for a specific candidate and job."""
    db: AsyncIOMotorDatabase = db_from(request)
    candidate = await db.candidates.find_one({"slug": candidate_id})
    if not candidate:
        raise ApiError(404, "Candidate not found")
    if is_candidate(claims):
        if not owns_candidate(candidate, claims):
            raise ApiError(403, "This candidate record belongs to another account")
    else:
        await assert_candidate_in_company(db, candidate, claims)
        job_check = await db.jobs.find_one({"slug": job_id})
        if job_check:
            await assert_job_in_company(db, job_check, claims)

    result = await db.screening_results.find_one(
        {"job_id": job_id, "candidate_id": candidate_id}
    )
    if not result:
        # If not yet screened, run it on demand
        job = await db.jobs.find_one({"slug": job_id})
        if not job:
            raise ApiError(404, "Job not found")
        if not is_candidate(claims):
            await assert_job_in_company(db, job, claims)
        qdrant = getattr(request.app.state, "qdrant", None)
        result = await screen_service.screen_single_candidate(db, qdrant, job, candidate)

    result.pop("_id", None)
    return result


@router.post("/{job_id}/run")
async def run_screening_batch(
    job_id: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Run full screening batch across all candidates for a job."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db: AsyncIOMotorDatabase = db_from(request)
    job = await db.jobs.find_one({"slug": job_id})
    if not job:
        raise ApiError(404, "Job not found")
    staff = await assert_job_in_company(db, job, claims)

    qdrant = getattr(request.app.state, "qdrant", None)
    screening_output = await screen_service.screen_job(db, qdrant, job, limit=20)

    redis = redis_from(request)
    if redis:
        await invalidate_stats_cache(redis)
    fresh_stats = await get_stats(
        db, redis, force=True, user_id=staff["user_id"], company_id=staff["company_id"], scope="personal"
    )
    await broadcast_ws_event("stats:updated", fresh_stats)

    await broadcast_ws_event(
        "notification:new",
        {
            "id": f"notif-{uuid.uuid4().hex[:6]}",
            "company_id": staff["company_id"],
            "title": "Batch Screening Complete",
            "message": f"Screened {len(screening_output.get('candidates', []))} candidates for {job['title']}",
            "time": "just now",
            "tone": "olive",
        },
    )

    return {
        "job_id": job_id,
        "status": "completed",
        "engine": screening_output.get("engine"),
        "candidates": screening_output.get("candidates", []),
    }
