"""Timed, proctored assessments (SRS section 4.2 and 4.4).

Lifecycle of one attempt:

    SCHEDULED  -- recruiter issues a link bound to the candidate's account
    IN_PROGRESS -- candidate starts; the server fixes the deadline
    COMPLETED  -- submitted, or auto-submitted when the timer ran out
    INVALIDATED -- terminated by the proctoring limit
    EXPIRED    -- the link was never used before it lapsed

The server owns the clock, the answer keys, the grading and the pipeline
transition. The browser only displays state and sends answers.
"""

import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, Depends, Request, Response
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.schemas.requests import StartAssessmentIn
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
from app.core.tenancy import (
    assert_candidate_in_company,
    resolve_candidate_company,
    staff_company,
)
from app.db.minio import EVIDENCE_BUCKET
from app.services import auth_service, mailer
from app.services.evalix_code.executor import CHALLENGES, compare_code_similarity, run_test_cases
from app.services.evalix_proctoring.proctor_engine import calculate_risk_score, log_proctor_violation
from app.services.pipeline import as_utc, email_recruiter, notify_recruiters, publish_candidate, utcnow
from app.services.question_bank import (
    FORMATS,
    build_question_set,
    generate_ai_assessment_from_prompt,
    grade_mcq,
    grade_theory,
    new_question_id,
    public_view,
)

log = logging.getLogger("evalix.assessments")
settings = get_settings()
router = APIRouter(prefix="/assessments", tags=["assessments"])

LANGUAGES = ("python", "javascript", "cpp", "c", "java")
OPEN_STATES = ("SCHEDULED", "IN_PROGRESS")


# ------------------------------ schemas ------------------------------

