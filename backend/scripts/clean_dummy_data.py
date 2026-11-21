"""Clean all dummy and seeded data from EvalixAI MongoDB, Qdrant, and Redis.

Preserves:
- All real registered user accounts in `db.users` (including recruiter demo@evalix.ai,
  aakashsarang91@gmail.com, aakashsarang01@gmail.com, aakashsarang11@gmail.com, etc.)
- User auth collection structure and indexes
- Valid user sessions

Purges:
- Seeded dummy candidates (c1..c20, Marcus Chen, Priya Patel, Aisha Khan, etc.)
- Seeded dummy jobs (Senior Frontend, ML Engineer, etc.) & gibberish test jobs
- Seeded weekly metrics in db.metric_weekly (Jul-Sep fake counts)
- Seeded static insight copy in db.insights
- Seeded screening results
- Dummy assessments (candidate-eval, Technical Candidate)
- Qdrant candidate vector points in collection candidate_profiles
- Redis stats cache
"""

import asyncio
import logging
from motor.motor_asyncio import AsyncIOMotorClient
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
import redis.asyncio as aioredis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("evalix_clean")

SEEDED_JOB_SLUGS = ["fe", "be", "ml", "pd", "da", "ops", "fs", "devops", "data", "qa", "sec", "pm"]
SEEDED_JOB_TITLES = [
    "Senior Frontend Engineer",
    "ML Engineer",
    "Backend Engineer (Go)",
    "Product Designer",
    "Data Analyst",
    "DevOps Engineer",
    "yyjf",
    "hello",
]


async def clean_database():
    client = AsyncIOMotorClient("mongodb://mongo:27017")
    db = client.evalixai

    # 1. Purge seeded dummy candidates (c1..c20, @mail.com)
    cand_res = await db.candidates.delete_many({
        "$or": [
            {"slug": {"$regex": "^c[0-9]+$"}},
            {"email": {"$regex": "@mail\\.com$"}},
            {"name": {"$in": [
                "Aisha Khan", "Marcus Chen", "Priya Patel", "Sofia Ramirez",
                "David Okafor", "Emily Nakamura", "James Whitfield", "Léa Dubois",
                "Tomasz Nowak", "Hana Yamamoto", "Rahul Mehta", "Grace Adeyemi",
                "Nikolai Petrov", "Olivia Bennett"
            ]}}
        ]
    })
    log.info("Purged %d seeded dummy candidates from db.candidates", cand_res.deleted_count)

    # 2. Purge seeded and placeholder jobs
    job_res = await db.jobs.delete_many({
        "$or": [
            {"slug": {"$in": SEEDED_JOB_SLUGS}},
            {"title": {"$in": SEEDED_JOB_TITLES}},
        ]
    })
    log.info("Purged %d dummy jobs from db.jobs", job_res.deleted_count)

    # 3. Purge seeded weekly metrics (fake historical flow chart)
    met_res = await db.metric_weekly.delete_many({})
    log.info("Purged %d fake weekly metrics from db.metric_weekly", met_res.deleted_count)

    # 4. Purge seeded static insights (fake editorial copy)
    ins_res = await db.insights.delete_many({})
    log.info("Purged %d fake insights from db.insights", ins_res.deleted_count)

    # 5. Purge seeded screening results
    screen_res = await db.screening_results.delete_many({
        "$or": [
            {"candidate_id": {"$regex": "^c[0-9]+$"}},
            {"candidate_id": "candidate-eval"},
        ]
    })
    log.info("Purged %d dummy screening results from db.screening_results", screen_res.deleted_count)

    # 6. Purge dummy assessments (candidate-eval / Technical Candidate)
    asm_res = await db.assessments.delete_many({
        "$or": [
            {"candidate_id": "candidate-eval"},
            {"candidate_name": "Technical Candidate"},
            {"candidate_id": {"$regex": "^c[0-9]+$"}},
        ]
    })
    log.info("Purged %d dummy assessments from db.assessments", asm_res.deleted_count)

    # 7. Purge test interview sessions for dummy candidates
    int_res = await db.interview_sessions.delete_many({
        "$or": [
            {"candidate_id": {"$regex": "^c[0-9]+$"}},
            {"candidate_id": "candidate-eval"},
        ]
    })
    log.info("Purged %d dummy interview sessions from db.interview_sessions", int_res.deleted_count)

    # 8. Clean Qdrant candidate vectors from candidate_profiles
    try:
        qdrant = QdrantClient(url="http://qdrant:6333", timeout=10)
        for col_name in ["candidate_profiles", "evalix_candidates"]:
            if qdrant.collection_exists(col_name):
                # Delete points matching seeded slugs c1..c20
                for slug in [f"c{i}" for i in range(1, 25)]:
                    try:
                        qdrant.delete(
                            collection_name=col_name,
                            points_selector=qmodels.FilterSelector(
                                filter=qmodels.Filter(
                                    must=[
                                        qmodels.FieldCondition(
                                            key="slug",
                                            match=qmodels.MatchValue(value=slug),
                                        )
                                    ]
                                )
                            ),
                        )
                    except Exception:
                        pass
                info = qdrant.get_collection(col_name)
                log.info("Qdrant collection '%s' points remaining: %d", col_name, info.points_count)
    except Exception as e:
        log.warning("Qdrant cleanup encountered exception: %s", e)

    # 9. Invalidate Redis stats cache
    try:
        r = aioredis.from_url("redis://redis:6379", decode_responses=True)
        await r.delete("cache:stats")
        await r.aclose()
        log.info("Invalidated Redis stats cache 'cache:stats'")
    except Exception as e:
        log.warning("Redis cache invalidation skipped: %s", e)

    # 10. Display remaining real state
    user_count = await db.users.count_documents({})
    cands_count = await db.candidates.count_documents({})
    jobs_count = await db.jobs.count_documents({})
    log.info(
        "Cleanup complete! Real database state: %d registered users, %d candidates, %d jobs.",
        user_count,
        cands_count,
        jobs_count,
    )


if __name__ == "__main__":
    asyncio.run(clean_database())
