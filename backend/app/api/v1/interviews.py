"""Conversational interviews (SRS section 4.3).

An interview is created by a recruiter for one candidate and the link only
opens for that candidate's account. The server keeps the transcript and the
question pointer, so refreshing the page or reconnecting resumes exactly
where the candidate stopped instead of restarting.
"""

import asyncio
import logging
import secrets
from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.core.access import (
    authorize_candidate_owner,
    authorize_candidate_view,
    find_candidate,
    is_candidate,
    mask_email,
    require_recruiter,
)
from app.core.config import get_settings
from app.core.guards import ApiError, origin_allowed
from app.core.rate_limit import parse_rule, rate_limit
from app.core.tenancy import (
    assert_candidate_in_company,
    resolve_candidate_company,
    staff_company,
)
from app.services import auth_service, mailer
from app.services.evalix_interview import (
    build_questions,
    evaluate_interview_transcript,
    generate_followup,
    public_question,
    redact_pii,
)
from app.services.pipeline import as_utc, email_recruiter, notify_recruiters, publish_candidate, utcnow

log = logging.getLogger("evalix.interviews")
settings = get_settings()
router = APIRouter(prefix="/interviews", tags=["interviews"])

OPEN_STATES = ("READY", "IN_PROGRESS")
MODALITIES = ("text", "audio", "video")


class LinkIn(BaseModel):
    candidate_id: str = Field(min_length=1, max_length=80)
    retake: bool = False
    round_type: str = Field(default="technical", max_length=30)
    interviewer_mode: str = Field(default="ai", max_length=30)


class RespondIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class WebRTCSignalIn(BaseModel):
    peer_id: Optional[str] = None
    role: Optional[str] = None
    jitsi_room: Optional[str] = None
    question_text: Optional[str] = None
    human_score: Optional[int] = None
    human_notes: Optional[str] = None


class RecordingIn(BaseModel):
    recording_url: str = Field(min_length=1, max_length=1000)


# ------------------------------ helpers ------------------------------

async def _recruiter_prefs(db: AsyncIOMotorDatabase, user_id: str) -> Dict[str, Any]:
    doc = await db.settings.find_one({"user_id": user_id}) or {}
    depth = doc.get("interview_depth", "deep")
    base = settings.interview_default_questions
    count = {"standard": max(2, base - 2), "deep": base, "comprehensive": base + 3}.get(depth, base)
    modality = doc.get("interview_modality", "video")
    return {
        "question_count": count,
        "modality": modality if modality in MODALITIES else "video",
        "share_feedback": bool(doc.get("interview_share_feedback", True)),
        "question_seconds": settings.interview_question_seconds,
    }


