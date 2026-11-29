"""Multi-tenant isolation regression suite (Phase 1: T1–T9 + company-less guards).

Reproduces every cross-company attack vector between two isolated companies
(Company A and Company B) and verifies 403 enforcement and strict tenant scoping:
  T1: GET /candidates/{slug} -> 403 CROSS_TENANT_FORBIDDEN for Company B
  T2: GET /candidates/{slug} cross_applications -> only Company A's applications
  T3: POST /candidates/{slug}/stage (and PATCH, DELETE, batch-stage) -> 403
  T4: PATCH /jobs/{slug} -> 403 CROSS_TENANT_FORBIDDEN
  T5: POST /jobs/{slug}/screen (and GET /jobs/{slug}/screen, /screening/*) -> 403
  T6: POST /candidates/upload (and POST /candidates) with foreign job_id -> 403
  T7: GET /analytics/export.csv -> exports only caller's company candidates; foreign job_id -> 403
  T8: GET /notifications -> returns only caller's company notifications
  T9: WebSocket /api/v1/ws -> staff receive only own-company events; missing company_id goes to nobody except explicit subject
  Extra: Company-less staff account gets 403 NO_COMPANY on list/overview/export/cindy/stats/assessments/interviews.
"""

from datetime import datetime, timezone
import io
import json
import secrets
from typing import Any, Dict, List

from fastapi.testclient import TestClient
from motor.motor_asyncio import AsyncIOMotorClient
import pytest

from app.api.v1.ws import ConnectionManager
from app.core.config import get_settings
from app.core.security import sign_access_token
from app.main import app

settings = get_settings()
ORIGIN = settings.frontend_origins_list[0] if settings.frontend_origins_list else "http://localhost:3000"


