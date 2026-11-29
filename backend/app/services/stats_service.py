"""Dashboard statistics, computed from the live collections on every
request that misses the short Redis cache. Nothing here is seeded or typed
in: the funnel, the weekly flow, the insights and the upcoming interviews
are all derived from candidates, jobs, assessments and interview sessions.
"""

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from app.serializers import age_minutes

log = logging.getLogger("evalix.stats")

CACHE_KEY = "cache:stats"
CACHE_TTL = 30
WEEKS = 8
LATE_STAGES = ("INTERVIEW", "OFFER", "HIRED")
OFFER_STAGES = ("OFFER", "HIRED")


async def invalidate_stats_cache(redis: Optional[Redis]) -> None:
    if redis is None:
        return
    try:
        keys = [k async for k in redis.scan_iter("cache:stats*")]
        if keys:
            await redis.delete(*keys)
        else:
            await redis.delete(CACHE_KEY)
    except Exception:
        pass


def _reached(c: Dict[str, Any]) -> List[bool]:
    """[applied, screened, assessed, interviewed, offered] for one candidate."""
    stage = str(c.get("stage") or "").upper()
    prev = str(c.get("previous_stage") or "").upper()
    effective = prev if stage == "REJECTED" and prev else stage
    screened = (c.get("resume_score") or 0) > 0 or effective not in ("", "SCREENING")
    assessed = (c.get("assessment_score") or 0) > 0 or bool(c.get("assessment_result")) or effective in LATE_STAGES
    interviewed = (c.get("interview_score") or 0) > 0 or effective in OFFER_STAGES
    offered = effective in OFFER_STAGES
    return [True, screened, assessed, interviewed, offered]


async def job_pipelines(db: AsyncIOMotorDatabase) -> Dict[str, List[int]]:
    """Live per-job funnel counts. Replaces hand-maintained counters."""
    totals: Dict[str, List[int]] = {}
    async for c in db.candidates.find({}, {"job_id": 1, "stage": 1, "previous_stage": 1, "resume_score": 1,
                                          "assessment_score": 1, "assessment_result": 1, "interview_score": 1}):
        key = c.get("job_id") or ""
        row = totals.setdefault(key, [0, 0, 0, 0, 0])
        for i, hit in enumerate(_reached(c)):
            row[i] += 1 if hit else 0
    return totals


def _week_start(moment: datetime) -> datetime:
    day = moment.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


