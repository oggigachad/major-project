"""Candidate endpoints: list (search / stage / sort), shortlist toggle and
the server-owned stage state machine (advance / reject / restore)."""

from datetime import datetime, timezone
import hashlib
import os
import re
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse as Resp
from pydantic import BaseModel, Field

from app.services.evalix_screening.extractor import extract_resume_text
from app.services.evalix_screening.profile_parser import parse_job_profile, parse_resume_profile
from app.services.evalix_screening.matcher import match_candidate_to_job
from app.services.evalix_screening.llm_screener import screen_candidate_llm
from app.services.screen_service import upsert_candidate_vector, screen_single_candidate

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.core.access import is_candidate, owns_candidate
from app.core.config import get_settings
from app.core.guards import ApiError, origin_allowed
from app.core.rate_limit import parse_rule, rate_limit
from app.core.tenancy import (
    assert_can_mutate,
    assert_candidate_in_company,
    assert_job_in_company,
    resolve_candidate_company,
    staff_company,
)
from app.db.mongo import user_public
from app.schemas.requests import (
    ApplyIn,
    BatchStageActionIn,
    CandidateCreateIn,
    CandidateProfileUpdateIn,
    CandidateStagePatchIn,
    ShortlistIn,
    StageActionIn,
)
from app.serializers import serialize_candidate
from app.services import auth_service, mailer
from app.services.pipeline import notify_recruiters, publish_candidate, utcnow
from app.services.stats_service import get_stats, invalidate_stats_cache

settings = get_settings()
router = APIRouter(prefix="/candidates", tags=["candidates"])

STAGES = ["screening", "assessment", "interview", "offer", "hired", "rejected"]
SORTS = ["match", "composite", "recent", "name"]
FLOW = ["SCREENING", "ASSESSMENT", "INTERVIEW", "OFFER", "HIRED"]


def _require_recruiter(claims: Dict[str, Any]) -> None:
    if (claims.get("role") or "").upper() == "CANDIDATE":
        raise ApiError(403, "Recruiter access required")



async def _send_stage_transition_email(
    db, candidate: Dict[str, Any], new_stage: str, company_name: str = "EvalixAI"
) -> None:
    """Email candidate on stage transition (advance, reject, offer, hired, restore — FR-6.4)."""
    cand_email = (candidate.get("email") or "").strip()
    if not cand_email:
        return
    st_upper = (new_stage or "").upper()
    cand_name = candidate.get("name") or "Candidate"
    role_title = candidate.get("role") or "the position"
    comp = candidate.get("company_name") or company_name or "EvalixAI"

    if st_upper == "REJECTED":
        subject = f"Update on your application for {role_title} at {comp}"
        body = (
            f"Hello {cand_name},\n\n"
            f"Thank you for interviewing for the {role_title} position at {comp}. "
            "After careful review, we have decided not to move forward with your application at this stage.\n\n"
            f"Best regards,\n{comp} Hiring Team"
        )
    elif st_upper == "OFFER":
        subject = f"Congratulations! Offer stage for {role_title} at {comp}"
        body = (
            f"Hello {cand_name},\n\n"
            f"We are pleased to inform you that your application for {role_title} at {comp} has advanced to the Offer stage!\n\n"
            f"Best regards,\n{comp} Hiring Team"
        )
    elif st_upper == "HIRED":
        subject = f"Welcome aboard! You have been hired for {role_title} at {comp}"
        body = (
            f"Hello {cand_name},\n\n"
            f"Congratulations! Your status for {role_title} at {comp} has been updated to Hired.\n\n"
            f"Best regards,\n{comp} Hiring Team"
        )
    else:
        subject = f"Your application for {role_title} advanced to {st_upper.title()}"
        body = (
            f"Hello {cand_name},\n\n"
            f"Good news! Your application for {role_title} at {comp} has moved to the {st_upper.title()} stage.\n\n"
            f"Best regards,\n{comp} Hiring Team"
        )

    try:
        await mailer.send_email(cand_email, subject, body)
    except Exception:
        pass


@router.get("")
async def list_candidates(
    request: Request,
    search: str = Query(default="", max_length=120),
    stage: str = Query(default="all"),
    sort: str = Query(default="match"),
    job_id: str = Query(default="", max_length=80),
    min_score: int = Query(default=0, ge=0, le=100),
    min_experience: Optional[float] = Query(default=None, ge=0, le=60),
    max_experience: Optional[float] = Query(default=None, ge=0, le=60),
    experience: Optional[float] = Query(default=None, ge=0, le=60),
    skill: str = Query(default="", max_length=60),
    location: str = Query(default="", max_length=80),
    scope: str = Query(default="personal", max_length=20),
    page: int = Query(default=1, ge=1),
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    claims: Dict[str, Any] = Depends(get_payload),
):
    _require_recruiter(claims)
    db = db_from(request)

    if sort not in SORTS:
        raise ApiError(400, f"Invalid sort. Use one of {', '.join(SORTS)}")
    if stage != "all" and stage not in STAGES:
        raise ApiError(400, f"Invalid stage. Use one of {', '.join(STAGES)}")

    query: Dict[str, Any] = {}
    clauses: list = []

    staff = await staff_company(db, claims)
    user_id = staff["user_id"]
    comp_id = staff["company_id"]

    if str(scope).lower() == "company":
        # Company Data scope: all candidates belonging to the recruiter's company (strictly by company_id)
        comp_or: list = [{"company_id": comp_id}]
        company_job_slugs = [
            j["slug"] async for j in db.jobs.find({"company_id": comp_id}, {"slug": 1})
        ]
        if company_job_slugs:
            comp_or.append({"job_id": {"$in": company_job_slugs}})
        clauses.append({"$or": comp_or})
    else:
        # Personal scope (default): strictly only candidates created by this recruiter or applying to this recruiter's personal jobs within their company!
        personal_job_slugs = [
            j["slug"] async for j in db.jobs.find({"created_by_id": user_id, "company_id": comp_id}, {"slug": 1})
        ]
        personal_or: list = [
            {"created_by_id": user_id, "company_id": comp_id},
            {"created_by": user_id, "company_id": comp_id},
        ]
        if personal_job_slugs:
            personal_or.append({"job_id": {"$in": personal_job_slugs}})
        clauses.append({"$or": personal_or})

    if stage != "all":
        query["stage"] = stage.upper()
    if job_id:
        job_doc = await db.jobs.find_one({"slug": job_id})
        await assert_job_in_company(db, job_doc, claims)
        query["job_id"] = job_id
    if min_score:
        query["match"] = {"$gte": min_score}
    eff_min_exp = min_experience if min_experience is not None else experience
    if eff_min_exp is not None:
        clauses.append({"parsed_profile.years_experience": {"$gte": float(eff_min_exp)}})
    if max_experience is not None:
        clauses.append({"parsed_profile.years_experience": {"$lte": float(max_experience)}})
    if search.strip():
        rx = re.compile(re.escape(search.strip()), re.IGNORECASE)
        clauses.append({"$or": [{"name": rx}, {"role": rx}, {"email": rx}]})
    if skill.strip():
        clauses.append({"matched": re.compile(f"^{re.escape(skill.strip())}$", re.IGNORECASE)})
    if location.strip():
        clauses.append({"location": re.compile(re.escape(location.strip()), re.IGNORECASE)})
    if clauses:
        query["$and"] = clauses

    order = (
        [("composite_score", -1), ("match", -1)] if sort == "composite"
        else [("match", -1)] if sort == "match"
        else [("created_at", -1)] if sort == "recent"
        else [("name", 1)]
    )

    if limit is not None:
        total = await db.candidates.count_documents(query)
        cursor = db.candidates.find(query).sort(order).skip((page - 1) * limit).limit(limit)
        rows = [d async for d in cursor]
        return {
            "candidates": [serialize_candidate(r) for r in rows],
            "total": total,
            "page": page,
            "pageSize": limit,
        }

    rows = [d async for d in db.candidates.find(query).sort(order)]

    return {"candidates": [serialize_candidate(r) for r in rows], "total": len(rows)}


