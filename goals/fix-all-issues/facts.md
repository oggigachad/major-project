# EvalixAI — Verified System Facts & Technical Baseline

## 1. Storage & Cloud Infrastructure
- **Object Storage Engine**: Powered by official MinIO Inc. (`evalix-minio`) on port 9000 (S3 REST API) and port 9001 (Web Console).
- **Dual-Mode Upload Pipeline**:
  - Direct presigned PUT (`/api/v1/uploads/presign`) using AWS SigV4 with public host `localhost:9000`.
  - Direct server multipart stream (`/api/v1/uploads/direct`) with automatic fallback to `/app/data/uploads/` if MinIO is unreachable.
- **SeaweedFS Status**: Completely purged from configuration and runtime dependencies.

## 2. Multi-Tenancy & Workspace Boundary
- **Company Attribution**: Every recruiter registration generates a slugified `company_id` (e.g. `comp-nvidia`, `comp-evalix`).
- **Data Scoping**: Job requisitions, candidate pipeline records, and real-time WebSocket distribution filter strictly on `company_id`.
- **Public Career Portal**: `/apply/[jobId]` dynamically renders the job requisition with company workspace details and executes atomic self-registration with auto-application.

## 3. Real-Time Telemetry & WebSocket Security
- **Handshake Authentication**: `GET /api/v1/ws` authenticates incoming connections via `access_token` HttpOnly cookie or Bearer token query parameter.
- **CSWSH Mitigation**: Validates the `Origin` header against `frontend_origins_list` and active server hosts.
- **Channel PII Isolation**: `ConnectionManager._can_receive()` prevents candidates from receiving global candidate records, allowing only `PUBLIC_EVENTS` or personal pipeline updates.

## 4. Screening Integrity & Zero-Fake Data
- **No Resume Fallback**: Candidates without an uploaded resume are assigned `status: "awaiting_resume"`, `overall_score: 0`, and `screening_score: 0`. Scores are only computed upon valid file upload.
- **Keyword Stuffing Scanner (`FR-1.8`)**: Text extraction pipeline scans for repeated high-frequency unigrams/bigrams and hidden text anomaly flags before computing embedding similarity.

## 5. Assessment, Interview & Sandbox Execution
- **Dynamic Shuffling (`FR-2.6`)**: MCQs and option arrays are deterministically randomized per candidate session using a hashed session seed.
- **Proctoring Engine**: Real-time webcam face presence detection, tab-switching telemetry, and strike limits broadcast alerts via `proctor:alert`.
- **Code Execution Sandbox (`FR-4.6`)**: Python AST inspection calculates cyclomatic complexity, AST depth, function count, and lines of code without executing malicious imports.
- **AI Conversational Cockpit (`FR-3.3`, `FR-3.4`)**: Turn-based conversational interviews feature a 2-minute countdown timer per response and browser Web Speech speech-to-text input with PII filtering.

## 6. Recruiter Pipeline & Analytics
- **Batch Actions (`FR-6.8`)**: Multi-candidate selection allows batch status advancement (`POST /api/v1/candidates/batch-stage`).
- **Interactive Weight Simulation (`FR-5.7`)**: Recruiter analytics interface provides live sliders for Screening, Assessment, and Interview weight tuning with client-side preview.
- **Safe CSV Export (`FR-5.4`)**: Single-quote neutralization prevents CSV formula injection (CWE-1236) on all exported reports.

## 7. Security Hardening
- **Email Verification (`FR-7.2`)**: Cryptographic token generation and verification endpoints validate candidate and recruiter email ownership.
- **MFA / TOTP (`FR-7.4`)**: PyOTP-compatible TOTP secret generation, QR code payload generation, and token verification.