def _build_insights(facts: Dict[str, int]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    if facts["top_matches"]:
        out.append({"tone": "olive", "text": f"{facts['top_matches']} candidate(s) are above a 90% match."})
    if facts["stale_top"]:
        out.append({"tone": "amber", "text": f"{facts['stale_top']} strong candidate(s) have had no update for five days or more."})
    if facts["assessment_waiting"]:
        out.append({"tone": "ink", "text": f"{facts['assessment_waiting']} assessment(s) were sent and have not been started."})
    if facts["interview_waiting"]:
        out.append({"tone": "ink", "text": f"{facts['interview_waiting']} interview(s) are scheduled and waiting for the candidate."})
    if facts["flagged"]:
        out.append({"tone": "amber", "text": f"{facts['flagged']} attempt(s) were stopped by proctoring and need your review."})
    if not out and facts["total"] == 0:
        out.append({"tone": "ink", "text": "No candidates yet. Publish a role or upload resumes to begin."})
    return out


async def get_stats(
    db: AsyncIOMotorDatabase,
    redis: Optional[Redis],
    force: bool = False,
    *,
    user_id: Optional[str] = None,
    company_id: Optional[str] = None,
    scope: str = "personal",
) -> Dict[str, Any]:
    cache_key = f"{CACHE_KEY}:{scope}:{user_id if scope == 'personal' and user_id else (company_id or 'global')}"
    if not force and redis is not None:
        try:
            cached = await redis.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            pass

    now = datetime.now(timezone.utc)
    if scope == "personal" and user_id:
        job_filter: Dict[str, Any] = {"created_by_id": user_id}
        if company_id:
            job_filter["company_id"] = company_id
        jobs = [j async for j in db.jobs.find(job_filter, {"slug": 1, "status": 1})]
        personal_job_slugs = [j["slug"] for j in jobs if j.get("slug")]
        cand_or: List[Dict[str, Any]] = [{"created_by_id": user_id}, {"created_by": user_id}]
        if company_id:
            cand_or = [
                {"created_by_id": user_id, "company_id": company_id},
                {"created_by": user_id, "company_id": company_id},
            ]
        if personal_job_slugs:
            cand_or.append({"job_id": {"$in": personal_job_slugs}})
        candidates = [c async for c in db.candidates.find({"$or": cand_or})]
    elif company_id:
        jobs = [j async for j in db.jobs.find({"company_id": company_id}, {"slug": 1, "status": 1})]
        company_job_slugs = [j["slug"] for j in jobs if j.get("slug")]
        cand_or = [{"company_id": company_id}]
        if company_job_slugs:
            cand_or.append({"job_id": {"$in": company_job_slugs}})
        candidates = [c async for c in db.candidates.find({"$or": cand_or})]
    else:
        candidates = []
        jobs = []

    cand_slugs = [c["slug"] for c in candidates if c.get("slug")]

    funnel_counts = [0, 0, 0, 0, 0]
    for c in candidates:
        for i, hit in enumerate(_reached(c)):
            funnel_counts[i] += 1 if hit else 0
    hired = sum(1 for c in candidates if str(c.get("stage") or "").upper() == "HIRED")

    matches = [c["match"] for c in candidates if isinstance(c.get("match"), (int, float)) and c["match"] > 0]
    assessed = [c["assessment_score"] for c in candidates if (c.get("assessment_score") or 0) > 0]

    # Weekly applications and shortlists, oldest week first.
    first = _week_start(now) - timedelta(weeks=WEEKS - 1)
    labels: List[str] = []
    applied = [0] * WEEKS
    shortlisted = [0] * WEEKS
    for i in range(WEEKS):
        labels.append((first + timedelta(weeks=i)).strftime("%b %d"))
    for c in candidates:
        created = c.get("created_at")
        if not isinstance(created, datetime):
            continue
        idx = int((_week_start(created) - first).days // 7)
        if 0 <= idx < WEEKS:
            applied[idx] += 1
            if c.get("shortlisted"):
                shortlisted[idx] += 1

    top_matches = sum(1 for c in candidates if (c.get("match") or 0) >= 90)
    stale_top = sum(
        1 for c in candidates if (c.get("match") or 0) >= 90 and age_minutes(c.get("updated_at"), 0) >= 7200
    )
    assess_filter: Dict[str, Any] = {"candidate_id": {"$in": cand_slugs}}
    facts = {
        "total": len(candidates),
        "top_matches": top_matches,
        "stale_top": stale_top,
        "assessment_waiting": (
            await db.assessments.count_documents({**assess_filter, "status": "SCHEDULED"})
            if cand_slugs
            else 0
        ),
        "interview_waiting": (
            await db.interview_sessions.count_documents({**assess_filter, "status": "READY"})
            if cand_slugs
            else 0
        ),
        "flagged": (
            await db.assessments.count_documents({**assess_filter, "status": "INVALIDATED"})
            if cand_slugs
            else 0
        ),
    }
    insights = _build_insights(facts)
    insight_filter: Dict[str, Any] = {"source": "ai"}
    if scope == "personal" and user_id:
        insight_filter["user_id"] = user_id
    elif company_id:
        insight_filter["company_id"] = company_id
    saved = [i async for i in db.insights.find(insight_filter).sort("created_at", -1).limit(2)]
    insights += [{"tone": i.get("tone", "ink"), "text": i["text"]} for i in saved if i.get("text")]

    upcoming: List[Dict[str, Any]] = []
    if cand_slugs:
        sess_query: Dict[str, Any] = {
            "status": {"$in": ["READY", "IN_PROGRESS"]},
            "candidate_id": {"$in": cand_slugs},
        }
        sessions = db.interview_sessions.find(sess_query).sort("created_at", -1).limit(4)
        async for sess in sessions:
            cand = next((c for c in candidates if c.get("slug") == sess.get("candidate_id")), None)
            if not cand:
                continue
            mins = age_minutes(sess.get("started_at") or sess.get("created_at"), 0)
            upcoming.append(
                {
                    "id": cand["slug"],
                    "name": cand.get("name"),
                    "role": cand.get("role"),
                    "when": ("In progress" if sess["status"] == "IN_PROGRESS" else f"Invited {max(1, mins // 60) if mins >= 60 else mins}{'h' if mins >= 60 else 'm'} ago"),
                    "readiness": cand.get("match", 0),
                }
            )

    stats: Dict[str, Any] = {
        "scope": scope,
        "company_id": company_id or "",
        "target_user_id": user_id if scope == "personal" and user_id else "",
        "kpis": {
            "activeJobs": sum(1 for j in jobs if str(j.get("status") or "").upper() == "OPEN"),
            "totalCandidates": len(candidates),
            "assessmentRate": round(sum(assessed) / len(assessed)) if assessed else 0,
            "avgMatch": round(sum(matches) / len(matches)) if matches else 0,
        },
        "flow": {"labels": labels, "applied": applied, "shortlisted": shortlisted},
        "funnel": [
            {"label": "Applied", "value": funnel_counts[0]},
            {"label": "AI-screened", "value": funnel_counts[1]},
            {"label": "Assessed", "value": funnel_counts[2]},
            {"label": "Interviewed", "value": funnel_counts[3]},
            {"label": "Offers", "value": funnel_counts[4]},
            {"label": "Hired", "value": hired},
        ],
        "insights": insights,
        "upcoming": upcoming,
    }

    if redis is not None:
        try:
            await redis.set(cache_key, json.dumps(stats), ex=CACHE_TTL)
        except Exception:
            pass
    return stats


async def generate_dynamic_insight(
    db: AsyncIOMotorDatabase,
    redis: Optional[Redis],
    *,
    user_id: Optional[str] = None,
    company_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Ask the AI provider for one sentence about the live pipeline and keep it."""
    base_filter: Dict[str, Any] = {}
    if user_id:
        job_q: Dict[str, Any] = {"created_by_id": user_id}
        if company_id:
            job_q["company_id"] = company_id
        personal_jobs = [j["slug"] async for j in db.jobs.find(job_q, {"slug": 1})]
        or_clauses: List[Dict[str, Any]] = (
            [
                {"created_by_id": user_id, "company_id": company_id},
                {"created_by": user_id, "company_id": company_id},
            ]
            if company_id
            else [{"created_by_id": user_id}, {"created_by": user_id}]
        )
        if personal_jobs:
            or_clauses.append({"job_id": {"$in": personal_jobs}})
        base_filter = {"$or": or_clauses}
    elif company_id:
        base_filter = {"company_id": company_id}
    else:
        return {"tone": "ink", "text": "No company workspace configured.", "company_id": ""}

    total = await db.candidates.count_documents(base_filter)
    screening = await db.candidates.count_documents({**base_filter, "stage": "SCREENING"})
    interview = await db.candidates.count_documents({**base_filter, "stage": "INTERVIEW"})
    top_matches = await db.candidates.count_documents({**base_filter, "match": {"$gte": 90}})
    hired = await db.candidates.count_documents({**base_filter, "stage": "HIRED"})

    text = ""
    tone = "olive" if top_matches else "ink"
    try:
        import asyncio

        from app.core.ai_client import run_ai_completion

        prompt = (
            f"Pipeline: {total} candidates, {screening} in screening, {interview} in interview, "
            f"{top_matches} above 90% match, {hired} hired. Write one practical sentence (max 22 words) "
            "for a recruiter about what to do next. Plain text only."
        )
        result = await asyncio.wait_for(
            asyncio.to_thread(run_ai_completion, [{"role": "user", "content": prompt}], None, False, 0.3, 80),
            timeout=30,
        )
        text = result.strip().strip('"').strip("'")
    except Exception as exc:
        log.warning("insight generation unavailable: %s", type(exc).__name__)

    if len(text) < 15:
        facts_text = _build_insights(
            {
                "total": total, "top_matches": top_matches, "stale_top": 0, "assessment_waiting": 0,
                "interview_waiting": 0, "flagged": 0,
            }
        )
        if facts_text:
            tone, text = facts_text[0]["tone"], facts_text[0]["text"]
        else:
            text = f"{total} candidates tracked, {hired} hired."

    await db.insights.insert_one(
        {
            "source": "ai",
            "user_id": user_id,
            "company_id": company_id,
            "tone": tone,
            "text": text,
            "created_at": datetime.now(timezone.utc),
        }
    )
    await invalidate_stats_cache(redis)
    return {"tone": tone, "text": text, "company_id": company_id or ""}
