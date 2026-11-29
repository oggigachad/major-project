"""Analytics (SRS FR-5.3, FR-5.5, FR-5.9): funnel, drop-off, time to hire,
score distribution, skills and sourcing channels, all computed from the live
collections on each request."""

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import db_from, get_payload
from app.core.access import require_recruiter
from app.core.tenancy import assert_job_in_company, staff_company
from app.services.pipeline import as_utc
from app.services.stats_service import _reached

router = APIRouter(prefix="/analytics", tags=["analytics"])

FUNNEL_LABELS = ["Applied", "Screened", "Assessed", "Interviewed", "Offered"]
SCORE_BUCKETS = [(0, 49), (50, 69), (70, 84), (85, 100)]


def _days(a: Any, b: Any) -> float | None:
    start, end = as_utc(a), as_utc(b)
    if not start or not end:
        return None
    return max(0.0, (end - start).total_seconds() / 86400)


def _compute_bias_indicators(cands: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute four-fifths (80% rule) adverse-impact ratios across non-protected pipeline cohorts
    (source channel, location, education level) — SRS FR-5.6."""
    cohorts_by_dim: Dict[str, Dict[str, List[bool]]] = {
        "source": {},
        "location": {},
        "education": {},
    }
    for c in cands:
        passed_screen = (c.get("resume_score") or 0) >= 60 or str(c.get("stage") or "").upper() in (
            "ASSESSMENT", "INTERVIEW", "OFFER", "HIRED"
        )
        src = str(c.get("source") or "Unknown").strip() or "Unknown"
        loc = str(c.get("location") or "Remote").strip() or "Remote"
        edu = str(((c.get("parsed_profile") or {}).get("education") or {}).get("degree") or "Unspecified")
        cohorts_by_dim["source"].setdefault(src, []).append(passed_screen)
        cohorts_by_dim["location"].setdefault(loc, []).append(passed_screen)
        cohorts_by_dim["education"].setdefault(edu, []).append(passed_screen)

    flags: List[Dict[str, Any]] = []
    dimensions_report: Dict[str, List[Dict[str, Any]]] = {}

    for dim, groups in cohorts_by_dim.items():
        rates = []
        for grp, outcomes in groups.items():
            if not outcomes:
                continue
            rate = sum(1 for x in outcomes if x) / len(outcomes)
            rates.append((grp, len(outcomes), rate))
        max_rate = max((r[2] for r in rates), default=0.0)
        dim_rows = []
        for grp, count, rate in sorted(rates, key=lambda x: -x[1]):
            impact_ratio = round(rate / max_rate, 2) if max_rate > 0 else 1.0
            flagged = bool(max_rate > 0 and count >= 2 and impact_ratio < 0.80)
            row = {
                "dimension": dim,
                "group": grp,
                "count": count,
                "selection_rate": round(rate * 100, 1),
                "adverse_impact_ratio": impact_ratio,
                "four_fifths_flagged": flagged,
            }
            dim_rows.append(row)
            if flagged:
                flags.append(row)
        dimensions_report[dim] = dim_rows

    return {
        "rule": "four_fifths_0.80",
        "flagged_count": len(flags),
        "has_adverse_impact": len(flags) > 0,
        "flags": flags,
        "dimensions": dimensions_report,
    }


@router.get("/overview")
async def get_analytics_overview(
    request: Request,
    scope: str = "company",
    job_id: str = "",
    claims: Dict[str, Any] = Depends(get_payload),
):
    require_recruiter(claims)
    db: AsyncIOMotorDatabase = db_from(request)

    staff = await staff_company(db, claims)
    user_id = staff["user_id"]
    comp_id = staff["company_id"]

    if job_id:
        target_job = await db.jobs.find_one({"slug": job_id})
        await assert_job_in_company(db, target_job, claims)
        jobs = [target_job]
        cands = [c async for c in db.candidates.find({"job_id": job_id})]
    elif str(scope).lower() == "personal":
        jobs = [
            j
            async for j in db.jobs.find(
                {"created_by_id": user_id, "company_id": comp_id}, {"slug": 1, "status": 1}
            )
        ]
        personal_job_slugs = [j["slug"] for j in jobs if j.get("slug")]
        cand_or: List[Dict[str, Any]] = [
            {"created_by_id": user_id, "company_id": comp_id},
            {"created_by": user_id, "company_id": comp_id},
        ]
        if personal_job_slugs:
            cand_or.append({"job_id": {"$in": personal_job_slugs}})
        cands = [c async for c in db.candidates.find({"$or": cand_or})]
    else:
        jobs = [j async for j in db.jobs.find({"company_id": comp_id}, {"slug": 1, "status": 1})]
        company_job_slugs = [j["slug"] for j in jobs if j.get("slug")]
        cand_or = [{"company_id": comp_id}]
        if company_job_slugs:
            cand_or.append({"job_id": {"$in": company_job_slugs}})
        cands = [c async for c in db.candidates.find({"$or": cand_or})]

    cand_slugs = [c["slug"] for c in cands if c.get("slug")]
    interviews = (
        [
            i
            async for i in db.interview_sessions.find(
                {"candidate_id": {"$in": cand_slugs}},
                {"status": 1},
            )
        ]
        if cand_slugs
        else []
    )
    total = len(cands)

    stage_counts = {k: 0 for k in ("screening", "assessment", "interview", "offer", "hired", "rejected")}
    for c in cands:
        st = str(c.get("stage") or "screening").lower()
        if st in stage_counts:
            stage_counts[st] += 1

    reached = [0, 0, 0, 0, 0]
    for c in cands:
        for i, hit in enumerate(_reached(c)):
            reached[i] += 1 if hit else 0

    funnel: List[Dict[str, Any]] = []
    for i, label in enumerate(FUNNEL_LABELS):
        prev = reached[i - 1] if i else reached[0]
        funnel.append(
            {
                "stage": label,
                "count": reached[i],
                "rate": round(reached[i] / reached[0] * 100) if reached[0] else 0,
                "drop_off": round((prev - reached[i]) / prev * 100) if i and prev else 0,
            }
        )
    funnel.append({"stage": "Hired", "count": stage_counts["hired"], "rate": round(stage_counts["hired"] / reached[0] * 100) if reached[0] else 0, "drop_off": 0})

    matches = [c["match"] for c in cands if (c.get("match") or 0) > 0]
    interview_scores = [c["interview_score"] for c in cands if (c.get("interview_score") or 0) > 0]
    assessment_scores = [c["assessment_score"] for c in cands if (c.get("assessment_score") or 0) > 0]

    skills: Dict[str, int] = {}
    sources: Dict[str, int] = {}
    hire_sources: Dict[str, int] = {}
    for c in cands:
        for s in c.get("matched") or []:
            skills[s] = skills.get(s, 0) + 1
        label = c.get("source") or "Unknown"
        sources[label] = sources.get(label, 0) + 1
        if str(c.get("stage") or "").upper() == "HIRED":
            hire_sources[label] = hire_sources.get(label, 0) + 1

    hired = [c for c in cands if str(c.get("stage") or "").upper() == "HIRED"]
    effective_sources = hire_sources if hire_sources else sources
    bias_info = _compute_bias_indicators(cands)
    hire_days = [d for d in (_days(c.get("created_at"), c.get("updated_at")) for c in hired) if d is not None]
    screen_days = []
    if cand_slugs:
        async for r in db.screening_results.find({"candidate_id": {"$in": cand_slugs}}, {"candidate_id": 1, "created_at": 1}):
            cand = next((c for c in cands if c.get("slug") == r.get("candidate_id")), None)
            d = _days(cand.get("created_at"), r.get("created_at")) if cand else None
            if d is not None:
                screen_days.append(d)

    def buckets(values: List[int]) -> List[Dict[str, Any]]:
        return [{"range": f"{lo}-{hi}", "count": sum(1 for v in values if lo <= v <= hi)} for lo, hi in SCORE_BUCKETS]

    completed = sum(1 for i in interviews if i.get("status") == "COMPLETED")
    return {
        "job_id": job_id or None,
        "kpis": {
            "total_applicants": total,
            "active_jobs": sum(1 for j in jobs if str(j.get("status") or "").upper() == "OPEN"),
            "avg_match_rate": round(sum(matches) / len(matches)) if matches else 0,
            "avg_interview_score": round(sum(interview_scores) / len(interview_scores)) if interview_scores else 0,
            "avg_assessment_score": round(sum(assessment_scores) / len(assessment_scores)) if assessment_scores else 0,
            "time_to_hire_days": round(sum(hire_days) / len(hire_days)) if hire_days else 0,
            "time_to_screen_days": round(sum(screen_days) / len(screen_days), 1) if screen_days else 0,
            "interview_completion_rate": round(completed / len(interviews) * 100) if interviews else 0,
            "pass_through_rate": round(reached[4] / reached[3] * 100) if reached[3] else 0,
        },
        "funnel": funnel,
        "stage_counts": stage_counts,
        "top_skills": sorted(({"skill": k, "count": v} for k, v in skills.items()), key=lambda x: -x["count"])[:8],
        "sources": sorted(({"source": k, "count": v} for k, v in effective_sources.items()), key=lambda x: -x["count"]),
        "source_of_hire": sorted(({"source": k, "count": v} for k, v in hire_sources.items()), key=lambda x: -x["count"]),
        "applicant_sources": sorted(({"source": k, "count": v} for k, v in sources.items()), key=lambda x: -x["count"]),
        "bias_indicators": bias_info,
        "fairness": bias_info,
        "score_distribution": {"match": buckets(matches), "assessment": buckets(assessment_scores), "interview": buckets(interview_scores)},
        "total_interviews": len(interviews),
    }


def _safe_csv(val: Any) -> Any:
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{val}"
    return val


@router.get("/export/csv")
@router.get("/export.csv")
async def export_ranking(request: Request, job_id: str = "", claims: Dict[str, Any] = Depends(get_payload)):
    """Ranked candidate report as CSV (SRS FR-5.4, FR-5.9) scoped to the caller's company."""
    require_recruiter(claims)
    db = db_from(request)
    staff = await staff_company(db, claims)
    comp_id = staff["company_id"]

    company_jobs = [j async for j in db.jobs.find({"company_id": comp_id}, {"slug": 1, "title": 1})]
    jobs = {j["slug"]: j.get("title", "") for j in company_jobs if j.get("slug")}

    if job_id:
        target_job = await db.jobs.find_one({"slug": job_id})
        await assert_job_in_company(db, target_job, claims)
        query: Dict[str, Any] = {"job_id": job_id}
    else:
        cand_or: List[Dict[str, Any]] = [{"company_id": comp_id}]
        if jobs:
            cand_or.append({"job_id": {"$in": list(jobs.keys())}})
        query = {"$or": cand_or}

    rows = [c async for c in db.candidates.find(query).sort([("composite_score", -1), ("match", -1)])]

    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(["Rank", "Name", "Email", "Job", "Stage", "Composite", "Resume", "Assessment", "Coding", "Interview", "Shortlisted", "Applied", "Source"])
    for rank, c in enumerate(rows, 1):
        applied = as_utc(c.get("created_at"))
        out.writerow(
            [
                rank,
                _safe_csv(c.get("name", "")),
                _safe_csv(c.get("email", "")),
                _safe_csv(jobs.get(c.get("job_id"), "")),
                _safe_csv(str(c.get("stage") or "").lower()),
                c.get("composite_score") if c.get("composite_score") is not None else "",
                c.get("resume_score") or "",
                c.get("assessment_score") or "",
                c.get("task_score") or "",
                c.get("interview_score") or "",
                "yes" if c.get("shortlisted") else "no",
                applied.date().isoformat() if applied else "",
                _safe_csv(c.get("source", "")),
            ]
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="candidates-{stamp}.csv"'},
    )


def _build_minimal_pdf(lines: List[str]) -> bytes:
    """Pure-Python fallback generator producing a valid PDF 1.4 document when reportlab is unavailable."""
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text_ops = ["BT", "/F1 10 Tf", "50 760 Td", "14 TL"]
    for idx, ln in enumerate(lines[:48]):
        safe = _esc(ln.encode("latin-1", "replace").decode("latin-1"))
        if idx == 0:
            text_ops.append(f"({safe}) Tj")
        else:
            text_ops.append(f"T* ({safe}) Tj")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1") + stream_bytes + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


@router.get("/export/pdf")
@router.get("/export.pdf")
async def export_ranking_pdf(request: Request, job_id: str = "", claims: Dict[str, Any] = Depends(get_payload)):
    """Ranked candidate report as PDF (SRS FR-5.4) strictly scoped to the caller's company."""
    require_recruiter(claims)
    db = db_from(request)
    staff = await staff_company(db, claims)
    comp_id = staff["company_id"]

    company_jobs = [j async for j in db.jobs.find({"company_id": comp_id}, {"slug": 1, "title": 1})]
    jobs = {j["slug"]: j.get("title", "") for j in company_jobs if j.get("slug")}

    if job_id:
        target_job = await db.jobs.find_one({"slug": job_id})
        await assert_job_in_company(db, target_job, claims)
        query: Dict[str, Any] = {"job_id": job_id}
    else:
        cand_or: List[Dict[str, Any]] = [{"company_id": comp_id}]
        if jobs:
            cand_or.append({"job_id": {"$in": list(jobs.keys())}})
        query = {"$or": cand_or}

    rows = [c async for c in db.candidates.find(query).sort([("composite_score", -1), ("match", -1)])]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")

    lines = [
        f"EvalixAI Candidate Ranking Report ({comp_id}) - {stamp}",
        f"Total Candidates: {len(rows)}",
        "-" * 85,
        f"{'Rank':<5} {'Name':<22} {'Email':<26} {'Stage':<12} {'Comp':<6} {'Match':<6}",
        "-" * 85,
    ]
    for rank, c in enumerate(rows, 1):
        comp_sc = c.get("composite_score") if c.get("composite_score") is not None else c.get("match", 0)
        lines.append(
            f"{rank:<5} {str(c.get('name') or '')[:20]:<22} {str(c.get('email') or '')[:24]:<26} "
            f"{str(c.get('stage') or '').lower()[:10]:<12} {str(comp_sc):<6} {str(c.get('match') or 0):<6}"
        )

    pdf_bytes = _build_minimal_pdf(lines)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="candidates-{stamp}.pdf"'},
    )

