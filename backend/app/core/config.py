"""Application settings — every value is environment-driven (soft-coded).

Loads from (in order): real environment variables, then the `.env` file
next to the backend, then the repo-root `.env` (sandbox scripts source the
root file). No secrets, URLs, credentials or limits are hard-coded here.
"""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---------------- app ----------------
    app_name: str = "EvalixAI API"
    app_version: str = "1.0.0"
    environment: str = "development"  # development | staging | production
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"
    docs_enabled: bool = True

    # ---------------- security ----------------
    # Comma-separated list of browser origins allowed to call this API
    # (used for CORS and the Origin CSRF check on state-changing requests).
    frontend_origins: str = "http://localhost:3000"
    # Trust X-Forwarded-For / X-Real-IP headers (set true only behind a
    # trusted reverse proxy such as the sandbox gateway or an LB).
    trust_proxy: bool = False
    max_body_bytes: int = 1_048_576  # 1 MiB JSON cap; files go via MinIO presign

    # ---------------- MongoDB ----------------
    mongodb_url: str = "mongodb://127.0.0.1:27017"
    mongodb_db_name: str = "evalixai"
    mongodb_timeout_ms: int = 5000

    # ---------------- Redis ----------------
    redis_url: str = "redis://127.0.0.1:6379"

    # ---------------- JWT / sessions ----------------
    jwt_access_secret: str = ""
    jwt_access_ttl: int = 604_800  # 7 days persistent session
    jwt_refresh_ttl: int = 2_592_000  # 30 days
    jwt_issuer: str = "evalixai"
    jwt_audience: str = "evalixai:web"

    # ---------------- auth policy ----------------
    bcrypt_rounds: int = 12
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    allow_otp_bypass: bool = False
    expose_dev_otp: bool = False
    # "requests/seconds" fixed-window limits
    rate_login_ip: str = "30/900"
    rate_login_account: str = "20/900"
    rate_register: str = "60/3600"
    rate_contact: str = "20/3600"
    rate_presign_anon: str = "30/3600"

    # ---------------- contact form notifications (optional SMTP) ----------------
    # When set, every website contact request is also emailed to
    # CONTACT_NOTIFY_TO. Messages are always stored in MongoDB.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    contact_notify_to: str = ""

    # ---------------- cookies ----------------
    access_cookie: str = "evalix_at"
    refresh_cookie: str = "evalix_rt"
    refresh_cookie_path: str = "/"
    # A refresh token that was rotated moments ago is still honoured for this
    # many seconds (parallel tabs / retried requests) before it is treated as
    # a replay and every session of the user is revoked.
    refresh_grace_seconds: int = 20

    # ---------------- assessments & interviews ----------------
    assessment_default_questions: int = 10
    assessment_minutes_per_question: int = 3
    assessment_coding_minutes: int = 20
    assessment_default_pass_threshold: int = 60
    assessment_default_max_violations: int = 3
    assessment_link_valid_days: int = 7
    assessment_resume_grace_seconds: int = 300
    assessment_submit_grace_seconds: int = 30
    assessment_autosave_seconds: int = 15
    interview_question_seconds: int = 120
    interview_default_questions: int = 5
    interview_pass_threshold: int = 70
    link_lookup_rate: str = "30/300"

    # ---------------- Qdrant (semantic resume matching) ----------------
    enable_vector_search: bool = True
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "candidate_profiles"
    embedding_dim: int = 256

    # ---------------- MinIO (object storage for resumes) ----------------
    enable_object_storage: bool = True
    minio_endpoint: str = "127.0.0.1:9000"
    minio_public_url: str = ""
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "resumes"
    minio_secure: bool = False
    presign_expire_seconds: int = 900

    # ---------------- code execution ----------------
    # Remote runner for compiled languages. Leave empty to disable them.
    judge0_url: str = ""
    judge0_api_key: str = ""
    code_runner: str = "local"  # "judge0" | "local"
    code_time_limit_seconds: float = 2.0
    code_memory_limit_mb: int = 256

    # ---------------- AI provider (KodeKloud) ----------------
    # "heuristic" works fully offline; "kodekloud" calls the external API.
    ai_provider: str = "kodekloud"
    kodekloud_api_base_url: str = "https://api.ai.kodekloud.com/v1"
    kodekloud_api_key: str = ""
    ai_model_primary: str = "claude-haiku-5-5"
    ai_model_haiku: str = "claude-haiku-5-5"
    ai_model_sonnet: str = "claude-sonnet-5-5"
    ai_model_interview: str = "claude-sonnet-5-5"
    ai_model_search: str = "google/gemini-3.5-flash"
    ai_timeout_seconds: int = 30

    # ---------------- Supabase Auth & Verification ----------------
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    supabase_jwks_url: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""

    # ---------------- derived ----------------
    @property
    def frontend_origins_list(self) -> List[str]:
        return [
            o.strip().rstrip("/")
            for o in self.frontend_origins.split(",")
            if o.strip()
        ]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def validate_runtime(self) -> None:
        """Fail fast on unsafe configuration (called at startup)."""
        if not self.jwt_access_secret or len(self.jwt_access_secret) < 32:
            raise RuntimeError(
                "JWT_ACCESS_SECRET is missing or shorter than 32 chars — "
                'generate one with: python -c "import secrets; print(secrets.token_hex(48))"'
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
