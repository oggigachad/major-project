"""End-to-end test verifying candidate rejection on non-resume document and RAG screening on valid resume."""

import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from qdrant_client import AsyncQdrantClient
from app.core.config import get_settings
from app.services.screen_service import screen_single_candidate

settings = get_settings()

SAMPLE_COURT_DOC = """
IN THE COURT OF DISTRICT JUDGE AT NEW DELHI
CIVIL SUIT NO. 412 OF 2024
IN THE MATTER OF:
ABC TECHNOLOGIES PVT LTD ... PETITIONER
VERSUS
XYZ ENTERPRISES CORP ... RESPONDENT
CONTENTION OF RESPONDENT
WRITTEN STATEMENT ON BEHALF OF RESPONDENT UNDER ORDER VIII RULE 1 OF CPC
1. That the dispute in question is governed by an arbitration clause under Section 9 of the Arbitration and Conciliation Act.
PRAYER: Wherefore, the respondent respectfully prays that this Hon'ble Court dismiss the suit with costs.
"""

SAMPLE_VALID_RESUME = """
Alex Morgan
Senior Cloud & Distributed Systems Engineer
Email: alex.morgan@cloudscale.io | Phone: (555) 019-2834 | San Francisco, CA

PROFESSIONAL SUMMARY
Senior Cloud Systems Architect with 7+ years of experience engineering high-scale distributed backend systems, Kubernetes clusters, and asynchronous microservices in Python, Go, and TypeScript.

TECHNICAL SKILLS
Cloud Infrastructure: AWS (EKS, ECS, Lambda, S3, CloudFront), Docker, Kubernetes, Terraform
Backend Engineering: Python, FastAPI, Go, TypeScript, Node.js, REST APIs, gRPC
Databases & Caching: PostgreSQL, Redis Cluster, MongoDB, Qdrant Vector DB

WORK EXPERIENCE
Principal Cloud Architect — CloudSphere Solutions (2022 – Present)
- Architected enterprise multi-region Kubernetes infrastructure on AWS with 99.995% uptime SLA across 4 global regions.
- Deployed high-throughput distributed caching layer with Redis Cluster, slashing p99 latency from 180ms to 12ms.

EDUCATION
University of California, Berkeley
Bachelor of Science in Computer Science (2014 – 2018)
"""


async def main():
    mongo = AsyncIOMotorClient(settings.mongodb_url)
    db = mongo[settings.mongodb_db_name]
    qc = AsyncQdrantClient(host="qdrant", port=6333)
    qc = AsyncQdrantClient(url=settings.qdrant_url or "http://127.0.0.1:6333")

    job = {
        "slug": "job-cloud-architect-test",
        "title": "Senior Cloud Infrastructure Architect",
        "dept": "Core Engineering",
        "company_name": "CloudScale",
        "company_description": "High-throughput cloud systems",
        "description": "Lead Kubernetes clusters, AWS cloud infrastructure, and Redis distributed caching.",
        "required_skills": ["Kubernetes", "AWS", "Python", "Redis"],
        "preferred_skills": ["Terraform", "Docker"],
        "min_experience_years": 5,
    }

    # Test Case 1: Candidate uploads court filing -> REJECTED
    cand_fake = {
        "slug": "cand-court-filer-001",
        "name": "Disputed Entity",
        "role": "Litigant",
        "job_id": job["slug"],
        "stage": "SCREENING",
        "matched": [],
        "missing": [],
        "match": 0,
        "resume_score": 0,
    }
    await db.candidates.update_one({"slug": cand_fake["slug"]}, {"$set": cand_fake}, upsert=True)

    res_fake = await screen_single_candidate(
        db, qc, job, cand_fake, raw_resume_text=SAMPLE_COURT_DOC
    )
    print("\n--- Test 1: Non-Resume Upload ---")
    print("Recommendation:", res_fake["recommendation"])
    print("Overall Score:", res_fake["overall_score"])
    print("Status:", res_fake["status"])
    print("Reasoning:", res_fake["reasoning"])

    cand_fake_db = await db.candidates.find_one({"slug": cand_fake["slug"]})
    print("Candidate DB Stage:", cand_fake_db["stage"])
    assert cand_fake_db["stage"] == "REJECTED"
    assert cand_fake_db["match"] == 0
    assert cand_fake_db["resume_score"] == 0
    assert res_fake["status"] == "rejected"
    print("[PASS] Non-resume document automatically rejected candidate!")

    # Test Case 2: Candidate uploads legitimate resume -> SCREENED WITH RAG
    cand_real = {
        "slug": "cand-alex-morgan-001",
        "name": "Alex Morgan",
        "role": "Cloud Architect",
        "job_id": job["slug"],
        "stage": "SCREENING",
        "matched": [],
        "missing": [],
        "match": 0,
        "resume_score": 0,
    }
    await db.candidates.update_one({"slug": cand_real["slug"]}, {"$set": cand_real}, upsert=True)

    res_real = await screen_single_candidate(
        db, qc, job, cand_real, raw_resume_text=SAMPLE_VALID_RESUME
    )
    print("\n--- Test 2: Valid Resume Upload ---")
    print("Recommendation:", res_real["recommendation"])
    print("Overall Score:", res_real["overall_score"])
    print("Screening Score:", res_real["screening_score"])
    print("Status:", res_real["status"])
    print("RAG Metrics:", res_real.get("rag_metrics"))

    cand_real_db = await db.candidates.find_one({"slug": cand_real["slug"]})
    print("Candidate DB Stage:", cand_real_db["stage"])
    assert cand_real_db["stage"] == "SCREENING"
    assert cand_real_db["match"] >= 70
    assert cand_real_db["resume_score"] >= 70
    assert res_real["status"] == "completed"
    assert res_real["rag_metrics"]["chunks_used"] >= 1
    print("[PASS] Valid resume screened with RAG successfully!")

    # Clean up test candidates
    await db.candidates.delete_many({"slug": {"$in": [cand_fake["slug"], cand_real["slug"]]}})
    await db.screening_results.delete_many({"candidate_id": {"$in": [cand_fake["slug"], cand_real["slug"]]}})
    await qc.close()
    mongo.close()
    print("\n=== E2E SCREENING REJECTION & RAG VERIFICATION PASSED! ===\n")


if __name__ == "__main__":
    asyncio.run(main())
