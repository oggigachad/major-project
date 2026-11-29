"""Audit script: lists staff accounts (role != CANDIDATE) that have no company_id.

Does NOT modify any records. Exit code 0.
"""

import asyncio
import sys
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import get_settings


async def main() -> None:
    cfg = get_settings()
    client = AsyncIOMotorClient(cfg.mongodb_url)
    db = client[cfg.mongodb_db_name]
    query = {
        "role": {"$ne": "CANDIDATE"},
        "$or": [
            {"company_id": {"$exists": False}},
            {"company_id": None},
            {"company_id": ""},
        ],
    }
    rows = [u async for u in db.users.find(query, {"_id": 0, "id": 1, "email": 1, "name": 1, "role": 1, "created_at": 1})]
    print(f"Found {len(rows)} company-less staff account(s):")
    for r in rows:
        print(f"  - id={r.get('id')} email={r.get('email')} role={r.get('role')} name={r.get('name')}")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(0)
