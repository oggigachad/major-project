"""Cindy Autonomous Agent API endpoints.

Enables recruiters to trigger autonomous recruitment cycles, inspect agent logs,
chat with Cindy to configure assessment questions (MCQ/Theory/Coding/Count),
and candidate career coaching powered by KodeKloud Claude Haiku.
"""

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.core.access import is_candidate, require_recruiter
from app.core.ai_client import run_ai_completion
from app.core.config import get_settings
from app.core.guards import ApiError, origin_allowed
from app.core.tenancy import staff_company
from app.services.cindy_agent import cindy_agent

log = logging.getLogger("evalix.cindy")
router = APIRouter(prefix="/cindy", tags=["cindy-agent"])


class CindyRunIn(BaseModel):
    auto_advance: bool = Field(default=True, description="Whether to automatically advance qualified candidates")
    min_screen_match: int = Field(default=75, ge=50, le=100, description="Minimum resume match % to advance to assessment")
    min_assessment_score: int = Field(default=70, ge=40, le=100, description="Minimum assessment score to advance to interview")


class CindyChatIn(BaseModel):
    message: str = Field(min_length=1)


@router.get("/status")
async def get_cindy_status(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Return Cindy agent operational status and last run metadata for the recruiter's company."""
    require_recruiter(claims)
    db = db_from(request)
    staff = await staff_company(db, claims)
    recent_runs = [
        {k: v for k, v in doc.items() if k != "_id"}
        async for doc in db.cindy_runs.find({"company_id": staff["company_id"]}).sort("started_at", -1).limit(5)
    ]
    return {
        "agent_name": "Cindy Autonomous Recruiter",
        "is_running": cindy_agent.is_running,
        "last_run_at": recent_runs[0].get("completed_at") if recent_runs else None,
        "recent_runs": recent_runs,
    }


@router.post("/run")
async def trigger_cindy_autopilot(
    payload: CindyRunIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Trigger an autonomous recruitment triage and advancement cycle over own company."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    staff = await staff_company(db, claims)
    result = await cindy_agent.execute_autopilot_cycle(
        db,
        redis=redis_from(request),
        qdrant=getattr(request.app.state, "qdrant", None),
        actor_id=staff["user_id"],
        company_id=staff["company_id"],
        company_domain=staff["company_domain"],
        auto_advance=payload.auto_advance,
        min_screen_match=payload.min_screen_match,
        min_assessment_score=payload.min_assessment_score,
    )
    return result


@router.post("/chat")
async def chat_with_cindy(
    payload: CindyChatIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Chat with Cindy to adjust pipeline configurations or inquire about candidate status."""
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    staff = await staff_company(db, claims)
    text = payload.message.lower().strip()
    now = datetime.now(timezone.utc)
    settings = get_settings()

    # Check if recruiter is configuring assessment format or question count
    detected_count = None
    count_match = re.search(r"\b(5|10|15|20)\b", text)
    if count_match:
        detected_count = int(count_match.group(1))

    detected_format = None
    if "mcq" in text and "theory" in text:
        detected_format = "HYBRID"
    elif "mcq" in text or "multiple choice" in text:
        detected_format = "MCQ"
    elif "theory" in text or "concept" in text:
        detected_format = "THEORY"
    elif "code" in text or "coding" in text:
        detected_format = "CODING"
    elif "hybrid" in text:
        detected_format = "HYBRID"

    key = f"assessment:{claims['sub']}"
    cfg = await db.assessment_configs.find_one({"config_key": key}) or await db.assessment_configs.find_one(
        {"config_key": "active_assessment_config"}
    ) or {}

    if detected_count or detected_format:
        update_doc = {
            "config_key": key,
            "format": detected_format or cfg.get("format", "HYBRID"),
            "question_count": detected_count or cfg.get("question_count", 10),
            "difficulty": cfg.get("difficulty", "Medium"),
            "domain": cfg.get("domain", ""),
            "challenge_id": cfg.get("challenge_id"),
            "time_limit_minutes": cfg.get("time_limit_minutes"),
            "pass_threshold": cfg.get("pass_threshold"),
            "tab_switch_auto_submit": bool(cfg.get("tab_switch_auto_submit", False)),
            "max_violations": cfg.get("max_violations"),
            "updated_at": now,
        }
        update_doc = {k: v for k, v in update_doc.items() if v is not None or k in ("challenge_id", "time_limit_minutes")}
        await db.assessment_configs.update_one({"config_key": key}, {"$set": update_doc}, upsert=True)
        await broadcast_ws_event(
            "assessment:config_updated",
            {"owner": claims["sub"], "company_id": staff["company_id"], "format": update_doc["format"]},
        )
        reply = (
            f"The assessment is now set to {update_doc['question_count']} questions in {update_doc['format']} format. "
            "It applies to every link you issue from now on; links already sent keep the settings they were issued with."
        )
        return {"reply": reply, "action": "assessment_configured", "config": {k: v for k, v in update_doc.items() if k != "config_key"}}

    if any(k in text for k in ["question", "assessment", "mcq", "theory", "test", "format"]):
        reply = (
            f"The assessment is currently set to {cfg.get('question_count', 10)} questions in {cfg.get('format', 'HYBRID')} format. "
            "Tell me, for example, 'set 15 questions in MCQ and theory format', or change the full set of rules "
            "from the Assessments tab."
        )
        return {"reply": reply, "action": "prompt_assessment_setup"}

    # Dynamic AI assistance via Claude Haiku
    if settings.ai_provider == "kodekloud":
        try:
            ai_reply = run_ai_completion(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are Cindy, the autonomous recruiter and AI pipeline co-pilot for EvalixAI. "
                            "You assist recruiters with candidate screening, setting up technical assessments, and managing hiring pipelines. "
                            "Be professional, direct, and actionable in 2-3 sentences."
                        ),
                    },
                    {"role": "user", "content": payload.message},
                ],
                model=getattr(settings, "ai_model_haiku", "claude-haiku-5-5"),
                temperature=0.3,
                max_tokens=250,
            )
            if ai_reply and len(ai_reply.strip()) > 10:
                return {"reply": ai_reply.strip(), "action": "general_help"}
        except Exception as exc:
            log.warning("Cindy chat AI response failed: %s", exc)

    return {
        "reply": (
            "I'm Cindy. I can run resume screening, advance candidates who score above your threshold, "
            "and set up your assessment round (format and number of questions)."
        ),
        "action": "general_help",
    }


class CandidateCoachIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post("/coach")
async def cindy_candidate_coach(
    payload: CandidateCoachIn,
    request: Request,
    claims: Dict[str, Any] = Depends(get_payload),
):
    """Candidate career coaching and interview preparation powered by Cindy (Claude Haiku)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    if not is_candidate(claims):
        raise ApiError(403, "Candidate access required")
    db = db_from(request)
    settings = get_settings()

    cand = await db.candidates.find_one({"user_id": claims.get("sub")})
    if not cand:
        email = str(claims.get("email") or "").strip().lower()
        cand = await db.candidates.find_one({"email": email}) if email else None

    text = payload.message.lower().strip()
    role = cand.get("role", "Software Engineer") if cand else "Open Position"
    stage = str(cand.get("stage", "screening")).lower() if cand else "screening"
    matched = cand.get("matched", []) if cand else []
    missing = cand.get("missing", []) if cand else []

    # Dynamic Haiku-powered coaching response
    if settings.ai_provider == "kodekloud":
        try:
            coach_prompt = (
                f"You are Cindy, an empathetic and highly knowledgeable AI career & interview coach for EvalixAI.\n"
                f"Candidate role: {role}\n"
                f"Current recruitment stage: {stage}\n"
                f"Candidate skills: {', '.join(matched) if matched else 'Foundational technical skills'}\n"
                f"Skills to develop: {', '.join(missing) if missing else 'None'}\n\n"
                f"Candidate asks: {payload.message}\n\n"
                f"Provide concise, practical, empowering advice (2 short paragraphs max). Focus on interview and assessment readiness."
            )
            ai_reply = run_ai_completion(
                messages=[
                    {"role": "system", "content": "You are Cindy, EvalixAI's official career and interview coach."},
                    {"role": "user", "content": coach_prompt},
                ],
                model=getattr(settings, "ai_model_haiku", "claude-haiku-5-5"),
                temperature=0.3,
                max_tokens=400,
            )
            if ai_reply and len(ai_reply.strip()) > 20:
                return {
                    "reply": ai_reply.strip(),
                    "suggestions": [
                        "How should I prepare for the assessment?",
                        "Give me interview tips",
                        "Review my skills for this role",
                    ],
                    "stage": stage,
                    "role": role,
                }
        except Exception as exc:
            log.warning("Cindy candidate coach AI response failed: %s", exc)

    # Contextual guidance fallback tailored to the candidate's exact application stage and role
    if any(k in text for k in ["assessment", "test", "coding", "exam", "proctor", "time"]):
        reply = (
            f"For your {role} assessment: Expect timed challenges testing core fundamentals and problem solving. "
            "Make sure your webcam is active and permissions are granted, as proctoring monitors tab focus and environment. "
            "You can test your code using the built-in compiler before final submission."
        )
        suggestions = ["What are the proctoring rules?", "How is code evaluated?", "Can I retake if my network drops?"]
    elif any(k in text for k in ["interview", "questions", "speak", "voice", "answer", "tips"]):
        reply = (
            f"For your AI interview for {role}: You'll interact directly with our AI interviewer. "
            "Structure your responses using the STAR method (Situation, Task, Action, Result). "
            "Speak clearly into your microphone—the evaluator assesses technical depth, communication clarity, and problem-solving rationale."
        )
        suggestions = ["Give me a practice question for this role", "How is communication scored?", "What if I get nervous?"]
    elif any(k in text for k in ["skill", "resume", "match", "improve"]):
        matched_str = ", ".join(matched[:4]) if matched else "your submitted skills"
        missing_str = ", ".join(missing[:3]) if missing else "role-specific design patterns"
        reply = (
            f"Analyzing your profile for {role}: Strong match found on {matched_str}. "
            f"To boost your readiness, review key concepts in: {missing_str}. "
            "You can update your skills anytime in your Profile & Resume tab."
        )
        suggestions = ["How can I update my profile?", "How is profile match calculated?", "Can I upload a revised resume?"]
    else:
        reply = (
            f"Hello! I'm Cindy, your career prep coach for the {role} position. "
            f"Your application is currently at the {stage.capitalize()} stage. "
            "Ask me anything about preparing for your technical assessment, practicing for your AI interview, or strengthening your skills profile!"
        )
        suggestions = ["How should I prepare for the assessment?", "Give me interview tips", "Review my skills for this role"]

    return {
        "reply": reply,
        "suggestions": suggestions,
        "stage": stage,
        "role": role,
    }