async def _seed_two_tenants() -> Dict[str, Any]:
    client = AsyncIOMotorClient(settings.mongodb_url, serverSelectionTimeoutMS=3000, tz_aware=True)
    await client.admin.command("ping")
    db = client[settings.mongodb_db_name]

    tag = secrets.token_hex(4)
    now = datetime.now(timezone.utc)

    comp_a = f"comp-alpha-{tag}"
    comp_b = f"comp-beta-{tag}"

    rec_a_id = f"u-reca-{tag}"
    rec_b_id = f"u-recb-{tag}"
    rec_none_id = f"u-recnone-{tag}"
    sid_a = f"sid-a-{tag}"
    sid_b = f"sid-b-{tag}"
    sid_none = f"sid-none-{tag}"

    await db.companies.insert_many(
        [
            {
                "company_id": comp_a,
                "canonical_brand": f"alpha{tag}",
                "company_name": f"Alpha Corp {tag}",
                "company_domain": f"alpha-{tag}.io",
                "owner_id": rec_a_id,
                "created_at": now,
                "updated_at": now,
            },
            {
                "company_id": comp_b,
                "canonical_brand": f"beta{tag}",
                "company_name": f"Beta Corp {tag}",
                "company_domain": f"beta-{tag}.io",
                "owner_id": rec_b_id,
                "created_at": now,
                "updated_at": now,
            },
        ]
    )

    await db.users.insert_many(
        [
            {
                "id": rec_a_id,
                "email": f"alice@alpha-{tag}.io",
                "name": "Alice Alpha",
                "role": "RECRUITER",
                "org_role": "OWNER",
                "company_id": comp_a,
                "company_name": f"Alpha Corp {tag}",
                "company_domain": f"alpha-{tag}.io",
                "company_membership_status": "APPROVED",
                "email_verified": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": rec_b_id,
                "email": f"bob@beta-{tag}.io",
                "name": "Bob Beta",
                "role": "RECRUITER",
                "org_role": "OWNER",
                "company_id": comp_b,
                "company_name": f"Beta Corp {tag}",
                "company_domain": f"beta-{tag}.io",
                "company_membership_status": "APPROVED",
                "email_verified": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": rec_none_id,
                "email": f"orphan-{tag}@orphan.io",
                "name": "Orphan Staff",
                "role": "RECRUITER",
                "org_role": "RECRUITER",
                "company_id": "",
                "company_domain": "",
                "company_membership_status": "APPROVED",
                "email_verified": True,
                "created_at": now,
                "updated_at": now,
            },
        ]
    )

    await db.sessions.insert_many(
        [
            {"id": sid_a, "user_id": rec_a_id, "revoked_at": None, "created_at": now},
            {"id": sid_b, "user_id": rec_b_id, "revoked_at": None, "created_at": now},
            {"id": sid_none, "user_id": rec_none_id, "revoked_at": None, "created_at": now},
        ]
    )

    job_a1 = f"j-a1-{tag}"
    job_a2 = f"j-a2-{tag}"
    job_b1 = f"j-b1-{tag}"

    await db.jobs.insert_many(
        [
            {
                "slug": job_a1,
                "title": "Alpha Backend Engineer",
                "dept": "Platform",
                "location": "Remote",
                "employment_type": "Full-time",
                "company_id": comp_a,
                "company_name": f"Alpha Corp {tag}",
                "company_domain": f"alpha-{tag}.io",
                "description": "Python FastAPI distributed systems",
                "required_skills": ["Python", "FastAPI"],
                "min_experience_years": 2,
                "status": "OPEN",
                "created_by_id": rec_a_id,
                "created_at": now,
                "updated_at": now,
            },
            {
                "slug": job_a2,
                "title": "Alpha Data Engineer",
                "dept": "Data",
                "location": "Remote",
                "employment_type": "Full-time",
                "company_id": comp_a,
                "company_name": f"Alpha Corp {tag}",
                "company_domain": f"alpha-{tag}.io",
                "description": "Python SQL pipelines",
                "required_skills": ["Python", "SQL"],
                "min_experience_years": 2,
                "status": "OPEN",
                "created_by_id": rec_a_id,
                "created_at": now,
                "updated_at": now,
            },
            {
                "slug": job_b1,
                "title": "Beta Systems Architect",
                "dept": "Core",
                "location": "Remote",
                "employment_type": "Full-time",
                "company_id": comp_b,
                "company_name": f"Beta Corp {tag}",
                "company_domain": f"beta-{tag}.io",
                "description": "Go Kubernetes cloud",
                "required_skills": ["Go", "Kubernetes"],
                "min_experience_years": 3,
                "status": "OPEN",
                "created_by_id": rec_b_id,
                "created_at": now,
                "updated_at": now,
            },
        ]
    )

    shared_cand_email = f"priya.{tag}@candidate.test"
    cand_a1 = f"c-a1-{tag}"
    cand_a2 = f"c-a2-{tag}"
    cand_b1 = f"c-b1-{tag}"

    await db.candidates.insert_many(
        [
            {
                "slug": cand_a1,
                "name": "Priya Nair",
                "email": shared_cand_email,
                "role": "Alpha Backend Engineer",
                "job_id": job_a1,
                "company_id": comp_a,
                "company_domain": f"alpha-{tag}.io",
                "created_by_id": rec_a_id,
                "stage": "INTERVIEW",
                "match": 88,
                "resume_score": 88,
                "composite_score": 88,
                "summary": "Experienced Python FastAPI backend developer",
                "matched": ["Python", "FastAPI"],
                "missing": [],
                "created_at": now,
                "updated_at": now,
            },
            {
                "slug": cand_a2,
                "name": "Priya Nair",
                "email": shared_cand_email,
                "role": "Alpha Data Engineer",
                "job_id": job_a2,
                "company_id": comp_a,
                "company_domain": f"alpha-{tag}.io",
                "created_by_id": rec_a_id,
                "stage": "SCREENING",
                "match": 79,
                "resume_score": 79,
                "composite_score": 79,
                "summary": "Python SQL data engineer",
                "matched": ["Python"],
                "missing": ["SQL"],
                "created_at": now,
                "updated_at": now,
            },
            {
                "slug": cand_b1,
                "name": "Priya Nair",
                "email": shared_cand_email,
                "role": "Beta Systems Architect",
                "job_id": job_b1,
                "company_id": comp_b,
                "company_domain": f"beta-{tag}.io",
                "created_by_id": rec_b_id,
                "stage": "SCREENING",
                "match": 91,
                "resume_score": 91,
                "composite_score": 91,
                "summary": "Go Kubernetes architect",
                "matched": ["Go", "Kubernetes"],
                "missing": [],
                "created_at": now,
                "updated_at": now,
            },
        ]
    )

    asm_a1 = f"asm-a1-{tag}"
    int_a1 = f"int-a1-{tag}"
    await db.assessments.insert_one(
        {
            "assessment_id": asm_a1,
            "candidate_id": cand_a1,
            "company_id": comp_a,
            "candidate_name": "Priya Nair",
            "invited_email": shared_cand_email,
            "role": "Alpha Backend Engineer",
            "job_id": job_a1,
            "created_by": rec_a_id,
            "status": "COMPLETED",
            "outcome": "PASSED",
            "total_score": 85,
            "config": {"format": "MCQ", "question_count": 5, "time_limit_minutes": 15, "pass_threshold": 60, "max_violations": 3},
            "created_at": now,
            "updated_at": now,
        }
    )
    await db.interview_sessions.insert_one(
        {
            "session_id": int_a1,
            "candidate_id": cand_a1,
            "company_id": comp_a,
            "candidate_name": "Priya Nair",
            "invited_email": shared_cand_email,
            "role_title": "Alpha Backend Engineer",
            "job_id": job_a1,
            "created_by": rec_a_id,
            "status": "COMPLETED",
            "config": {"modality": "text", "share_feedback": True, "question_seconds": 120},
            "questions": [{"id": "q1", "text": "Explain async IO"}],
            "transcript": [],
            "scorecard": {"overall_score": 82, "verdict": "Hire"},
            "created_at": now,
            "updated_at": now,
        }
    )

    await db.notifications.insert_many(
        [
            {
                "id": f"notif-a-{tag}",
                "company_id": comp_a,
                "title": "Alpha Secret Hire",
                "message": "Alpha confidential notification",
                "sent_at": now.isoformat(),
                "tone": "olive",
                "created_at": now,
            },
            {
                "id": f"notif-b-{tag}",
                "company_id": comp_b,
                "title": "Beta Internal Alert",
                "message": "Beta confidential notification",
                "sent_at": now.isoformat(),
                "tone": "amber",
                "created_at": now,
            },
        ]
    )

    tok_a = sign_access_token(rec_a_id, sid_a, f"alice@alpha-{tag}.io", "Alice Alpha", "RECRUITER")
    tok_b = sign_access_token(rec_b_id, sid_b, f"bob@beta-{tag}.io", "Bob Beta", "RECRUITER")
    tok_none = sign_access_token(rec_none_id, sid_none, f"orphan-{tag}@orphan.io", "Orphan Staff", "RECRUITER")

    client.close()
    return {
        "tag": tag,
        "comp_a": comp_a,
        "comp_b": comp_b,
        "rec_a_id": rec_a_id,
        "rec_b_id": rec_b_id,
        "rec_none_id": rec_none_id,
        "sid_a": sid_a,
        "sid_b": sid_b,
        "sid_none": sid_none,
        "job_a1": job_a1,
        "job_a2": job_a2,
        "job_b1": job_b1,
        "cand_a1": cand_a1,
        "cand_a2": cand_a2,
        "cand_b1": cand_b1,
        "asm_a1": asm_a1,
        "int_a1": int_a1,
        "tok_a": tok_a,
        "tok_b": tok_b,
        "tok_none": tok_none,
    }


