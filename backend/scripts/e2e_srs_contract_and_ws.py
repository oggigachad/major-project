"""Comprehensive Integration and Real-Time Verification Test Suite for EvalixAI.
Verifies all SRS Table 3.2 endpoints, real-time WebSocket broadcasting, and latency < 1s.
"""

import asyncio
import json
import os
import time
import uuid
import httpx
import websockets

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")
WS_URL = os.getenv("WS_BASE_URL", "ws://localhost:8000/api/v1/ws")


async def run_all_tests():
    print("=== Starting EvalixAI SRS Specification & Real-Time Test Suite ===")
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        # 1. Health Probe
        print("\n[Step 1] Verifying GET /health contract...")
        res = await client.get("/health")
        assert res.status_code == 200, f"Health check failed: {res.text}"
        h_data = res.json()
        assert h_data["status"] == "healthy"
        assert h_data["services"] == {"mongo": "ok", "redis": "ok", "qdrant": "ok", "s3": "ok"}
        print(f"  PASS: Health status={h_data['status']}, services={h_data['services']}")

        # 2. Candidate Registration via POST /auth/register
        print("\n[Step 2] Verifying POST /auth/register (Role: CANDIDATE, full_name)...")
        cand_email = f"test.candidate.{uuid.uuid4().hex[:6]}@example.com"
        cand_pw = "Passw0rd123!"
        res = await client.post(
            "/auth/register",
            json={
                "full_name": "Autonomous Verifier",
                "email": cand_email,
                "password": cand_pw,
                "role": "CANDIDATE",
            },
            headers={"Origin": "http://localhost:3000"},
        )
        assert res.status_code == 201, f"Candidate registration failed: {res.status_code} {res.text}"
        cand_auth = res.json()
        assert "user_id" in cand_auth
        assert cand_auth.get("status") in ("CREATED", "verification_link_sent")
        cand_cookies = res.cookies
        if cand_auth.get("requires_link_verification"):
            from pymongo import MongoClient
            from app.core.config import get_settings
            cfg = get_settings()
            _mc = MongoClient(cfg.mongodb_url)
            _db = _mc[cfg.mongodb_db_name]
            tok = _db.verification_tokens.find_one({"email": cand_email})
            if tok:
                conf = await client.get(f"/auth/confirm-email?token={tok['token']}")
                cand_cookies = conf.cookies
            _mc.close()
        print(f"  PASS: Registered candidate id={cand_auth['user_id']} status={cand_auth['status']}")

        # 3. Recruiter Registration & Auth Refresh
        print("\n[Step 3] Verifying POST /auth/register/recruiter (Recruiter) & POST /auth/refresh via header...")
        rec_suffix = uuid.uuid4().hex[:6]
        rec_email = f"test.recruiter.{rec_suffix}@evalix{rec_suffix}.com"
        rec_pw = "Recruiter123!"
        res = await client.post(
            "/auth/register/recruiter",
            json={
                "name": "Lead Recruiter",
                "email": rec_email,
                "phone": f"+1555{random_digits if (random_digits := str(int(rec_suffix, 16))[:7].ljust(7, '0')) else '1234567'}",
                "password": rec_pw,
                "company_name": f"Evalix {rec_suffix}",
                "designation": "Lead Recruiter",
                "location": "United States",
            },
            headers={"Origin": "http://localhost:3000"},
        )
        assert res.status_code == 201, f"Recruiter registration failed: {res.status_code} {res.text}"
        rec_cookies = res.cookies
        if res.json().get("requires_link_verification"):
            from pymongo import MongoClient
            from app.core.config import get_settings
            cfg = get_settings()
            _mc = MongoClient(cfg.mongodb_url)
            _db = _mc[cfg.mongodb_db_name]
            tok = _db.verification_tokens.find_one({"email": rec_email})
            if tok:
                conf = await client.get(f"/auth/confirm-email?token={tok['token']}")
                rec_cookies = conf.cookies
            _mc.close()
        rec_refresh_token = rec_cookies.get("evalix_rt")

        # Test refresh via header
        res_ref = await client.post(
            "/auth/refresh",
            headers={
                "Origin": "http://localhost:3000",
                "refresh_token": rec_refresh_token or "",
            },
            cookies=rec_cookies,
        )
        assert res_ref.status_code == 200, f"Refresh failed: {res_ref.status_code} {res_ref.text}"
        ref_data = res_ref.json()
        assert "refresh_token" in ref_data
        rec_cookies = res_ref.cookies
        print(f"  PASS: Refresh token rotated successfully via Header & Cookie")

        # 4. Upload Presign & Size Validation
        print("\n[Step 4] Verifying POST /uploads/presign (file_name, file_type, size_bytes)...")
        # Oversized file check
        res_oversized = await client.post(
            "/uploads/presign",
            json={
                "file_name": "giant_resume.pdf",
                "file_type": "application/pdf",
                "size_bytes": 15 * 1024 * 1024,
            },
            headers={"Origin": "http://localhost:3000"},
        )
        assert res_oversized.status_code == 413, f"Expected 413 for oversized file, got: {res_oversized.status_code}"
        print("  PASS: 413 Payload Too Large enforced for files > 10MB")

        # Valid presign
        res_valid = await client.post(
            "/uploads/presign",
            json={
                "file_name": "candidate_resume.pdf",
                "file_type": "application/pdf",
                "size_bytes": 500 * 1024,
            },
            headers={"Origin": "http://localhost:3000"},
        )
        assert res_valid.status_code == 200, f"Presign failed: {res_valid.status_code} {res_valid.text}"
        presign_data = res_valid.json()
        assert "presigned_put_url" in presign_data
        assert "s3_key" in presign_data
        assert presign_data.get("expires_in") == 900
        print(f"  PASS: Presign returned s3_key={presign_data['s3_key']} expires_in={presign_data['expires_in']}")

        # 5. Create Job & Candidate Application
        print("\n[Step 5] Creating Job & Candidate Application...")
        job_slug = f"job-{uuid.uuid4().hex[:6]}"
        res_job = await client.post(
            "/jobs",
            json={
                "title": "Senior AI Architect",
                "department": "Engineering",
                "description": "Looking for expert in Python, FastApi, MinIO, Redis, and LLMs.",
                "required_skills": ["python", "fastapi", "minio", "redis", "docker"],
                "weights": {"resume": 40, "assessment": 30, "interview": 30},
            },
            headers={"Origin": "http://localhost:3000"},
            cookies=rec_cookies,
        )
        assert res_job.status_code == 201, f"Job creation failed: {res_job.status_code} {res_job.text}"
        job_res_json = res_job.json()
        job_data = job_res_json["job"]
        job_slug = job_res_json.get("slug") or job_data.get("id") or job_data.get("slug")
        print(f"  PASS: Job created slug={job_slug}")

        # Candidate applies
        res_apply = await client.post(
            "/candidates/apply",
            json={
                "job_id": job_slug,
                "name": "Autonomous Verifier",
                "email": cand_email,
                "phone": "+1-555-0199",
                "resume_url": f"/api/v1/uploads/file/{presign_data['s3_key']}",
            },
            headers={"Origin": "http://localhost:3000"},
            cookies=cand_cookies,
        )
        assert res_apply.status_code == 201, f"Application failed: {res_apply.status_code} {res_apply.text}"
        cand_record = res_apply.json()["candidate"]
        print(f"  PASS: Applied to job, candidate slug={cand_record['slug']}")

        # 6. Candidate Stage Patch (SRS Table 3.2: PATCH /api/v1/candidates/{id}/stage)
        print("\n[Step 6] Verifying PATCH /candidates/{id}/stage (Stage: assessment)...")
        res_patch = await client.patch(
            f"/candidates/{cand_record['slug']}/stage",
            json={"stage": "assessment"},
            headers={"Origin": "http://localhost:3000"},
            cookies=rec_cookies,
        )
        assert res_patch.status_code == 200, f"Stage patch failed: {res_patch.status_code} {res_patch.text}"
        patch_data = res_patch.json()
        assert patch_data["new_stage"] == "assessment"
        assert "candidate_id" in patch_data
        print(f"  PASS: Candidate stage patched to '{patch_data['new_stage']}'")

        # 7. Start Assessment (SRS Table 3.2: POST /api/v1/assessments/start)
        print("\n[Step 7] Verifying POST /assessments/start (candidate_id, job_id)...")
        res_asm = await client.post(
            "/assessments/start",
            json={
                "candidate_id": cand_record["slug"],
                "job_id": job_slug,
            },
            headers={"Origin": "http://localhost:3000"},
            cookies=cand_cookies,
        )
        assert res_asm.status_code == 200, f"Start assessment failed: {res_asm.status_code} {res_asm.text}"
        asm_data = res_asm.json()
        assert "session_id" in asm_data
        assert "time_limit_minutes" in asm_data
        asm_id = asm_data["session_id"]
        print(f"  PASS: Assessment started session_id={asm_id} time_limit={asm_data['time_limit_minutes']} min")

        # 8. Real-time Telemetry & Proctor Alert (SRS Table 3.2: POST /assessments/{id}/telemetry)
        print("\n[Step 8] Verifying POST /assessments/{id}/telemetry (event_type: tab_blur)...")
        res_telem = await client.post(
            f"/assessments/{asm_id}/telemetry",
            json={
                "event_type": "tab_blur",
                "timestamp": "2026-11-15T12:00:00Z",
                "detail": "Candidate navigated away from assessment window",
            },
            headers={"Origin": "http://localhost:3000"},
            cookies=cand_cookies,
        )
        assert res_telem.status_code == 200, f"Telemetry failed: {res_telem.status_code} {res_telem.text}"
        telem_data = res_telem.json()
        assert telem_data.get("logged") is True
        assert telem_data.get("violation_count") >= 1
        print(f"  PASS: Telemetry logged={telem_data['logged']}, violation_count={telem_data['violation_count']}")

        # 9. Submit Assessment (SRS Table 3.2: POST /assessments/{id}/submit)
        print("\n[Step 9] Verifying POST /assessments/{id}/submit ({answers: [...]})...")
        res_submit = await client.post(
            f"/assessments/{asm_id}/submit",
            json={
                "answers": [
                    {"question_id": "q1", "answer_value": 0},
                    {"question_id": "q2", "answer_value": 1},
                ],
                "source_code": "def solution(a, b):\n    return a + b\n",
                "language": "python",
            },
            headers={"Origin": "http://localhost:3000"},
            cookies=cand_cookies,
        )
        assert res_submit.status_code == 200, f"Submit failed: {res_submit.status_code} {res_submit.text}"
        submit_data = res_submit.json()
        assert submit_data.get("auto_graded") is True
        assert "objective_score" in submit_data
        print(f"  PASS: Assessment submitted auto_graded={submit_data['auto_graded']} score={submit_data['objective_score']}")

        # 10. Multi-Client Real-Time WebSocket Latency Test (< 1s Proof)
        print("\n[Step 10] Verifying Multi-Client Real-Time WebSocket Broadcast & Latency (< 1s)...")
        rec_access_token = rec_cookies.get("evalix_at")
        cand_access_token = cand_cookies.get("evalix_at")

        rec_headers = {"Cookie": f"evalix_at={rec_access_token}"}
        cand_headers = {"Cookie": f"evalix_at={cand_access_token}"}

        async with websockets.connect(WS_URL, additional_headers=rec_headers) as ws_rec, \
                   websockets.connect(WS_URL, additional_headers=cand_headers) as ws_cand:
            
            # Flush initial welcome or connect frames if any
            await asyncio.sleep(0.1)

            # Trigger an event from backend
            t0 = time.monotonic()
            res_trigger = await client.patch(
                f"/candidates/{cand_record['slug']}/stage",
                json={"stage": "interview"},
                headers={"Origin": "http://localhost:3000"},
                cookies=rec_cookies,
            )
            assert res_trigger.status_code == 200

            # Wait for event on recruiter WS
            rec_event = None
            cand_event = None

            async def wait_rec():
                nonlocal rec_event
                while True:
                    msg = await asyncio.wait_for(ws_rec.recv(), timeout=2.0)
                    data = json.loads(msg)
                    if data.get("type") in ("candidate:updated", "stats:updated"):
                        rec_event = data
                        break

            async def wait_cand():
                nonlocal cand_event
                while True:
                    msg = await asyncio.wait_for(ws_cand.recv(), timeout=2.0)
                    data = json.loads(msg)
                    if data.get("type") in ("candidate:updated", "stats:updated"):
                        cand_event = data
                        break

            await asyncio.gather(wait_rec(), wait_cand())
            t1 = time.monotonic()
            latency_ms = (t1 - t0) * 1000

            assert rec_event is not None, "Recruiter WS did not receive event"
            assert cand_event is not None, "Candidate WS did not receive event"
            assert latency_ms < 1000, f"Broadcast latency {latency_ms:.2f}ms exceeded 1.0s limit!"

            print(f"  PASS: Both WebSocket clients received '{rec_event['type']}' synchronously!")
            print(f"  LATENCY: {latency_ms:.2f}ms (Well below 1000ms threshold — sub-second SLA verified!)")

    print("\n=== ALL 10 SRS SPECIFICATION & REAL-TIME TESTS PASSED SUCCESSFULLY! ===")


if __name__ == "__main__":
    asyncio.run(run_all_tests())
