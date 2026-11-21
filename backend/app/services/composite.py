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
    """None means the stage has not produced a score yet."""
    scores = cand.get("scores") or {}

    def pick(*names: str) -> Optional[float]:
        for name in names:
            value = cand.get(name)
            if value is None:
                value = scores.get(name.replace("_score", ""))
            if isinstance(value, (int, float)) and value > 0:
                return float(value)
        return None

    return {
        "resume": pick("resume_score"),
        "assessment": pick("assessment_score"),
        "interview": pick("interview_score"),
        "coding": pick("task_score"),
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
