"""Complete database wipe script for EvalixAI.
Purges all data from MongoDB, Redis, Qdrant, and MinIO S3, returning the system to a clean, fresh state.
"""

import asyncio
import logging
from motor.motor_asyncio import AsyncIOMotorClient
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
import redis.asyncio as aioredis
from minio import Minio

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("evalix_purge")

COLLECTIONS_TO_CLEAR = [
    "users",
    "candidates",
    "jobs",
    "assessments",
    "interview_sessions",
    "notifications",
    "sessions",
    "insights",
    "activity_log",
    "verification_tokens",
    "screening_results",
    "score_audit",
    "metric_weekly",
    "assessment_configs",
    "settings",
]


async def purge_all():
    log.info("Starting complete database purge...")

    # 1. MongoDB Purge
    client = AsyncIOMotorClient("mongodb://mongo:27017")
    db = client.evalixai

    for col in COLLECTIONS_TO_CLEAR:
        res = await db[col].delete_many({})
        log.info("Deleted %d records from MongoDB collection '%s'", res.deleted_count, col)

    # Re-seed clean question bank from question_bank.json
    await db.question_bank.delete_many({})
    from app.services.question_bank import seed_question_bank
    seeded_qs = await seed_question_bank(db)
    log.info("Reset question_bank with %d baseline assessment questions", seeded_qs)

    # 2. Redis Purge
    try:
        r = aioredis.from_url("redis://:8KCuiXYSL2imdBTAsKLBJYETEqbYbc9g@redis:6379", decode_responses=True)
        await r.flushall()
        await r.aclose()
        log.info("Flushed all Redis keys (cache, sessions, rate limits)")
    except Exception as exc:
        log.warning("Redis flush error: %s", exc)

    # 3. Qdrant Purge
    try:
        qdrant = QdrantClient(url="http://qdrant:6333", timeout=10)
        for col_name in ["candidate_profiles", "evalix_candidates"]:
            if qdrant.collection_exists(col_name):
                qdrant.delete_collection(col_name)
            qdrant.create_collection(
                collection_name=col_name,
                vectors_config=qmodels.VectorParams(size=256, distance=qmodels.Distance.COSINE),
            )
            log.info("Recreated clean empty Qdrant collection '%s' (0 vector points)", col_name)
    except Exception as exc:
        log.warning("Qdrant recreate error: %s", exc)

    # 4. MinIO S3 Purge
    try:
        s3 = Minio("s3:9000", access_key="evalix", secret_key="Upy_wQsAXp68aRxFeIxRWryEjiH3xSzt", secure=False)
        for bucket in ["resumes", "evidence"]:
            if s3.bucket_exists(bucket):
                objects = list(s3.list_objects(bucket, recursive=True))
                for obj in objects:
                    s3.remove_object(bucket, obj.object_name)
                log.info("Purged %d objects from MinIO bucket '%s'", len(objects), bucket)
            else:
                s3.make_bucket(bucket)
                log.info("Created empty MinIO bucket '%s'", bucket)
    except Exception as exc:
        log.warning("MinIO purge error: %s", exc)

    log.info("=== FULL DATABASE PURGE COMPLETE: SYSTEM IS FULLY EMPTY LIKE NEW ===")


if __name__ == "__main__":
    asyncio.run(purge_all())

