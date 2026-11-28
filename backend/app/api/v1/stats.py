import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from app.api.deps import db_from, get_payload, redis_from
from app.api.v1.ws import broadcast_ws_event
from app.core.access import require_recruiter
from app.core.guards import ApiError, origin_allowed
from app.core.tenancy import staff_company
from app.services.stats_service import generate_dynamic_insight, get_stats

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("")
async def stats(
    request: Request,
    scope: str = "personal",
    claims: Dict[str, Any] = Depends(get_payload),
):
    require_recruiter(claims)
    db = db_from(request)
    redis = redis_from(request)
    staff = await staff_company(db, claims)
    norm_scope = "company" if str(scope).lower() == "company" else "personal"
    return await get_stats(
        db,
        redis,
        user_id=staff["user_id"],
        company_id=staff["company_id"],
        scope=norm_scope,
    )


@router.post("/insights/generate")
async def generate_insight(
    request: Request,
    scope: str = "personal",
    claims: Dict[str, Any] = Depends(get_payload),
):
    require_recruiter(claims)
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    staff = await staff_company(db, claims)
    user_id = staff["user_id"]
    comp_id = staff["company_id"]
    norm_scope = "company" if str(scope).lower() == "company" else "personal"
    insight = await generate_dynamic_insight(
        db,
        redis,
        user_id=user_id if norm_scope == "personal" else None,
        company_id=comp_id,
    )
    fresh_stats = await get_stats(
        db,
        redis,
        force=True,
        user_id=user_id,
        company_id=comp_id,
        scope=norm_scope,
    )

    await broadcast_ws_event("stats:updated", fresh_stats)
    await broadcast_ws_event("insight:new", insight)
    return {"insight": insight, "stats": fresh_stats}

