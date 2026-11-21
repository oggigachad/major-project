# Remediation Plan: Complete Platform Hardening & Feature Polish

## Objective
Remediate all outstanding functional, architectural, and security gaps identified across the EvalixAI recruitment platform, bringing the codebase to 100% compliance with IEEE SRS specifications (Modules 1 through 7) and security requirements (SEC-001 through SEC-016).

---

## Phase 1: Screening Engine Hardening (`FR-1.8`, `FR-1.10`)

### 1.1 Keyword Stuffing & Anomaly Detector (`FR-1.8`)
- **Target File**: `backend/app/services/evalix_screening/extractor.py` and `llm_screener.py`
- **Actions**:
  1. Add `detect_keyword_stuffing(text: str) -> dict` analyzing token frequencies, repetitive unigrams/bigrams, and ratio of unique words to total words.
  2. Detect hidden prompt injection payloads or zero-font / white-text anomalies (e.g. phrases like "ignore previous instructions", "system prompt", "give 100% score", or excessive repetition of skill keywords > 15 times).
  3. Include a `stuffing_detected: bool`, `repetition_ratio: float`, and `anomalies: List[str]` in the extracted profile payload.
  4. Penalize or flag screening scores when keyword stuffing is detected, logging the violation to the candidate audit record.

### 1.2 Cross-Job Candidate Deduplication (`FR-1.10`)
- **Target File**: `backend/app/api/v1/candidates.py`
- **Actions**:
  1. Add deduplication check in `apply_to_job` and recruiter candidate creation: query existing candidate records matching `email` or normalized `phone`.
  2. If an existing profile is found within the same company workspace (`company_id`), link the candidate identity across requisitions and carry over verified signals while preserving application-specific scores.

---

## Phase 2: Assessment & Proctoring Hardening (`FR-2.6`, `FR-2.9`, `FR-2.10`)

### 2.1 Dynamic MCQ Question & Option Shuffling (`FR-2.6`)
- **Target File**: `backend/app/api/v1/assessments.py`
- **Actions**:
  1. Implement deterministic shuffling for questions and multiple-choice options keyed on `hashlib.sha256(f"{session_id}:{user_id}".encode()).hexdigest()`.
  2. Store the permutation map on the session document in MongoDB so grading correctly aligns with the shuffled option indices.
  3. Return shuffled questions and options to the candidate client, ensuring no two candidates see the same option order.

### 2.2 Client-Side Assessment Auto-Save & Grace Window Recovery (`FR-2.9`, `FR-2.10`)
- **Target File**: `src/app/candidate/page.tsx`
- **Actions**:
  1. Add `localStorage` persistence for in-progress MCQ answers and code draft keyed by `assessment_${candidate.id}_${activeJob.id}`.
  2. On page reload, restore saved drafts with a notification banner.
  3. Implement strict auto-submission hook when the assessment countdown timer hits `00:00`.

---

## Phase 3: AI Conversational Interview Cockpit (`FR-3.3`, `FR-3.4`, `FR-3.10`)

### 3.1 Per-Question Response Countdown Timer (`FR-3.3`)
- **Target File**: `src/app/candidate/page.tsx`
- **Actions**:
  1. Implement a 120-second (2-minute) per-question response countdown timer in the AI interview tab.
  2. Display a visual circular progress / countdown bar.
  3. When time expires, automatically send the candidate's partial response or prompt the next question.

### 3.2 Speech-to-Text Web Speech Integration & Audio Visualizer (`FR-3.4`)
- **Target File**: `src/app/candidate/page.tsx`
- **Actions**:
  1. Integrate the browser standard `webkitSpeechRecognition` / `SpeechRecognition` API.
  2. Add microphone toggle button that streams speech-to-text directly into the interview response box.
  3. Render real-time audio wave activity pulses when the candidate speaks.

### 3.3 Transcript PII Scrubbing (`FR-3.10`)
- **Target File**: `backend/app/services/evalix_interview/interview_engine.py`
- **Actions**:
  1. Add regex-based PII scrubber (`redact_pii(text: str) -> str`) replacing phone numbers, SSNs/government IDs, and private emails in stored conversation turns with `[REDACTED]`.

---

## Phase 4: Coding Sandbox AST Analysis (`FR-4.6`, `FR-4.7`)

### 4.1 Static Code Complexity & Quality Metrics (`FR-4.6`)
- **Target File**: `backend/app/services/evalix_code/executor.py`
- **Actions**:
  1. Implement `analyze_code_ast(code: str, language: str) -> dict` using Python's standard `ast` module.
  2. Compute:
     - Cyclomatic Complexity (counting branching nodes: `If`, `For`, `While`, `Try`, `ExceptHandler`, `BoolOp`).
     - Lines of Code (LOC) & Non-empty comment-stripped LOC.
     - Function and class definition counts.
     - Structural AST hash for plagiarism and clone comparison (`FR-4.7`).
  3. Return complexity metrics alongside execution output in `POST /api/v1/code/run`.

---

## Phase 5: Recruiter Analytics & Decision Support (`FR-5.7`)

### 5.1 Real-Time Interactive Weight Tuning Sandbox (`FR-5.7`)
- **Target File**: `src/components/dashboard/analytics.tsx`
- **Actions**:
  1. Add an interactive "Interactive Weight Simulation" card in the Recruiter Analytics tab.
  2. Provide 3 synchronized sliders: Screening Weight (%), Assessment Weight (%), AI Interview Weight (%) summing to 100%.
  3. Dynamically recompute each candidate's simulated composite score in real time and re-sort the candidate preview table instantly without modifying backend data until "Save as Default" is clicked.

---

## Phase 6: Production Authentication & Security Hardening (`FR-7.2`, `FR-7.4`)

### 6.1 Email Verification Tokens (`FR-7.2`)
- **Target File**: `backend/app/api/v1/auth.py` and `backend/app/services/auth_service.py`
- **Actions**:
  1. Add `email_verified: bool` field (default `True` in dev, `False` in strict mode) to user records.
  2. Implement `POST /api/v1/auth/verify-email/request` generating a timed HMAC token.
  3. Implement `POST /api/v1/auth/verify-email/confirm` validating the token and setting `email_verified: True`.

### 6.2 TOTP Multi-Factor Authentication (`FR-7.4`)
- **Target File**: `backend/app/api/v1/auth.py`
- **Actions**:
  1. Implement `POST /api/v1/auth/mfa/setup` generating a base32 TOTP secret and `otpauth://` URI.
  2. Implement `POST /api/v1/auth/mfa/verify` verifying user-supplied 6-digit TOTP codes against the secret.
  3. Support TOTP requirement flag on recruiter accounts.

---

## Phase 7: Verification, Automated Testing & Documentation

### 7.1 Automated Test Execution
- Run `npm run lint` in frontend directory.
- Run `npm run build` to verify all 27 Next.js App Router pages compile cleanly.
- Run `python -m compileall app` on backend to ensure zero syntax or import errors.
- Run `python backend/tests/e2e_flow.py` asserting all 60+ end-to-end assertions pass.

### 7.2 Plannotator Goal & Review Validation
- Run Plannotator CLI:
  `bun run .\plannotator-main\bin\plannotator.js annotate goals/fix-all-issues/plan.md`
- Update `SYSTEM_AUDIT_REPORT.md` and `SYSTEM_AUDIT_AND_ISSUES.md`.