class AssessmentConfigIn(BaseModel):
    format: str = "HYBRID"
    question_count: int = Field(default=10, ge=1, le=40)
    difficulty: str = Field(default="Medium", max_length=30)
    domain: str = Field(default="", max_length=120)
    ai_prompt: str = Field(default="", max_length=2000)
    ai_model: str = Field(default="sonnet", max_length=40)
    challenge_id: Optional[str] = None
    time_limit_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    section_minutes: Optional[Dict[str, int]] = None
    pass_threshold: Optional[int] = Field(default=None, ge=0, le=100)
    tab_switch_auto_submit: bool = False
    max_violations: Optional[int] = Field(default=None, ge=0, le=10)

    @field_validator("format")
    @classmethod
    def check_format(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in FORMATS:
            raise ValueError(f"Format must be one of {', '.join(FORMATS)}")
        return v


class LinkIn(BaseModel):
    candidate_id: str = Field(min_length=1, max_length=80)
    challenge_id: Optional[str] = None
    retake: bool = False


class RunCodeIn(BaseModel):
    source_code: str = Field(min_length=1, max_length=60_000)
    language: str = "python"


class AutosaveIn(BaseModel):
    mcq: Dict[str, Union[int, List[int]]] = Field(default_factory=dict)
    theory: Dict[str, str] = Field(default_factory=dict)
    code: Optional[str] = Field(default=None, max_length=60_000)
    language: Optional[str] = None
    timings: Dict[str, int] = Field(default_factory=dict)


class SubmitIn(BaseModel):
    source_code: Optional[str] = Field(default=None, max_length=60_000)
    language: Optional[str] = None
    answers: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None


class ProctorEventIn(BaseModel):
    type: Optional[str] = Field(default=None, max_length=40)
    event_type: Optional[str] = Field(default=None, max_length=60)
    detail: Optional[str] = Field(default=None, max_length=300)
    timestamp: Optional[Any] = None
    snapshot_base64: Optional[str] = Field(default=None, max_length=700_000)

    @model_validator(mode="before")
    @classmethod
    def norm_event(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "event_type" in data and ("type" not in data or not data.get("type")):
                data["type"] = data["event_type"]
            if "type" in data and ("event_type" not in data or not data.get("event_type")):
                data["event_type"] = data["type"]
            if "detail" not in data or not data.get("detail"):
                data["detail"] = f"{data.get('type') or 'telemetry'} event"
        return data


class QuestionIn(BaseModel):
    type: str
    category: str = Field(min_length=2, max_length=60)
    prompt: str = Field(min_length=10, max_length=1200)
    title: Optional[str] = Field(default=None, max_length=120)
    options: Optional[List[str]] = None
    correct_answer: Optional[Union[int, List[int]]] = None
    correct_answers: Optional[List[int]] = None

    @field_validator("type")
    @classmethod
    def check_type(cls, v: str) -> str:
        v = v.strip().lower().replace("-", "_")
        if v in ("multiple_select", "multiselect", "msq", "multi_select"):
            return "multi_select"
        if v in ("short_answer", "short", "written", "essay"):
            return "theory"
        if v not in ("mcq", "theory", "multi_select"):
            raise ValueError("Type must be mcq, multi_select, or theory")
        return v


# ------------------------------ helpers ------------------------------

def _owner_key(claims: Dict[str, Any]) -> str:
    return f"assessment:{claims['sub']}"


async def _get_config(db: AsyncIOMotorDatabase, claims: Dict[str, Any]) -> Dict[str, Any]:
    cfg = await db.assessment_configs.find_one({"config_key": _owner_key(claims)})
    if not cfg:
        cfg = await db.assessment_configs.find_one({"config_key": "active_assessment_config"})
    base = {
        "format": "HYBRID",
        "question_count": settings.assessment_default_questions,
        "difficulty": "Medium",
        "domain": "",
        "ai_prompt": "",
        "ai_model": "sonnet",
        "challenge_id": None,
        "time_limit_minutes": None,
        "pass_threshold": settings.assessment_default_pass_threshold,
        "tab_switch_auto_submit": False,
        "max_violations": settings.assessment_default_max_violations,
    }
    if cfg:
        cfg.pop("_id", None)
        cfg.pop("config_key", None)
        base.update({k: v for k, v in cfg.items() if v is not None or k in ("challenge_id", "time_limit_minutes")})
    return base


def _time_limit(cfg: Dict[str, Any]) -> int:
    if cfg.get("time_limit_minutes"):
        return int(cfg["time_limit_minutes"])
    fmt = str(cfg.get("format", "HYBRID")).upper()
    minutes = 0
    if fmt != "CODING":
        minutes += int(cfg.get("question_count", 10)) * settings.assessment_minutes_per_question
    if fmt in ("CODING", "HYBRID"):
        minutes += settings.assessment_coding_minutes
    return max(10, minutes)


def _pick_challenge(challenge_id: Optional[str], difficulty: str) -> Dict[str, Any]:
    if challenge_id and challenge_id in CHALLENGES:
        return CHALLENGES[challenge_id]
    wanted = (difficulty or "").lower()
    pool = [c for c in CHALLENGES.values() if c["difficulty"].lower() == wanted] or list(CHALLENGES.values())
    return secrets.SystemRandom().choice(pool)


def _normalise(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Map records written before the lifecycle was introduced onto it."""
    status = doc.get("status")
    if status in ("PASSED", "FAILED"):
        doc["outcome"] = doc.get("outcome") or status
        doc["status"] = "INVALIDATED" if doc.get("disqualified") else "COMPLETED"
    doc.setdefault("outcome", None)
    doc.setdefault("strikes", len(doc.get("proctoring_violations") or []))
    return doc


def _seconds_left(doc: Dict[str, Any]) -> Optional[int]:
    deadline = as_utc(doc.get("deadline_at"))
    if not deadline:
        return None
    return max(0, int((deadline - utcnow()).total_seconds()))


def _candidate_view(doc: Dict[str, Any], include_questions: bool = False) -> Dict[str, Any]:
    """What the candidate browser may see. Never answer keys or hidden tests."""
    cfg = doc.get("config") or {}
    view = {
        "assessment_id": doc["assessment_id"],
        "candidate_name": doc.get("candidate_name"),
        "role": doc.get("role"),
        "status": doc["status"],
        "outcome": doc.get("outcome"),
        "format": cfg.get("format", "HYBRID"),
        "time_limit_minutes": cfg.get("time_limit_minutes"),
        "max_violations": cfg.get("max_violations"),
        "zero_tolerance_tab": bool(cfg.get("tab_switch_auto_submit")),
        "strikes": int(doc.get("strikes") or 0),
        "started_at": doc.get("started_at"),
        "deadline_at": doc.get("deadline_at"),
        "expires_at": doc.get("expires_at"),
        "seconds_left": _seconds_left(doc) if doc["status"] == "IN_PROGRESS" else None,
        "submitted_at": doc.get("submitted_at"),
        "submit_reason": doc.get("submit_reason"),
        "total_score": doc.get("total_score"),
        "section_scores": doc.get("section_scores"),
        "invalidation_reason": doc.get("invalidation_reason"),
    }
    if doc["status"] in ("COMPLETED", "INVALIDATED") and doc.get("test_results"):
        view["test_results"] = _public_test_results(doc["test_results"])
    if include_questions and doc["status"] == "IN_PROGRESS":
        qs = doc.get("questions") or {}
        view["mcq_questions"] = public_view(qs.get("mcq", []))
        view["theory_questions"] = public_view(qs.get("theory", []))
        challenge = CHALLENGES.get(doc.get("challenge_id") or "")
        if challenge and str(cfg.get("format")).upper() in ("CODING", "HYBRID"):
            view["challenge"] = {
                "id": challenge["id"],
                "title": challenge["title"],
                "difficulty": challenge["difficulty"],
                "category": challenge["category"],
                "description": challenge["description"],
                "starter_code": challenge["starter_code"],
                "sample_test_cases": challenge["sample_test_cases"],
            }
        view["saved"] = doc.get("answers_state") or {}
        view["autosave_seconds"] = settings.assessment_autosave_seconds
        view["languages"] = ["python", "javascript"] + (["cpp", "c", "java"] if settings.judge0_url else [])
    return view


def _public_test_results(result: Dict[str, Any]) -> Dict[str, Any]:
    """Hidden cases report pass/fail only - never inputs or expected output."""
    cleaned = []
    for r in result.get("results", []):
        if r.get("hidden"):
            cleaned.append({"test_case_id": r.get("test_case_id"), "passed": r.get("passed"), "hidden": True})
        else:
            cleaned.append(r)
    return {**{k: v for k, v in result.items() if k != "results"}, "results": cleaned}


def _recruiter_view(doc: Dict[str, Any], detail: bool = False) -> Dict[str, Any]:
    keep_out = {"_id", "answer_key"}
    view = {k: v for k, v in doc.items() if k not in keep_out}
    qs = view.get("questions")
    if isinstance(qs, dict):
        view["questions"] = {
            "mcq": [{k: v for k, v in q.items()} for q in qs.get("mcq", [])],
            "theory": qs.get("theory", []),
        }
    if not detail:
        view.pop("questions", None)
        view.pop("answers_state", None)
        view.pop("answer_history", None)
    view["seconds_left"] = _seconds_left(doc) if doc.get("status") == "IN_PROGRESS" else None
    return view


async def _load(
    db: AsyncIOMotorDatabase,
    assessment_id: str,
    claims: Dict[str, Any],
    *,
    owner: bool,
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    doc = await db.assessments.find_one({"assessment_id": assessment_id})
    if not doc:
        raise ApiError(404, "Assessment not found", code="NOT_FOUND")
    cand = await db.candidates.find_one({"slug": doc.get("candidate_id")}) or await find_candidate(
        db, doc.get("candidate_id", "")
    )
    if not cand:
        raise ApiError(404, "The candidate for this assessment no longer exists", code="NOT_FOUND")
    if owner:
        await authorize_candidate_owner(db, cand, claims, "Assessment")
    else:
        await authorize_candidate_view(db, cand, claims, "Assessment")
    return _normalise(doc), cand


async def _lapse_if_needed(db: AsyncIOMotorDatabase, redis: Any, doc: Dict[str, Any], cand: Dict[str, Any]) -> Dict[str, Any]:
    """Apply the clock: expire unused links, auto-submit overrun attempts."""
    now = utcnow()
    if doc["status"] == "SCHEDULED":
        expires = as_utc(doc.get("expires_at"))
        if expires and expires < now:
            await db.assessments.update_one(
                {"assessment_id": doc["assessment_id"], "status": "SCHEDULED"},
                {"$set": {"status": "EXPIRED", "updated_at": now}},
            )
            doc["status"] = "EXPIRED"
            cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
            await broadcast_ws_event("assessment:updated", _event_payload(doc, cand, cand_comp))
            await notify_recruiters(
                db,
                cand_comp,
                "Assessment link expired",
                f"{cand.get('name')} did not start the assessment before the link expired.",
                tone="amber",
                action={"label": "Review", "tab": "assessments"},
            )
    elif doc["status"] == "IN_PROGRESS":
        deadline = as_utc(doc.get("deadline_at"))
        last_seen = as_utc(doc.get("last_seen_at")) or as_utc(doc.get("started_at")) or now
        if deadline and now >= deadline:
            doc = await _finalize(db, redis, doc, cand, reason="time_expired")
        elif (now - last_seen).total_seconds() > settings.assessment_resume_grace_seconds:
            doc = await _finalize(db, redis, doc, cand, reason="disconnected")
    return doc


def _event_payload(doc: Dict[str, Any], cand: Dict[str, Any], company_id: str = "") -> Dict[str, Any]:
    comp_id = str(company_id or doc.get("company_id") or cand.get("company_id") or "").strip()
    return {
        "assessment_id": doc["assessment_id"],
        "id": cand.get("slug"),
        "candidate_id": cand.get("slug"),
        "company_id": comp_id,
        "user_id": cand.get("user_id"),
        "email": cand.get("email"),
        "candidate_name": cand.get("name"),
        "status": doc["status"],
        "outcome": doc.get("outcome"),
        "total_score": doc.get("total_score"),
        "strikes": doc.get("strikes", 0),
    }


# ------------------------------ finalisation ------------------------------

async def _finalize(
    db: AsyncIOMotorDatabase,
    redis: Any,
    doc: Dict[str, Any],
    cand: Dict[str, Any],
    *,
    reason: str,
    payload: Optional[SubmitIn] = None,
    invalidate: Optional[str] = None,
) -> Dict[str, Any]:
    """Grade the attempt exactly once and move the candidate along the pipeline."""
    now = utcnow()
    cfg = doc.get("config") or {}
    fmt = str(cfg.get("format", "HYBRID")).upper()
    saved = dict(doc.get("answers_state") or {})
    raw_answers = (payload.answers if payload and payload.answers else {}) or {}
    if isinstance(raw_answers, list):
        norm_mcq = {}
        for item in raw_answers:
            if isinstance(item, dict) and "question_id" in item:
                norm_mcq[item["question_id"]] = item.get("answer_value")
        answers = {"mcq": norm_mcq}
    else:
        answers = raw_answers
    mcq_answers = {**(saved.get("mcq") or {}), **(answers.get("mcq") or {})}
    theory_answers = {**(saved.get("theory") or {}), **(answers.get("theory") or {})}
    code = (payload.source_code if payload and payload.source_code else None) or saved.get("code") or ""
    language = (payload.language if payload and payload.language else None) or saved.get("language") or "python"

    qs = doc.get("questions") or {}
    sections: Dict[str, Dict[str, Any]] = {}
    weights: Dict[str, float] = {}

    if qs.get("mcq"):
        sections["mcq"] = grade_mcq(qs["mcq"], mcq_answers)
        weights["mcq"] = 1.0
    if qs.get("theory"):
        sections["theory"] = await grade_theory(qs["theory"], theory_answers)
        weights["theory"] = 1.0

    test_results: Optional[Dict[str, Any]] = None
    plagiarism_info: Optional[Dict[str, Any]] = None
    challenge = CHALLENGES.get(doc.get("challenge_id") or "")
    if fmt in ("CODING", "HYBRID") and challenge:
        weights["coding"] = 2.0 if len(weights) else 1.0
        if code.strip():
            visible = [dict(t, hidden=False) for t in challenge["sample_test_cases"]]
            hidden = [dict(t, hidden=True) for t in challenge["hidden_test_cases"]]
            try:
                test_results = await run_test_cases(code, language, visible + hidden)
                for idx, r in enumerate(test_results["results"]):
                    r["hidden"] = (visible + hidden)[idx]["hidden"]
            except Exception as exc:
                log.warning("final code run failed: %s", type(exc).__name__)

            # FR-4.4: Plagiarism comparison against prior submissions
            max_sim = 0.0
            matched_aid: Optional[str] = None
            prior_cursor = db.assessments.find(
                {
                    "assessment_id": {"$ne": doc["assessment_id"]},
                    "submitted_code": {"$nin": [None, ""]},
                },
                {"assessment_id": 1, "submitted_code": 1, "language": 1, "challenge_id": 1, "candidate_id": 1},
            ).limit(200)
            async for prior in prior_cursor:
                if prior.get("challenge_id") and doc.get("challenge_id") and prior["challenge_id"] != doc["challenge_id"]:
                    continue
                sim = compare_code_similarity(code, prior.get("submitted_code") or "", language)
                if sim > max_sim:
                    max_sim = sim
                    matched_aid = prior.get("assessment_id")

            flagged_plag = max_sim >= 0.85
            plagiarism_info = {
                "flagged": flagged_plag,
                "is_plagiarized": flagged_plag,
                "max_similarity": max_sim,
                "similarity": max_sim,
                "similarity_score": round(max_sim * 100, 1),
                "matched_assessment_id": matched_aid if flagged_plag else None,
            }
            if test_results is not None:
                test_results["plagiarism"] = plagiarism_info

            # If plagiarism >= 0.85 detected, also update the matched prior assessment report so both flag it
            if flagged_plag and matched_aid:
                prior_plag = {
                    "flagged": True,
                    "is_plagiarized": True,
                    "max_similarity": max_sim,
                    "similarity": max_sim,
                    "similarity_score": round(max_sim * 100, 1),
                    "matched_assessment_id": doc["assessment_id"],
                }
                await db.assessments.update_one(
                    {"assessment_id": matched_aid},
                    {"$set": {"plagiarism": prior_plag, "test_results.plagiarism": prior_plag}},
                )

        coding_pct = (test_results or {}).get("pass_percentage", 0)
        sections["coding"] = {
            "score": coding_pct,
            "correctness": (test_results or {}).get("correctness_score", coding_pct),
            "efficiency": (test_results or {}).get("efficiency_score", 0),
            "style": (test_results or {}).get("style_score", 0),
            "time_complexity": (test_results or {}).get("time_complexity", "O(1)"),
            "space_complexity": (test_results or {}).get("space_complexity", "O(1)"),
            "code_review": (test_results or {}).get("code_review", ""),
            "plagiarism": plagiarism_info,
            "passed": (test_results or {}).get("passed_count", 0),
            "total": (test_results or {}).get("total_test_cases", len(challenge["sample_test_cases"]) + len(challenge["hidden_test_cases"])),
        }

    weight_sum = sum(weights.values()) or 1.0
    raw_total = round(sum(sections[k]["score"] * weights[k] for k in sections) / weight_sum) if sections else 0

    invalidated = bool(invalidate)
    job_doc = await db.jobs.find_one({"slug": cand.get("job_id")}) if cand.get("job_id") else None
    job_cutoffs = (job_doc or {}).get("cutoffs") or {}
    threshold = (
        int(job_cutoffs["assessment"])
        if job_cutoffs.get("assessment") is not None
        else int(cfg.get("pass_threshold", settings.assessment_default_pass_threshold))
    )
    outcome = "PASSED" if (not invalidated and raw_total >= threshold) else "FAILED"
    status = "INVALIDATED" if invalidated else "COMPLETED"

    update = {
        "status": status,
        "outcome": outcome,
        "submit_reason": reason,
        "invalidation_reason": invalidate,
        "answers_state": {"mcq": mcq_answers, "theory": theory_answers, "code": code, "language": language},
        "section_scores": {k: v["score"] for k, v in sections.items()},
        "grading": {
            "mcq": sections.get("mcq", {}).get("detail"),
            "theory": sections.get("theory", {}).get("detail"),
            "coding": sections.get("coding"),
        },
        "raw_score": raw_total,
        "total_score": 0 if invalidated else raw_total,
        "pass_threshold": threshold,
        "test_results": test_results,
        "coding_scorecard": (test_results or {}).get("scorecard"),
        "code_review": (test_results or {}).get("code_review"),
        "time_complexity": (test_results or {}).get("time_complexity"),
        "plagiarism": plagiarism_info,
        "submitted_code": code,
        "language": language,
        "submitted_at": now,
        "updated_at": now,
    }
    claimed = await db.assessments.update_one(
        {"assessment_id": doc["assessment_id"], "status": "IN_PROGRESS"}, {"$set": update}
    )
    if claimed.modified_count == 0:
        # Another request finalised it first - return that result untouched.
        fresh = await db.assessments.find_one({"assessment_id": doc["assessment_id"]})
        return _normalise(fresh or doc)

    doc.update(update)

    # ---- candidate record and pipeline transition ----
    violations = doc.get("proctoring_violations") or []
    cand_set: Dict[str, Any] = {
        "assessment_score": update["total_score"],
        "assessment_sections": [
            {"label": label, "score": sections[key]["score"]}
            for key, label in (("mcq", "Multiple choice"), ("theory", "Written answers"), ("coding", "Coding"))
            if key in sections
        ]
        + [{"label": "Integrity", "score": max(0, 100 - 25 * int(doc.get("strikes") or 0))}],
        "assessment_result": {
            "assessment_id": doc["assessment_id"],
            "outcome": outcome,
            "status": status,
            "submitted_at": now,
        },
        "proctoring_flags": violations,
        "updated_at": now,
    }
    if "coding" in sections:
        cand_set["task_score"] = 0 if invalidated else sections["coding"]["score"]
        cand_set["task"] = {
            "title": doc.get("challenge_title"),
            "passed": sections["coding"]["passed"],
            "total": sections["coding"]["total"],
            "correctness": sections["coding"].get("correctness", sections["coding"]["score"]),
            "efficiency": sections["coding"].get("efficiency", 0),
            "style": sections["coding"].get("style", 0),
            "time_complexity": sections["coding"].get("time_complexity", "O(1)"),
            "space_complexity": sections["coding"].get("space_complexity", "O(1)"),
            "code_review": sections["coding"].get("code_review", ""),
            "plagiarism": plagiarism_info,
            "quality": "Clean" if sections["coding"]["score"] >= 80 else "Needs refinement",
            "minutes": max(1, round(((now - (as_utc(doc.get("started_at")) or now)).total_seconds()) / 60)),
            "note": f"{sections['coding']['passed']} of {sections['coding']['total']} test cases passed.",
            "source_code": code,
            "language": language,
        }
    stage = str(cand.get("stage") or "").upper()
    if outcome == "PASSED" and stage in ("SCREENING", "ASSESSMENT"):
        cand_set["stage"] = "INTERVIEW"
        cand_set["previous_stage"] = None
        await db.score_audit.insert_one({
            "candidate_id": cand["slug"],
            "kind": "auto_stage_move",
            "from_stage": stage,
            "to_stage": "INTERVIEW",
            "score": update["total_score"],
            "cutoff": threshold,
            "at": now,
        })
    elif outcome == "FAILED" and job_cutoffs.get("assessment") is not None and stage == "ASSESSMENT":
        cand_set["stage"] = "REJECTED"
        cand_set["previous_stage"] = stage
        await db.score_audit.insert_one({
            "candidate_id": cand["slug"],
            "kind": "auto_stage_move",
            "from_stage": stage,
            "to_stage": "REJECTED",
            "score": update["total_score"],
            "cutoff": threshold,
            "at": now,
        })
    await db.candidates.update_one({"slug": cand["slug"]}, {"$set": cand_set})
    await auth_service.log_activity(
        db,
        doc.get("created_by") or "system",
        "assessment_" + status.lower(),
        f"{cand.get('name')}: {outcome} {update['total_score']}% ({reason})",
    )

    if outcome == "PASSED":
        try:
            from app.api.v1.interviews import ensure_candidate_interview
            updated_cand = await db.candidates.find_one({"slug": cand["slug"]}) or {**cand, **cand_set}
            await ensure_candidate_interview(db, redis, updated_cand, created_by=doc.get("created_by") or "system")
        except Exception as exc:
            log.warning("Auto-interview provisioning after assessment pass failed: %s", exc)

    cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
    ser = await publish_candidate(db, redis, cand["slug"])
    await broadcast_ws_event(
        "assessment:completed",
        {**_event_payload(doc, cand, cand_comp), "stage": (ser or {}).get("stage")},
    )

    if invalidated:
        await notify_recruiters(
            db,
            cand_comp,
            "Assessment terminated",
            f"{cand.get('name')}'s attempt was ended by the proctoring limit. Review the evidence before deciding.",
            tone="crimson",
            action={"label": "Review evidence", "tab": "assessments"},
        )
    await email_recruiter(
        db,
        doc.get("created_by"),
        f"Assessment {'ended' if invalidated else 'submitted'}: {cand.get('name')}",
        f"{cand.get('name')} ({cand.get('role')}) {'was stopped by the proctoring limit' if invalidated else 'submitted the assessment'} "
        f"with a score of {update['total_score']}% ({outcome.lower()}).",
    )
    if not invalidated:
        await notify_recruiters(
            db,
            cand_comp,
            "Assessment submitted",
            f"{cand.get('name')} scored {update['total_score']}% ({outcome.lower()}).",
            tone="olive" if outcome == "PASSED" else "amber",
            action={"label": "Open results", "tab": "assessments"},
        )
    return _normalise(doc)


async def ensure_candidate_assessment(
    db: AsyncIOMotorDatabase,
    redis: Any,
    cand: Dict[str, Any],
    created_by: str = "system",
) -> Optional[Dict[str, Any]]:
    """Automatically provision a scheduled assessment for a candidate in the ASSESSMENT stage if none exists."""
    if not cand or not cand.get("slug") or not cand.get("email"):
        return None
    if str(cand.get("stage") or "").upper() == "REJECTED":
        return None

    existing = await db.assessments.find_one(
        {"candidate_id": cand["slug"], "status": {"$in": ["SCHEDULED", "IN_PROGRESS", "COMPLETED"]}},
        sort=[("created_at", -1)],
    )
    if existing:
        existing = await _lapse_if_needed(db, redis, _normalise(existing), cand)
        if existing["status"] in ("SCHEDULED", "IN_PROGRESS", "COMPLETED"):
            return existing

    job = await db.jobs.find_one({"slug": cand.get("job_id")}) if cand.get("job_id") else None
    owner_id = created_by if created_by != "system" else (job or {}).get("created_by_id") or "system"
    cfg = await _get_config(db, {"sub": owner_id})
    challenge = _pick_challenge(cfg.get("challenge_id"), cfg.get("difficulty", "Medium"))
    now = utcnow()
    snapshot = {
        "format": cfg["format"],
        "question_count": cfg["question_count"],
        "difficulty": cfg.get("difficulty"),
        "domain": cfg.get("domain"),
        "time_limit_minutes": _time_limit(cfg),
        "pass_threshold": cfg["pass_threshold"],
        "tab_switch_auto_submit": bool(cfg["tab_switch_auto_submit"]),
        "max_violations": int(cfg["max_violations"]),
    }
    cand_comp = str(cand.get("company_id") or (job or {}).get("company_id") or "").strip()
    assessment_id = f"asm-{secrets.token_hex(8)}"
    doc = {
        "assessment_id": assessment_id,
        "candidate_id": cand["slug"],
        "company_id": cand_comp,
        "candidate_name": cand.get("name"),
        "invited_email": str(cand["email"]).lower(),
        "role": cand.get("role"),
        "job_id": cand.get("job_id"),
        "created_by": owner_id,
        "challenge_id": challenge["id"],
        "challenge_title": challenge["title"],
        "difficulty": challenge["difficulty"],
        "status": "SCHEDULED",
        "outcome": None,
        "config": snapshot,
        "strikes": 0,
        "proctoring_violations": [],
        "proctoring_risk": {"risk_score": 0, "risk_level": "LOW", "total_violations": 0},
        "created_at": now,
        "updated_at": now,
        "expires_at": now + timedelta(days=settings.assessment_link_valid_days),
        "started_at": None,
        "deadline_at": None,
        "submitted_at": None,
        "retake_of": None,
    }
    await db.assessments.insert_one(doc)
    await db.candidates.update_one({"slug": cand["slug"]}, {"$set": {"updated_at": now}})
    await publish_candidate(db, redis, cand["slug"])
    await broadcast_ws_event(
        "assessment:assigned",
        {
            **_event_payload(doc, cand, cand_comp),
            "challenge_title": challenge["title"],
            "format": snapshot["format"],
            "time_limit_minutes": snapshot["time_limit_minutes"],
            "path": f"/assessment/{assessment_id}",
        },
    )
    return _normalise(doc)


# ------------------------------ recruiter: configuration ------------------------------

@router.get("/config")
async def get_assessment_config(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    db = db_from(request)
    await staff_company(db, claims)
    cfg = await _get_config(db, claims)
    bank = {
        "mcq": await db.question_bank.count_documents({"type": "mcq", "active": {"$ne": False}}),
        "theory": await db.question_bank.count_documents({"type": "theory", "active": {"$ne": False}}),
    }
    return {
        "config": cfg,
        "effective_time_limit_minutes": _time_limit(cfg),
        "available_formats": list(FORMATS),
        "question_bank": bank,
        "challenges": [
            {"id": k, "title": v["title"], "difficulty": v["difficulty"], "category": v["category"]}
            for k, v in CHALLENGES.items()
        ],
    }


@router.post("/configure")
async def update_assessment_config(
    body: AssessmentConfigIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    if body.challenge_id and body.challenge_id not in CHALLENGES:
        raise ApiError(422, "Unknown coding challenge")
    db = db_from(request)
    staff = await staff_company(db, claims)
    doc = {
        "format": body.format,
        "question_count": body.question_count,
        "difficulty": body.difficulty,
        "domain": body.domain.strip(),
        "ai_prompt": body.ai_prompt.strip(),
        "ai_model": body.ai_model.strip() or "sonnet",
        "challenge_id": body.challenge_id,
        "time_limit_minutes": body.time_limit_minutes,
        "pass_threshold": body.pass_threshold
        if body.pass_threshold is not None
        else settings.assessment_default_pass_threshold,
        "tab_switch_auto_submit": body.tab_switch_auto_submit,
        "max_violations": body.max_violations
        if body.max_violations is not None
        else settings.assessment_default_max_violations,
        "company_id": staff["company_id"],
        "updated_at": utcnow(),
    }
    await db.assessment_configs.update_one(
        {"config_key": _owner_key(claims)}, {"$set": {"config_key": _owner_key(claims), **doc}}, upsert=True
    )
    await broadcast_ws_event(
        "assessment:config_updated",
        {"owner": claims["sub"], "company_id": staff["company_id"], "format": body.format},
    )
    return {"status": "ok", "config": await _get_config(db, claims), "effective_time_limit_minutes": _time_limit(doc)}


# ------------------------------ recruiter: question bank ------------------------------

@router.get("/question-bank")
async def list_question_bank(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    db = db_from(request)
    staff = await staff_company(db, claims)
    rows = [
        r
        async for r in db.question_bank.find(
            {"$or": [{"company_id": {"$in": [None, ""]}}, {"company_id": staff["company_id"]}]},
            {"_id": 0},
        ).sort("qid", 1)
    ]
    return {"questions": rows, "total": len(rows)}


@router.post("/question-bank", status_code=201)
async def add_question(body: QuestionIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    staff = await staff_company(db, claims)
    doc: Dict[str, Any] = {
        "qid": new_question_id(body.type),
        "type": body.type,
        "category": body.category.strip(),
        "prompt": body.prompt.strip(),
        "active": True,
        "source": "recruiter",
        "created_by": claims["sub"],
        "company_id": staff["company_id"],
    }
    if body.type == "mcq":
        options = [o.strip() for o in (body.options or []) if o and o.strip()]
        if len(options) < 2 or len(options) > 6:
            raise ApiError(422, "Provide between 2 and 6 answer options")
        ans_val = body.correct_answer if isinstance(body.correct_answer, int) else (body.correct_answers[0] if body.correct_answers else None)
        if ans_val is None or not 0 <= int(ans_val) < len(options):
            raise ApiError(422, "Select which option is correct")
        doc["options"] = options
        doc["correct_answer"] = int(ans_val)
    elif body.type == "multi_select":
        options = [o.strip() for o in (body.options or []) if o and o.strip()]
        if len(options) < 2 or len(options) > 6:
            raise ApiError(422, "Provide between 2 and 6 answer options")
        raw_ans = body.correct_answers if body.correct_answers is not None else (
            body.correct_answer if isinstance(body.correct_answer, list) else ([body.correct_answer] if isinstance(body.correct_answer, int) else [])
        )
        ans_list = sorted(list({int(x) for x in raw_ans if 0 <= int(x) < len(options)}))
        if not ans_list:
            raise ApiError(422, "Select at least one correct option index")
        doc["options"] = options
        doc["correct_answers"] = ans_list
    else:
        doc["title"] = (body.title or body.category).strip()
    await db.question_bank.insert_one(doc)
    doc.pop("_id", None)
    return {"question": doc}


@router.delete("/question-bank/{qid}")
async def retire_question(qid: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    staff = await staff_company(db, claims)
    res = await db.question_bank.update_one(
        {"qid": qid, "$or": [{"company_id": staff["company_id"]}, {"created_by": staff["user_id"]}]},
        {"$set": {"active": False}},
    )
    if res.matched_count == 0:
        raise ApiError(404, "Question not found")
    return {"status": "ok"}


# ------------------------------ recruiter: links and review ------------------------------

@router.get("")
async def list_assessments(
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
        # Personal scope: only assessments created by this recruiter or for their personal candidates within their company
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

    docs = [d async for d in db.assessments.find(query).sort("created_at", -1).limit(500)]
    slugs = list({d.get("candidate_id") for d in docs if d.get("candidate_id")})
    stages = {
        c["slug"]: str(c.get("stage") or "screening").lower()
        async for c in db.candidates.find({"slug": {"$in": slugs}}, {"slug": 1, "stage": 1})
    }
    out = []
    for d in docs:
        d = _normalise(d)
        view = _recruiter_view(d)
        view["candidate_stage"] = stages.get(d.get("candidate_id"), "screening")
        out.append(view)
    return {"assessments": out, "total": len(out)}


@router.post("/links", status_code=201)
async def issue_link(body: LinkIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Issue an assessment link bound to the candidate's account (email)."""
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
        raise ApiError(409, "This candidate was rejected. Restore them before issuing an assessment.")
    if not cand.get("email"):
        raise ApiError(409, "This candidate has no email address, so the link cannot be bound to an account.")

    existing = await db.assessments.find_one(
        {"candidate_id": cand["slug"], "status": {"$in": list(OPEN_STATES)}}, sort=[("created_at", -1)]
    )
    if existing:
        existing = await _lapse_if_needed(db, redis, _normalise(existing), cand)
    if existing and existing["status"] in OPEN_STATES:
        return {
            "assessment": _recruiter_view(existing),
            "path": f"/assessment/{existing['assessment_id']}",
            "email_hint": mask_email(cand.get("email")),
            "reused": True,
        }

    previous = await db.assessments.find_one(
        {"candidate_id": cand["slug"], "status": {"$in": ["COMPLETED", "INVALIDATED"]}}, sort=[("created_at", -1)]
    )
    if previous and not body.retake:
        raise ApiError(
            409,
            "This candidate already attempted the assessment. A retake needs your explicit authorisation.",
            code="RETAKE_REQUIRES_AUTHORIZATION",
        )

    cfg = await _get_config(db, claims)
    challenge = _pick_challenge(body.challenge_id or cfg.get("challenge_id"), cfg.get("difficulty", "Medium"))
    now = utcnow()
    snapshot = {
        "format": cfg["format"],
        "question_count": cfg["question_count"],
        "difficulty": cfg.get("difficulty"),
        "domain": cfg.get("domain"),
        "time_limit_minutes": _time_limit(cfg),
        "pass_threshold": cfg["pass_threshold"],
        "tab_switch_auto_submit": bool(cfg["tab_switch_auto_submit"]),
        "max_violations": int(cfg["max_violations"]),
    }
    assessment_id = f"asm-{secrets.token_hex(8)}"
    doc = {
        "assessment_id": assessment_id,
        "candidate_id": cand["slug"],
        "company_id": staff["company_id"],
        "candidate_name": cand.get("name"),
        "invited_email": str(cand["email"]).lower(),
        "role": cand.get("role"),
        "job_id": cand.get("job_id"),
        "created_by": claims["sub"],
        "challenge_id": challenge["id"],
        "challenge_title": challenge["title"],
        "difficulty": challenge["difficulty"],
        "status": "SCHEDULED",
        "outcome": None,
        "config": snapshot,
        "strikes": 0,
        "proctoring_violations": [],
        "proctoring_risk": {"risk_score": 0, "risk_level": "LOW", "total_violations": 0},
        "created_at": now,
        "updated_at": now,
        "expires_at": now + timedelta(days=settings.assessment_link_valid_days),
        "started_at": None,
        "deadline_at": None,
        "submitted_at": None,
        "retake_of": previous["assessment_id"] if previous else None,
    }
    await db.assessments.insert_one(doc)

    cand_set: Dict[str, Any] = {"updated_at": now}
    if str(cand.get("stage") or "").upper() == "SCREENING":
        cand_set["stage"] = "ASSESSMENT"
    await db.candidates.update_one({"slug": cand["slug"]}, {"$set": cand_set})
    await auth_service.log_activity(
        db, claims["sub"], "assessment_assigned", f"{cand.get('name')}: {challenge['title']} ({snapshot['format']})"
    )

    path = f"/assessment/{assessment_id}"
    emailed = await mailer.send_email(
        cand.get("email"),
        "Your assessment is ready",
        f"Hello {cand.get('name')},\n\nYou have been invited to complete an assessment for the "
        f"{cand.get('role')} role. Sign in with this email address to begin:\n\n{mailer.public_base_url()}{path}\n\n"
        f"You will have {snapshot['time_limit_minutes']} minutes once you start. The link is valid for "
        f"{settings.assessment_link_valid_days} days.",
    )

    ser = await publish_candidate(db, redis, cand["slug"])
    await broadcast_ws_event(
        "assessment:assigned",
        {
            "assessment_id": assessment_id,
            "id": cand["slug"],
            "candidate_id": cand["slug"],
            "company_id": staff["company_id"],
            "email": cand.get("email"),
            "path": path,
            "stage": (ser or {}).get("stage"),
        },
    )
    doc.pop("_id", None)
    return {
        "assessment": _recruiter_view(doc),
        "path": path,
        "email_hint": mask_email(cand.get("email")),
        "emailed": emailed,
        "reused": False,
    }


@router.get("/{assessment_id}/report")
async def assessment_report(assessment_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Full audit view for recruiters: answers, timings, revisions, violations."""
    require_recruiter(claims)
    db = db_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=False)
    view = _recruiter_view(doc, detail=True)
    view["candidate_email"] = cand.get("email")
    view["candidate_stage"] = str(cand.get("stage") or "").lower()
    view["risk"] = calculate_risk_score(doc.get("proctoring_violations") or [])
    return {"assessment": view}


@router.post("/{assessment_id}/retake", status_code=201)
async def authorize_retake(assessment_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """SRS 5.5: a new attempt exists only because a recruiter allowed it."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=False)
    if doc["status"] in OPEN_STATES:
        raise ApiError(409, "This attempt is still open.")
    return await issue_link(LinkIn(candidate_id=cand["slug"], retake=True), request, claims)


@router.get("/{assessment_id}/evidence/{evidence_path:path}")
async def get_proctoring_evidence(
    assessment_id: str, evidence_path: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    require_recruiter(claims)
    if not evidence_path.startswith(f"evidence/{assessment_id}/") or ".." in evidence_path:
        raise ApiError(404, "Evidence not found")

    # Multi-tenant organization authorization gate
    db = db_from(request)
    await _load(db, assessment_id, claims, owner=False)

    minio_client = getattr(request.app.state, "minio", None)
    if not minio_client:
        raise ApiError(503, "Evidence storage is unavailable")
    try:
        stream = minio_client.get_object(EVIDENCE_BUCKET, evidence_path)
        return Response(content=stream.read(), media_type="image/jpeg")
    except Exception:
        raise ApiError(404, "Evidence not found")


# ------------------------------ candidate: the room ------------------------------

@router.get("/{assessment_id}")
async def get_assessment(assessment_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Room state for the candidate (or a read-only summary for recruiters)."""
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=False)
    doc = await _lapse_if_needed(db, redis, doc, cand)
    if doc["status"] == "EXPIRED":
        raise ApiError(410, "This assessment link has expired. Ask the recruiter for a new one.", code="LINK_EXPIRED")
    if is_candidate(claims):
        return {"assessment": _candidate_view(doc, include_questions=True)}
    return {"assessment": _recruiter_view(doc)}


@router.post("/start")
async def start_assessment_by_spec(
    body: StartAssessmentIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Start assessment by candidate / job conforming to SRS Table 3.2 POST /api/v1/assessments/start."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)

    cand = None
    if body.candidate_id:
        cand = await db.candidates.find_one({"slug": body.candidate_id})
        if not cand and len(body.candidate_id) == 24:
            try:
                from bson import ObjectId
                cand = await db.candidates.find_one({"_id": ObjectId(body.candidate_id)})
            except Exception:
                pass
    if not cand and is_candidate(claims):
        cand = await db.candidates.find_one(
            {"$or": [{"user_id": claims.get("sub")}, {"email": str(claims.get("email") or "").lower()}]},
            sort=[("updated_at", -1)],
        )

    if not cand:
        raise ApiError(404, "Candidate record not found")
    await authorize_candidate_owner(db, cand, claims, "Assessment")

    query: Dict[str, Any] = {"candidate_id": cand["slug"]}
    if body.job_id:
        query["job_id"] = body.job_id
    doc = await db.assessments.find_one(query, sort=[("created_at", -1)])
    if not doc:
        cfg = await _get_config(db, claims)
        challenge = _pick_challenge(cfg.get("challenge_id"), cfg.get("difficulty", "Medium"))
        now = utcnow()
        snapshot = {
            "format": cfg["format"],
            "question_count": cfg["question_count"],
            "difficulty": cfg.get("difficulty"),
            "domain": cfg.get("domain"),
            "time_limit_minutes": _time_limit(cfg),
            "pass_threshold": cfg["pass_threshold"],
            "tab_switch_auto_submit": bool(cfg["tab_switch_auto_submit"]),
            "max_violations": int(cfg["max_violations"]),
        }
        assessment_id = f"asm-{secrets.token_hex(8)}"
        doc = {
            "assessment_id": assessment_id,
            "candidate_id": cand["slug"],
            "candidate_name": cand.get("name"),
            "invited_email": str(cand.get("email") or "").lower(),
            "role": cand.get("role"),
            "job_id": cand.get("job_id"),
            "created_by": claims.get("sub", "system"),
            "challenge_id": challenge["id"],
            "challenge_title": challenge["title"],
            "difficulty": challenge["difficulty"],
            "status": "SCHEDULED",
            "outcome": None,
            "config": snapshot,
            "strikes": 0,
            "proctoring_violations": [],
            "proctoring_risk": {"risk_score": 0, "risk_level": "LOW", "total_violations": 0},
            "created_at": now,
            "updated_at": now,
            "expires_at": now + timedelta(days=settings.assessment_link_valid_days),
            "started_at": None,
            "deadline_at": None,
            "submitted_at": None,
        }
        await db.assessments.insert_one(doc)

    started_res = await start_assessment(doc["assessment_id"], request, claims)
    cand_view = started_res.get("assessment") or {}
    return {
        "session_id": doc["assessment_id"],
        "time_limit_minutes": (doc.get("config") or {}).get("time_limit_minutes", 30),
        "randomized_questions": cand_view.get("mcq_questions", []),
        "assessment": cand_view,
    }


@router.post("/{assessment_id}/start")
async def start_assessment(assessment_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=True)
    doc = await _lapse_if_needed(db, redis, doc, cand)

    if doc["status"] == "EXPIRED":
        raise ApiError(410, "This assessment link has expired. Ask the recruiter for a new one.", code="LINK_EXPIRED")
    if doc["status"] in ("COMPLETED", "INVALIDATED"):
        return {"assessment": _candidate_view(doc)}
    if doc["status"] == "IN_PROGRESS":
        await db.assessments.update_one({"assessment_id": assessment_id}, {"$set": {"last_seen_at": utcnow()}})
        return {"assessment": _candidate_view(doc, include_questions=True)}

    cfg = dict(doc["config"] or {})
    recruiter_cfg = await _get_config(db, {"sub": doc.get("created_by") or "system"})
    ai_prompt = (cfg.get("ai_prompt") or recruiter_cfg.get("ai_prompt") or cfg.get("domain") or "").strip()
    ai_model = (cfg.get("ai_model") or recruiter_cfg.get("ai_model") or "sonnet").strip()
    role_title = doc.get("role") or cand.get("role") or ""

    from app.services.question_bank import _infer_non_coding_from_text
    use_ai_prompt = bool(ai_prompt) or _infer_non_coding_from_text(f"{role_title} {ai_prompt}")

    if use_ai_prompt:
        ai_gen = await generate_ai_assessment_from_prompt(
            db,
            prompt_text=ai_prompt or f"Assessment for {role_title}",
            role_title=role_title,
            total_questions=int(cfg.get("question_count") or 8),
            model_choice=ai_model,
        )
        mcq = ai_gen.get("mcq") or []
        theory = ai_gen.get("theory") or []
        cfg["format"] = ai_gen.get("format") or cfg.get("format", "MCQ")
        cfg["ai_prompt"] = ai_prompt
        cfg["ai_model"] = ai_model
        if not ai_gen.get("include_coding", False):
            doc["challenge_id"] = None
            doc["challenge_title"] = ai_gen.get("domain_title") or f"{role_title} Assessment"
    else:
        mcq, theory = await build_question_set(db, cfg["format"], int(cfg["question_count"]), cfg.get("domain"))

    if cfg["format"] != "CODING" and not mcq and not theory:
        raise ApiError(503, "The question bank has no active questions for this test. Contact the recruiter.")
    now = utcnow()
    deadline = now + timedelta(minutes=int(cfg["time_limit_minutes"]))
    started = await db.assessments.update_one(
        {"assessment_id": assessment_id, "status": "SCHEDULED"},
        {
            "$set": {
                "status": "IN_PROGRESS",
                "started_at": now,
                "deadline_at": deadline,
                "last_seen_at": now,
                "config": cfg,
                "challenge_id": doc.get("challenge_id"),
                "challenge_title": doc.get("challenge_title"),
                "questions": {"mcq": mcq, "theory": theory},
                "answers_state": {"mcq": {}, "theory": {}, "code": None, "language": "python"},
                "updated_at": now,
            }
        },
    )
    fresh = _normalise(await db.assessments.find_one({"assessment_id": assessment_id}))
    if started.modified_count:
        cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
        await broadcast_ws_event("assessment:started", _event_payload(fresh, cand, cand_comp))
        await notify_recruiters(
            db, cand_comp, "Assessment started", f"{cand.get('name')} began the assessment.", tone="ink",
            action={"label": "Monitor", "tab": "assessments"},
        )
    return {"assessment": _candidate_view(fresh, include_questions=True)}


@router.put("/{assessment_id}/autosave")
async def autosave(assessment_id: str, body: AutosaveIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Persist in-progress answers (SRS FR-2.5) and keep the attempt alive."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=True)
    doc = await _lapse_if_needed(db, redis, doc, cand)
    if doc["status"] != "IN_PROGRESS":
        return {"closed": True, "assessment": _candidate_view(doc)}

    now = utcnow()
    previous = doc.get("answers_state") or {}
    changed = [
        qid for qid, val in {**body.mcq, **body.theory}.items()
        if (previous.get("mcq") or {}).get(qid) != val and (previous.get("theory") or {}).get(qid) != val
    ]
    state = {
        "mcq": body.mcq,
        "theory": body.theory,
        "code": body.code if body.code is not None else previous.get("code"),
        "language": body.language if body.language in LANGUAGES else previous.get("language", "python"),
    }
    update: Dict[str, Any] = {
        "$set": {
            "answers_state": state,
            "last_seen_at": now,
            "updated_at": now,
            "timings": {**(doc.get("timings") or {}), **{k: max(0, v) for k, v in body.timings.items()}},
        }
    }
    if changed:
        update["$push"] = {
            "answer_history": {"$each": [{"qid": q, "at": now} for q in changed[:50]], "$slice": -500}
        }
    await db.assessments.update_one({"assessment_id": assessment_id, "status": "IN_PROGRESS"}, update)
    return {
        "saved_at": now.isoformat(),
        "seconds_left": _seconds_left(doc),
        "strikes": int(doc.get("strikes") or 0),
    }


@router.post("/{assessment_id}/run")
async def run_assessment_code(
    assessment_id: str, body: RunCodeIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Run the candidate's code against the visible sample cases only."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    if body.language not in LANGUAGES:
        raise ApiError(422, "Unsupported language")
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=True)
    doc = await _lapse_if_needed(db, redis, doc, cand)
    if doc["status"] != "IN_PROGRESS":
        raise ApiError(409, "This attempt is closed", code="ATTEMPT_CLOSED")
    challenge = CHALLENGES.get(doc.get("challenge_id") or "")
    if not challenge:
        raise ApiError(409, "This assessment has no coding section")
    result = await run_test_cases(body.source_code, body.language, challenge["sample_test_cases"])
    await db.assessments.update_one({"assessment_id": assessment_id}, {"$set": {"last_seen_at": utcnow()}})
    return {"status": "ok", "test_run": result}


@router.post("/{assessment_id}/submit")
async def submit_assessment(
    assessment_id: str, body: SubmitIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=True)
    if doc["status"] == "SCHEDULED":
        raise ApiError(409, "Start the assessment before submitting it.", code="NOT_STARTED")
    if doc["status"] == "EXPIRED":
        raise ApiError(410, "This assessment link has expired.", code="LINK_EXPIRED")
    if doc["status"] == "IN_PROGRESS":
        now = utcnow()
        deadline = as_utc(doc.get("deadline_at"))
        late = bool(deadline and now >= deadline)
        # D4: Never grade answers submitted after the deadline; grade only previously autosaved answers
        doc = await _finalize(
            db,
            redis,
            doc,
            cand,
            reason="time_expired" if late else "submitted",
            payload=None if late else body,
        )
    
    sec = doc.get("section_scores") or {}
    mcq_score = sec.get("mcq", {}).get("score") if isinstance(sec.get("mcq"), dict) else sec.get("mcq")
    obj_score = mcq_score if mcq_score is not None else doc.get("total_score", 0)
    return {
        "status": "completed" if doc.get("status") == "COMPLETED" else "ok",
        "objective_score": obj_score,
        "auto_graded": True,
        "assessment": _candidate_view(doc),
    }


@router.post("/{assessment_id}/abandon")
async def abandon_assessment(
    assessment_id: str, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Permanently lock and finalize an assessment when the candidate closes the tab or deletes/leaves the test."""
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=True)
    if doc["status"] == "IN_PROGRESS":
        doc = await _finalize(
            db,
            redis,
            doc,
            cand,
            reason="tab_closed",
            invalidate="Attempt ended permanently because the assessment tab or window was closed.",
        )
    elif doc["status"] == "SCHEDULED":
        body = {}
        try:
            body = await request.json()
        except Exception:
            pass
        if body.get("delete"):
            now = utcnow()
            await db.assessments.update_one(
                {"assessment_id": assessment_id},
                {
                    "$set": {
                        "status": "INVALIDATED",
                        "outcome": "FAILED",
                        "invalidation_reason": "Assessment was cancelled/deleted by the candidate and cannot be retaken.",
                        "submitted_at": now,
                        "updated_at": now,
                    }
                },
            )
            doc = _normalise(await db.assessments.find_one({"assessment_id": assessment_id}) or doc)
    return {"status": "closed", "assessment": _candidate_view(doc)}


@router.post("/{assessment_id}/telemetry")
@router.post("/{assessment_id}/proctor-event")
async def receive_proctor_event(
    assessment_id: str, body: ProctorEventIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    doc, cand = await _load(db, assessment_id, claims, owner=True)
    doc = await _lapse_if_needed(db, redis, doc, cand)
    if doc["status"] != "IN_PROGRESS":
        return {
            "status": "closed",
            "logged": False,
            "violation_count": int(doc.get("strikes") or 0),
            "terminate": doc["status"] == "INVALIDATED",
            "assessment": _candidate_view(doc),
        }

    cfg = doc.get("config") or {}
    v_type = body.event_type or body.type or "telemetry"
    if v_type == "tab_blur":
        v_type = "tab_switch"
    v_detail = body.detail or f"{v_type} event recorded at {body.timestamp or utcnow()}"
    res = await log_proctor_violation(
        db=db,
        assessment_id=assessment_id,
        violation_type=v_type,
        detail=v_detail,
        snapshot_base64=body.snapshot_base64,
        minio_client=getattr(request.app.state, "minio", None),
        max_violations=int(cfg.get("max_violations", settings.assessment_default_max_violations)),
        zero_tolerance_tab=bool(cfg.get("tab_switch_auto_submit")),
    )
    if res.get("recorded"):
        cand_comp = (await resolve_candidate_company(db, cand)).get("company_id", "")
        await broadcast_ws_event(
            "proctor:alert",
            {
                "assessment_id": assessment_id,
                "candidate_id": cand.get("slug"),
                "user_id": cand.get("user_id"),
                "email": cand.get("email"),
                "company_id": cand_comp,
                "candidate_name": cand.get("name"),
                "violation": {k: v for k, v in res["violation"].items() if k != "evidence_url"},
                "strikes": res["strikes"],
                "risk": res["risk"],
            },
        )
    strikes_count = int(res.get("strikes", 0))
    if strikes_count == 0 and res.get("recorded"):
        strikes_count = 1
    out = {
        "status": "ok",
        "logged": bool(res.get("recorded", False)),
        "violation_count": strikes_count,
        "recorded": res.get("recorded", False),
        "strikes": res.get("strikes", 0),
        "max_violations": res.get("max_violations", cfg.get("max_violations")),
        "terminate": False,
    }
    if res.get("terminate"):
        fresh = _normalise(await db.assessments.find_one({"assessment_id": assessment_id}) or doc)
        fresh = await _finalize(db, redis, fresh, cand, reason="proctoring", invalidate=res["terminate_reason"])
        out["terminate"] = True
        out["assessment"] = _candidate_view(fresh)
    return out