async def _cleanup_two_tenants(ctx: Dict[str, Any]) -> None:
    client = AsyncIOMotorClient(settings.mongodb_url, serverSelectionTimeoutMS=3000, tz_aware=True)
    db = client[settings.mongodb_db_name]
    await db.companies.delete_many({"company_id": {"$in": [ctx["comp_a"], ctx["comp_b"]]}})
    await db.users.delete_many({"id": {"$in": [ctx["rec_a_id"], ctx["rec_b_id"], ctx["rec_none_id"]]}})
    await db.sessions.delete_many({"id": {"$in": [ctx["sid_a"], ctx["sid_b"], ctx["sid_none"]]}})
    await db.jobs.delete_many({"slug": {"$in": [ctx["job_a1"], ctx["job_a2"], ctx["job_b1"]]}})
    await db.candidates.delete_many({"company_id": {"$in": [ctx["comp_a"], ctx["comp_b"]]}})
    await db.assessments.delete_many({"assessment_id": ctx["asm_a1"]})
    await db.interview_sessions.delete_many({"session_id": ctx["int_a1"]})
    await db.notifications.delete_many({"company_id": {"$in": [ctx["comp_a"], ctx["comp_b"]]}})
    await db.cindy_runs.delete_many({"company_id": {"$in": [ctx["comp_a"], ctx["comp_b"]]}})
    client.close()