async def _own_candidate(db, claims: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The signed-in candidate's most recent active record: linked by account, else by email."""
    cand = await db.candidates.find_one(
        {"user_id": claims.get("sub")},
        sort=[("updated_at", -1), ("created_at", -1)],
    )
    if cand:
        return cand
    email = str(claims.get("email") or "").strip().lower()
    cand = (
        await db.candidates.find_one(
            {"email": email},
            sort=[("updated_at", -1), ("created_at", -1)],
        )
        if email
        else None
    )
    if cand and not cand.get("user_id"):
        await db.candidates.update_one({"slug": cand["slug"]}, {"$set": {"user_id": claims["sub"]}})
        cand["user_id"] = claims["sub"]
    return cand


@router.get("/profile/me")
async def get_my_candidate_profile(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """The signed-in candidate's application, with the links issued for them."""
    db = db_from(request)
    redis = redis_from(request)
    user_doc = await db.users.find_one({"id": claims["sub"]})
    user_info = user_public(user_doc)
    cand = await _own_candidate(db, claims)
    if not cand:
        return {
            "candidate": None,
            "screening": None,
            "user": user_info,
            "assessment": None,
            "assessment_id": None,
            "assessment_status": None,
            "interview": None,
            "interview_session_id": None,
            "interview_status": None,
            "interview_feedback_shared": True,
        }

    cand_stage = str(cand.get("stage") or "").upper()
    if cand_stage != "REJECTED" and (
        cand_stage in ("ASSESSMENT", "INTERVIEW", "OFFER", "HIRED")
        or int(cand.get("match") or 0) >= 50
        or int(cand.get("resume_score") or 0) >= 50
    ):
        try:
            from app.api.v1.assessments import ensure_candidate_assessment
            await ensure_candidate_assessment(db, redis, cand)
        except Exception:
            pass
    if cand_stage != "REJECTED" and (
        cand_stage in ("INTERVIEW", "OFFER", "HIRED")
        or int(cand.get("assessment_score") or 0) >= 50
    ):
        try:
            from app.api.v1.interviews import ensure_candidate_interview
            await ensure_candidate_interview(db, redis, cand)
        except Exception:
            pass

    screening = await db.screening_results.find_one({"candidate_id": cand.get("slug")})
    if screening:
        screening.pop("_id", None)

    active_assessment = await db.assessments.find_one(
        {"candidate_id": cand.get("slug"), "status": {"$in": ["SCHEDULED", "IN_PROGRESS"]}},
        sort=[("created_at", -1)],
        projection={"_id": 0, "assessment_id": 1, "status": 1, "expires_at": 1, "time_limit_minutes": 1, "proctoring_enabled": 1, "score": 1, "total_score": 1, "format": 1},
    )
    latest_assessment = await db.assessments.find_one(
        {"candidate_id": cand.get("slug")},
        sort=[("created_at", -1)],
        projection={"_id": 0, "assessment_id": 1, "status": 1, "expires_at": 1, "time_limit_minutes": 1, "proctoring_enabled": 1, "score": 1, "total_score": 1, "format": 1},
    )
    assessment = active_assessment or latest_assessment

    active_interview = await db.interview_sessions.find_one(
        {"candidate_id": cand.get("slug"), "status": {"$in": ["READY", "IN_PROGRESS"]}},
        sort=[("created_at", -1)],
        projection={"_id": 0, "session_id": 1, "status": 1, "modality": 1},
    )
    latest_interview = await db.interview_sessions.find_one(
        {"candidate_id": cand.get("slug")},
        sort=[("created_at", -1)],
        projection={"_id": 0, "session_id": 1, "status": 1, "modality": 1},
    )
    interview = active_interview or latest_interview

    shares_feedback = True
    done = await db.interview_sessions.find_one(
        {"candidate_id": cand.get("slug"), "status": "COMPLETED"}, sort=[("created_at", -1)]
    )
    if done:
        shares_feedback = bool((done.get("config") or {}).get("share_feedback", True))

    serialized = serialize_candidate(cand)
    if not shares_feedback:
        serialized["interview"] = None
        serialized["interviewScorecard"] = None
    return {
        "candidate": serialized,
        "screening": screening,
        "user": user_info,
        "assessment": assessment,
        "assessment_id": assessment.get("assessment_id") if assessment else None,
        "assessment_status": assessment.get("status") if assessment else None,
        "interview": interview,
        "interview_session_id": interview.get("session_id") if interview else None,
        "interview_status": interview.get("status") if interview else None,
        "interview_feedback_shared": shares_feedback,
    }


@router.patch("/profile/me")
async def update_my_candidate_profile(
    body: CandidateProfileUpdateIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """The candidate updates their contact information, skills, and resume."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    if not is_candidate(claims):
        raise ApiError(403, "Only candidate accounts can update applicant profile")
    db = db_from(request)
    redis = redis_from(request)

    user = await db.users.find_one({"id": claims["sub"]})
    if not user:
        raise ApiError(401, "Account no longer exists")

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        return {"status": "ok"}

    now = utcnow()
    updates["updated_at"] = now
    await db.users.update_one({"id": user["id"]}, {"$set": updates})

    cand = await _own_candidate(db, claims)
    ser_cand = None
    if cand:
        cand_updates: Dict[str, Any] = {"updated_at": now}
        if "name" in updates:
            cand_updates["name"] = updates["name"]
        if "phone" in updates:
            cand_updates["phone"] = updates["phone"]
        if "location" in updates:
            cand_updates["location"] = updates["location"]
        resume_newly_attached = False
        if "resume_url" in updates and updates["resume_url"]:
            # Once a resume is submitted for an application, it is locked for all time
            # and must NOT be overwritten when the user changes their profile resume.
            if not cand.get("resume_url") and not cand.get("resume_locked"):
                cand_updates["resume_url"] = updates["resume_url"]
                cand_updates["resume_locked"] = True
                resume_newly_attached = True
        if "skills" in updates:
            new_skills = [s.strip() for s in str(updates["skills"]).split(",") if s.strip()]
            cand_updates["matched"] = new_skills
        if "experience" in updates or "education" in updates:
            exp = updates.get("experience", user.get("experience") or "")
            edu = updates.get("education", user.get("education") or "")
            cand_updates["summary"] = f"{exp} {edu}".strip()

        await db.candidates.update_one({"slug": cand["slug"]}, {"$set": cand_updates})

        if resume_newly_attached:
            job_id = cand.get("job_id")
            if job_id:
                job_doc = await db.jobs.find_one({"slug": job_id})
                if job_doc:
                    try:
                        latest_cand = await db.candidates.find_one({"slug": cand["slug"]})
                        scr_res = await screen_single_candidate(
                            db,
                            getattr(request.app.state, "qdrant", None),
                            job_doc,
                            latest_cand or {**cand, **cand_updates},
                            minio_client=getattr(request.app.state, "minio", None),
                        )
                        if scr_res.get("status") == "rejected":
                            cand_comp = (await resolve_candidate_company(db, latest_cand or cand)).get("company_id", "")
                            await notify_recruiters(
                                db,
                                cand_comp,
                                "Resume Rejected",
                                f"{cand.get('name', 'Candidate')} uploaded an invalid document: {scr_res.get('reasoning')}",
                                tone="amber",
                            )
                    except Exception as exc:
                        log.warning("Screening on resume upload failed: %s", exc)
        ser_cand = await publish_candidate(db, redis, cand["slug"], stage_event=False)
        cand_comp_id = (await resolve_candidate_company(db, cand)).get("company_id", "")
        if ser_cand and cand_comp_id:
            ser_cand["company_id"] = cand_comp_id
        await broadcast_ws_event("candidate:updated", ser_cand)
        await notify_recruiters(
            db,
            cand_comp_id,
            "Profile Updated",
            f"{cand.get('name', 'Candidate')} updated their profile and skills.",
            tone="ink",
        )

    updated_user = await db.users.find_one({"id": user["id"]})
    return {
        "status": "ok",
        "user": user_public(updated_user),
        "candidate": ser_cand,
    }


@router.post("/profile/me/withdraw")
async def withdraw_application(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """The candidate withdraws their application (SRS FR-6.9)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    if not is_candidate(claims):
        raise ApiError(403, "Only candidates can withdraw an application")
    db = db_from(request)
    redis = redis_from(request)
    cand = await _own_candidate(db, claims)
    if not cand:
        raise ApiError(404, "No active application found")
    if cand.get("withdrawn"):
        raise ApiError(409, "This application was already withdrawn")
    now = utcnow()
    await db.candidates.update_one(
        {"slug": cand["slug"]},
        {
            "$set": {
                "withdrawn": True,
                "withdrawn_at": now,
                "previous_stage": cand.get("stage"),
                "stage": "REJECTED",
                "updated_at": now,
            }
        },
    )
    await db.assessments.update_many(
        {"candidate_id": cand["slug"], "status": "SCHEDULED"}, {"$set": {"status": "EXPIRED", "updated_at": now}}
    )
    await db.interview_sessions.update_many(
        {"candidate_id": cand["slug"], "status": "READY"}, {"$set": {"status": "EXPIRED", "updated_at": now}}
    )
    await auth_service.log_activity(db, claims["sub"], "application_withdrawn", f"{cand.get('name')} withdrew their application")
    await publish_candidate(db, redis, cand["slug"])
    cand_comp_id = (await resolve_candidate_company(db, cand)).get("company_id", "")
    await notify_recruiters(db, cand_comp_id, "Application withdrawn", f"{cand.get('name')} withdrew their application.", tone="amber")
    return {"status": "ok"}


@router.get("/{slug}")
async def get_candidate_detail(slug: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Fetch individual candidate details along with full AI screening history."""
    db = db_from(request)
    candidate = await db.candidates.find_one({"slug": slug})
    if not candidate and len(slug) == 24:
        try:
            from bson import ObjectId
            candidate = await db.candidates.find_one({"_id": ObjectId(slug)})
        except Exception:
            pass
    if not candidate:
        raise ApiError(404, "Candidate not found")

    cross_filter: Dict[str, Any] = {"email": candidate.get("email"), "slug": {"$ne": candidate["slug"]}}
    if is_candidate(claims):
        if not owns_candidate(candidate, claims):
            raise ApiError(403, "This candidate record belongs to another account")
    else:
        staff = await assert_candidate_in_company(db, candidate, claims)
        comp_id = staff["company_id"]
        company_job_slugs = [j["slug"] async for j in db.jobs.find({"company_id": comp_id}, {"slug": 1})]
        comp_or: list = [{"company_id": comp_id}]
        if company_job_slugs:
            comp_or.append({"job_id": {"$in": company_job_slugs}})
        cross_filter = {"$and": [cross_filter, {"$or": comp_or}]}

    screening = await db.screening_results.find_one({"candidate_id": candidate["slug"]})
    if screening:
        screening.pop("_id", None)

    # Cross-job candidate deduplication & application history strictly within the caller's company (FR-1.10)
    cross_apps_cursor = db.candidates.find(
        cross_filter,
        {"_id": 0, "slug": 1, "role": 1, "job_id": 1, "stage": 1, "match": 1, "created_at": 1}
    )
    cross_applications = [c async for c in cross_apps_cursor]

    notes_cursor = db.candidate_notes.find(
        {"candidate_id": candidate["slug"]}, {"_id": 0}
    ).sort("created_at", -1)
    notes = [n async for n in notes_cursor]

    return {
        "candidate": {
            **serialize_candidate(candidate),
            "crossApplications": cross_applications,
            "notes": notes,
        },
        "screening": screening,
        "cross_applications": cross_applications,
        "notes": notes,
    }


class CandidateNoteIn(BaseModel):
    kind: str = Field(default="comment", max_length=30)  # "comment" | "scorecard"
    text: Optional[str] = Field(default="", max_length=4000)
    comment: Optional[str] = Field(default=None, max_length=4000)
    notes: Optional[str] = Field(default=None, max_length=4000)
    ratings: Optional[Dict[str, Any]] = None
    scores: Optional[Dict[str, Any]] = None
    overall_score: Optional[int] = Field(default=None, ge=0, le=100)
    score: Optional[int] = Field(default=None, ge=0, le=100)
    recommendation: Optional[str] = Field(default=None, max_length=120)
    verdict: Optional[str] = Field(default=None, max_length=120)


@router.get("/{slug}/notes")
@router.get("/{slug}/comments")
@router.get("/{slug}/scorecards")
async def list_candidate_notes(slug: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """List hiring-team comments and human scorecards for a candidate (FR-6.5)."""
    _require_recruiter(claims)
    db = db_from(request)
    cand = await db.candidates.find_one({"slug": slug})
    if not cand:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, cand, claims)
    rows = [
        n
        async for n in db.candidate_notes.find(
            {"candidate_id": cand["slug"], "company_id": staff["company_id"]}, {"_id": 0}
        ).sort("created_at", -1)
    ]
    return {"notes": rows, "comments": rows, "scorecards": [r for r in rows if r.get("kind") == "scorecard"], "total": len(rows)}


@router.post("/{slug}/notes", status_code=201)
@router.post("/{slug}/comments", status_code=201)
@router.post("/{slug}/scorecards", status_code=201)
async def add_candidate_note(
    slug: str,
    body: CandidateNoteIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Add a hiring-team comment or human evaluation scorecard on a candidate (FR-6.5)."""
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    cand = await db.candidates.find_one({"slug": slug})
    if not cand:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, cand, claims)
    author = await db.users.find_one({"id": staff["user_id"]}, {"name": 1, "email": 1, "org_role": 1}) or {}

    text_val = (body.text or body.comment or body.notes or "").strip()
    ratings_val = body.ratings or body.scores or {}
    rec_val = (body.recommendation or body.verdict or "").strip() or None
    score_val = body.overall_score if body.overall_score is not None else body.score
    kind_val = "scorecard" if (body.kind.lower() == "scorecard" or ratings_val or rec_val or score_val is not None or request.url.path.endswith("/scorecards")) else "comment"

    if not text_val and not ratings_val and rec_val is None and score_val is None:
        raise ApiError(422, "Provide comment text or scorecard ratings")

    now = utcnow()
    note_doc = {
        "id": f"note-{uuid.uuid4().hex[:8]}",
        "note_id": f"note-{uuid.uuid4().hex[:8]}",
        "candidate_id": cand["slug"],
        "company_id": staff["company_id"],
        "author_id": staff["user_id"],
        "author_name": author.get("name") or claims.get("name") or "Hiring Team Member",
        "author_email": author.get("email") or claims.get("email") or "",
        "author_role": staff.get("org_role") or "RECRUITER",
        "kind": kind_val,
        "text": text_val,
        "comment": text_val,
        "ratings": ratings_val,
        "overall_score": score_val,
        "recommendation": rec_val,
        "created_at": now.isoformat(),
    }
    await db.candidate_notes.insert_one(dict(note_doc))
    return {"status": "ok", "note": note_doc, "comment": note_doc, "scorecard": note_doc}


@router.delete("/{slug}")
async def erase_candidate(slug: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Right to erasure (SRS FR-7.8): remove the candidate and everything derived
    from them - assessments and evidence, interviews, screening results, the
    vector point and stored files. The audit entry keeps the reference only."""
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    cand = await db.candidates.find_one({"slug": slug})
    if not cand:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, cand, claims)
    assert_can_mutate(staff)

    minio = getattr(request.app.state, "minio", None)
    assessment_ids = [a["assessment_id"] async for a in db.assessments.find({"candidate_id": slug}, {"assessment_id": 1})]
    if minio is not None:
        from app.db.minio import EVIDENCE_BUCKET

        for aid in assessment_ids:
            try:
                for obj in minio.list_objects(EVIDENCE_BUCKET, prefix=f"evidence/{aid}/", recursive=True):
                    minio.remove_object(EVIDENCE_BUCKET, obj.object_name)
            except Exception:
                pass
        user = await db.users.find_one({"id": cand.get("user_id")}, {"resume_key": 1}) if cand.get("user_id") else None
        key = (user or {}).get("resume_key")
        if isinstance(key, str) and key and ".." not in key:
            try:
                minio.remove_object(settings.minio_bucket, key)
                await db.users.update_one({"id": cand["user_id"]}, {"$set": {"resume_key": None, "resume_url": None}})
            except Exception:
                pass

    qdrant = getattr(request.app.state, "qdrant", None)
    if qdrant is not None:
        try:
            from qdrant_client.http import models as qmodels

            from app.services.screen_service import point_id

            await qdrant.delete(
                collection_name=settings.qdrant_collection,
                points_selector=qmodels.PointIdsList(points=[point_id(slug)]),
            )
        except Exception:
            pass

    await db.assessments.delete_many({"candidate_id": slug})
    await db.interview_sessions.delete_many({"candidate_id": slug})
    await db.screening_results.delete_many({"candidate_id": slug})
    await db.score_audit.delete_many({"candidate_id": slug})
    await db.candidates.delete_one({"slug": slug})
    await auth_service.log_activity(db, claims["sub"], "candidate_erased", f"Candidate record {slug} erased on request")
    await invalidate_stats_cache(redis)
    await broadcast_ws_event(
        "candidate:deleted",
        {"id": slug, "candidate_id": slug, "email": cand.get("email"), "company_id": staff["company_id"]},
    )
    await broadcast_ws_event(
        "stats:updated",
        await get_stats(db, redis, force=True, user_id=str(claims["sub"]), company_id=staff["company_id"], scope="personal"),
    )
    return {"status": "ok", "erased": slug}


@router.post("/{slug}/screen")
async def screen_candidate_on_demand(
    slug: str,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Run full Evalix AI resume screening for this specific candidate against target job."""
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)

    limit, window = parse_rule("10/60")
    ok, _, retry_after = await rate_limit(redis, f"screen:{claims['sub']}", limit, window)
    if not ok:
        raise ApiError(429, "Too many screening requests. Please slow down.", retryAfter=retry_after)

    candidate = await db.candidates.find_one({"slug": slug})
    if not candidate and len(slug) == 24:
        try:
            from bson import ObjectId
            candidate = await db.candidates.find_one({"_id": ObjectId(slug)})
        except Exception:
            pass
    if not candidate:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, candidate, claims)

    job_id = candidate.get("job_id")
    job_doc = await db.jobs.find_one({"slug": job_id}) if job_id else None
    if not job_doc:
        raise ApiError(409, "Assign this candidate to a job before screening.", code="NO_JOB")
    await assert_job_in_company(db, job_doc, claims)

    if not candidate.get("resume_url") and not candidate.get("resume_text") and not candidate.get("summary") and not candidate.get("parsed_profile"):
        raise ApiError(400, "Candidate has not submitted a resume document yet.", code="NO_RESUME")

    qdrant = getattr(request.app.state, "qdrant", None)
    minio = getattr(request.app.state, "minio", None)
    result = await screen_single_candidate(db, qdrant, job_doc, candidate, minio_client=minio)

    if redis:
        await invalidate_stats_cache(redis)

    updated = await db.candidates.find_one({"slug": candidate["slug"]})
    ser_cand = serialize_candidate(updated)
    ser_cand["company_id"] = staff["company_id"]
    fresh_stats = await get_stats(
        db, redis, force=True, user_id=str(claims["sub"]), company_id=staff["company_id"], scope="personal"
    )

    # Real-time WebSocket broadcast to recruiter and candidate
    await broadcast_ws_event("candidate:updated", ser_cand)
    await broadcast_ws_event("stats:updated", fresh_stats)
    await broadcast_ws_event(
        "notification:new",
        {
            "id": f"notif-{uuid.uuid4().hex[:6]}",
            "company_id": staff["company_id"],
            "title": "Resume Screened (Evalix)",
            "message": f"{updated['name']} scored {result['overall_score']}% ({result.get('recommendation', 'good_match').replace('_', ' ').title()})",
            "time": "just now",
            "tone": "olive" if result["overall_score"] >= 75 else "amber",
        },
    )

    result.pop("_id", None)
    return {
        "candidate": ser_cand,
        "screening": result,
    }


@router.patch("/{slug}")
async def toggle_shortlist(slug: str, body: ShortlistIn, request: Request,
                           claims: Dict[str, Any] = Depends(get_payload)):
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)

    candidate = await db.candidates.find_one({"slug": slug})
    if not candidate and len(slug) == 24:
        try:
            from bson import ObjectId
            candidate = await db.candidates.find_one({"_id": ObjectId(slug)})
        except Exception:
            pass
    if not candidate:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, candidate, claims)
    assert_can_mutate(staff)

    await db.candidates.update_one(
        {"slug": candidate["slug"]}, {"$set": {"shortlisted": body.shortlisted}}
    )

    await invalidate_stats_cache(redis)
    updated = await db.candidates.find_one({"slug": candidate["slug"]})
    ser_cand = serialize_candidate(updated)
    ser_cand["company_id"] = staff["company_id"]
    fresh_stats = await get_stats(
        db, redis, force=True, user_id=str(claims["sub"]), company_id=staff["company_id"], scope="personal"
    )

    await broadcast_ws_event("candidate:updated", ser_cand)
    await broadcast_ws_event("stats:updated", fresh_stats)
    await broadcast_ws_event(
        "notification:new",
        {
            "id": f"notif-{uuid.uuid4().hex[:6]}",
            "company_id": staff["company_id"],
            "title": "Shortlist Updated",
            "message": f"{updated['name']} {'starred' if body.shortlisted else 'removed from shortlist'}",
            "time": "just now",
            "tone": "olive" if body.shortlisted else "ink",
        },
    )
    return {"candidate": ser_cand}


