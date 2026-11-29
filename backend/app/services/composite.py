"""Composite candidate score (SRS FR-5.1).

    composite = w_r * resume + w_a * assessment + w_i * interview + w_c * coding

Weights come from the job (recruiter-configured, sum to 1.0); jobs created
before weights existed use the platform defaults. A stage that has
not been attempted yet is left out and the remaining weights are
re-normalised, so a candidate is never penalised for a round they have not
been invited to.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

STAGES = ("resume", "assessment", "interview", "coding")

DEFAULT_WEIGHTS: Dict[str, float] = {
    "resume": 0.25,
    "assessment": 0.25,
    "interview": 0.30,
    "coding": 0.20,
}


def normalise_weights(raw: Optional[Dict[str, Any]]) -> Dict[str, float]:
    weights: Dict[str, float] = {}
    for key in STAGES:
        try:
            value = float((raw or {}).get(key, DEFAULT_WEIGHTS[key]))
        except (TypeError, ValueError):
            value = DEFAULT_WEIGHTS[key]
        weights[key] = max(0.0, value)
    total = sum(weights.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {k: v / total for k, v in weights.items()}


def candidate_stage_scores(cand: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """None means the stage has not been attempted yet.
    A completed stage scored 0 is returned as 0.0 (never dropped as 'not attempted' — fixes D3)."""
    scores = cand.get("scores") or {}

    def raw_val(field: str, short_key: str) -> Optional[float]:
        val = cand.get(field)
        if val is None:
            val = scores.get(short_key)
        if isinstance(val, (int, float)):
            return float(val)
        return None

    # 1. Resume screening
    r_val = raw_val("resume_score", "resume")
    r_attempted = (
        (r_val is not None and r_val > 0)
        or (cand.get("match") or 0) > 0
        or bool(cand.get("parsed_profile"))
        or bool(cand.get("resume_text"))
        or bool(cand.get("resume_locked"))
    )
    resume_score = (r_val if r_val is not None else 0.0) if r_attempted else None

    # 2. Assessment
    a_val = raw_val("assessment_score", "assessment")
    a_res = cand.get("assessment_result")
    a_attempted = (
        (a_val is not None and a_val > 0)
        or (isinstance(a_res, dict) and a_res.get("status") in ("COMPLETED", "INVALIDATED", "PASSED", "FAILED"))
        or bool(cand.get("assessment_sections"))
    )
    assessment_score = (a_val if a_val is not None else 0.0) if a_attempted else None

    # 3. Interview
    i_val = raw_val("interview_score", "interview")
    i_obj = cand.get("interview")
    i_attempted = (
        (i_val is not None and i_val > 0)
        or (
            isinstance(i_obj, dict)
            and (
                bool(i_obj.get("completed"))
                or bool(i_obj.get("completed_at"))
                or bool(i_obj.get("verdict"))
                or isinstance(i_obj.get("scorecard"), dict)
            )
        )
    )
    interview_score = (i_val if i_val is not None else 0.0) if i_attempted else None

    # 4. Coding task
    c_val = raw_val("task_score", "task")
    t_obj = cand.get("task")
    c_attempted = (
        (c_val is not None and c_val > 0)
        or (
            isinstance(t_obj, dict)
            and bool(str(t_obj.get("source_code") or t_obj.get("sourceCode") or "").strip())
        )
    )
    coding_score = (c_val if c_val is not None else 0.0) if c_attempted else None

    return {
        "resume": resume_score,
        "assessment": assessment_score,
        "interview": interview_score,
        "coding": coding_score,
    }


def compute_composite(cand: Dict[str, Any], weights: Optional[Dict[str, Any]] = None) -> Optional[int]:
    w = normalise_weights(weights)
    stage_scores = candidate_stage_scores(cand)
    present = {k: v for k, v in stage_scores.items() if v is not None}
    if not present:
        return None
    denom = sum(w[k] for k in present)
    if denom <= 0:
        return None
    return round(sum(w[k] * v for k, v in present.items()) / denom)


async def refresh_composite(db: AsyncIOMotorDatabase, slug: str) -> Optional[int]:
    """Recompute and persist the composite for one candidate; audit trail kept."""
    cand = await db.candidates.find_one({"slug": slug})
    if not cand:
        return None
    job = await db.jobs.find_one({"slug": cand.get("job_id")}) if cand.get("job_id") else None
    composite = compute_composite(cand, (job or {}).get("weights"))
    if composite != cand.get("composite_score"):
        await db.candidates.update_one({"slug": slug}, {"$set": {"composite_score": composite}})
        await db.score_audit.insert_one(
            {
                "candidate_id": slug,
                "kind": "composite_recompute",
                "previous": cand.get("composite_score"),
                "value": composite,
                "weights": normalise_weights((job or {}).get("weights")),
                "at": datetime.now(timezone.utc),
            }
        )
    return composite
