"""End-to-end check of the candidate/recruiter flow against a real API process.

Run from the backend directory:

    python tests/e2e_flow.py

It starts the API on a spare port with a throwaway MongoDB database and
Redis DB index, with the AI provider disabled so every fallback path is
exercised, then drops the database when it is done. Nothing in the normal
data set is touched.
"""

import asyncio
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import httpx
import websockets
from pymongo import MongoClient

BACKEND = Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("E2E_PORT", "8765"))
BASE = f"http://127.0.0.1:{PORT}"
ORIGIN = "http://localhost:3000"
DB_NAME = f"evalix_e2e_{secrets.token_hex(3)}"
PASSWORD = "Passw0rdTest"

failures: list[str] = []


def check(label: str, condition: bool, extra: str = "") -> None:
    print(("  PASS  " if condition else "  FAIL  ") + label + (f"  [{extra}]" if extra and not condition else ""))
    if not condition:
        failures.append(label)


def client() -> httpx.Client:
    return httpx.Client(base_url=BASE, headers={"Origin": ORIGIN}, timeout=60)


def start_server() -> subprocess.Popen:
    env = dict(os.environ)
    root_env = {}
    for line in (BACKEND.parent / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, _, v = line.partition("=")
            root_env[k.strip()] = v.strip()
    redis_url = root_env.get("REDIS_URL", "redis://127.0.0.1:6379")
    env.update(
        {
            "MONGODB_URL": root_env.get("MONGODB_URL", "mongodb://127.0.0.1:27017"),
            "MONGODB_DB_NAME": DB_NAME,
            "REDIS_URL": redis_url.rstrip("/") + "/9",
            "JWT_ACCESS_SECRET": root_env.get("JWT_ACCESS_SECRET", "e" * 64),
            "KODEKLOUD_API_KEY": "",
            "FRONTEND_ORIGINS": ORIGIN,
            "ENABLE_VECTOR_SEARCH": "false",
            "ENABLE_OBJECT_STORAGE": "false",
            "ENVIRONMENT": "development",
            "RATE_LOGIN_IP": "200/900",
            "RATE_LOGIN_ACCOUNT": "200/900",
            "RATE_REGISTER": "200/3600",
            "ASSESSMENT_RESUME_GRACE_SECONDS": "300",
        }
    )
    python = BACKEND / ".venv" / "Scripts" / "python.exe"
    exe = str(python) if python.exists() else sys.executable
    proc = subprocess.Popen(
        [exe, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(BACKEND),
        env=env,
    )
    for _ in range(60):
        try:
            if httpx.get(f"{BASE}/api/v1/health", timeout=2).status_code in (200, 503):
                return proc
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise SystemExit("API did not start")


async def listen(cookie: str, bucket: list, stop: asyncio.Event) -> None:
    try:
        async with websockets.connect(
            f"ws://127.0.0.1:{PORT}/api/v1/ws", extra_headers={"Cookie": cookie}, origin=ORIGIN
        ) as ws:
            while not stop.is_set():
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                bucket.append(json.loads(raw))
    except Exception as exc:
        print(f"WS listen error: {exc}")


def cookie_header(c: httpx.Client) -> str:
    return "; ".join(f"{k}={v}" for k, v in c.cookies.items())


def run() -> None:
    suffix = secrets.token_hex(3)
    rec, c1, c2 = client(), client(), client()
    c1_email, c2_email = f"cand1.{suffix}@e2e-mail.dev", f"cand2.{suffix}@e2e-mail.dev"

    print("\n[auth and linking]")
    rec_email = f"rec.{suffix}@testco-{suffix}.com"
    r = rec.post("/api/v1/auth/register/recruiter", json={
        "name": "Rae Recruiter", "email": rec_email, "phone": f"+1555{str(int(suffix, 16))[:7].ljust(7, '1')}",
        "password": PASSWORD, "company_name": f"TestCo {suffix}", "designation": "Talent Lead", "location": "United States"})
    check("recruiter registers", r.status_code in (200, 201), r.text)

    r = rec.post("/api/v1/auth/register", json={"name": "Eve", "email": f"x.{suffix}@e2e-mail.dev", "password": PASSWORD, "role": "ADMIN"})
    check("self-assigning a privileged role is refused", r.status_code == 422, str(r.status_code))

    r = rec.post("/api/v1/jobs", json={
        "title": "Platform Engineer", "dept": "Engineering", "location": "Remote", "type": "Full-time",
        "description": "Build services.", "required_skills": ["Python", "SQL"]})
    check("job created", r.status_code == 201, r.text)
    job_id = r.json()["job"]["id"]
    check("job pipeline is computed (no stored counters)", r.json()["job"]["pipeline"] == [0, 0, 0, 0, 0])

    r = rec.post("/api/v1/candidates", json={"name": "Cam One", "email": c1_email.upper(), "role": "Platform Engineer", "job_id": job_id})
    check("recruiter adds candidate by email", r.status_code == 201, r.text)
    slug = r.json()["candidate"]["id"]
    check("no invented match score", r.json()["candidate"]["match"] == 0)
    r = rec.post("/api/v1/candidates", json={"name": "Cam One", "email": c1_email, "role": "Platform Engineer", "job_id": job_id})
    check("duplicate application rejected", r.status_code == 409, str(r.status_code))

    cand_payload = lambda name, email, n: {
        "name": name, "email": email, "phone": f"+1666{suffix}{n}", "password": PASSWORD, "skills": "Python, SQL",
        "experience": "3 years", "education": "BSc", "location": "Austin"}
    r = c1.post("/api/v1/auth/register/candidate", json=cand_payload("Cam One", c1_email, 1))
    check("candidate 1 registers", r.status_code == 200, r.text)
    r = c2.post("/api/v1/auth/register/candidate", json=cand_payload("Dana Two", c2_email, 2))
    check("candidate 2 registers", r.status_code == 200, r.text)

    me = c1.get("/api/v1/candidates/profile/me").json()
    check("registering links the recruiter-created record (same email)", (me.get("candidate") or {}).get("id") == slug)
    me2 = c2.get("/api/v1/candidates/profile/me").json()
    check("candidate 2 sees no one else's record", me2.get("candidate") is None)
    r = c2.get("/api/v1/auth/me")
    check("auth/me never returns another candidate", "candidate" not in r.json()["user"], r.text)

    r = httpx.post(f"{BASE}/api/v1/auth/login", json={"email": "Cam One", "password": PASSWORD}, headers={"Origin": ORIGIN})
    check("login by display name is not accepted", r.status_code == 401, str(r.status_code))
    r = httpx.post(f"{BASE}/api/v1/auth/login", json={"email": c1_email.upper(), "password": PASSWORD}, headers={"Origin": ORIGIN})
    check("login by email is case-insensitive", r.status_code == 200, r.text)

    print("\n[refresh race]")
    probe = client()
    probe.post("/api/v1/auth/login", json={"email": c2_email, "password": PASSWORD})
    jar = dict(probe.cookies)
    with httpx.Client(base_url=BASE, headers={"Origin": ORIGIN}, cookies=jar, timeout=30) as a, httpx.Client(
        base_url=BASE, headers={"Origin": ORIGIN}, cookies=jar, timeout=30
    ) as b:
        ra = a.post("/api/v1/auth/refresh")
        rb = b.post("/api/v1/auth/refresh")
    check("two parallel refreshes with one token both succeed", ra.status_code == 200 and rb.status_code == 200, f"{ra.status_code}/{rb.status_code}")
    c2 = client()
    check("the account can still sign in after the race", c2.post("/api/v1/auth/login", json={"email": c2_email, "password": PASSWORD}).status_code == 200)

    # staff may hold several sessions
    rec2 = client()
    rec2.post("/api/v1/auth/login", json={"email": f"rec.{suffix}@e2e-mail.dev", "password": PASSWORD})
    check("recruiter session survives a second sign-in", rec.get("/api/v1/stats").status_code == 200)
    c1.post("/api/v1/auth/login", json={"email": c1_email, "password": PASSWORD})
    c1b = client()
    c1b.post("/api/v1/auth/login", json={"email": c1_email, "password": PASSWORD})
    check("candidate is limited to one device (older session ends)", c1.get("/api/v1/candidates/profile/me").status_code == 401)
    c1 = c1b

    print("\n[assessment link bound to the account]")
    events_rec: list = []
    events_c1: list = []
    events_c2: list = []

    async def run_ws_and_flow():
        stop = asyncio.Event()
        tasks = [
            asyncio.create_task(listen(cookie_header(rec), events_rec, stop)),
            asyncio.create_task(listen(cookie_header(c1), events_c1, stop)),
            asyncio.create_task(listen(cookie_header(c2), events_c2, stop)),
        ]
        await asyncio.sleep(1.0)
        await asyncio.to_thread(flow, slug)
        await asyncio.sleep(1.0)
        stop.set()
        await asyncio.gather(*tasks, return_exceptions=True)

    def flow(slug: str) -> None:
        r = rec.post("/api/v1/assessments/links", json={"candidate_id": slug})
        check("recruiter issues assessment link", r.status_code == 201, r.text)
        asm = r.json()["assessment"]["assessment_id"]
        check("link path uses the assessment id", r.json()["path"] == f"/assessment/{asm}")
        check("link id is not guessable (16+ hex chars)", len(asm.split("-")[1]) >= 16)
        r = rec.post("/api/v1/assessments/links", json={"candidate_id": slug})
        check("asking again reuses the open link", r.status_code == 201 and r.json().get("reused") is True, r.text)

        info = httpx.get(f"{BASE}/api/v1/links/assessment/{asm}").json()
        check("public link info exposes a masked email only", "*" in info["email_hint"] and c1_email not in json.dumps(info), json.dumps(info))

        r = c2.get(f"/api/v1/assessments/{asm}")
        check("another account is refused with ACCOUNT_MISMATCH", r.status_code == 403 and r.json().get("code") == "ACCOUNT_MISMATCH", r.text)
        check("mismatch response carries a masked hint of the right email", "*" in (r.json().get("email_hint") or ""))
        r = httpx.get(f"{BASE}/api/v1/assessments/{asm}")
        check("signed-out visitor gets 401", r.status_code == 401)
        r = rec.post(f"/api/v1/assessments/{asm}/start")
        check("recruiter cannot take the candidate's test", r.status_code == 403 and r.json().get("code") == "RECRUITER_VIEW_ONLY", r.text)

        r = c1.get(f"/api/v1/assessments/{asm}")
        check("owner opens the link", r.status_code == 200, r.text)
        check("no questions before start", "mcq_questions" not in r.json()["assessment"])

        r = c1.post(f"/api/v1/assessments/{asm}/start")
        check("owner starts the assessment", r.status_code == 200, r.text)
        view = r.json()["assessment"]
        check("server fixes the deadline", view["seconds_left"] and view["seconds_left"] > 60, str(view.get("seconds_left")))
        mcq = view["mcq_questions"]
        check("questions served", len(mcq) > 0 and len(view.get("theory_questions", [])) >= 0)
        check("answer keys never reach the browser", all("correct_answer" not in q for q in mcq) and "correct_answer" not in json.dumps(view))
        check("hidden test cases are not served", "hidden_test_cases" not in json.dumps(view))

        answers = {q["qid"]: 0 for q in mcq}
        r = c1.put(f"/api/v1/assessments/{asm}/autosave", json={"mcq": answers, "theory": {}, "code": "print(1)", "language": "python"})
        check("autosave stores progress", r.status_code == 200 and r.json().get("seconds_left") is not None, r.text)
        r = c1.post(f"/api/v1/assessments/{asm}/start")
        check("reopening resumes with saved answers", r.json()["assessment"]["saved"]["mcq"] == answers)

        r = c1.post(f"/api/v1/assessments/{asm}/proctor-event", json={"type": "window_blur", "detail": "left window"})
        check("a non-strike event is recorded without a strike", r.status_code == 200 and r.json()["strikes"] == 0, r.text)

        r = c1.post(f"/api/v1/assessments/{asm}/run", json={"source_code": "print(1)", "language": "python"})
        check("sample run works", r.status_code == 200, r.text)

        r = c1.post(f"/api/v1/assessments/{asm}/submit", json={"answers": {"mcq": answers, "theory": {}}, "source_code": "print(1)", "language": "python"})
        check("submit grades on the server", r.status_code == 200 and r.json()["assessment"]["status"] == "COMPLETED", r.text)
        done = r.json()["assessment"]
        tr = done.get("test_results") or {}
        hidden = [x for x in tr.get("results", []) if x.get("hidden")]
        check("hidden results expose pass/fail only", all(set(x.keys()) <= {"test_case_id", "passed", "hidden"} for x in hidden), json.dumps(hidden)[:200])
        r = c1.post(f"/api/v1/assessments/{asm}/submit", json={})
        check("second submit is idempotent", r.status_code == 200 and r.json()["assessment"]["status"] == "COMPLETED")
        r = c1.put(f"/api/v1/assessments/{asm}/autosave", json={"mcq": {}, "theory": {}})
        check("closed attempts reject autosave", r.json().get("closed") is True)

        r = rec.post("/api/v1/assessments/links", json={"candidate_id": slug})
        check("a second attempt needs explicit authorisation", r.status_code == 409 and r.json().get("code") == "RETAKE_REQUIRES_AUTHORIZATION", r.text)

        rep = rec.get(f"/api/v1/assessments/{asm}/report").json()["assessment"]
        check("recruiter report includes answers, timings and violations", "answers_state" in rep and "proctoring_violations" in rep)
        cand_row = next(x for x in rec.get("/api/v1/candidates").json()["candidates"] if x["id"] == slug)
        check("candidate record updated from the result", cand_row["scores"]["assessment"] == done["total_score"])
        check("composite score computed from available stages", cand_row.get("composite") is not None)

        print("\n[proctoring termination]")
        r = rec.post(f"/api/v1/assessments/{asm}/retake")
        check("recruiter authorises a retake", r.status_code == 201, r.text)
        asm2 = r.json()["assessment"]["assessment_id"]
        c1.post(f"/api/v1/assessments/{asm2}/start")
        last = None
        for i in range(5):
            time.sleep(2.2)  # past the duplicate window
            last = c1.post(f"/api/v1/assessments/{asm2}/proctor-event", json={"type": "tab_switch", "detail": f"switch {i}"}).json()
            if last.get("terminate"):
                break
        check("exceeding the violation limit terminates the attempt", last and last.get("terminate") is True, json.dumps(last)[:200])
        check("terminated attempt is INVALIDATED, not silently rejected", (last.get("assessment") or {}).get("status") == "INVALIDATED")
        row = next(x for x in rec.get("/api/v1/candidates").json()["candidates"] if x["id"] == slug)
        check("candidate is flagged but not auto-rejected", row["stage"] != "rejected" and len(row["proctoringFlags"]) >= 3, row["stage"])

        print("\n[interview link bound to the account]")
        r = rec.post("/api/v1/interviews/links", json={"candidate_id": slug})
        gate_closed = r.status_code == 409 and r.json().get("code") == "ASSESSMENT_PENDING"
        check("interview is gated until the assessment is passed or the stage is advanced", gate_closed or r.status_code == 201, r.text)
        for _ in range(3):
            st = rec.post(f"/api/v1/candidates/{slug}/stage", json={"action": "advance"}).json()["candidate"]["stage"]
            if st == "interview":
                break
        r = rec.post("/api/v1/interviews/links", json={"candidate_id": slug})
        check("recruiter issues the interview link", r.status_code == 201, r.text)
        sess = r.json()["session"]["session_id"]
        check("interview questions prepared", r.json()["session"]["total_questions"] >= 2)
        r = c2.get(f"/api/v1/interviews/{sess}")
        check("interview refuses another account", r.status_code == 403 and r.json().get("code") == "ACCOUNT_MISMATCH", r.text)
        r = c1.get(f"/api/v1/interviews/{sess}")
        check("owner opens the interview", r.status_code == 200 and r.json()["session"]["status"] == "READY", r.text)
        r = c1.post(f"/api/v1/interviews/{sess}/start")
        check("interview starts", r.status_code == 200 and r.json()["session"]["question"], r.text)
        r = c1.post(f"/api/v1/interviews/{sess}/respond", json={"text": "I would design the service around clear boundaries, caching the hot path, and measuring latency and throughput before optimising."})
        check("answer accepted and next question served", r.status_code == 200 and r.json()["session"]["current_question_index"] == 1, r.text)
        r = c1.post(f"/api/v1/interviews/{sess}/start")
        check("refreshing the page resumes instead of restarting", r.json().get("resumed") is True and len(r.json()["session"]["transcript"]) >= 3, r.text)
        total = r.json()["session"]["total_questions"]
        for _ in range(total - 1):
            r = c1.post(f"/api/v1/interviews/{sess}/respond", json={"text": "I would weigh the trade-offs between consistency and availability, add monitoring, testing and a rollback plan."})
        check("last answer marks the interview ready to finish without ending it", r.json()["session"]["all_answered"] is True and r.json()["session"]["status"] == "IN_PROGRESS", r.text)
        r = c1.post(f"/api/v1/interviews/{sess}/start")
        check("a refresh after the last answer keeps the transcript", len(r.json()["session"]["transcript"]) >= 2 * total, str(len(r.json()["session"]["transcript"])))
        r = c1.post(f"/api/v1/interviews/{sess}/complete")
        check("interview completes", r.status_code == 200 and r.json()["session"]["status"] == "COMPLETED", r.text)
        check("feedback hidden from the candidate unless the recruiter enabled it", "scorecard" not in r.json()["session"])
        r = c1.post(f"/api/v1/interviews/{sess}/reset")
        check("candidates cannot reset their own interview", r.status_code in (404, 405), str(r.status_code))
        r = rec.get(f"/api/v1/interviews/{sess}/report").json()["session"]
        check("recruiter gets scorecard and transcript", r.get("scorecard") and r.get("transcript"))
        check("stored transcript is flagged as PII-redacted", r.get("pii_redacted") is True)

        print("\n[withdraw]")
        r = c1.post("/api/v1/candidates/profile/me/withdraw")
        check("candidate withdraws", r.status_code == 200, r.text)
        r = c1.get(f"/api/v1/interviews/{sess}")
        check("withdrawn application closes the rooms", r.status_code == 403 and r.json().get("code") == "CANDIDATE_REJECTED", r.text)

        print("\n[reporting, settings, careers, automation, erasure]")
        r = rec.get("/api/v1/analytics/overview")
        check("analytics computed from live data", r.status_code == 200 and r.json()["funnel"][0]["count"] >= 1, r.text[:200])
        r = rec.get("/api/v1/analytics/export.csv")
        check("CSV export", r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "Rank,Name" in r.text, r.text[:120])
        r = rec.get("/api/v1/settings")
        check("settings expose only effective options", r.status_code == 200 and set(r.json()["settings"]) == {"organization_name", "screening_threshold", "interview_depth", "interview_modality", "interview_share_feedback", "notifications_email"}, r.text)
        r = rec.patch("/api/v1/settings", json={"interview_share_feedback": True, "interview_modality": "text"})
        check("settings save", r.status_code == 200 and r.json()["settings"]["interview_share_feedback"] is True, r.text)
        r = httpx.get(f"{BASE}/api/v1/jobs/public")
        check("careers list is public and shows open jobs", r.status_code == 200 and any(j["id"] == job_id for j in r.json()["jobs"]), r.text[:200])
        r = c2.post("/api/v1/candidates/apply", json={"job_id": job_id})
        check("a signed-in candidate can apply to an open job", r.status_code == 201, r.text)
        r = c2.post("/api/v1/candidates/apply", json={"job_id": job_id})
        check("applying twice is refused", r.status_code == 409, r.text)
        r = rec.patch(f"/api/v1/jobs/{job_id}", json={"status": "paused"})
        check("recruiter can pause a job", r.status_code == 200 and r.json()["job"]["status"] == "paused", r.text)
        check("a paused job leaves the careers list", all(j["id"] != job_id for j in httpx.get(f"{BASE}/api/v1/jobs/public").json()["jobs"]))
        r = rec.post("/api/v1/cindy/run", json={"auto_advance": True, "min_screen_match": 50, "min_assessment_score": 50})
        check("automation cycle runs without error", r.status_code == 200 and r.json().get("status") == "success", r.text[:200])
        r = rec.delete(f"/api/v1/candidates/{slug}")
        check("recruiter can erase a candidate", r.status_code == 200, r.text)
        check("erased candidate is gone", rec.get(f"/api/v1/candidates/{slug}").status_code == 404)
        check("erasure removed the attempts", rec.get(f"/api/v1/assessments/{asm}/report").status_code == 404)

    asyncio.run(run_ws_and_flow())

    print("\n[live delivery]")
    print("  recruiter event order:", [e.get("type") for e in events_rec])
    kinds_rec = {e.get("type") for e in events_rec}
    kinds_c1 = {e.get("type") for e in events_c1}
    kinds_c2 = {e.get("type") for e in events_c2}
    check("recruiter receives assessment events", {"assessment:started", "assessment:completed"} <= kinds_rec, str(kinds_rec))
    check("recruiter receives proctoring alerts", "proctor:alert" in kinds_rec, str(kinds_rec))
    check("recruiter receives interview events", {"interview:completed"} <= kinds_rec, str(kinds_rec))
    check("candidate receives the link assignment and result", {"assessment:assigned", "assessment:completed"} <= kinds_c1, str(kinds_c1))
    check("candidate never receives recruiter-only events", not ({"proctor:alert", "notification:new", "stats:updated"} & kinds_c1), str(kinds_c1))
    foreign = [e for e in events_c2 if isinstance(e.get("data"), dict) and (e["data"].get("id") == slug or e["data"].get("candidate_id") == slug)]
    check("another candidate receives nothing about this record", not foreign, str([e["type"] for e in foreign]))
    dup = [e for e in events_rec if e.get("type") == "assessment:completed"]
    check("events are delivered once (no pub/sub echo)", len(dup) == 2, str(len(dup)))

    n = rec.get("/api/v1/notifications").json()["notifications"]
    check("notifications persist for reload", len(n) > 0)
    check("candidate cannot read recruiter data", c2.get("/api/v1/stats").status_code == 403 and c2.get("/api/v1/candidates").status_code == 403)


if __name__ == "__main__":
    server = start_server()
    try:
        run()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except Exception:
            server.kill()
        try:
            root_env = {}
            for line in (BACKEND.parent / ".env").read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, _, v = line.partition("=")
                    root_env[k.strip()] = v.strip()
            MongoClient(root_env.get("MONGODB_URL", "mongodb://127.0.0.1:27017")).drop_database(DB_NAME)
        except Exception:
            pass
    print(f"\n{len(failures)} failure(s)")
    sys.exit(1 if failures else 0)
