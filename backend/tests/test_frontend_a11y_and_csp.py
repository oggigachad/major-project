"""UI Accessibility (WCAG 2.1 A/AA via axe-core) & Production CSP Nonce Test Suite (F-04, F-05, F-06, F-08)."""

import json
import os
from pathlib import Path
from playwright.sync_api import Browser, BrowserContext, Page, Route, sync_playwright
import pytest

from app.core.security import sign_access_token

FRONTEND_URL = os.environ.get("FRONTEND_TEST_URL", "http://localhost:3100")
AXE_PATH = Path(__file__).resolve().parents[2] / "node_modules" / "axe-core" / "axe.min.js"

MOCK_USER = {
    "id": "u-test-owner",
    "name": "Aakash Recruiter",
    "email": "aakash@evalix.ai",
    "role": "RECRUITER",
    "org_role": "OWNER",
    "company_id": "comp-evalix",
    "company_name": "EvalixAI",
}

MOCK_JOBS = [
    {
        "id": "job-1",
        "title": "Senior Distributed Systems Engineer",
        "dept": "Platform",
        "location": "Bengaluru, India",
        "companyName": "EvalixAI",
        "companyId": "comp-evalix",
        "type": "Full-time",
        "status": "open",
        "posted": "2d ago",
        "pipeline": [6, 4, 2, 1, 1],
    },
    {
        "id": "job-2",
        "title": "Product Designer",
        "dept": "Design",
        "location": "Remote",
        "companyName": "EvalixAI",
        "companyId": "comp-evalix",
        "type": "Full-time",
        "status": "paused",
        "posted": "5d ago",
        "pipeline": [3, 1, 0, 0, 0],
    },
]

MOCK_CANDIDATES = [
    {
        "id": "cand-1",
        "name": "Priya Sharma",
        "email": "priya@example.org",
        "role": "Senior Distributed Systems Engineer",
        "jobId": "job-1",
        "companyId": "comp-evalix",
        "companyName": "EvalixAI",
        "location": "Bengaluru",
        "initials": "PS",
        "avatarClass": "bg-[#dde0b8] text-[#454e1e]",
        "appliedDays": 1,
        "appliedAt": "1d ago",
        "updated": "2h ago",
        "stage": "interview",
        "match": 91,
        "composite": 89,
        "scores": {"resume": 91, "assessment": 88, "interview": 87, "task": 90},
        "source": "Direct",
        "shortlisted": True,
        "summary": "Strong distributed systems background.",
        "matched": ["Python", "FastAPI", "Kubernetes"],
        "missing": [],
        "assessmentSections": [{"label": "System Design", "score": 88}],
    },
    {
        "id": "cand-2",
        "name": "Rohan Verma",
        "email": "rohan@example.org",
        "role": "Product Designer",
        "jobId": "job-2",
        "companyId": "comp-evalix",
        "companyName": "EvalixAI",
        "location": "Mumbai",
        "initials": "RV",
        "avatarClass": "bg-[#f1ecd7] text-[#5c5120]",
        "appliedDays": 3,
        "appliedAt": "3d ago",
        "updated": "1d ago",
        "stage": "screening",
        "match": 74,
        "composite": 72,
        "scores": {"resume": 74, "assessment": 0, "interview": 0, "task": 0},
        "source": "Referral",
        "shortlisted": False,
        "summary": "Good UI portfolio.",
        "matched": ["Figma"],
        "missing": ["Design Systems"],
        "assessmentSections": [],
    },
]

MOCK_STATS = {
    "kpis": {"activeJobs": 1, "totalCandidates": 2, "assessmentRate": 50, "avgMatch": 83},
    "flow": {"labels": ["Oct 19", "Oct 26", "Nov 02", "Nov 09"], "applied": [2, 4, 3, 5], "shortlisted": [1, 2, 2, 3]},
    "funnel": [
        {"label": "Screening", "value": 9},
        {"label": "Assessment", "value": 5},
        {"label": "Interview", "value": 2},
        {"label": "Offer", "value": 1},
        {"label": "Hired", "value": 1},
    ],
    "insights": [
        {"tone": "olive", "text": "Shortlisted candidates convert 42% faster on Senior Backend roles."},
        {"tone": "amber", "text": "2 candidates are awaiting technical assessment review."},
        {"tone": "ink", "text": "Median interview completion time is 18 minutes."},
    ],
    "upcoming": [
        {"id": "cand-1", "name": "Priya Sharma", "role": "Senior Distributed Systems Engineer", "when": "Today, 4:00 PM", "readiness": 91}
    ],
}

MOCK_ANALYTICS = {
    "kpis": {
        "total_applicants": 14,
        "active_jobs": 2,
        "avg_match_rate": 83,
        "avg_interview_score": 87,
        "time_to_hire_days": 9,
        "interview_completion_rate": 92,
        "pass_through_rate": 64,
    },
    "funnel": [
        {"stage": "Screening", "count": 14, "rate": 100},
        {"stage": "Assessment", "count": 9, "rate": 64},
        {"stage": "Interview", "count": 5, "rate": 36},
        {"stage": "Offer", "count": 2, "rate": 14},
        {"stage": "Hired", "count": 1, "rate": 7},
    ],
    "stage_counts": {"screening": 5, "assessment": 4, "interview": 3, "offer": 1, "hired": 1},
    "top_skills": [{"skill": "Python", "count": 9}, {"skill": "Kubernetes", "count": 6}],
    "total_interviews": 5,
}


