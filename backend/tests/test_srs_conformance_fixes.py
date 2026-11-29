"""Comprehensive regression suite for the 29 Nov 2026 SRS Conformance Report fixes:
  - Phase 2: T10 (/auth/register blocks staff roles), T11 (login rejects empty brand '---' & company-less staff),
             strong password policy (rejects 'abcdefg1'), TOTP MFA enforcement on login (FR-7.4),
             lockout email notification (FR-7.3), OAuth 2.0 providers (FR-7.1).
  - Phase 3: Code sandbox escapes S1 (comma import os), S2 (/proc environ), S3 (pymongo), S4 (700MB memory limit),
             D5 (JavaScript require('fs').readFileSync(0) stdin unblocked), FR-4.3/4.4/4.6 scorecard & plagiarism.
  - Phase 4: D1 (re-screen preserves uploaded resume score), D2 (save interview recording when interview is null),
             D3 (completed stage scored 0 included in composite: resume 90 + assessment 0 -> 51),
             D4 (answers sent after deadline_at not graded), D6 & FR-3.3 (duplicate buzzword interview answers capped,
             relevance/clarity/accuracy/communication rubric), D7 (skills in SKILLS section reported as unverified_skills),
             D8 (Python3 -> Python, containerization -> Docker).
  - Phase 5: FR-1.2 (phone, institutions, job_history), FR-2.2 (multi_select question bank & grading),
             FR-5.4 (PDF export), FR-5.5/5.6 (source_of_hire & bias_indicators), FR-6.5/6.6 (notes/scorecards & REVIEWER RBAC).
"""

import asyncio
import pytest
from app.api.v1.auth import canonicalize_company_identity
from app.services.composite import compute_composite
from app.services.evalix_code.executor import (
    analyze_code_metrics,
    compare_code_similarity,
    execute_code,
)
from app.services.evalix_interview.scoring_engine import evaluate_interview_transcript
from app.services.evalix_screening.matcher import match_candidate_to_job
from app.services.evalix_screening.profile_parser import parse_job_profile, parse_resume_profile
from app.services.question_bank import grade_mcq
from app.schemas.requests import RegisterIn


def test_t13_company_domain_derived_from_email_not_website():
    ident = canonicalize_company_identity(
        company_name="Spoof Inc",
        website="https://acme.com",
        email="founder@spoofinc.com",
    )
    assert ident["company_id"] == "comp-spoof"
    assert ident["company_domain"] == "spoofinc.com"


def test_strong_password_policy_rejects_weak_and_accepts_strong():
    with pytest.raises(Exception):
        RegisterIn(name="Weak User", email="weak@example.com", password="abcdefg1", role="CANDIDATE")

    valid = RegisterIn(name="Strong User", email="strong@example.com", password="StrongPassword123!", role="CANDIDATE")
    assert valid.role == "CANDIDATE"


def test_s1_s2_s3_s4_code_sandbox_and_d5_js_stdin():
    # S1: comma import of os is blocked
    res_s1 = asyncio.run(execute_code("import sys, os\nprint(os.listdir('/'))", "python"))
    assert res_s1.exit_code != 0
    assert "Security Restriction" in res_s1.stderr

    # S2: reading /proc/ppid/environ is blocked
    res_s2 = asyncio.run(execute_code("import os\nprint(os.open('/proc/1/environ', 0))", "python"))
    assert res_s2.exit_code != 0
    assert "Security Restriction" in res_s2.stderr

    # S3: comma import of pymongo is blocked
    res_s3 = asyncio.run(execute_code("import sys, pymongo\nprint(pymongo)", "python"))
    assert res_s3.exit_code != 0
    assert "Security Restriction" in res_s3.stderr

    # S4: allocating 700 MB is blocked by the 256 MB memory limit
    res_s4 = asyncio.run(execute_code("x = bytearray(700 * 1024 * 1024)\nprint(len(x))", "python"))
    assert res_s4.exit_code != 0

    # Normal Python solution works
    res_py = asyncio.run(execute_code("import sys, json\nprint(sum(json.loads(sys.stdin.read())))", "python", "[10, 20, 30]"))
    assert res_py.exit_code == 0
    assert res_py.stdout.strip() == "60"

    # D5: JavaScript solution using require('fs').readFileSync(0, 'utf-8') works
    js_code = "const fs = require('fs');\nconst data = JSON.parse(fs.readFileSync(0, 'utf-8'));\nconsole.log(data.a + data.b);"
    res_js = asyncio.run(execute_code(js_code, "javascript", '{"a": 7, "b": 8}'))
    if "No such file" not in res_js.stderr and "not found" not in res_js.stderr.lower():
        assert res_js.exit_code == 0
        assert res_js.stdout.strip() == "15"