@router.post("/{slug}/stage")
async def stage_action(slug: str, body: StageActionIn, request: Request,
                       claims: Dict[str, Any] = Depends(get_payload)):
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)

    candidate = await db.candidates.find_one({"slug": slug})
    if not candidate and len(slug) == 24:
        try:
            from bson import ObjectId
            candidate = await db.candidates.find_one({"_id": ObjectId(slug)})
        except Exception:
            pass
    if not candidate:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, candidate, claims)
    assert_can_mutate(staff)
    cand_slug = candidate["slug"]

    stage = candidate.get("stage", "SCREENING")
    detail_from = f"{candidate['name']}: {stage}"

    if body.action == "advance":
        if stage == "REJECTED":
            raise ApiError(409, "Candidate was rejected — restore them first")
        try:
            idx = FLOW.index(stage)
        except ValueError:
            idx = -1
        if idx == -1 or idx == len(FLOW) - 1:
            raise ApiError(409, f"Candidate is already {stage.lower()}")
        next_stage = FLOW[idx + 1]
        await db.candidates.update_one(
            {"slug": cand_slug},
            {"$set": {"stage": next_stage, "updated_at": utcnow(), "previous_stage": None}},
        )
        await auth_service.log_activity(
            db, claims["sub"], "stage_change", f"{detail_from} → {next_stage}"
        )
        notif_title = f"{candidate['name']} Advanced"
        notif_msg = f"Moved to {next_stage.title()} stage"
        notif_tone = "olive"

    elif body.action == "reject":
        if stage == "REJECTED":
            raise ApiError(409, "Candidate is already rejected")
        await db.candidates.update_one(
            {"slug": cand_slug},
            {"$set": {"stage": "REJECTED", "previous_stage": stage, "updated_at": utcnow()}},
        )
        await auth_service.log_activity(
            db, claims["sub"], "stage_change", f"{detail_from} → REJECTED"
        )
        notif_title = f"{candidate['name']} Rejected"
        notif_msg = "Moved to Rejected stage"
        notif_tone = "amber"

    else:  # restore (undo reject)
        if stage != "REJECTED":
            raise ApiError(409, "Only rejected candidates can be restored")
        restored_stage = candidate.get("previous_stage") or "SCREENING"
        await db.candidates.update_one(
            {"slug": cand_slug},
            {"$set": {"stage": restored_stage, "previous_stage": None, "updated_at": utcnow()}},
        )
        await auth_service.log_activity(
            db, claims["sub"], "stage_change", f"{detail_from} → {restored_stage}"
        )
        notif_title = f"{candidate['name']} Restored"
        notif_msg = f"Restored back to {restored_stage.title()}"
        notif_tone = "olive"

    await invalidate_stats_cache(redis)
    updated = await db.candidates.find_one({"slug": cand_slug})
    if updated:
        new_st = str(updated.get("stage") or "").upper()
        await _send_stage_transition_email(db, updated, new_st)
        if new_st == "ASSESSMENT":
            try:
                from app.api.v1.assessments import ensure_candidate_assessment
                await ensure_candidate_assessment(db, redis, updated, created_by=claims["sub"])
            except Exception:
                pass
        elif new_st == "INTERVIEW":
            try:
                from app.api.v1.interviews import ensure_candidate_interview
                await ensure_candidate_interview(db, redis, updated, created_by=claims["sub"])
            except Exception:
                pass
        updated = await db.candidates.find_one({"slug": cand_slug}) or updated

    ser_cand = serialize_candidate(updated)
    ser_cand["company_id"] = staff["company_id"]
    fresh_stats = await get_stats(
        db, redis, force=True, user_id=str(claims["sub"]), company_id=staff["company_id"], scope="personal"
    )

    await broadcast_ws_event("candidate:updated", ser_cand)
    await broadcast_ws_event("candidate:stage", ser_cand)
    await broadcast_ws_event("stats:updated", fresh_stats)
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
    return {"candidate": ser_cand}


