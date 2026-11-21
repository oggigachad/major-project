"""Proctoring for timed assessments.

Responsibilities:
  - risk scoring from the recorded violations (0-100)
  - evidence snapshot storage in object storage
  - atomic violation logging with de-duplication and strike counting

Whether an attempt is terminated is decided here from the limits stored on
the assessment (set by the recruiter when the link was issued); the caller
performs the actual finalisation.
"""

import base64
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from minio import Minio
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.db.minio import EVIDENCE_BUCKET, upload_bytes

log = logging.getLogger("evalix.proctoring")

VIOLATION_WEIGHTS = {
    "tab_switch": 20,
    "tab_blur": 20,
    "window_blur": 15,
    "browser_switch": 20,
    "face_missing": 15,
    "multiple_faces": 35,
    "phone_detected": 40,
    "object_detected": 35,
    "screen_share_detected": 40,
    "screen_record_detected": 40,
    "right_click": 10,
    "clipboard_action": 15,
    "devtools_shortcut": 30,
    "audio_spike": 10,
    "camera_covered": 25,
    "fullscreen_exit": 15,
    "devtools_open": 35,
}

# Events that count against the recruiter-configured violation limit.
STRIKE_TYPES = {
    "tab_switch",
    "tab_blur",
    "window_blur",
    "browser_switch",
    "face_missing",
    "multiple_faces",
    "phone_detected",
    "object_detected",
    "screen_share_detected",
    "screen_record_detected",
    "clipboard_action",
    "devtools_shortcut",
    "camera_covered",
    "fullscreen_exit",
    "devtools_open",
}

ALLOWED_TYPES = set(VIOLATION_WEIGHTS)
MAX_SNAPSHOT_BYTES = 750 * 1024


def _as_utc(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def calculate_risk_score(violations: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_penalty = 0
    event_counts: Dict[str, int] = {}
    for v in violations:
        v_type = v.get("type", "")
        total_penalty += VIOLATION_WEIGHTS.get(v_type, 5)
        event_counts[v_type] = event_counts.get(v_type, 0) + 1

    risk_score = min(100, max(0, total_penalty))
    risk_level = "HIGH" if risk_score >= 50 else "MEDIUM" if risk_score >= 25 else "LOW"
    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "total_violations": len(violations),
        "breakdown": event_counts,
    }


def _store_snapshot(
    minio_client: Optional[Minio], assessment_id: str, snapshot_base64: Optional[str]
) -> Optional[str]:
    if not snapshot_base64:
        return None
    try:
        import os
        from app.core.config import get_settings
        payload = snapshot_base64.split(",", 1)[1] if "," in snapshot_base64 else snapshot_base64
        image_bytes = base64.b64decode(payload, validate=False)
        if not image_bytes or len(image_bytes) > MAX_SNAPSHOT_BYTES:
            return None
        object_name = f"evidence/{assessment_id}/{uuid.uuid4().hex[:12]}.jpg"
        upload_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "uploads"))
        dest_path = os.path.join(upload_dir, object_name)
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        with open(dest_path, "wb") as f:
            f.write(image_bytes)
        if minio_client:
            try:
                from app.db.minio import ensure_bucket
                ensure_bucket(minio_client)
                upload_bytes(minio_client, EVIDENCE_BUCKET, object_name, image_bytes, content_type="image/jpeg")
                upload_bytes(minio_client, get_settings().minio_bucket, object_name, image_bytes, content_type="image/jpeg")
            except Exception as exc:
                log.warning("minio snapshot upload fallback: %s", type(exc).__name__)
        return f"/api/v1/uploads/file/{object_name}"
    except Exception as exc:
        log.warning("could not store proctoring snapshot: %s", type(exc).__name__)
        return None


async def log_proctor_violation(
    db: AsyncIOMotorDatabase,
    assessment_id: str,
    violation_type: str,
    detail: str,
    snapshot_base64: Optional[str] = None,
    minio_client: Optional[Minio] = None,
    max_violations: int = 3,
    zero_tolerance_tab: bool = False,
    dedupe_seconds: float = 2.0,
) -> Dict[str, Any]:
    """Record one proctoring event against an in-progress attempt."""
    now = datetime.now(timezone.utc)
    if violation_type not in ALLOWED_TYPES:
        violation_type = "window_blur"

    current = await db.assessments.find_one(
        {"assessment_id": assessment_id}, {"proctoring_violations": {"$slice": -1}, "strikes": 1}
    )
    if not current:
        return {"recorded": False, "terminate": False, "strikes": 0}

    last = (current.get("proctoring_violations") or [None])[-1]
    if last and last.get("type") == violation_type:
        last_at = _as_utc(last.get("timestamp"))
        if last_at and (now - last_at) < timedelta(seconds=dedupe_seconds):
            return {
                "recorded": False,
                "terminate": False,
                "strikes": int(current.get("strikes") or 0),
                "max_violations": max_violations,
            }

    is_strike = violation_type in STRIKE_TYPES
    record = {
        "id": f"viol-{uuid.uuid4().hex[:8]}",
        "type": violation_type,
        "detail": detail[:300],
        "evidence_url": _store_snapshot(minio_client, assessment_id, snapshot_base64),
        "strike": is_strike,
        "timestamp": now.isoformat(),
    }

    updated = await db.assessments.find_one_and_update(
        {"assessment_id": assessment_id, "status": "IN_PROGRESS"},
        {
            "$push": {"proctoring_violations": record},
            "$inc": {"strikes": 1 if is_strike else 0},
            "$set": {"updated_at": now},
        },
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        return {"recorded": False, "terminate": False, "strikes": int(current.get("strikes") or 0)}

    violations = updated.get("proctoring_violations") or []
    risk = calculate_risk_score(violations)
    await db.assessments.update_one({"assessment_id": assessment_id}, {"$set": {"proctoring_risk": risk}})

    strikes = int(updated.get("strikes") or 0)
    terminate = False
    reason = None
    if zero_tolerance_tab and violation_type == "tab_switch":
        terminate = True
        reason = "Leaving the assessment window is not permitted for this test."
    elif is_strike and strikes > max_violations:
        terminate = True
        reason = f"The limit of {max_violations} integrity violations was exceeded."

    return {
        "recorded": True,
        "violation": record,
        "risk": risk,
        "strikes": strikes,
        "max_violations": max_violations,
        "terminate": terminate,
        "terminate_reason": reason,
    }
