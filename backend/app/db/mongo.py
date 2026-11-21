"""MongoDB connection and index management using Motor (asyncio)."""

import logging
from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
import pymongo

from app.core.config import get_settings

log = logging.getLogger("evalix.db.mongo")
settings = get_settings()


def create_mongo_client() -> AsyncIOMotorClient:
    return AsyncIOMotorClient(
        settings.mongodb_url,
        serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
        tz_aware=True,
    )


async def ping_mongo(client: AsyncIOMotorClient) -> bool:
    try:
        await client.admin.command("ping")
        return True
    except Exception as exc:
        log.warning("MongoDB ping failed: %s", exc)
        return False


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create indexes for users, jobs, candidates, sessions, and activity logs."""
    try:
        await db.users.create_index([("email", pymongo.ASCENDING)], unique=True)
        try:
            await db.users.drop_index("phone_1")
        except Exception:
            pass
        await db.users.create_index(
            [("phone", pymongo.ASCENDING)],
            unique=True,
            partialFilterExpression={"phone": {"$type": "string", "$gt": ""}},
        )
        await db.users.create_index([("id", pymongo.ASCENDING)], unique=True)

        await db.sessions.create_index([("id", pymongo.ASCENDING)], unique=True)
        await db.sessions.create_index([("user_id", pymongo.ASCENDING)])
        await db.sessions.create_index([("expires_at", pymongo.ASCENDING)], expireAfterSeconds=0)

        await db.jobs.create_index([("slug", pymongo.ASCENDING)], unique=True)
        await db.jobs.create_index([("created_at", pymongo.DESCENDING)])

        await db.candidates.create_index([("slug", pymongo.ASCENDING)], unique=True)
        await db.candidates.create_index([("job_id", pymongo.ASCENDING)])
        await db.candidates.create_index([("stage", pymongo.ASCENDING)])
        await db.candidates.create_index([("match", pymongo.DESCENDING)])

        await db.assessments.create_index([("assessment_id", pymongo.ASCENDING)], unique=True)
        await db.assessments.create_index([("candidate_id", pymongo.ASCENDING)])
        await db.assessment_configs.create_index([("config_key", pymongo.ASCENDING)], unique=True)
        await db.assessments.create_index([("candidate_id", pymongo.ASCENDING), ("status", pymongo.ASCENDING)])
        await db.interview_sessions.create_index([("session_id", pymongo.ASCENDING)], unique=True)
        await db.interview_sessions.create_index([("candidate_id", pymongo.ASCENDING), ("status", pymongo.ASCENDING)])
        await db.candidates.create_index([("email", pymongo.ASCENDING), ("job_id", pymongo.ASCENDING)])
        await db.candidates.create_index([("user_id", pymongo.ASCENDING)])
        await db.notifications.create_index([("created_at", pymongo.DESCENDING)])
        await db.score_audit.create_index([("candidate_id", pymongo.ASCENDING), ("at", pymongo.DESCENDING)])
        await db.screening_results.create_index([("candidate_id", pymongo.ASCENDING), ("job_id", pymongo.ASCENDING)], unique=True)
        await db.screening_results.create_index([("candidate_id", pymongo.ASCENDING)])

        await db.activity_log.create_index([("created_at", pymongo.DESCENDING)])
        await db.activity_log.create_index([("company_id", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)])
        await db.companies.create_index([("company_id", pymongo.ASCENDING)], unique=True)
        await db.companies.create_index([("canonical_brand", pymongo.ASCENDING)], unique=True)

        # Multi-tenant & ownership indexes for scalable recruiter/company queries
        await db.users.create_index([("company_id", pymongo.ASCENDING), ("org_role", pymongo.ASCENDING)])
        await db.jobs.create_index([("company_id", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)])
        await db.jobs.create_index([("owner_id", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)])
        await db.candidates.create_index([("company_id", pymongo.ASCENDING), ("stage", pymongo.ASCENDING)])
        await db.candidates.create_index([("owner_id", pymongo.ASCENDING), ("match", pymongo.DESCENDING)])
        await db.notifications.create_index([("company_id", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)])
        await db.verification_tokens.create_index([("email", pymongo.ASCENDING)])
        await db.verification_tokens.create_index([("expires_at", pymongo.ASCENDING)], expireAfterSeconds=0)
    except Exception as exc:
        log.warning("Failed to create mongo indexes: %s", exc)


def user_public(user: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not user:
        return None
    role = user.get("role", "RECRUITER")
    org_role = user.get("org_role") or ("OWNER" if role == "RECRUITER" else "CANDIDATE")
    membership_status = user.get("company_membership_status") or "APPROVED"
    return {
        "id": user.get("id") or str(user.get("_id", "")),
        "name": user.get("name"),
        "email": user.get("email"),
        "role": role,
        "org_role": org_role,
        "company_membership_status": membership_status,
        "phone": user.get("phone"),
        "location": user.get("location"),
        "skills": user.get("skills"),
        "experience": user.get("experience"),
        "education": user.get("education"),
        "profile_photo_url": user.get("profile_photo_url"),
        "resume_url": user.get("resume_url"),
        "company_name": user.get("company_name"),
        "company_id": user.get("company_id"),
        "designation": user.get("designation"),
        "company_description": user.get("company_description"),
        "website": user.get("website"),
        "company_domain": user.get("company_domain"),
        "company_logo_url": user.get("company_logo_url"),
        "company_docs_url": user.get("company_docs_url"),
        "email_verified": bool(user.get("email_verified", False)),
    }

