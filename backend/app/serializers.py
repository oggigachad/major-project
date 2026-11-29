"""Serializers: MongoDB documents -> the exact camelCase JSON shapes the
frontend dashboard consumes (mirrors the reference TS implementation)."""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

# Avatar chip palettes (index-stable with the frontend design system).
AVATAR_TONES: List[str] = [
    "bg-[#dde0b8] text-[#454e1e]",
    "bg-[#e8dfc9] text-[#6b5d21]",
    "bg-[#dfe3e0] text-[#3d4a42]",
    "bg-[#efe0d4] text-[#7a4b32]",
    "bg-[#e4dcec] text-[#544468]",
    "bg-[#f0e0e0] text-[#8a4444]",
]


def initials_of(name: str) -> str:
    return "".join(p[0] for p in name.split()[:2]).upper()


def tone_for(slug: str, name: str) -> str:
    numeric = re.search(r"\d+", slug)
    if numeric:
        # Seeded candidates (c1, c2, …) keep their original tone by index.
        return AVATAR_TONES[(int(numeric.group(0)) - 1) % len(AVATAR_TONES)]
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) % 997
    return AVATAR_TONES[h % len(AVATAR_TONES)]


def _aware(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def ago_from_minutes(minutes: int) -> str:
    if minutes >= 1440:
        return f"{minutes // 1440}d ago"
    if minutes >= 60:
        return f"{max(1, minutes // 60)}h ago"
    return f"{max(1, int(minutes))}m ago"


def age_minutes(stamp: Any, fallback_minutes: int = 0) -> int:
    """Minutes since a stored timestamp - computed on read so it never goes stale."""
    moment = _aware(stamp)
    if moment is None:
        return fallback_minutes
    return max(0, int((datetime.now(timezone.utc) - moment).total_seconds() // 60))


def serialize_candidate(row: Dict[str, Any]) -> Dict[str, Any]:
    # Defensive .get()s: candidate docs come from several writers (portal
    # sign-up, recruiter upload, manual create) that don't set every field.
    created = row.get("created_at")
    applied_minutes = age_minutes(created, (row.get("applied_days_ago", 0) or 0) * 1440)
    applied_days = applied_minutes // 1440
    updated_minutes = age_minutes(row.get("updated_at"), row.get("updated_minutes_ago", 0) or 0)
    return {
        "id": row.get("slug"),
        "slug": row.get("slug"),
        "name": row.get("name"),
        "email": row.get("email"),
        "role": row.get("role"),
        "jobId": row.get("job_id"),
        "userId": row.get("user_id"),
        "company_id": row.get("company_id") or "",
        "companyId": row.get("company_id") or "",
        "companyName": row.get("company_name") or "Evalix AI",
        "companyLogoUrl": row.get("company_logo_url"),
        "location": row.get("location"),
        "initials": initials_of(row.get("name") or ""),
        "avatarClass": tone_for(row.get("slug") or "", row.get("name") or ""),
        "appliedDays": applied_days,
        "appliedAt": "today" if applied_minutes < 1440 else f"{applied_days}d ago",
        "updated": ago_from_minutes(updated_minutes),
        "stage": str(row.get("stage") or "screening").lower(),
        "match": row.get("match", 0),
        "composite": row.get("composite_score"),
        "scores": {
            "resume": row.get("resume_score", 0),
            "assessment": row.get("assessment_score", 0),
            "interview": row.get("interview_score", 0),
            "task": row.get("task_score", 0),
        },
        "source": row.get("source", ""),
        "shortlisted": bool(row.get("shortlisted")),
        "phone": row.get("phone") or (row.get("parsed_profile") or {}).get("phone"),
        "summary": row.get("summary", ""),
        "matched": row.get("matched") or [],
        "unverifiedSkills": row.get("unverified_skills") or [],
        "unverified_skills": row.get("unverified_skills") or [],
        "missing": row.get("missing") or [],
        "parsedProfile": row.get("parsed_profile"),
        "parsed_profile": row.get("parsed_profile"),
        "duplicateOf": row.get("duplicate_of"),
        "duplicate_of": row.get("duplicate_of"),
        "isDuplicate": bool(row.get("duplicate_of")),
        "assessmentSections": row.get("assessment_sections") or [],
        "interview": row.get("interview"),
        "interviewScorecard": (row.get("interview") or {}).get("scorecard") or row.get("interview_scorecard"),
        "task": {
            **row.get("task", {}),
            "sourceCode": row.get("task", {}).get("source_code") or row.get("task", {}).get("sourceCode"),
        } if row.get("task") else None,
        "profilePhotoUrl": row.get("profile_photo_url"),
        "resumeUrl": row.get("resume_url"),
        "resumeLocked": bool(row.get("resume_locked") or row.get("resume_url")),
        "proctoringFlags": [
            {k: f.get(k) for k in ("type", "detail", "timestamp", "strike", "evidence_url")}
            for f in (row.get("proctoring_flags") or [])
        ],
        "withdrawn": bool(row.get("withdrawn")),
    }


def serialize_job(row: Dict[str, Any]) -> Dict[str, Any]:
    posted_minutes = age_minutes(row.get("created_at"), (row.get("posted_days_ago", 0) or 0) * 1440)
    return {
        "id": row.get("slug"),
        "title": row.get("title"),
        "dept": row.get("dept"),
        "company_id": row.get("company_id") or "",
        "companyId": row.get("company_id") or "",
        "companyName": row.get("company_name") or "Evalix AI",
        "companyLogoUrl": row.get("company_logo_url"),
        "location": row.get("location"),
        "type": row.get("employment_type"),
        "status": str(row.get("status") or "open").lower(),
        "posted": "today" if posted_minutes < 1440 else f"{posted_minutes // 1440}d ago",
        "pipeline": row.get("pipeline") or [0, 0, 0, 0, 0],
        "description": row.get("description") or "",
        "requiredSkills": row.get("required_skills") or [],
        "minExperience": row.get("min_experience_years"),
        "weights": row.get("weights"),
        "cutoffs": row.get("cutoffs"),
    }
