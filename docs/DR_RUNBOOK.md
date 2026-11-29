# EvalixAI — Disaster Recovery (DR) Runbook (SRS 5.4)

## Service Level Objectives

- **Recovery Point Objective (RPO)**: **≤ 24 hours** (daily automated snapshots via `backend/scripts/backup.sh` and the `backup` service in `docker-compose.yml`).
- **Recovery Time Objective (RTO)**: **≤ 4 hours** (full infrastructure provisioning, database restore, object storage sync, and health check verification).

---

## 1. Automated Backup Schedule

The `backup` service in `docker-compose.yml` executes `/scripts/backup.sh` every 24 hours:
1. Runs `mongodump --uri="$MONGODB_URL" --db="$MONGODB_DB_NAME" --archive --gzip` into a timestamped archive (`evalixai-YYYYMMDD-HHMMSS.gz`).
2. Copies the archive to off-host S3/MinIO storage when `BACKUP_S3_BUCKET` is configured.
3. Prunes local archives older than `BACKUP_RETENTION_DAYS` (default 14 days).

---

## 2. Step-by-Step Recovery Procedure

### Step 1: Provision Infrastructure (< 30 min)
```bash
cp .env.example .env
# Populate production secrets (JWT_ACCESS_SECRET, MINIO_SECRET_KEY, REDIS_PASSWORD)
docker compose up -d mongo redis qdrant s3
```

### Step 2: Restore Primary Database from Latest Snapshot (< 45 min)
```bash
LATEST_ARCHIVE=$(ls -t /backups/evalixai-*.gz | head -n 1)
mongorestore --uri="$MONGODB_URL" --gzip --archive="$LATEST_ARCHIVE" --drop
```

### Step 3: Rebuild Vector Index & Start Application Services (< 30 min)
```bash
docker compose up -d backend frontend
```

### Step 4: Post-Recovery Verification (< 15 min)
1. Query `GET /api/v1/health` and verify `{"status": "healthy", "services": {"mongo": "ok", "redis": "ok", "qdrant": "ok", "s3": "ok"}}`.
2. Run smoke verification: `pytest backend/tests/test_tenant_isolation.py`.