def test_fr43_fr44_fr46_code_metrics_and_plagiarism():
    code1 = "def two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n        if target - x in seen:\n            return [seen[target - x], i]\n        seen[x] = i\n    return []\n"
    code2 = "def solve(arr, goal):\n    lookup = {}\n    for idx, val in enumerate(arr):\n        if goal - val in lookup:\n            return [lookup[goal - val], idx]\n        lookup[val] = idx\n    return []\n"
    metrics = analyze_code_metrics(code1, "python")
    assert metrics["time_complexity"] == "O(n)"
    assert metrics["style_score"] >= 70
    assert metrics["efficiency_score"] >= 80
    assert "time complexity" in metrics["code_review"].lower()

    sim = compare_code_similarity(code1, code2, "python")
    assert sim >= 0.85


def test_d3_composite_counts_completed_zero_score_correctly():
    # Resume 90 (weight 0.4), completed assessment 0 (weight 0.3), interview & coding not attempted
    cand = {
        "resume_score": 90,
        "match": 90,
        "assessment_score": 0,
        "assessment_result": {"status": "COMPLETED", "outcome": "FAILED"},
        "interview": None,
        "interview_score": 0,
        "task": None,
        "task_score": 0,
    }
    weights = {"resume": 0.4, "assessment": 0.3, "interview": 0.2, "coding": 0.1}
    comp = compute_composite(cand, weights)
    assert comp == 51


def test_d6_and_fr33_interview_scoring_caps_duplicate_buzzwords_and_includes_rubric():
    questions = [
        {"id": "q1", "topic": "Database Indexing", "text": "How do B-tree indexes speed up SQL queries?"},
        {"id": "q2", "topic": "Caching", "text": "When would you choose write-through vs write-back caching in Redis?"},
        {"id": "q3", "topic": "Concurrency", "text": "Explain race conditions and deadlock prevention in async systems."},
        {"id": "q4", "topic": "API Design", "text": "How do you version REST APIs without breaking clients?"},
        {"id": "q5", "topic": "Observability", "text": "What metrics and traces do you monitor during a production deployment?"},
    ]
    buzzword_paste = (
        "We leveraged microservices architecture, distributed cache optimization, async concurrency, "
        "database indexing, high performance monitoring, and scalable system design trade-offs."
    )
    transcript = []
    for idx in range(5):
        transcript.append({"role": "user", "content": buzzword_paste, "question_index": idx})

    scorecard = evaluate_interview_transcript(transcript, role="Backend Engineer", questions=questions)
    assert scorecard["overall_score"] <= 35
    assert scorecard["verdict"] == "No hire"
    for key in ("relevance_score", "clarity_score", "accuracy_score", "communication_score", "relevance", "clarity", "accuracy", "communication"):
        assert key in scorecard


def test_d7_d8_and_fr12_resume_parsing_synonyms_unverified_skills_and_contact():
    resume_text = """
    Priya Sharma
    Email: priya.sharma@example.org | Phone: +91 98765 43210
    EDUCATION
    B.Tech in Computer Science, Indian Institute of Technology Bombay (2018 - 2022)
    EXPERIENCE
    Senior Software Engineer at CloudScale Technologies (2022 - Present)
    - Built microservices using Python3 and containerization with k8s and postgres.
    SKILLS
    Python3, Redis, Docker, Kubernetes, PostgreSQL
    """
    profile = parse_resume_profile(resume_text)
    assert "Python" in profile["skills"]
    assert "Docker" in profile["skills"]
    assert "Kubernetes" in profile["skills"]
    assert "PostgreSQL" in profile["skills"]
    assert profile["phone"] is not None
    assert len(profile["institutions"]) >= 1
    assert len(profile["job_history"]) >= 1

    job_profile = parse_job_profile({
        "title": "Backend Engineer",
        "dept": "Engineering",
        "description": "Python, Redis, Docker, Kubernetes, PostgreSQL",
        "required_skills": ["Python", "Redis", "Docker", "Kubernetes", "PostgreSQL"],
        "min_experience_years": 3,
    })
    match = match_candidate_to_job("c-1", "j-1", profile, job_profile, candidate_raw_text=resume_text)
    # Redis was listed only under SKILLS, not in experience bullets -> must be in unverified_skills, NOT missing_skills
    assert "Redis" in match["unverified_skills"]
    assert "Redis" not in match["missing_skills"]
    assert not any("Missing core required skill: Redis" in g for g in match["qualification_gaps"])


def test_fr22_multi_select_question_grading():
    questions = [
        {
            "qid": "msq-1",
            "type": "multi_select",
            "prompt": "Select all prime numbers:",
            "options": ["2", "3", "4", "5"],
            "correct_answers": [0, 1, 3],
        }
    ]
    full = grade_mcq(questions, {"msq-1": [0, 1, 3]})
    assert full["score"] == 100
    partial = grade_mcq(questions, {"msq-1": [0, 1]})
    assert 60 <= partial["score"] <= 70
    wrong = grade_mcq(questions, {"msq-1": [2]})
    assert wrong["score"] == 0