@pytest.fixture
def tenants():
    import asyncio

    try:
        ctx = asyncio.run(_seed_two_tenants())
    except Exception as exc:
        pytest.skip(f"MongoDB unavailable for tenant isolation integration tests: {exc}")
    yield ctx
    asyncio.run(_cleanup_two_tenants(ctx))


def _headers(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Origin": ORIGIN}


def test_t1_and_t2_candidate_detail_and_cross_applications_isolated(tenants):
    with TestClient(app) as client:
        # T1: Company B recruiter cannot read Company A's candidate
        r_cross = client.get(
            f"/api/v1/candidates/{tenants['cand_a1']}",
            headers=_headers(tenants["tok_b"]),
        )
        assert r_cross.status_code == 403
        assert r_cross.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        # T2: Company A recruiter reads own candidate; cross_applications contains ONLY Company A's other job (cand_a2), NEVER Company B's cand_b1
        r_own = client.get(
            f"/api/v1/candidates/{tenants['cand_a1']}",
            headers=_headers(tenants["tok_a"]),
        )
        assert r_own.status_code == 200
        body = r_own.json()
        cross_slugs = {c["slug"] for c in body["cross_applications"]}
        assert tenants["cand_a2"] in cross_slugs
        assert tenants["cand_b1"] not in cross_slugs
        cand_cross_slugs = {c["slug"] for c in body["candidate"]["crossApplications"]}
        assert tenants["cand_b1"] not in cand_cross_slugs


def test_t3_cross_company_candidate_mutations_blocked(tenants):
    with TestClient(app) as client:
        hb = _headers(tenants["tok_b"])
        ca = tenants["cand_a1"]

        # POST /candidates/{slug}/stage
        r1 = client.post(f"/api/v1/candidates/{ca}/stage", json={"action": "reject"}, headers=hb)
        assert r1.status_code == 403
        assert r1.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        # PATCH /candidates/{slug}/stage
        r2 = client.patch(f"/api/v1/candidates/{ca}/stage", json={"stage": "REJECTED"}, headers=hb)
        assert r2.status_code == 403
        assert r2.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        # PATCH /candidates/{slug} (shortlist)
        r3 = client.patch(f"/api/v1/candidates/{ca}", json={"shortlisted": True}, headers=hb)
        assert r3.status_code == 403

        # POST /candidates/{slug}/screen
        r4 = client.post(f"/api/v1/candidates/{ca}/screen", headers=hb)
        assert r4.status_code == 403

        # DELETE /candidates/{slug}
        r5 = client.delete(f"/api/v1/candidates/{ca}", headers=hb)
        assert r5.status_code == 403

        # POST /candidates/batch-stage
        r6 = client.post(
            "/api/v1/candidates/batch-stage",
            json={"slugs": [ca], "action": "reject"},
            headers=hb,
        )
        assert r6.status_code == 403

        # Verify Company A's candidate stage was untouched
        r_check = client.get(f"/api/v1/candidates/{ca}", headers=_headers(tenants["tok_a"]))
        assert r_check.status_code == 200
        assert r_check.json()["candidate"]["stage"] == "interview"


def test_t4_and_t5_cross_company_job_update_and_screening_blocked(tenants):
    with TestClient(app) as client:
        hb = _headers(tenants["tok_b"])
        ja = tenants["job_a1"]
        ca = tenants["cand_a1"]

        # T4: PATCH /jobs/{slug}
        r_patch = client.patch(f"/api/v1/jobs/{ja}", json={"status": "PAUSED"}, headers=hb)
        assert r_patch.status_code == 403
        assert r_patch.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        # T5: POST /jobs/{slug}/screen and GET /jobs/{slug}/screen
        r_screen = client.post(f"/api/v1/jobs/{ja}/screen", headers=hb)
        assert r_screen.status_code == 403
        assert r_screen.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        r_get_scr = client.get(f"/api/v1/jobs/{ja}/screen", headers=hb)
        assert r_get_scr.status_code == 403

        # All /screening/* routes
        assert client.post(f"/api/v1/screening/resume/{ca}", headers=hb).status_code == 403
        assert client.post(f"/api/v1/screening/job/{ja}", headers=hb).status_code == 403
        assert client.post(f"/api/v1/screening/{ja}/{ca}", headers=hb).status_code == 403
        assert client.get(f"/api/v1/screening/{ja}/candidates", headers=hb).status_code == 403
        assert client.get(f"/api/v1/screening/{ja}/candidate/{ca}", headers=hb).status_code == 403
        assert client.post(f"/api/v1/screening/{ja}/run", headers=hb).status_code == 403


def test_t6_cross_company_candidate_upload_and_create_blocked(tenants):
    with TestClient(app) as client:
        hb = _headers(tenants["tok_b"])
        ja = tenants["job_a1"]

        # T6: POST /candidates/upload with foreign job_id
        resume_txt = b"Jane Doe\njane.doe@example.com\nSenior Python FastAPI Engineer with 5 years experience."
        r_up = client.post(
            "/api/v1/candidates/upload",
            data={"job_id": ja, "name": "Jane Doe", "email": "jane.doe@example.com"},
            files={"file": ("resume.txt", io.BytesIO(resume_txt), "text/plain")},
            headers=hb,
        )
        assert r_up.status_code == 403
        assert r_up.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        # POST /candidates with foreign job_id
        r_create = client.post(
            "/api/v1/candidates",
            json={
                "name": "Injected Applicant",
                "email": "injected@example.com",
                "role": "Backend Engineer",
                "job_id": ja,
            },
            headers=hb,
        )
        assert r_create.status_code == 403
        assert r_create.json().get("code") == "CROSS_TENANT_FORBIDDEN"


def test_assessments_and_interviews_cross_tenant_blocked(tenants):
    with TestClient(app) as client:
        hb = _headers(tenants["tok_b"])
        ca = tenants["cand_a1"]
        asm = tenants["asm_a1"]
        intr = tenants["int_a1"]

        assert client.post("/api/v1/assessments/links", json={"candidate_id": ca}, headers=hb).status_code == 403
        assert client.get(f"/api/v1/assessments/{asm}", headers=hb).status_code == 403
        assert client.get(f"/api/v1/assessments/{asm}/report", headers=hb).status_code == 403
        assert client.post(f"/api/v1/assessments/{asm}/retake", headers=hb).status_code == 403
        assert client.get(f"/api/v1/assessments/{asm}/evidence/evidence/{asm}/snap.jpg", headers=hb).status_code == 403

        assert client.post("/api/v1/interviews/links", json={"candidate_id": ca}, headers=hb).status_code == 403
        assert client.get(f"/api/v1/interviews/{intr}", headers=hb).status_code == 403
        assert client.get(f"/api/v1/interviews/{intr}/report", headers=hb).status_code == 403
        assert client.post(f"/api/v1/interviews/{intr}/retake", headers=hb).status_code == 403
        assert client.post(
            f"/api/v1/interviews/{intr}/recording",
            json={"recording_url": "https://evil.example/vid.webm"},
            headers=hb,
        ).status_code == 403
        assert client.post(
            f"/api/v1/interviews/{intr}/webrtc-signal",
            json={"peer_id": "peer-evil"},
            headers=hb,
        ).status_code == 403


def test_t7_analytics_csv_export_and_overview_tenant_scoped(tenants):
    with TestClient(app) as client:
        ha = _headers(tenants["tok_a"])
        hb = _headers(tenants["tok_b"])

        # Company B exports CSV -> must contain Beta's job, NEVER Alpha's jobs
        r_csv = client.get("/api/v1/analytics/export.csv", headers=hb)
        assert r_csv.status_code == 200
        text = r_csv.text
        assert "Beta Systems Architect" in text
        assert "Alpha Backend Engineer" not in text
        assert "Alpha Data Engineer" not in text

        # Foreign job_id filter on export -> 403
        r_foreign = client.get(f"/api/v1/analytics/export.csv?job_id={tenants['job_a1']}", headers=hb)
        assert r_foreign.status_code == 403
        assert r_foreign.json().get("code") == "CROSS_TENANT_FORBIDDEN"

        # Overview for Company B counts only Company B's 1 candidate, not Company A's 2
        r_ov_b = client.get("/api/v1/analytics/overview?scope=company", headers=hb)
        assert r_ov_b.status_code == 200
        assert r_ov_b.json()["kpis"]["total_applicants"] == 1

        r_ov_a = client.get("/api/v1/analytics/overview?scope=company", headers=ha)
        assert r_ov_a.status_code == 200
        assert r_ov_a.json()["kpis"]["total_applicants"] == 2


def test_t8_notifications_tenant_scoped(tenants):
    with TestClient(app) as client:
        ha = _headers(tenants["tok_a"])
        hb = _headers(tenants["tok_b"])

        r_a = client.get("/api/v1/notifications", headers=ha)
        assert r_a.status_code == 200
        titles_a = {n["title"] for n in r_a.json()["notifications"]}
        assert "Alpha Secret Hire" in titles_a
        assert "Beta Internal Alert" not in titles_a

        r_b = client.get("/api/v1/notifications", headers=hb)
        assert r_b.status_code == 200
        titles_b = {n["title"] for n in r_b.json()["notifications"]}
        assert "Beta Internal Alert" in titles_b
        assert "Alpha Secret Hire" not in titles_b


def test_t9_websocket_can_receive_and_live_connection_tenant_isolated(tenants):
    # Unit verification of _can_receive rules
    claims_a = {"sub": tenants["rec_a_id"], "role": "RECRUITER", "company_id": tenants["comp_a"]}
    claims_b = {"sub": tenants["rec_b_id"], "role": "RECRUITER", "company_id": tenants["comp_b"]}
    claims_none = {"sub": tenants["rec_none_id"], "role": "RECRUITER", "company_id": ""}

    alpha_event = {"id": tenants["cand_a1"], "company_id": tenants["comp_a"], "name": "Priya"}
    assert ConnectionManager._can_receive("candidate:updated", alpha_event, claims_a) is True
    assert ConnectionManager._can_receive("candidate:updated", alpha_event, claims_b) is False
    assert ConnectionManager._can_receive("candidate:updated", alpha_event, claims_none) is False

    # Events without company_id go to nobody except explicit subject
    untagged_event = {"id": "c-mystery", "name": "No Company"}
    assert ConnectionManager._can_receive("candidate:updated", untagged_event, claims_a) is False
    assert ConnectionManager._can_receive("candidate:updated", untagged_event, claims_b) is False

    personal_event = {"userId": tenants["rec_a_id"], "organization_name": "Alpha"}
    assert ConnectionManager._can_receive("settings:updated", personal_event, claims_a) is True
    assert ConnectionManager._can_receive("settings:updated", personal_event, claims_b) is False

    # Live WebSocket end-to-end check: Company A action does NOT push to Company B's WebSocket
    with TestClient(app) as client:
        with (
            client.websocket_connect(f"/api/v1/ws?token={tenants['tok_a']}") as ws_a,
            client.websocket_connect(f"/api/v1/ws?token={tenants['tok_b']}") as ws_b,
        ):
            ack_a = ws_a.receive_json()
            ack_b = ws_b.receive_json()
            assert ack_a["type"] == "ws:connected"
            assert ack_b["type"] == "ws:connected"

            # Trigger shortlist toggle in Company A
            res = client.patch(
                f"/api/v1/candidates/{tenants['cand_a1']}",
                json={"shortlisted": True},
                headers=_headers(tenants["tok_a"]),
            )
            assert res.status_code == 200

            # ws_a receives the update
            msg_a = ws_a.receive_json()
            assert msg_a["type"] in ("candidate:updated", "stats:updated", "notification:new")

            # Send ping on ws_b; the very next message on ws_b MUST be pong (zero leaked events from Company A)
            ws_b.send_text(json.dumps({"type": "ping"}))
            msg_b = ws_b.receive_json()
            assert msg_b["type"] == "pong", f"Company B leaked event from Company A: {msg_b}"


def test_companyless_staff_denied_with_no_company(tenants):
    with TestClient(app) as client:
        h_none = _headers(tenants["tok_none"])

        for path in (
            "/api/v1/candidates?scope=company",
            "/api/v1/candidates?scope=personal",
            "/api/v1/jobs?scope=company",
            "/api/v1/analytics/overview?scope=company",
            "/api/v1/analytics/export.csv",
            "/api/v1/notifications",
            "/api/v1/stats?scope=company",
            "/api/v1/assessments?scope=company",
            "/api/v1/interviews?scope=company",
            "/api/v1/cindy/status",
            "/api/v1/company/overview",
        ):
            res = client.get(path, headers=h_none)
            assert res.status_code == 403, f"Expected 403 NO_COMPANY on {path}, got {res.status_code}"
            assert res.json().get("code") == "NO_COMPANY", f"Expected NO_COMPANY code on {path}, got {res.json()}"


def test_cindy_autopilot_runs_only_over_caller_company(tenants):
    with TestClient(app) as client:
        # Company B runs Cindy autopilot with min_screen_match=50 -> advances cand_b1 (91%), MUST NOT touch cand_a2 (79%)
        res = client.post(
            "/api/v1/cindy/run",
            json={"auto_advance": True, "min_screen_match": 50, "min_assessment_score": 50},
            headers=_headers(tenants["tok_b"]),
        )
        assert res.status_code == 200
        data = res.json()
        acted_slugs = {a["candidate_id"] for a in data.get("actions", [])}
        assert tenants["cand_b1"] in acted_slugs
        assert tenants["cand_a1"] not in acted_slugs
        assert tenants["cand_a2"] not in acted_slugs

        # Verify cand_a2 is still in screening
        r_a2 = client.get(f"/api/v1/candidates/{tenants['cand_a2']}", headers=_headers(tenants["tok_a"]))
        assert r_a2.status_code == 200
        assert r_a2.json()["candidate"]["stage"] == "screening"


def test_t13_domain_spoof_workspace_cannot_access_target_company(tenants):
    """T13 regression: Even if a company workspace has the exact same company_domain (e.g. spoofed website)
    as Company A, different company_id values are strictly isolated across all endpoints."""
    import asyncio

    tag = tenants["tag"]
    spoof_comp = f"comp-spoof-{tag}"
    spoof_uid = f"u-spoof-{tag}"
    spoof_sid = f"sid-spoof-{tag}"
    now = datetime.now(timezone.utc)

    async def _seed_spoof():
        mc = AsyncIOMotorClient(settings.mongodb_url, serverSelectionTimeoutMS=3000, tz_aware=True)
        db = mc[settings.mongodb_db_name]
        # Spoof workspace intentionally carries Company A's exact company_domain!
        await db.users.insert_one({
            "id": spoof_uid,
            "email": f"attacker@spoof-{tag}.com",
            "name": "Spoof Attacker",
            "role": "RECRUITER",
            "org_role": "OWNER",
            "company_id": spoof_comp,
            "company_name": f"Spoof {tag}",
            "company_domain": f"alpha-{tag}.io",  # Same domain as Company A!
            "company_membership_status": "APPROVED",
            "email_verified": True,
            "created_at": now,
            "updated_at": now,
        })
        await db.sessions.insert_one({"id": spoof_sid, "user_id": spoof_uid, "revoked_at": None, "created_at": now})
        mc.close()

    async def _clean_spoof():
        mc = AsyncIOMotorClient(settings.mongodb_url, serverSelectionTimeoutMS=3000, tz_aware=True)
        db = mc[settings.mongodb_db_name]
        await db.users.delete_one({"id": spoof_uid})
        await db.sessions.delete_one({"id": spoof_sid})
        mc.close()

    asyncio.run(_seed_spoof())
    try:
        tok_spoof = sign_access_token(spoof_uid, spoof_sid, f"attacker@spoof-{tag}.com", "Spoof Attacker", "RECRUITER")
        h_spoof = _headers(tok_spoof)
        with TestClient(app) as client:
            # 1. GET /candidates?scope=company -> 0 Alpha candidates
            r_list = client.get("/api/v1/candidates?scope=company", headers=h_spoof)
            assert r_list.status_code == 200
            listed_slugs = {c["id"] for c in r_list.json()["candidates"]}
            assert tenants["cand_a1"] not in listed_slugs
            assert tenants["cand_a2"] not in listed_slugs

            # 2. GET /candidates/{acme_slug} -> 403 CROSS_TENANT_FORBIDDEN
            r_det = client.get(f"/api/v1/candidates/{tenants['cand_a1']}", headers=h_spoof)
            assert r_det.status_code == 403
            assert r_det.json().get("code") == "CROSS_TENANT_FORBIDDEN"

            # 3. PATCH /candidates/{acme_slug} -> 403
            r_short = client.patch(
                f"/api/v1/candidates/{tenants['cand_a1']}",
                json={"shortlisted": True},
                headers=h_spoof,
            )
            assert r_short.status_code == 403

            # 4. GET /analytics/export.csv -> no Alpha candidates
            r_csv = client.get("/api/v1/analytics/export.csv", headers=h_spoof)
            assert r_csv.status_code == 200
            assert "Alpha Backend Engineer" not in r_csv.text

            # 5. GET /jobs?scope=company -> 0 Alpha jobs
            r_jobs = client.get("/api/v1/jobs?scope=company", headers=h_spoof)
            assert r_jobs.status_code == 200
            job_ids = {j["id"] for j in r_jobs.json()["jobs"]}
            assert tenants["job_a1"] not in job_ids
    finally:
        asyncio.run(_clean_spoof())


def test_d9_personal_stats_updated_delivered_only_to_owning_teammate(tenants):
    """D9 regression: Personal-scope stats:updated event carries target_user_id and is only
    received by the owning recruiter, never overwriting a same-company teammate's dashboard."""
    claims_a1 = {"sub": tenants["rec_a_id"], "role": "RECRUITER", "company_id": tenants["comp_a"]}
    claims_a2 = {"sub": "u-teammate-a2", "role": "RECRUITER", "company_id": tenants["comp_a"]}

    personal_stats_a1 = {
        "scope": "personal",
        "company_id": tenants["comp_a"],
        "target_user_id": tenants["rec_a_id"],
        "kpis": {"totalCandidates": 9},
    }
    assert ConnectionManager._can_receive("stats:updated", personal_stats_a1, claims_a1) is True
    assert ConnectionManager._can_receive("stats:updated", personal_stats_a1, claims_a2) is False