@router.patch("/{slug}/stage")
async def patch_candidate_stage(
    slug: str,
    body: CandidateStagePatchIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Direct stage update conforming to SRS Table 3.2 PATCH /api/v1/candidates/{id}/stage."""
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)

    candidate = await db.candidates.find_one({"slug": slug})
    if not candidate and len(slug) == 24:
        try:
            from bson import ObjectId
            candidate = await db.candidates.find_one({"_id": ObjectId(slug)})
        except Exception:
            pass
    if not candidate:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, candidate, claims)
    assert_can_mutate(staff)

    new_stage = body.stage
    old_stage = candidate.get("stage", "SCREENING")

    await db.candidates.update_one(
        {"_id": candidate["_id"]},
        {"$set": {"stage": new_stage, "updated_at": utcnow()}},
    )
    await auth_service.log_activity(
        db, claims["sub"], "stage_change", f"{candidate.get('name')}: {old_stage} → {new_stage}"
    )

    await invalidate_stats_cache(redis)
    updated = await db.candidates.find_one({"_id": candidate["_id"]})
    if updated:
        await _send_stage_transition_email(db, updated, new_stage)
        if new_stage == "ASSESSMENT":
            try:
                from app.api.v1.assessments import ensure_candidate_assessment
                await ensure_candidate_assessment(db, redis, updated, created_by=claims["sub"])
            except Exception:
                pass
        elif new_stage == "INTERVIEW":
            try:
                from app.api.v1.interviews import ensure_candidate_interview
                await ensure_candidate_interview(db, redis, updated, created_by=claims["sub"])
            except Exception:
                pass
        updated = await db.candidates.find_one({"_id": candidate["_id"]}) or updated

    ser_cand = serialize_candidate(updated)
    ser_cand["company_id"] = staff["company_id"]
    fresh_stats = await get_stats(
        db, redis, force=True, user_id=str(claims["sub"]), company_id=staff["company_id"], scope="personal"
    )

    await broadcast_ws_event("candidate:updated", ser_cand)
    await broadcast_ws_event("candidate:stage", ser_cand)
    await broadcast_ws_event("stats:updated", fresh_stats)

    return {
        "candidate_id": str(candidate["_id"]),
        "new_stage": new_stage.lower(),
        "updated_at": updated.get("updated_at"),
        "candidate": ser_cand,
    }


@router.post("/batch-stage")
async def batch_stage_action(
    body: BatchStageActionIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Bulk stage transitions for multiple candidates (advance, reject, or restore)."""
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    staff = await staff_company(db, claims)
    now = utcnow()
    updated_count = 0
    updated_candidates = []

    for slug in body.slugs:
        candidate = await db.candidates.find_one({"slug": slug})
        if not candidate:
            continue
        await assert_candidate_in_company(db, candidate, claims)
        stage = candidate.get("stage", "SCREENING")

        if body.action == "advance":
            if stage == "REJECTED":
                continue
            try:
                idx = FLOW.index(stage)
            except ValueError:
                idx = -1
            if idx == -1 or idx == len(FLOW) - 1:
                continue
            next_stage = FLOW[idx + 1]
            await db.candidates.update_one(
                {"slug": slug},
                {"$set": {"stage": next_stage, "updated_at": now, "previous_stage": None}},
            )
            await auth_service.log_activity(
                db, claims["sub"], "stage_change", f"{candidate['name']}: {stage} → {next_stage} (bulk)"
            )
        elif body.action == "reject":
            if stage == "REJECTED":
                continue
            await db.candidates.update_one(
                {"slug": slug},
                {"$set": {"stage": "REJECTED", "previous_stage": stage, "updated_at": now}},
            )
            await auth_service.log_activity(
                db, claims["sub"], "stage_change", f"{candidate['name']}: {stage} → REJECTED (bulk)"
            )
        elif body.action == "restore":
            if stage != "REJECTED":
                continue
            restored = candidate.get("previous_stage") or "SCREENING"
            await db.candidates.update_one(
                {"slug": slug},
                {"$set": {"stage": restored, "previous_stage": None, "updated_at": now}},
            )
            await auth_service.log_activity(
                db, claims["sub"], "stage_change", f"{candidate['name']}: {stage} → {restored} (bulk)"
            )

        fresh = await db.candidates.find_one({"slug": slug})
        if fresh:
            ser = serialize_candidate(fresh)
            ser["company_id"] = staff["company_id"]
            updated_candidates.append(ser)
            await broadcast_ws_event("candidate:updated", ser)
            updated_count += 1

    if updated_count > 0:
        await invalidate_stats_cache(redis)
        fresh_stats = await get_stats(
            db, redis, force=True, user_id=str(claims["sub"]), company_id=staff["company_id"], scope="personal"
        )
        await broadcast_ws_event("stats:updated", fresh_stats)

    return {"status": "ok", "updated": updated_count, "candidates": updated_candidates}


async def _resolve_job(
    db, job_id: Optional[str], claims: Dict[str, Any]
) -> Dict[str, Any]:
    """A candidate always belongs to a real job inside the recruiter's company:
    the one named, else the recruiter's only open role in their company."""
    staff = await staff_company(db, claims)
    if job_id:
        job = await db.jobs.find_one({"slug": job_id})
        if not job:
            raise ApiError(404, "Job not found")
        await assert_job_in_company(db, job, claims)
        return job
    q: Dict[str, Any] = {
        "status": "OPEN",
        "created_by_id": staff["user_id"],
        "company_id": staff["company_id"],
    }
    open_jobs = [j async for j in db.jobs.find(q).limit(2)]
    if len(open_jobs) == 1:
        return open_jobs[0]
    raise ApiError(422, "Choose the job this candidate is applying for.", code="JOB_REQUIRED")


async def _ensure_not_duplicate(db, email: str, job_slug: str) -> None:
    """The same email cannot enter the same job pipeline twice (SRS FR-1.10)."""
    dup = await db.candidates.find_one({"email": email, "job_id": job_slug}, {"slug": 1})
    if dup:
        raise ApiError(409, "This candidate is already in the pipeline for that job.", code="DUPLICATE_APPLICATION")


async def _account_for(db, email: str) -> Optional[str]:
    user = await db.users.find_one({"email": email, "role": "CANDIDATE"}, {"id": 1})
    return user.get("id") if user else None


@router.post("", status_code=201)
async def create_candidate(body: CandidateCreateIn, request: Request,
                           claims: Dict[str, Any] = Depends(get_payload)):
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    now = utcnow()

    job = await _resolve_job(db, body.job_id, claims)
    email = body.email.strip().lower()
    await _ensure_not_duplicate(db, email, job["slug"])

    stage_upper = (body.stage or "screening").upper()
    if stage_upper not in FLOW and stage_upper != "REJECTED":
        stage_upper = "SCREENING"

    matched = [m.strip() for m in (body.matched or []) if m and m.strip()]
    missing = [m.strip() for m in (body.missing or []) if m and m.strip()]

    comp_id = str(job.get("company_id") or "").strip()
    slug = f"c-{uuid.uuid4().hex[:8]}"
    doc = {
        "slug": slug,
        "user_id": await _account_for(db, email),
        "created_by_id": str(claims["sub"]),
        "name": body.name.strip(),
        "email": email,
        "role": body.role.strip(),
        "job_id": job["slug"],
        "company_id": comp_id,
        "company_name": job.get("company_name") or "Evalix AI",
        "company_domain": job.get("company_domain") or "",
        "company_logo_url": job.get("company_logo_url") or "",
        "location": (body.location or "").strip(),
        "stage": stage_upper,
        "match": 0,
        "resume_score": 0,
        "assessment_score": 0,
        "interview_score": 0,
        "task_score": 0,
        "source": body.source or "Added by recruiter",
        "shortlisted": False,
        "summary": (body.summary or "").strip(),
        "matched": matched,
        "missing": missing,
        "assessment_sections": [],
        "interview": None,
        "task": None,
        "created_at": now,
        "updated_at": now,
    }
    await db.candidates.insert_one(doc)

    # Score the profile against the job only when there is something to score.
    if matched or doc["summary"]:
        qdrant = getattr(request.app.state, "qdrant", None)
        try:
            await screen_single_candidate(db, qdrant, job, doc)
        except Exception:
            pass

    await auth_service.log_activity(
        db, claims["sub"], "candidate_created", f"{doc['name']} added for {doc['role']}"
    )
    ser_cand = await publish_candidate(db, redis, slug, stage_event=False)
    await broadcast_ws_event("candidate:created", ser_cand)
    await notify_recruiters(db, comp_id, "New applicant", f"{doc['name']} was added for {doc['role']}.", tone="olive")
    return {"candidate": ser_cand}


@router.post("/apply", status_code=201)
async def apply_to_job(body: ApplyIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """A signed-in candidate applies to an open position (SRS FR-6.2)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    if not is_candidate(claims):
        raise ApiError(403, "Sign in with a candidate account to apply.")
    db = db_from(request)
    redis = redis_from(request)
    user = await db.users.find_one({"id": claims["sub"]})
    if not user:
        raise ApiError(401, "Account no longer exists")
    job = await db.jobs.find_one({"slug": body.job_id, "status": "OPEN"})
    if not job:
        raise ApiError(404, "This position is no longer open.")
    email = str(user.get("email") or "").lower()
    await _ensure_not_duplicate(db, email, job["slug"])

    now = utcnow()
    skills = [x.strip() for x in str(body.skills or user.get("skills") or "").split(",") if x.strip()]
    slug = f"c-{uuid.uuid4().hex[:8]}"
    chosen_resume = (body.resume_url or "").strip() or user.get("resume_url")
    has_resume = bool(chosen_resume)
    if body.resume_url and body.resume_url.strip():
        await db.users.update_one({"id": user["id"]}, {"$set": {"resume_url": body.resume_url.strip(), "updated_at": now}})
    doc = {
        "slug": slug,
        "user_id": user["id"],
        "created_by_id": job.get("created_by_id"),
        "name": user.get("name"),
        "email": email,
        "phone": user.get("phone"),
        "role": job["title"],
        "job_id": job["slug"],
        "company_id": str(job.get("company_id") or "").strip(),
        "company_name": job.get("company_name") or "Evalix AI",
        "company_domain": job.get("company_domain") or "",
        "company_logo_url": job.get("company_logo_url") or "",
        "location": user.get("location") or "",
        "stage": "SCREENING",
        "match": 0,
        "resume_score": 0,
        "assessment_score": 0,
        "interview_score": 0,
        "task_score": 0,
        "source": "Careers page",
        "shortlisted": False,
        "summary": (f"{user.get('experience') or ''} {user.get('education') or ''}".strip()) if has_resume else "No resume uploaded yet. Awaiting candidate submission.",
        "matched": skills if has_resume else [],
        "missing": [],
        "assessment_sections": [],
        "interview": None,
        "task": None,
        "profile_photo_url": user.get("profile_photo_url"),
        "resume_url": chosen_resume,
        "resume_locked": has_resume,
        "resume_submitted_at": now if has_resume else None,
        "created_at": now,
        "updated_at": now,
    }
    await db.candidates.insert_one(doc)
    if has_resume:
        try:
            await screen_single_candidate(
                db,
                getattr(request.app.state, "qdrant", None),
                job,
                doc,
                minio_client=getattr(request.app.state, "minio", None),
            )
        except Exception as exc:
            log.warning("Screening on apply failed: %s", exc)
    await auth_service.log_activity(db, user["id"], "candidate_applied", f"Applied to {job['title']}")
    ser = await publish_candidate(db, redis, slug, stage_event=False)
    await broadcast_ws_event("candidate:created", ser)
    await notify_recruiters(db, str(job.get("company_id") or "").strip(), "New application", f"{user.get('name')} applied for {job['title']}.", tone="olive")
    return {
        "candidate": ser,
        "candidate_id": ser.get("id") or slug,
        "stage": (ser.get("stage") or "applied").lower(),
    }


@router.post("/upload", status_code=201)
async def upload_candidate_resume(
    request: Request,
    file: UploadFile = File(...),
    job_id: Optional[str] = Form(None),
    name: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    role: Optional[str] = Form(None),
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Candidate Resume Upload & Automatic Screening (Steps 2, 4, 5, 10, 12, 13, 14).

    Validates file format (magic bytes for PDF/DOC/DOCX), extracts text,
    parses candidate profile, matches against target job, evaluates via Evalix LLM
    or deterministic engine, and persists candidate and screening result.
    """
    _require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    now = datetime.now(timezone.utc)

    # Validate recruiter workspace and target job BEFORE reading/processing foreign uploads
    target_job = await _resolve_job(db, job_id, claims)
    resolved_job_id = target_job["slug"]
    job_title = target_job["title"]
    job_comp_id = str(target_job.get("company_id") or "").strip()

    # 1. Read and validate file content (chunked read to prevent memory exhaustion)
    MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB cap
    chunks = []
    total_size = 0
    try:
        while True:
            chunk = await file.read(64 * 1024)
            if not chunk:
                break
            total_size += len(chunk)
            if total_size > MAX_UPLOAD_BYTES:
                raise ApiError(413, "Uploaded file exceeds the maximum size limit of 10MB")
            chunks.append(chunk)
        content = b"".join(chunks)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(400, f"Failed to read uploaded file: {exc}")

    if not content:
        raise ApiError(400, "Uploaded file is empty")

    filename = file.filename or "resume.pdf"
    try:
        raw_text, detected_fmt = extract_resume_text(filename, content)
    except ValueError as val_err:
        raise ApiError(400, str(val_err))
    except Exception as err:
        raise ApiError(400, f"Resume extraction error: {err}")

    # 2. Parse candidate profile
    cand_profile = parse_resume_profile(raw_text)

    # 4. Resolve candidate identity. Nothing is invented: if the resume does
    # not reveal a name and email, the recruiter is asked to supply them.
    cand_name = name.strip() if name and name.strip() else None
    cand_email = email.strip().lower() if email and email.strip() else None
    cand_role = role.strip() if role and role.strip() else job_title

    if not cand_name:
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        first_line = lines[0] if lines else ""
        if 2 <= len(first_line.split()) <= 4 and len(first_line) < 40 and not any(ch in first_line for ch in "@:/"):
            cand_name = first_line
    if not cand_name:
        raise ApiError(422, "We could not read the candidate's name from this resume. Enter it and upload again.", code="NAME_REQUIRED")

    if not cand_email:
        email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw_text)
        cand_email = email_match.group(0).lower() if email_match else None
    if not cand_email:
        raise ApiError(422, "We could not find an email address in this resume. Enter it and upload again.", code="EMAIL_REQUIRED")
    await _ensure_not_duplicate(db, cand_email, resolved_job_id)

    # 5. Run Evalix matching & screening against target job
    job_profile = parse_job_profile(target_job)

    matching = match_candidate_to_job(
        candidate_id="",
        job_id=resolved_job_id,
        candidate_profile=cand_profile,
        job_profile=job_profile,
        candidate_raw_text=raw_text,
        job_raw_text=f"{job_profile.get('title')} {job_profile.get('dept')}",
    )

    llm_eval = await screen_candidate_llm(
        matching_result=matching,
        candidate_profile=cand_profile,
        job_profile=job_profile,
        candidate_raw_text=raw_text,
        candidate_name=cand_name,
    )

    slug = f"c-{uuid.uuid4().hex[:8]}"
    matching["candidate_id"] = slug

    # FR-1.6: Content hash deduplication per company across different emails or jobs
    norm_resume_for_hash = re.sub(r"\s+", " ", raw_text.strip().lower())
    resume_hash = hashlib.sha256(norm_resume_for_hash.encode("utf-8")).hexdigest()
    prior_same_resume = await db.candidates.find_one(
        {"company_id": job_comp_id, "resume_hash": resume_hash},
        {"slug": 1, "email": 1, "name": 1, "job_id": 1},
    )
    duplicate_of = prior_same_resume["slug"] if prior_same_resume else None

    # D1: Persist uploaded resume file to local uploads directory & MinIO so re-screening never loses it
    safe_fname = re.sub(r"[^A-Za-z0-9._-]", "_", filename) or "resume.pdf"
    rel_key = f"resumes/{job_comp_id or 'org'}/{slug}-{safe_fname}"
    local_upload_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "uploads")
    )
    local_file_path = os.path.join(local_upload_root, rel_key)
    try:
        os.makedirs(os.path.dirname(local_file_path), exist_ok=True)
        with open(local_file_path, "wb") as out_f:
            out_f.write(content)
    except Exception:
        pass

    minio_client = getattr(request.app.state, "minio", None)
    if minio_client is not None:
        try:
            import io as _io
            minio_client.put_object(
                settings.minio_bucket,
                rel_key,
                _io.BytesIO(content),
                length=len(content),
                content_type=file.content_type or "application/pdf",
            )
        except Exception:
            pass
    stored_resume_url = f"/uploads/{rel_key}"

    # FR-6.3: Automatic stage progression when job.cutoffs.resume is satisfied
    initial_stage = "SCREENING"
    job_cutoffs = target_job.get("cutoffs") or {}
    if job_cutoffs.get("resume") is not None:
        try:
            rc_val = int(job_cutoffs["resume"])
            if matching["overall_score"] >= rc_val:
                initial_stage = "ASSESSMENT"
        except Exception:
            pass

    # 6. Build Candidate Document
    doc = {
        "slug": slug,
        "user_id": await _account_for(db, cand_email),
        "created_by_id": str(claims["sub"]),
        "name": cand_name,
        "email": cand_email,
        "phone": cand_profile.get("phone") if isinstance(cand_profile, dict) else None,
        "role": cand_role,
        "job_id": resolved_job_id,
        "company_id": job_comp_id,
        "company_name": target_job.get("company_name") or "Evalix AI",
        "company_domain": target_job.get("company_domain") or "",
        "company_logo_url": target_job.get("company_logo_url") or "",
        "location": (cand_profile.get("location") or "") if isinstance(cand_profile, dict) else "",
        "stage": initial_stage,
        "match": matching["overall_score"],
        "resume_score": llm_eval["score"],
        "assessment_score": 0,
        "interview_score": 0,
        "task_score": 0,
        "source": "Resume upload",
        "shortlisted": False,
        "summary": llm_eval["reasoning"],
        "matched": matching["matched_skills"],
        "unverified_skills": matching.get("unverified_skills", []),
        "missing": matching["missing_skills"],
        "parsed_profile": cand_profile,
        "resume_url": stored_resume_url,
        "resume_key": rel_key,
        "resume_text": raw_text[:100_000],
        "resume_hash": resume_hash,
        "duplicate_of": duplicate_of,
        "is_duplicate": bool(duplicate_of),
        "resume_locked": True,
        "assessment_sections": [],
        "interview": None,
        "task": None,
        "created_at": now,
        "updated_at": now,
    }

    await db.candidates.insert_one(doc)
    if initial_stage == "ASSESSMENT":
        await db.score_audit.insert_one({
            "candidate_id": slug,
            "kind": "auto_stage_move",
            "from_stage": "SCREENING",
            "to_stage": "ASSESSMENT",
            "score": matching["overall_score"],
            "cutoff": job_cutoffs.get("resume"),
            "at": now,
        })
        try:
            from app.api.v1.assessments import ensure_candidate_assessment
            await ensure_candidate_assessment(db, redis, doc, created_by=str(claims["sub"]))
        except Exception:
            pass

    # 7. Persist Screening Result (Step 8)
    screening_record = {
        "screening_id": f"scr-{uuid.uuid4().hex[:8]}",
        "candidate_id": slug,
        "job_id": resolved_job_id,
        "screening_version": "evalix-v1.0.0",
        "overall_score": matching["overall_score"],
        "screening_score": llm_eval["score"],
        "skill_score": matching["skill_score"],
        "experience_score": matching["experience_score"],
        "education_score": matching["education_score"],
        "semantic_score": matching["semantic_score"],
        "matched_skills": matching["matched_skills"],
        "unverified_skills": matching.get("unverified_skills", []),
        "missing_skills": matching["missing_skills"],
        "qualification_gaps": matching["qualification_gaps"],
        "recommendation": llm_eval["recommendation"],
        "reasoning": llm_eval["reasoning"],
        "strengths": llm_eval["strengths"],
        "concerns": llm_eval["concerns"],
        "missing_requirements": llm_eval["missing_requirements"],
        "duplicate_of": duplicate_of,
        "is_duplicate": bool(duplicate_of),
        "model_provider": llm_eval.get("provider", "evalix"),
        "screening_timestamp": now.isoformat(),
        "status": "completed",
        "created_at": now,
    }
    await db.screening_results.insert_one(screening_record)

    # Upsert vector in Qdrant if available
    qdrant = getattr(request.app.state, "qdrant", None)
    await upsert_candidate_vector(qdrant, doc)

    await auth_service.log_activity(
        db, claims["sub"], "resume_screened", f"{cand_name} screened for {cand_role} ({matching['overall_score']}%)"
    )
    ser_cand = await publish_candidate(db, redis, slug, stage_event=False)
    await broadcast_ws_event("candidate:created", ser_cand)
    await notify_recruiters(
        db,
        job_comp_id,
        "Resume screened",
        f"{cand_name} scored {matching['overall_score']}% ({llm_eval['recommendation'].replace('_', ' ').title()}).",
        tone="olive" if matching["overall_score"] >= 75 else "amber",
    )

    screening_record.pop("_id", None)
    return {
        "candidate": ser_cand,
        "screening": screening_record,
        "duplicate_of": duplicate_of,
        "is_duplicate": bool(duplicate_of),
        "format": detected_fmt,
    }