def _check_frontend_up():
    import urllib.request

    try:
        urllib.request.urlopen(f"{FRONTEND_URL}/login", timeout=15)
    except Exception:
        pytest.skip(f"Frontend server not running on {FRONTEND_URL}")


def _attach_api_mocks(context: BrowserContext):
    def handle_api(route: Route):
        path = route.request.url
        if "/api/v1/auth/me" in path:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"user": MOCK_USER}))
        elif "/api/v1/candidates" in path:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"candidates": MOCK_CANDIDATES}))
        elif "/api/v1/jobs" in path:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"jobs": MOCK_JOBS}))
        elif "/api/v1/stats" in path:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(MOCK_STATS))
        elif "/api/v1/analytics/overview" in path:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(MOCK_ANALYTICS))
        elif "/api/v1/notifications" in path:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"notifications": []}))
        else:
            route.fulfill(status=200, content_type="application/json", body="{}")

    context.route("**/api/v1/**", handle_api)


def _run_axe(page: Page, rules: list[str] | None = None) -> list[dict]:
    if not AXE_PATH.exists():
        pytest.skip("axe-core not installed in node_modules")
    page.add_script_tag(content=AXE_PATH.read_text(encoding="utf-8"))
    options = (
        {"runOnly": {"type": "rule", "values": rules}}
        if rules
        else {"runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]}}
    )
    res = page.evaluate(f"() => window.axe.run(document, {json.dumps(options)})")
    return res["violations"]


@pytest.fixture(scope="module")
def browser():
    _check_frontend_up()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


def test_f04_login_password_toggle_button_has_state_aware_accessible_name(browser: Browser):
    ctx = browser.new_context()
    page = ctx.new_page()
    page.add_init_script("try { localStorage.setItem('framer-motion-reduced', '1'); } catch {}")
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{FRONTEND_URL}/login", wait_until="networkidle")
    page.wait_for_timeout(400)

    violations = _run_axe(page, rules=["button-name"])
    assert violations == [], f"button-name violations on /login: {violations}"

    toggle = page.locator("button[aria-label='Show password']")
    assert toggle.count() == 1, "Expected Show password button on /login"
    toggle.click()
    assert page.locator("button[aria-label='Hide password']").count() == 1, "Expected label to switch to Hide password"
    ctx.close()


def test_f05_analytics_form_controls_all_labeled(browser: Browser):
    ctx = browser.new_context()
    token = sign_access_token("u-test-owner", "sid-test", "aakash@evalix.ai", "Aakash", "RECRUITER")
    ctx.add_cookies([{"name": "evalix_at", "value": token, "url": FRONTEND_URL}])
    _attach_api_mocks(ctx)
    page = ctx.new_page()
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{FRONTEND_URL}/dashboard/analytics", wait_until="networkidle")
    page.wait_for_timeout(500)

    violations = _run_axe(page, rules=["label"])
    assert violations == [], f"Unlabeled form controls on /dashboard/analytics: {violations}"
    ctx.close()


@pytest.mark.parametrize(
    "route_path",
    ["/login", "/dashboard", "/dashboard/jobs", "/dashboard/candidates", "/dashboard/analytics"],
)
def test_f06_wcag21_aa_no_critical_or_serious_violations(browser: Browser, route_path: str):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    if route_path != "/login":
        token = sign_access_token("u-test-owner", "sid-test", "aakash@evalix.ai", "Aakash", "RECRUITER")
        ctx.add_cookies([{"name": "evalix_at", "value": token, "url": FRONTEND_URL}])
        _attach_api_mocks(ctx)
    page = ctx.new_page()
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{FRONTEND_URL}{route_path}", wait_until="networkidle")
    page.wait_for_timeout(600)

    violations = _run_axe(page)
    severe = [v for v in violations if v.get("impact") in ("critical", "serious")]
    if severe:
        details = [
            {
                "id": v["id"],
                "impact": v["impact"],
                "nodes": [{"html": n["html"][:140], "summary": n.get("failureSummary", "")} for n in v["nodes"][:5]],
            }
            for v in severe
        ]
        pytest.fail(f"WCAG 2.1 A/AA critical/serious violations on {route_path}: {json.dumps(details, indent=2)}")
    ctx.close()


def test_f08_production_csp_uses_nonce_without_unsafe_inline_or_eval(browser: Browser):
    import urllib.request

    req = urllib.request.Request(f"{FRONTEND_URL}/login")
    with urllib.request.urlopen(req, timeout=5) as resp:
        csp = resp.headers.get("Content-Security-Policy") or ""
        req2 = urllib.request.Request(f"{FRONTEND_URL}/login")
        with urllib.request.urlopen(req2, timeout=5) as resp2:
            csp2 = resp2.headers.get("Content-Security-Policy") or ""

    directives = {d.strip().split()[0]: d.strip() for d in csp.split(";") if d.strip()}
    script_src = directives.get("script-src", "")
    assert "'unsafe-inline'" not in script_src, f"Production script-src must not allow 'unsafe-inline': {script_src}"
    assert "'unsafe-eval'" not in script_src, f"Production script-src must not allow 'unsafe-eval': {script_src}"
    assert "'nonce-" in script_src, f"Production script-src must include a cryptographic nonce: {script_src}"
    assert csp != csp2, "CSP nonce must be freshly generated per request"