async def _assessment_gate(db: AsyncIOMotorDatabase, cand: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """None when the candidate may interview; otherwise what is still outstanding."""
    if str(cand.get("stage") or "").upper() in ("INTERVIEW", "OFFER", "HIRED"):
        return None
    passed = await db.assessments.find_one(
        {"candidate_id": cand["slug"], "$or": [{"outcome": "PASSED"}, {"status": "PASSED"}]}, {"_id": 1}
    )
    if passed:
        return None
    pending = await db.assessments.find_one(
        {"candidate_id": cand["slug"], "status": {"$in": ["SCHEDULED", "IN_PROGRESS"]}},
        sort=[("created_at", -1)],
        projection={"assessment_id": 1},
    )
    return {"assessment_id": pending.get("assessment_id") if pending else None}


def _seconds_left(session: Dict[str, Any]) -> Optional[int]:
    started = as_utc(session.get("question_started_at"))
    if not started or session.get("status") != "IN_PROGRESS" or session.get("all_answered"):
        return None
    idx = int(session.get("current_question_index") or 0)
    questions = session.get("questions") or []
    if idx >= len(questions):
        return None
    base = int((session.get("config") or {}).get("question_seconds", settings.interview_question_seconds))
    allowed = base * (5 if questions[idx].get("question_type") == "coding" else 1)
    return max(0, allowed - int((utcnow() - started).total_seconds()))


def _transcript_view(session: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {k: m.get(k) for k in ("id", "role", "content", "timestamp", "question_index")}
        for m in session.get("transcript") or []
    ]


def _candidate_view(session: Dict[str, Any]) -> Dict[str, Any]:
    cfg = session.get("config") or {}
    questions = session.get("questions") or []
    idx = int(session.get("current_question_index") or 0)
    view = {
        "session_id": session["session_id"],
        "candidate_name": session.get("candidate_name"),
        "role_title": session.get("role_title"),
        "status": session["status"],
        "modality": cfg.get("modality", "video"),
        "round_type": session.get("round_type") or cfg.get("round_type") or "technical",
        "interviewer_mode": session.get("interviewer_mode") or cfg.get("interviewer_mode") or "ai",
        "jitsi_room": session.get("jitsi_room") or f"EvalixAI-{session['session_id']}",
        "recruiter_peer_id": session.get("recruiter_peer_id"),
        "candidate_peer_id": session.get("candidate_peer_id"),
        "recording_url": session.get("recording_url"),
        "proctor_strikes": int(session.get("proctor_strikes") or 0),
        "question_seconds": cfg.get("question_seconds"),
        "total_questions": len(questions),
        "current_question_index": idx,
        "all_answered": bool(session.get("all_answered")),
        "question": public_question(questions[idx]) if idx < len(questions) and session["status"] == "IN_PROGRESS" else None,
        "seconds_left": _seconds_left(session),
        "retry_available": session["status"] == "IN_PROGRESS" and idx not in (session.get("retries") or []),
        "transcript": _transcript_view(session),
        "started_at": session.get("started_at"),
        "ended_at": session.get("ended_at"),
    }
    if session["status"] == "COMPLETED":
        view["feedback_shared"] = bool(cfg.get("share_feedback", True))
        if cfg.get("share_feedback", True):
            view["scorecard"] = session.get("scorecard")
    return view


async def ensure_candidate_interview(
    db: AsyncIOMotorDatabase,
    redis: Any,
    cand: Dict[str, Any],
    created_by: str = "system",
) -> Optional[Dict[str, Any]]:
    """Automatically provision an AI interview session for a candidate in the INTERVIEW stage if none exists."""
    if not cand or not cand.get("slug") or not cand.get("email"):
        return None
    if str(cand.get("stage") or "").upper() == "REJECTED":
        return None

    existing = await db.interview_sessions.find_one(
        {"candidate_id": cand["slug"], "status": {"$in": ["READY", "IN_PROGRESS", "COMPLETED"]}},
        sort=[("created_at", -1)],
    )
    if existing:
        if existing["status"] == "READY":
            existing = await _expire_if_unused(db, existing)
        if existing["status"] in ("READY", "IN_PROGRESS", "COMPLETED"):
            return existing

    job = await db.jobs.find_one({"slug": cand.get("job_id")}) if cand.get("job_id") else None
    owner_id = created_by if created_by != "system" else (job or {}).get("created_by_id") or "system"
    prefs = await _recruiter_prefs(db, owner_id)
    role_title = cand.get("role") or (job or {}).get("title") or "Software Engineer"
    profile_text = " ".join(
        [
            str(cand.get("summary") or ""),
            ", ".join(cand.get("matched") or []),
            str((cand.get("parsed_profile") or {}).get("skills") or ""),
        ]
    )
    questions = await build_questions(role_title, job, profile_text, prefs["question_count"])

    now = utcnow()
    cand_comp = str(cand.get("company_id") or (job or {}).get("company_id") or "").strip()
    session_id = f"int-{secrets.token_hex(8)}"
    doc = {
        "session_id": session_id,
        "candidate_id": cand["slug"],
        "company_id": cand_comp,
        "candidate_name": cand.get("name"),
        "invited_email": str(cand["email"]).lower(),
        "role_title": role_title,
        "job_id": cand.get("job_id"),
        "created_by": owner_id,
        "status": "READY",
        "config": {
            "modality": prefs["modality"],
            "share_feedback": prefs["share_feedback"],
            "question_seconds": prefs["question_seconds"],
        },
        "current_question_index": 0,
        "questions": questions,
        "transcript": [],
        "retries": [],
        "all_answered": False,
        "created_at": now,
        "updated_at": now,
        "expires_at": now + timedelta(days=settings.assessment_link_valid_days),
        "started_at": None,
        "question_started_at": None,
        "ended_at": None,
        "retake_of": None,
    }
    await db.interview_sessions.insert_one(doc)
    await db.candidates.update_one({"slug": cand["slug"]}, {"$set": {"updated_at": now}})
    await publish_candidate(db, redis, cand["slug"])
    await broadcast_ws_event(
        "interview:assigned",
        _event(doc, cand, company_id=cand_comp, role_title=role_title, modality=prefs["modality"], path=f"/interview/{session_id}"),
    )
    return doc


def _event(session: Dict[str, Any], cand: Dict[str, Any], **extra: Any) -> Dict[str, Any]:
    comp_id = str(
        extra.pop("company_id", None)
        or session.get("company_id")
        or cand.get("company_id")
        or ""
    ).strip()
    return {
        "session_id": session["session_id"],
        "id": cand.get("slug"),
        "candidate_id": cand.get("slug"),
        "company_id": comp_id,
        "user_id": cand.get("user_id"),
        "email": cand.get("email"),
        "candidate_name": cand.get("name"),
        "status": session["status"],
        **extra,
    }


async def _load(
    db: AsyncIOMotorDatabase, session_id: str, claims: Dict[str, Any], *, owner: bool
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    session = await db.interview_sessions.find_one({"session_id": session_id})
    if not session:
        raise ApiError(404, "Interview not found", code="NOT_FOUND")
    cand = await find_candidate(db, session.get("candidate_id", ""))
    if not cand:
        raise ApiError(404, "The candidate for this interview no longer exists", code="NOT_FOUND")
    if owner:
        await authorize_candidate_owner(db, cand, claims, "Interview")
    else:
        await authorize_candidate_view(db, cand, claims, "Interview")
    return session, cand


async def _expire_if_unused(db: AsyncIOMotorDatabase, session: Dict[str, Any]) -> Dict[str, Any]:
    if session["status"] == "READY":
        expires = as_utc(session.get("expires_at"))
        if expires and expires < utcnow():
            await db.interview_sessions.update_one(
                {"session_id": session["session_id"], "status": "READY"}, {"$set": {"status": "EXPIRED"}}
            )
            session["status"] = "EXPIRED"
    return session


# ------------------------------ recruiter ------------------------------

@router.get("")
async def list_interviews(
    request: Request,
    status: str = "all",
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
    if status and status.lower() != "all":
        query["status"] = status.upper()

    if str(scope).lower() == "company":
        comp_or: list = [{"company_id": comp_id}]
        company_job_slugs = [
            j["slug"] async for j in db.jobs.find({"company_id": comp_id}, {"slug": 1})
        ]
        if company_job_slugs:
            comp_or.append({"job_id": {"$in": company_job_slugs}})
        company_cand_slugs = [
            c["slug"] async for c in db.candidates.find({"$or": comp_or}, {"slug": 1})
        ]
        query["candidate_id"] = {"$in": company_cand_slugs}
    else:
        # Personal scope: only interviews created by this recruiter or for their personal candidates within their company
        personal_job_slugs = [
            j["slug"] async for j in db.jobs.find({"created_by_id": user_id, "company_id": comp_id}, {"slug": 1})
        ]
        cand_or: list = [
            {"created_by_id": user_id, "company_id": comp_id},
            {"created_by": user_id, "company_id": comp_id},
        ]
        if personal_job_slugs:
            cand_or.append({"job_id": {"$in": personal_job_slugs}})
        personal_cand_slugs = [
            c["slug"] async for c in db.candidates.find({"$or": cand_or}, {"slug": 1})
        ]
        query["$or"] = [
            {"created_by": user_id, "candidate_id": {"$in": personal_cand_slugs}}
            if personal_cand_slugs
            else {"created_by": user_id, "company_id": comp_id},
            {"candidate_id": {"$in": personal_cand_slugs}},
        ]

    sessions = [s async for s in db.interview_sessions.find(query).sort("created_at", -1).limit(500)]
    slugs = list({s.get("candidate_id") for s in sessions if s.get("candidate_id")})
    stages = {
        c["slug"]: str(c.get("stage") or "screening").lower()
        async for c in db.candidates.find({"slug": {"$in": slugs}}, {"slug": 1, "stage": 1})
    }
    out = []
    for s in sessions:
        s.pop("_id", None)
        if s.get("scorecard") and not s.get("evaluation"):
            s["evaluation"] = _evaluation(s["scorecard"])
        s["candidate_stage"] = stages.get(s.get("candidate_id"), "screening")
        s["transcript"] = _transcript_view(s)
        out.append(s)
    return {"interviews": out, "total": len(out)}


@router.post("/links", status_code=201)
async def issue_link(body: LinkIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Create the interview for a candidate; the link opens only for their account."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)

    cand = await find_candidate(db, body.candidate_id)
    if not cand:
        raise ApiError(404, "Candidate not found")
    staff = await assert_candidate_in_company(db, cand, claims)
    if str(cand.get("stage") or "").upper() == "REJECTED":
        raise ApiError(409, "This candidate was rejected. Restore them before scheduling an interview.")
    if not cand.get("email"):
        raise ApiError(409, "This candidate has no email address, so the link cannot be bound to an account.")

    gate = await _assessment_gate(db, cand)
    if gate is not None:
        raise ApiError(
            409,
            "The candidate has not passed the assessment yet. Advance them manually to override.",
            code="ASSESSMENT_PENDING",
        )

    round_type = (body.round_type or "technical").strip().lower()
    if round_type not in ("technical", "hr"):
        round_type = "technical"
    interviewer_mode = (body.interviewer_mode or "ai").strip().lower()
    if interviewer_mode not in ("ai", "human_peerjs", "human_jitsi"):
        interviewer_mode = "ai"

    existing = await db.interview_sessions.find_one(
        {"candidate_id": cand["slug"], "round_type": round_type, "status": {"$in": list(OPEN_STATES)}}, sort=[("created_at", -1)]
    )
    if existing:
        existing = await _expire_if_unused(db, existing)
    if existing and existing["status"] in OPEN_STATES and not body.retake:
        return {
            "session": _summary(existing),
            "path": f"/interview/{existing['session_id']}",
            "email_hint": mask_email(cand.get("email")),
            "reused": True,
        }

    previous = await db.interview_sessions.find_one(
        {"candidate_id": cand["slug"], "round_type": round_type, "status": "COMPLETED"}, sort=[("created_at", -1)]
    )
    if previous and not body.retake:
        raise ApiError(
            409,
            "This candidate already completed this interview round. A retake needs your explicit authorisation.",
            code="RETAKE_REQUIRES_AUTHORIZATION",
        )

    prefs = await _recruiter_prefs(db, claims["sub"])
    job = await db.jobs.find_one({"slug": cand.get("job_id")}) if cand.get("job_id") else None
    role_title = cand.get("role") or (job or {}).get("title") or "this role"
    profile_text = " ".join(
        [str(cand.get("summary") or ""), ", ".join(cand.get("matched") or []), str((cand.get("parsed_profile") or {}).get("skills") or "")]
    )
    questions = await build_questions(role_title, job, profile_text, prefs["question_count"], round_type=round_type)

    now = utcnow()
    session_id = f"int-{secrets.token_hex(8)}"
    doc = {
        "session_id": session_id,
        "candidate_id": cand["slug"],
        "company_id": staff["company_id"],
        "candidate_name": cand.get("name"),
        "invited_email": str(cand["email"]).lower(),
        "role_title": f"{role_title} (HR Round)" if round_type == "hr" and "hr" not in role_title.lower() else role_title,
        "round_type": round_type,
        "interviewer_mode": interviewer_mode,
        "jitsi_room": f"EvalixAI-Live-{session_id}",
        "recruiter_peer_id": None,
        "candidate_peer_id": None,
        "recording_url": None,
        "job_id": cand.get("job_id"),
        "created_by": claims["sub"],
        "status": "READY",
        "config": {
            "modality": prefs["modality"],
            "share_feedback": prefs["share_feedback"],
            "question_seconds": prefs["question_seconds"],
            "round_type": round_type,
            "interviewer_mode": interviewer_mode,
        },
        "current_question_index": 0,
        "questions": questions,
        "transcript": [],
        "proctor_violations": [],
        "proctor_strikes": 0,
        "retries": [],
        "all_answered": False,
        "created_at": now,
        "updated_at": now,
        "expires_at": now + timedelta(days=settings.assessment_link_valid_days),
        "started_at": None,
        "question_started_at": None,
        "ended_at": None,
        "retake_of": previous["session_id"] if previous else None,
    }
    await db.interview_sessions.insert_one(doc)
    await db.candidates.update_one({"slug": cand["slug"]}, {"$set": {"updated_at": now}})
    await auth_service.log_activity(db, claims["sub"], "interview_assigned", f"{cand.get('name')}: {role_title}")

    path = f"/interview/{session_id}"
    emailed = await mailer.send_email(
        cand.get("email"),
        "Your interview is ready",
        f"Hello {cand.get('name')},\n\nYour interview for the {role_title} role is ready. "
        f"Sign in with this email address to begin:\n\n{mailer.public_base_url()}{path}\n\n"
        "Find a quiet place; the session takes about 20 minutes.",
    )
    await publish_candidate(db, redis, cand["slug"], stage_event=False)
    await broadcast_ws_event(
        "interview:assigned",
        {
            "session_id": session_id,
            "id": cand["slug"],
            "candidate_id": cand["slug"],
            "company_id": staff["company_id"],
            "email": cand.get("email"),
            "path": path,
        },
    )
    return {
        "session": _summary(doc),
        "path": path,
        "email_hint": mask_email(cand.get("email")),
        "emailed": emailed,
        "reused": False,
    }


def _summary(session: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in session.items() if k not in ("_id", "questions", "transcript")}
    out["total_questions"] = len(session.get("questions") or [])
    return out


@router.post("/{session_id}/retake", status_code=201)
async def authorize_retake(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=False)
    if session["status"] in OPEN_STATES:
        raise ApiError(409, "This interview is still open.")
    return await issue_link(LinkIn(candidate_id=cand["slug"], retake=True), request, claims)


@router.get("/{session_id}/report")
async def interview_report(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=False)
    out = {k: v for k, v in session.items() if k != "_id"}
    out["candidate_email"] = cand.get("email")
    return {"session": out}


# ------------------------------ candidate room ------------------------------

@router.get("/{session_id}")
async def get_session(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=False)
    session = await _expire_if_unused(db, session)
    if session["status"] == "EXPIRED":
        raise ApiError(410, "This interview link has expired. Ask the recruiter for a new one.", code="LINK_EXPIRED")

    gate = await _assessment_gate(db, cand)
    payload: Dict[str, Any] = {
        "assessment_required": gate is not None,
        "assessment_id": (gate or {}).get("assessment_id"),
        "assessment_url": f"/assessment/{gate['assessment_id']}" if gate and gate.get("assessment_id") else None,
    }
    if not is_candidate(claims):
        view = _candidate_view(session)
        view["is_recruiter"] = True
        view["scorecard"] = session.get("scorecard")
        view["proctor_violations"] = session.get("proctor_violations") or []
        payload["session"] = view
        payload["assessment_required"] = False
        return payload
    payload["session"] = _candidate_view(session)
    return payload


@router.post("/{session_id}/start")
async def start_interview(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Begin, or resume, the interview. Never restarts a session in progress."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=is_candidate(claims))
    session = await _expire_if_unused(db, session)
    if session["status"] == "EXPIRED":
        raise ApiError(410, "This interview link has expired.", code="LINK_EXPIRED")
    if await _assessment_gate(db, cand) is not None:
        raise ApiError(409, "Complete the assessment before the interview.", code="ASSESSMENT_PENDING")

    if session["status"] in ("IN_PROGRESS", "COMPLETED"):
        return {"session": _candidate_view(session), "resumed": True}

    questions = session.get("questions") or []
    if not questions:
        raise ApiError(503, "This interview has no questions. Contact the recruiter.")
    now = utcnow()
    greeting = (
        f"Hello {session.get('candidate_name') or 'there'}, welcome to your interview for the "
        f"{session.get('role_title')} role. Let's begin. {questions[0]['text']}"
    )
    message = {
        "id": f"msg-{secrets.token_hex(3)}",
        "role": "assistant",
        "content": greeting,
        "timestamp": now.isoformat(),
        "question_index": 0,
    }
    res = await db.interview_sessions.update_one(
        {"session_id": session_id, "status": "READY"},
        {
            "$set": {
                "status": "IN_PROGRESS",
                "started_at": now,
                "question_started_at": now,
                "current_question_index": 0,
                "transcript": [message],
                "updated_at": now,
            }
        },
    )
    fresh = await db.interview_sessions.find_one({"session_id": session_id}) or session
    if res.modified_count:
        cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
        await broadcast_ws_event("interview:started", _event(fresh, cand, company_id=cand_comp))
        await notify_recruiters(
            db, cand_comp, "Interview started", f"{cand.get('name')} entered the interview room.", tone="ink",
            action={"label": "Open", "tab": "interviews"},
        )
    return {"session": _candidate_view(fresh), "resumed": False}


@router.post("/{session_id}/respond")
async def respond_to_question(
    session_id: str, body: RespondIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    limit, window = parse_rule("30/60")
    ok, _, retry_after = await rate_limit(redis, f"interview_respond:{session_id}", limit, window)
    if not ok:
        raise ApiError(429, "Too many responses sent in a short time. Please wait.", retryAfter=retry_after)
    session, cand = await _load(db, session_id, claims, owner=True)
    if session["status"] != "IN_PROGRESS":
        raise ApiError(409, "This interview is not in progress.", code="NOT_IN_PROGRESS")
    if session.get("all_answered"):
        raise ApiError(409, "Every question has been answered. Finish the interview to submit it.", code="ALL_ANSWERED")

    questions = session.get("questions") or []
    idx = int(session.get("current_question_index") or 0)
    if idx >= len(questions):
        raise ApiError(409, "No question is pending.")
    question = questions[idx]
    now = utcnow()
    remaining = _seconds_left(session)
    text = body.text.strip()

    cand_msg = {
        "id": f"msg-{secrets.token_hex(3)}",
        "role": "user",
        "content": text,
        "timestamp": now.isoformat(),
        "question_index": idx,
        "timed_out": remaining is not None and remaining <= -15,
    }
    followup = await generate_followup(text, question, idx, len(questions))
    done = bool(followup["is_complete"])
    if done:
        reply = f"{followup['acknowledgement']} That completes the interview. Select Finish interview to submit it."
    else:
        reply = f"{followup['acknowledgement']} {questions[idx + 1]['text']}"
    ai_msg = {
        "id": f"msg-{secrets.token_hex(3)}",
        "role": "assistant",
        "content": reply,
        "timestamp": utcnow().isoformat(),
        "question_index": idx if done else idx + 1,
    }
    next_idx = idx if done else idx + 1
    updated = await db.interview_sessions.find_one_and_update(
        # The pointer guards against a double submit of the same answer.
        {"session_id": session_id, "status": "IN_PROGRESS", "current_question_index": idx, "all_answered": {"$ne": True}},
        {
            "$set": {
                "current_question_index": next_idx,
                "all_answered": done,
                "question_started_at": utcnow(),
                "updated_at": utcnow(),
            },
            "$push": {"transcript": {"$each": [cand_msg, ai_msg]}},
        },
        return_document=True,
    )
    if not updated:
        raise ApiError(409, "That question was already answered.", code="ALREADY_ANSWERED")
    cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
    await broadcast_ws_event(
        "interview:message",
        {
            "session_id": session_id,
            "candidate_id": cand.get("slug"),
            "company_id": cand_comp,
            "user_id": cand.get("user_id"),
            "email": cand.get("email"),
            "question_index": idx,
            "is_complete": done,
            "ai_message": reply,
        },
    )
    return {"session": _candidate_view(updated), "ai_message": reply, "is_complete": done}


@router.post("/{session_id}/retry")
async def retry_question(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """One retry per question after a media failure; earlier answers stay untouched (FR-3.9)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    session, _ = await _load(db, session_id, claims, owner=True)
    if session["status"] != "IN_PROGRESS" or session.get("all_answered"):
        raise ApiError(409, "There is no question to retry.")
    idx = int(session.get("current_question_index") or 0)
    if idx in (session.get("retries") or []):
        raise ApiError(409, "The retry for this question was already used.", code="RETRY_USED")
    updated = await db.interview_sessions.find_one_and_update(
        {"session_id": session_id, "status": "IN_PROGRESS", "retries": {"$ne": idx}},
        {"$push": {"retries": idx}, "$set": {"question_started_at": utcnow()}},
        return_document=True,
    )
    if not updated:
        raise ApiError(409, "The retry for this question was already used.", code="RETRY_USED")
    return {"session": _candidate_view(updated)}


def _evaluation(scorecard: Dict[str, Any]) -> Dict[str, Any]:
    tech = scorecard.get("technical_score", 0)
    comm = scorecard.get("communication_score", 0)
    prob = scorecard.get("problem_solving_score", 0)
    rel = scorecard.get("relevance_score", tech)
    clar = scorecard.get("clarity_score", comm)
    acc = scorecard.get("accuracy_score", tech)
    return {
        "score": scorecard.get("overall_score", 0),
        "overall_score": scorecard.get("overall_score", 0),
        "recommendation": scorecard.get("verdict", "Under review"),
        "summary": scorecard.get("recommendation", ""),
        "rationale": scorecard.get("rationale", ""),
        "relevance": rel,
        "clarity": clar,
        "accuracy": acc,
        "communication": comm,
        "technical": tech,
        "problem_solving": prob,
        "rubric": {
            "relevance": rel,
            "clarity": clar,
            "accuracy": acc,
            "communication": comm,
            "technical": tech,
            "problem_solving": prob,
        },
        "strengths": scorecard.get("strengths", []),
        "improvements": scorecard.get("improvements", []),
        "question_evaluations": scorecard.get("question_evaluations", []),
    }


@router.post("/{session_id}/complete")
async def complete_interview(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    session, cand = await _load(db, session_id, claims, owner=False)
    if session["status"] == "COMPLETED":
        return {"session": _candidate_view(session)}
    if session["status"] != "IN_PROGRESS":
        raise ApiError(409, "This interview has not started.", code="NOT_IN_PROGRESS")

    body = {}
    try:
        body = await request.json()
    except Exception:
        pass

    transcript = session.get("transcript") or []
    interviewer_mode = session.get("interviewer_mode") or (session.get("config") or {}).get("interviewer_mode") or "ai"
    if not [t for t in transcript if t.get("role") == "user"] and interviewer_mode == "ai" and not body.get("force"):
        raise ApiError(400, "Answer at least one question before finishing.", code="NO_ANSWERS")

    now = utcnow()
    started = as_utc(session.get("started_at")) or now
    duration = max(60, int((now - started).total_seconds()))
    scorecard = await asyncio.to_thread(
        evaluate_interview_transcript,
        transcript,
        session.get("role_title") or "this role",
        duration,
        session.get("questions") or [],
    )
    if body.get("human_score") is not None:
        h_score = int(max(0, min(100, int(body["human_score"]))))
        scorecard["overall_score"] = h_score
        scorecard["verdict"] = "Strong hire" if h_score >= 85 else "Hire" if h_score >= 70 else "Needs review"
    if body.get("human_notes"):
        scorecard["recommendation"] = str(body["human_notes"])[:1000]
    evaluation = _evaluation(scorecard)

    # Long-term storage keeps the transcript with contact details removed.
    stored = [{**m, "content": redact_pii(m.get("content", ""))} for m in transcript]
    update_fields: Dict[str, Any] = {
        "status": "COMPLETED",
        "ended_at": now,
        "duration_seconds": duration,
        "scorecard": scorecard,
        "evaluation": evaluation,
        "transcript": stored,
        "pii_redacted": True,
        "updated_at": now,
    }
    if body.get("recording_url"):
        update_fields["recording_url"] = str(body["recording_url"])

    claimed = await db.interview_sessions.update_one(
        {"session_id": session_id, "status": "IN_PROGRESS"},
        {"$set": update_fields},
    )
    fresh = await db.interview_sessions.find_one({"session_id": session_id}) or session
    if claimed.modified_count == 0:
        return {"session": _candidate_view(fresh)}

    overall = int(scorecard.get("overall_score", 0))
    job_doc = await db.jobs.find_one({"slug": cand.get("job_id")}) if cand.get("job_id") else None
    job_cutoffs = (job_doc or {}).get("cutoffs") or {}
    effective_cutoff = int(job_cutoffs.get("interview")) if job_cutoffs.get("interview") is not None else settings.interview_pass_threshold
    passed = overall >= effective_cutoff
    stage = str(cand.get("stage") or "").upper()
    cand_set: Dict[str, Any] = {
        "interview": {
            "session_id": session_id,
            "completed": True,
            "completed_at": now,
            "minutes": scorecard.get("minutes"),
            "verdict": scorecard.get("verdict"),
            "strengths": scorecard.get("strengths", []),
            "improvements": scorecard.get("improvements", []),
            "quote": scorecard.get("quote", ""),
            "scorecard": scorecard,
            "recording_url": fresh.get("recording_url"),
        },
        "interview_score": overall,
        "updated_at": now,
    }
    if passed and stage in ("SCREENING", "ASSESSMENT", "INTERVIEW"):
        cand_set["stage"] = "OFFER"
        cand_set["previous_stage"] = None
        await db.score_audit.insert_one({
            "candidate_id": cand["slug"],
            "kind": "auto_stage_move",
            "from_stage": stage,
            "to_stage": "OFFER",
            "score": overall,
            "cutoff": effective_cutoff,
            "at": now,
        })
    elif not passed and job_cutoffs.get("interview") is not None and stage == "INTERVIEW":
        cand_set["stage"] = "REJECTED"
        cand_set["previous_stage"] = stage
        await db.score_audit.insert_one({
            "candidate_id": cand["slug"],
            "kind": "auto_stage_move",
            "from_stage": stage,
            "to_stage": "REJECTED",
            "score": overall,
            "cutoff": effective_cutoff,
            "at": now,
        })
    await db.candidates.update_one({"slug": cand["slug"]}, {"$set": cand_set})
    await auth_service.log_activity(
        db, session.get("created_by") or "system", "interview_completed", f"{cand.get('name')}: {overall}% ({scorecard.get('verdict')})"
    )
    cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
    ser = await publish_candidate(db, redis, cand["slug"])
    await broadcast_ws_event(
        "interview:completed",
        _event(
            fresh,
            cand,
            company_id=cand_comp,
            overall_score=overall,
            verdict=scorecard.get("verdict"),
            stage=(ser or {}).get("stage"),
        ),
    )
    await email_recruiter(
        db,
        session.get("created_by"),
        f"Interview completed: {cand.get('name')}",
        f"{cand.get('name')} finished the {session.get('role_title')} interview with {overall}% ({scorecard.get('verdict')}).\n\n"
        f"{scorecard.get('recommendation', '')}",
    )
    await notify_recruiters(
        db,
        cand_comp,
        "Interview completed",
        f"{cand.get('name')} finished the interview with {overall}% ({scorecard.get('verdict')}).",
        tone="olive" if passed else "amber",
        action={"label": "Open scorecard", "tab": "interviews"},
    )
    return {"session": _candidate_view(fresh)}


@router.post("/{session_id}/abandon")
async def abandon_interview(session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Lock and finalize the interview permanently if the candidate closes the tab or leaves the session."""
    db = db_from(request)
    redis = redis_from(request)
    session, cand = await _load(db, session_id, claims, owner=True)
    if session["status"] == "IN_PROGRESS":
        now = utcnow()
        started = as_utc(session.get("started_at")) or now
        duration = max(30, int((now - started).total_seconds()))
        transcript = session.get("transcript") or []
        scorecard = await asyncio.to_thread(
            evaluate_interview_transcript,
            transcript,
            session.get("role_title") or "this role",
            duration,
            session.get("questions") or [],
        )
        evaluation = _evaluation(scorecard)
        await db.interview_sessions.update_one(
            {"session_id": session_id, "status": "IN_PROGRESS"},
            {
                "$set": {
                    "status": "COMPLETED",
                    "ended_at": now,
                    "duration_seconds": duration,
                    "scorecard": scorecard,
                    "evaluation": evaluation,
                    "submit_reason": "tab_closed",
                    "updated_at": now,
                }
            },
        )
        fresh = await db.interview_sessions.find_one({"session_id": session_id}) or session
        cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
        await publish_candidate(db, redis, cand["slug"])
        await broadcast_ws_event(
            "interview:completed",
            _event(fresh, cand, company_id=cand_comp, overall_score=scorecard.get("overall_score", 0)),
        )
        return {"status": "closed", "session": _candidate_view(fresh)}
    return {"status": "closed", "session": _candidate_view(session)}


@router.post("/{session_id}/recording")
async def save_interview_recording(
    session_id: str, body: RecordingIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Attach a recorded MediaRecorder video/audio URL stored in MinIO to the interview session."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=False)
    now = utcnow()
    await db.interview_sessions.update_one(
        {"session_id": session_id},
        {"$set": {"recording_url": body.recording_url, "updated_at": now}},
    )
    if isinstance(cand.get("interview"), dict):
        await db.candidates.update_one(
            {"slug": cand["slug"]},
            {"$set": {"interview.recording_url": body.recording_url, "updated_at": now}},
        )
    else:
        await db.candidates.update_one(
            {"slug": cand["slug"]},
            {"$set": {"interview": {"session_id": session_id, "recording_url": body.recording_url}, "updated_at": now}},
        )
    return {"status": "ok", "recording_url": body.recording_url}


@router.post("/{session_id}/webrtc-signal")
async def update_webrtc_signal(
    session_id: str, body: WebRTCSignalIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Exchange PeerJS IDs / Jitsi room / live human interviewer questions in real time."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=False)
    now = utcnow()
    updates: Dict[str, Any] = {"updated_at": now}
    if body.peer_id:
        if is_candidate(claims) or body.role == "candidate":
            updates["candidate_peer_id"] = body.peer_id
        else:
            updates["recruiter_peer_id"] = body.peer_id
            if session["status"] == "READY":
                updates["status"] = "IN_PROGRESS"
                updates["started_at"] = now
    if body.jitsi_room:
        updates["jitsi_room"] = body.jitsi_room
    push_ops: Dict[str, Any] = {}
    if body.question_text and not is_candidate(claims):
        msg = {
            "id": f"msg-{secrets.token_hex(3)}",
            "role": "assistant",
            "content": body.question_text.strip(),
            "timestamp": now.isoformat(),
            "question_index": len(session.get("questions") or []),
        }
        new_q = {
            "id": f"q{len(session.get('questions') or []) + 1}",
            "text": body.question_text.strip(),
            "topic": "Live HR / Interviewer Question",
            "question_type": "spoken",
            "expected_answer": "Direct, articulate verbal response addressing the live interviewer's prompt.",
        }
        push_ops = {"transcript": msg, "questions": new_q}

    op: Dict[str, Any] = {"$set": updates}
    if push_ops:
        op["$push"] = push_ops
    updated = await db.interview_sessions.find_one_and_update(
        {"session_id": session_id}, op, return_document=True
    ) or session
    cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
    await broadcast_ws_event(
        "interview:webrtc_signal",
        {
            "session_id": session_id,
            "candidate_id": cand.get("slug"),
            "user_id": cand.get("user_id"),
            "email": cand.get("email"),
            "company_id": cand_comp,
            "recruiter_peer_id": updated.get("recruiter_peer_id"),
            "candidate_peer_id": updated.get("candidate_peer_id"),
            "jitsi_room": updated.get("jitsi_room"),
            "question_text": body.question_text,
        },
    )
    return {
        "status": "ok",
        "recruiter_peer_id": updated.get("recruiter_peer_id"),
        "candidate_peer_id": updated.get("candidate_peer_id"),
        "jitsi_room": updated.get("jitsi_room"),
    }


@router.post("/{session_id}/telemetry")
@router.post("/{session_id}/proctor-event")
async def interview_proctor_event(
    session_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Real-time proctoring telemetry for AI & HR video interviews with screenshot evidence storage."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    session, cand = await _load(db, session_id, claims, owner=True)
    if session.get("status") not in ("IN_PROGRESS", "READY", "SCHEDULED"):
        return {"status": "closed", "logged": False, "violation_count": int(session.get("proctor_strikes") or 0)}

    body = await request.json()
    v_type = str(body.get("event_type") or body.get("type") or "telemetry")
    detail = str(body.get("detail") or f"{v_type} detected during interview")
    snapshot_base64 = body.get("snapshot_base64")
    now = utcnow()

    from app.services.evalix_proctoring.proctor_engine import _store_snapshot
    evidence_url = _store_snapshot(getattr(request.app.state, "minio", None), session_id, snapshot_base64)
    violation = {
        "id": f"viol-{secrets.token_hex(4)}",
        "type": v_type,
        "detail": detail,
        "evidence_url": evidence_url,
        "strike": True,
        "timestamp": now.isoformat(),
    }

    updated = await db.interview_sessions.find_one_and_update(
        {"session_id": session_id},
        {"$push": {"proctor_violations": violation}, "$inc": {"proctor_strikes": 1}, "$set": {"updated_at": now}},
        return_document=True,
    )
    await db.candidates.update_one(
        {"slug": cand["slug"]},
        {"$push": {"proctoring_flags": violation}, "$set": {"updated_at": now}},
    )
    strikes = int((updated or {}).get("proctor_strikes") or 1)
    cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
    await broadcast_ws_event(
        "proctor:alert",
        {
            "interview_id": session_id,
            "session_id": session_id,
            "candidate_id": cand.get("slug"),
            "user_id": cand.get("user_id"),
            "email": cand.get("email"),
            "company_id": cand_comp,
            "candidate_name": cand.get("name"),
            "violation": violation,
            "strikes": strikes,
        },
    )
    return {"status": "ok", "logged": True, "violation_count": strikes, "strikes": strikes, "evidence_url": evidence_url}
