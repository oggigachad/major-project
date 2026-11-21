# Project Changelog: EvalixAI

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.2.1] - 2026-09-21
### Added
- Created complete documentation suite in `/docs` adhering to the system specification tree.
- Cross-platform `npm run dev` script support for native Windows and macOS environments.
- Comprehensive SRS implementation gap analysis (`SRS_IMPLEMENTATION_GAP_ANALYSIS.md`).

### Fixed
- Fixed `npm run dev` WSL/bash dependency failure on Windows environments.

---

## [0.2.0] - 2026-09-18
### Added
- Complete Recruiter Cockpit Dashboard (`/dashboard`) built with Next.js 16 App Router and Tailwind CSS.
- Candidate table with real-time filtering, stage advancement, and multi-field sorting.
- Candidate detailed slide-out inspection drawer with radial score meters and resume viewer.
- FastAPI backend integration with MongoDB (Motor), Redis 7 sessions, Qdrant vector engine, and SeaweedFS S3.
- Bcrypt password hashing ($\ge 12$ rounds) and secure JWT single-use refresh token rotation with theft detection.
- Heuristic and vector-based candidate semantic resume screening pipeline.
- Docker Compose multi-service architecture for local development and deployment.

---

## [Unreleased] - 2026-10-27
### Fixed
- Assessment and interview links are bound to the candidate's account. They open only for the account registered with the invited email, and a visitor who is signed out or on the wrong account is told which address to use.
- Sign-in keeps the destination: a link opened while signed out returns to that room after login or sign-up.
- Parallel token refreshes no longer sign everyone out; a short grace window replaces the theft response for same-browser races.
- Login matches an exact email or phone only (no name or partial-phone matching), and `/auth/me` no longer returns another candidate's record.
- Assessment answer keys and hidden test cases are no longer sent to the browser; grading, timing and expiry happen on the server.
- Interviews resume instead of restarting, are not ended by a tab switch, and cannot be reset by the candidate.
- A websocket payload containing a date no longer drops every connected client; events are delivered once.
- Dashboard statistics, funnel, job pipeline counts and relative times are computed from live data. Invented defaults, demo scores and fabricated figures were removed.

### Added
- Timed assessments with autosave, resume, per-attempt rules, question bank, written-answer grading, integrity violations, retake authorisation and a recruiter report.
- Interview questions generated per role and candidate, one retry per question, PII-redacted transcripts and optional feedback sharing.
- Careers page and in-portal applications, application withdrawal, candidate erasure, CSV export, composite score with per-job weights, job editing.
- `backend/tests/e2e_flow.py`: end-to-end check against a throwaway database.

---

## [0.1.0] - 2026-09-01
### Added
- Initial project scaffold and core database schemas.
- Basic authentication and session management.
