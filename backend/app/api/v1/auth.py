"""Auth endpoints: register / login / refresh / logout / me / delete account.

Security posture (see SECURITY.md):
  * bcrypt (cost 12) password hashing, timing-equalized unknown emails
  * per-IP and per-account rate limits (Redis fixed window)
  * account lockout after MAX_FAILED_LOGINS consecutive failures
  * access JWT in an httpOnly SameSite=Lax cookie (15 min)
  * opaque refresh token in a path-scoped httpOnly cookie (7 days),
    single-use rotation with reuse (theft) detection
  * Origin allow-list on every state-changing verb
"""

import base64
import hashlib
import hmac
import logging
import re
import secrets
import struct
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse as Resp, RedirectResponse

from app.api.deps import db_from, get_payload, redis_from
from app.core.config import get_settings
from app.core.guards import ApiError, client_ip, origin_allowed
from app.core.rate_limit import parse_rule, rate_limit
from app.core.security import fake_compare, hash_password, sign_access_token, verify_password
from app.db.mongo import user_public
from app.serializers import serialize_candidate
from app.schemas.requests import (
    CandidateRegisterIn,
    DeleteAccountIn,
    EmailVerifyConfirmIn,
    EmailVerifyRequestIn,
    LoginIn,
    MfaDisableIn,
    MfaVerifyIn,
    RecruiterRegisterIn,
    RegisterIn,
    SendOtpIn,
    SupabaseExchangeIn,
    VerifyOtpIn,
)
from app.services import auth_service, mailer

log = logging.getLogger("evalix.auth")
settings = get_settings()
router = APIRouter(prefix="/auth", tags=["auth"])


# ------------------------------ cookie helpers ------------------------------

def _set_access_cookie(response, request: Request, sub: str, sid: str, email: str, name: str, role: str) -> None:
    response.set_cookie(
        settings.access_cookie,
        sign_access_token(sub, sid, email, name, role),
        httponly=True,
        samesite="lax",
        secure=settings.is_production and request.url.scheme == "https",
        path="/",
        max_age=settings.jwt_access_ttl,
    )


def _set_refresh_cookie(response, request: Request, token: str, persistent: bool = True) -> None:
    kwargs: Dict[str, Any] = {
        "httponly": True,
        "samesite": "lax",
        "secure": settings.is_production and request.url.scheme == "https",
        "path": settings.refresh_cookie_path,
    }
    if persistent:
        kwargs["max_age"] = settings.jwt_refresh_ttl
    response.set_cookie(settings.refresh_cookie, token, **kwargs)


def _clear_auth_cookies(response) -> None:
    response.delete_cookie(settings.access_cookie, path="/")
    response.delete_cookie(settings.refresh_cookie, path=settings.refresh_cookie_path)


def _user_payload(user: Dict[str, Any]) -> Dict[str, Any]:
    return user_public(user) or {
        "id": user.get("id"),
        "name": user.get("name"),
        "email": user.get("email"),
        "role": user.get("role", "RECRUITER"),
    }


FREE_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.uk", "yahoo.co.in",
    "hotmail.com", "hotmail.co.uk", "outlook.com", "live.com", "msn.com", "icloud.com",
    "me.com", "mac.com", "proton.me", "protonmail.com", "mail.com", "zoho.com",
    "zohomail.in", "aol.com", "rediffmail.com", "gmx.com", "yandex.com", "fastmail.com",
    "tutanota.com", "hey.com",
}


def extract_canonical_brand(raw_str: Optional[str]) -> str:
    """Normalize any company name, domain, or company_id into a single canonical brand token.
    Examples:
      'google', 'google.com', 'GOOGLE', 'Google', 'Google Inc.', 'comp-google', 'comp-google-com'
      -> 'google'
      'vih.in', 'VIH', 'vih' -> 'vih'
    """
    if not raw_str:
        return ""
    s = raw_str.strip().lower()
    s = re.sub(r"^https?://", "", s)
    s = s.split("/")[0].split("?")[0].split(":")[0]
    if s.startswith("www."):
        s = s[4:]
    if s.startswith("comp-"):
        s = s[5:]

    # Strip common domain extensions at the end
    s = re.sub(
        r"(\.com\.in|\.co\.in|\.co\.uk|\.com\.au|\.org\.in|\.com|\.in|\.io|\.ai|\.org|\.net|\.co|\.tech|\.dev|\.app|\.edu|\.gov|\.us|\.uk|\.de|\.fr|\.jp|\.ca|\.au|\.xyz|\.me|\.info|\.biz)+$",
        "",
        s,
    )
    s = re.sub(
        r"(-com-in|-co-in|-co-uk|-com|-in|-io|-ai|-org|-net|-co|-tech|-dev|-app)+$",
        "",
        s,
    )
    # Strip corporate legal suffixes
    tokens = [t for t in re.split(r"[^a-z0-9]+", s) if t]
    CORPORATE_SUFFIXES = {
        "inc", "incorporated", "llc", "ltd", "limited", "pvt", "private",
        "corp", "corporation", "co", "company", "group", "holdings", "plc", "llp",
    }
    while len(tokens) > 1 and tokens[-1] in CORPORATE_SUFFIXES:
        tokens.pop()

    brand = "".join(tokens)
    return brand


def _should_expose_otp() -> bool:
    """Only expose OTP/verification token in responses when explicitly enabled in development."""
    cfg = get_settings()
    return bool(cfg.expose_dev_otp and cfg.environment.lower() == "development")


def as_utc_dt(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def canonicalize_company_identity(
    company_name: Optional[str],
    website: Optional[str] = None,
    email: Optional[str] = None,
    raw_company_id: Optional[str] = None,
) -> Dict[str, str]:
    """Produce canonical company identity so 'google', 'google.com', 'GOOGLE', 'Google'
    all resolve to the exact same company_id ('comp-google').
    Company domain is always derived from the verified corporate email domain, never free-text website."""
    brand = (
        extract_canonical_brand(raw_company_id)
        or extract_canonical_brand(company_name)
    )
    if not brand and email and "@" in email:
        dom = email.strip().lower().split("@")[-1]
        if dom not in FREE_EMAIL_DOMAINS:
            brand = extract_canonical_brand(dom)
    if not brand:
        brand = "evalix"

    comp_id = f"comp-{brand}"
    comp_domain = extract_company_domain(None, email) or f"{brand}.com"

    # Format clean display name if user typed a domain or all-caps/all-lowercase
    raw_name = (company_name or brand).strip()
    cleaned_display = re.sub(r"^https?://(www\.)?", "", raw_name, flags=re.IGNORECASE).strip("/")
    cleaned_display = re.sub(
        r"\.(com|in|io|ai|org|net|co|tech|dev|app)$", "", cleaned_display, flags=re.IGNORECASE
    )
    if cleaned_display.isupper() or cleaned_display.islower():
        display_name = cleaned_display.title()
    else:
        display_name = cleaned_display

    return {
        "canonical_brand": brand,
        "company_id": comp_id,
        "company_domain": comp_domain,
        "display_name": display_name,
    }


def validate_corporate_recruiter_email(
    email: str, company_name: Optional[str] = None, website: Optional[str] = None
) -> str:
    """Enforce that Recruiter / Owner / Admin email is a corporate work email (never gmail/yahoo/hotmail/etc.)
    and contains the company brand or matches the company domain (e.g. @google.com, @vih.in)."""
    norm = (email or "").strip().lower()
    if "@" not in norm:
        raise ApiError(400, "Enter a valid corporate work email address (e.g. name@google.com or name@vih.in).")
    domain = norm.split("@")[-1].strip()
    if not domain or "." not in domain:
        raise ApiError(400, "Enter a valid corporate work email address with a company domain.")

    if domain in FREE_EMAIL_DOMAINS:
        raise ApiError(
            400,
            f"Personal email providers (@{domain}) are not allowed for Recruiter or Company accounts. "
            "Please use your official corporate email (e.g. @google.com, @vih.in).",
        )

    email_brand = extract_canonical_brand(domain)
    comp_brand = extract_canonical_brand(company_name) if company_name else ""

    if comp_brand and len(comp_brand) >= 2:
        if comp_brand not in email_brand and email_brand not in comp_brand:
            raise ApiError(
                400,
                f"Your work email domain (@{domain}) must match your company name '{company_name}' "
                f"(for example: name@{comp_brand}.com or name@{comp_brand}.in).",
            )
    return domain


def extract_company_domain(website: Optional[str], email: Optional[str]) -> Optional[str]:
    """Derive canonical company domain from the verified corporate email domain (never untrusted website text)."""
    if email and "@" in email:
        domain = email.strip().lower().split("@")[-1]
        if domain not in FREE_EMAIL_DOMAINS and "." in domain:
            return domain

    if website and website.strip():
        raw = website.strip().lower()
        raw = re.sub(r"^https?://", "", raw)
        raw = raw.split("/")[0].split("?")[0].split(":")[0]
        if raw.startswith("www."):
            raw = raw[4:]
        if "." in raw and len(raw) > 3:
            return raw

    return None


async def _issue_and_send_verification(
    db, email: str, name: str, user_id: Optional[str] = None, is_signup: bool = True
) -> Dict[str, Any]:
    """Generate 6-digit numeric OTP and URL token, store in MongoDB, and dispatch email & Supabase OTP."""
    now = datetime.now(timezone.utc)
    otp = f"{secrets.randbelow(900000) + 100000}"
    token = secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=15)

    await db.verification_tokens.delete_many({"email": email})
    await db.verification_tokens.insert_one(
        {
            "user_id": user_id,
            "email": email,
            "otp": otp,
            "token": token,
            "is_signup": is_signup,
            "created_at": now,
            "expires_at": expires,
        }
    )

    base_url = mailer.public_base_url().rstrip("/")
    confirmation_url = f"{base_url}/confirm-email?token={token}&email={email}"

    if is_signup:
        html = mailer.render_signup_confirmation_html(confirmation_url, otp)
        plain = (
            f"Confirm your EvalixAI email address.\n\n"
            f"Verification Code: {otp}\n"
            f"Or confirm via link: {confirmation_url}\n\n"
            f"Expires in 15 minutes."
        )
        subject = "Confirm your EvalixAI email address"
    else:
        html = mailer.render_signin_otp_html(otp, name=name, action="sign in to your EvalixAI account")
        plain = (
            f"Hi {name},\n\nYour EvalixAI verification code is {otp}.\n"
            f"It expires in 15 minutes."
        )
        subject = f"{otp} is your EvalixAI verification code"

    # Send transactional email with HTML template
    await mailer.send_email(email, subject, plain, html)
    # Also trigger Supabase Auth OTP delivery with explicit redirect_to
    await mailer.send_supabase_otp(email, is_signup=is_signup)

    return {"otp": otp, "token": token}


# ------------------------------ POST /register (Generic / Backward compatible) ------------------------------

@router.post("/register")
async def register(body: RegisterIn, request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    ip = client_ip(request)

    limit, window = parse_rule(settings.rate_register)
    ok, remaining, retry_after = await rate_limit(redis, f"register:{ip}", limit, window)
    if not ok:
        raise ApiError(429, "Too many sign-up attempts. Try again later.", retryAfter=retry_after)

    norm_email = body.email.strip().lower()
    existing = await db.users.find_one({"email": norm_email})
    if existing:
        raise ApiError(409, "An account with this email already exists")

    now = datetime.now(timezone.utc)
    role_str = (body.role or "CANDIDATE").strip().upper()
    if role_str not in ("CANDIDATE", "STUDENT"):
        raise ApiError(
            422,
            "Recruiter and staff accounts must register with a company workspace via /api/v1/auth/register/recruiter.",
            code="RECRUITER_REGISTER_REQUIRED",
        )
    user = {
        "id": uuid.uuid4().hex,
        "email": norm_email,
        "name": body.name,
        "password_hash": hash_password(body.password),
        "role": "CANDIDATE",
        "email_verified": False,
        "initial_login_completed": False,
        "failed_login_attempts": 0,
        "locked_until": None,
        "last_login_at": now,
        "created_at": now,
        "updated_at": now,
    }
    await db.users.insert_one(user)
    await db.candidates.update_one(
        {"email": norm_email},
        {
            "$setOnInsert": {
                "slug": uuid.uuid4().hex[:8],
                "name": body.name,
                "email": norm_email,
                "stage": "SCREENING",
                "email_verified": False,
                "created_at": now,
            }
        },
        upsert=True,
    )
    await auth_service.log_activity(db, user["id"], "register", f"Account created for {norm_email} as {user['role']}", ip)

    verif = await _issue_and_send_verification(
        db, norm_email, user["name"], user_id=user["id"], is_signup=True
    )
    expose = _should_expose_otp()
    resp = Resp(
        {
            "user_id": user["id"],
            "status": "verification_link_sent",
            "requires_link_verification": True,
            "email": norm_email,
            "message": "Verification link sent to your email. Please check your inbox and click the verification link to confirm your account.",
            "otp": verif["otp"] if expose else None,
            "token": verif["token"] if expose else None,
        },
        status_code=201,
    )
    resp.headers["X-RateLimit-Remaining"] = str(remaining)
    return resp


# ------------------------------ POST /register/candidate ------------------------------

@router.post("/register/candidate")
async def register_candidate(body: CandidateRegisterIn, request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    ip = client_ip(request)

    limit, window = parse_rule(settings.rate_register)
    ok, remaining, retry_after = await rate_limit(redis, f"register:{ip}", limit, window)
    if not ok:
        raise ApiError(429, "Too many sign-up attempts. Try again later.", retryAfter=retry_after)

    norm_email = body.email.strip().lower()
    norm_phone = body.phone.strip() if body.phone else None

    # Enforce unique email and unique phone across all user accounts
    check_query = [{"email": norm_email}]
    if norm_phone:
        check_query.append({"phone": norm_phone})

    existing = await db.users.find_one({"$or": check_query})
    if existing:
        if existing.get("email", "").lower() == norm_email:
            raise ApiError(409, "An account with this email already exists. Each user must have a unique email.")
        if norm_phone and existing.get("phone") == norm_phone:
            raise ApiError(409, "An account with this phone number already exists. Each user must have a unique phone number.")

    now = datetime.now(timezone.utc)
    user_id = uuid.uuid4().hex

    user = {
        "id": user_id,
        "email": norm_email,
        "name": body.name.strip(),
        "phone": norm_phone,
        "password_hash": hash_password(body.password),
        "role": "CANDIDATE",
        "skills": body.skills,
        "experience": body.experience,
        "education": body.education,
        "location": body.location,
        "profile_photo_url": body.profile_photo_url,
        "profile_photo_key": body.profile_photo_key,
        "resume_url": body.resume_url,
        "resume_key": body.resume_key,
        "email_verified": False,
        "initial_login_completed": False,
        "failed_login_attempts": 0,
        "locked_until": None,
        "last_login_at": now,
        "created_at": now,
        "updated_at": now,
    }
    await db.users.insert_one(user)

    # A recruiter may already have added this person by email. Attach the new
    # account to that record (same email = same identity) so invitation links
    # issued earlier open with these credentials. No application is invented.
    linked = await db.candidates.update_many(
        {"email": norm_email, "$or": [{"user_id": None}, {"user_id": ""}]},
        {
            "$set": {
                "user_id": user_id,
                "phone": norm_phone,
                "profile_photo_url": body.profile_photo_url,
                "updated_at": now,
            }
        },
    )
    if linked.modified_count:
        await auth_service.log_activity(
            db, user_id, "candidate_linked", f"{linked.modified_count} existing application(s) linked to the new account", ip
        )

    await auth_service.log_activity(db, user["id"], "candidate_register", f"Candidate account created for {norm_email}", ip)

    verif = await _issue_and_send_verification(
        db, norm_email, user["name"], user_id=user["id"], is_signup=True
    )

    expose = _should_expose_otp()
    resp = Resp({
        "user_id": user["id"],
        "status": "verification_link_sent",
        "requires_link_verification": True,
        "verification_email": norm_email,
        "email": norm_email,
        "message": "Verification link sent to your email. Please check your inbox and click the verification link to activate your candidate profile.",
        "otp": verif["otp"] if expose else None,
        "token": verif["token"] if expose else None,
    }, status_code=201)
    resp.headers["X-RateLimit-Remaining"] = str(remaining)
    return resp


# ------------------------------ POST /register/recruiter ------------------------------

@router.post("/register/recruiter")
async def register_recruiter(body: RecruiterRegisterIn, request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    ip = client_ip(request)

    limit, window = parse_rule(settings.rate_register)
    ok, remaining, retry_after = await rate_limit(redis, f"register:{ip}", limit, window)
    if not ok:
        raise ApiError(429, "Too many sign-up attempts. Try again later.", retryAfter=retry_after)

    norm_email = body.email.strip().lower()
    norm_phone = body.phone.strip() if body.phone else None

    # Enforce Corporate Work Email (reject @gmail.com, @yahoo.com, @hotmail.com, etc. and verify company match)
    comp_domain = validate_corporate_recruiter_email(norm_email, body.company_name, body.website)

    # Enforce unique email and unique phone across all user accounts
    check_query = [{"email": norm_email}]
    if norm_phone:
        check_query.append({"phone": norm_phone})

    existing = await db.users.find_one({"$or": check_query})
    if existing:
        if existing.get("email", "").lower() == norm_email:
            raise ApiError(409, "An account with this email already exists. Each user must have a unique email.")
        if norm_phone and existing.get("phone") == norm_phone:
            raise ApiError(409, "An account with this phone number already exists. Each user must have a unique phone number.")

    now = datetime.now(timezone.utc)
    user_id = uuid.uuid4().hex

    # Canonical Company Unification:
    # 'google', 'google.com', 'GOOGLE', 'Google', 'Google Inc.' -> company_id = 'comp-google'
    identity = canonicalize_company_identity(
        body.company_name,
        website=body.website,
        email=norm_email,
        raw_company_id=body.company_id,
    )
    canonical_brand = identity["canonical_brand"]
    company_id = identity["company_id"]
    comp_name = identity["display_name"]
    comp_domain = extract_company_domain(None, norm_email) or identity["company_domain"]

    # Check if this company already exists or already has an Owner
    existing_comp_doc = await db.companies.find_one(
        {"$or": [{"company_id": company_id}, {"canonical_brand": canonical_brand}]}
    )
    existing_owner = await db.users.find_one(
        {"company_id": company_id, "role": "RECRUITER", "org_role": "OWNER"}
    )
    if not existing_owner and not existing_comp_doc:
        # Check if any legacy recruiter exists for this company without org_role set
        legacy_owner = await db.users.find_one({"company_id": company_id, "role": "RECRUITER"})
        if legacy_owner:
            await db.users.update_one(
                {"id": legacy_owner["id"]},
                {"$set": {"org_role": "OWNER", "company_membership_status": "APPROVED"}},
            )
            existing_owner = legacy_owner

    if existing_comp_doc or existing_owner:
        # Company already has 1 Owner -> this user joins as RECRUITER pending Owner/Admin approval!
        if existing_comp_doc:
            company_id = existing_comp_doc.get("company_id") or company_id
            comp_name = existing_comp_doc.get("company_name") or comp_name
            company_logo_url = existing_comp_doc.get("company_logo_url") or body.company_logo_url
        else:
            company_id = existing_owner.get("company_id") or company_id
            comp_name = existing_owner.get("company_name") or comp_name
            company_logo_url = existing_owner.get("company_logo_url") or body.company_logo_url
        org_role = "RECRUITER"
        membership_status = "PENDING"
    else:
        # First registrant for this company becomes the sole Company OWNER!
        org_role = "OWNER"
        membership_status = "APPROVED"
        company_logo_url = body.company_logo_url
        await db.companies.update_one(
            {"company_id": company_id},
            {
                "$set": {
                    "company_id": company_id,
                    "canonical_brand": canonical_brand,
                    "company_name": comp_name,
                    "company_domain": comp_domain or "",
                    "website": body.website or f"https://{comp_domain}",
                    "company_description": body.company_description or "",
                    "company_logo_url": company_logo_url or "",
                    "company_docs_url": body.company_docs_url or "",
                    "owner_id": user_id,
                    "owner_email": norm_email,
                    "owner_name": body.name.strip(),
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )

    user = {
        "id": user_id,
        "email": norm_email,
        "name": body.name.strip(),
        "phone": norm_phone,
        "password_hash": hash_password(body.password),
        "role": "RECRUITER",
        "org_role": org_role,
        "company_membership_status": membership_status,
        "company_name": comp_name,
        "company_id": company_id,
        "canonical_brand": canonical_brand,
        "company_domain": comp_domain or "",
        "designation": body.designation,
        "company_description": body.company_description or "",
        "website": body.website or "",
        "location": body.location or "Remote",
        "company_logo_url": company_logo_url,
        "company_logo_key": body.company_logo_key,
        "company_docs_url": body.company_docs_url,
        "company_docs_key": body.company_docs_key,
        "email_verified": False,
        "initial_login_completed": False,
        "failed_login_attempts": 0,
        "locked_until": None,
        "last_login_at": now,
        "created_at": now,
        "updated_at": now,
    }
    await db.users.insert_one(user)

    # Update or initialize organization settings with recruiter's company name
    if comp_name:
        await db.settings.update_one(
            {"user_id": user_id},
            {"$set": {"organization_name": comp_name, "company_logo_url": company_logo_url or "", "updated_at": now}},
            upsert=True,
        )

    if membership_status == "PENDING":
        try:
            from app.api.v1.ws import broadcast_ws_event
            from app.services.pipeline import notify_recruiters
            await notify_recruiters(
                db,
                company_id,
                "New Recruiter Join Request",
                f"{body.name.strip()} ({norm_email}) requested to join {comp_name} ({company_id}). Approve in Team & Approvals.",
                tone="amber",
            )
            await broadcast_ws_event(
                "company:join_request",
                {
                    "company_id": company_id,
                    "company_name": comp_name,
                    "user_id": user_id,
                    "name": body.name.strip(),
                    "email": norm_email,
                    "designation": body.designation,
                    "status": "PENDING",
                },
            )
        except Exception:
            pass

    await auth_service.log_activity(
        db,
        user["id"],
        "recruiter_register",
        f"Recruiter registered for {comp_name} [{company_id}] as {org_role} ({membership_status})",
        ip,
    )

    verif = await _issue_and_send_verification(
        db, norm_email, user["name"], user_id=user["id"], is_signup=True
    )

    msg = (
        f"Verification link sent to {norm_email}. Your Company ID is {company_id} (Owner account)."
        if org_role == "OWNER"
        else f"Verification link sent to {norm_email}. Your request to join {comp_name} ({company_id}) has been sent to the Company Owner for approval."
    )

    expose = _should_expose_otp()
    resp = Resp({
        "user_id": user["id"],
        "status": "verification_link_sent",
        "requires_link_verification": True,
        "verification_email": norm_email,
        "email": norm_email,
        "company_id": company_id,
        "company_name": comp_name,
        "org_role": org_role,
        "company_membership_status": membership_status,
        "message": msg,
        "otp": verif["otp"] if expose else None,
        "token": verif["token"] if expose else None,
    }, status_code=201)
    resp.headers["X-RateLimit-Remaining"] = str(remaining)
    return resp


# ------------------------------ POST /login ------------------------------

@router.post("/login")
async def login(body: LoginIn, request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    ip = client_ip(request)

    identifier = body.email.strip()
    clean_digits = re.sub(r"[^\d+]", "", identifier)

    # Rate limits: per-IP and per-account
    ip_limit, ip_window = parse_rule(settings.rate_login_ip)
    ok, _, retry_after = await rate_limit(redis, f"login:ip:{ip}", ip_limit, ip_window)
    if not ok:
        raise ApiError(429, "Too many login attempts. Please wait a moment.", retryAfter=retry_after)
    acct_limit, acct_window = parse_rule(settings.rate_login_account)
    ok, _, retry_after = await rate_limit(redis, f"login:acct:{identifier.lower()}", acct_limit, acct_window)
    if not ok:
        raise ApiError(429, "Too many attempts for this account. Please wait a moment.", retryAfter=retry_after)

    GENERIC = "Invalid email, phone number, or password"

    # Exact identifier match only: email (case-insensitive), secondary email or
    # phone. Names and partial phone numbers are never accepted, so one
    # identifier can only ever resolve to a single account.
    or_clauses = [{"email": identifier.lower()}, {"secondary_email": identifier.lower()}]
    if "@" not in identifier and clean_digits:
        digits_only = clean_digits.lstrip("+")
        or_clauses += [
            {"phone": identifier},
            {"phone": clean_digits},
            {"phone": f"+{digits_only}"},
            {"phone": digits_only},
            {"phone": f"+91{digits_only}"},
        ]

    user = await db.users.find_one({"$or": or_clauses})

    if not user:
        fake_compare(body.password)  # Equalize timing -> no user enumeration
        raise ApiError(401, GENERIC)

    user_id = user.get("id") or str(user.get("_id", ""))
    user["id"] = user_id
    user_filter = {"_id": user["_id"]} if "_id" in user else {"id": user_id}

    locked_until = user.get("locked_until")
    if locked_until and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=timezone.utc)
    if locked_until and locked_until > datetime.now(timezone.utc):
        mins = max(1, -(-(locked_until - datetime.now(timezone.utc)).seconds // 60))
        raise ApiError(423, f"Account temporarily locked. Try again in {mins} minute(s).")

    if not verify_password(body.password, user.get("password_hash", "")):
        failed = user.get("failed_login_attempts", 0) + 1
        lock = failed >= settings.max_failed_logins
        await db.users.update_one(
            user_filter,
            {
                "$set": {
                    "failed_login_attempts": 0 if lock else failed,
                    "locked_until": (
                        datetime.now(timezone.utc) + timedelta(minutes=settings.lockout_minutes)
                    )
                    if lock
                    else None,
                }
            },
        )
        await auth_service.log_activity(
            db,
            user_id,
            "locked_out" if lock else "login_failed",
            f"{settings.max_failed_logins} consecutive failures"
            if lock
            else f"Failed attempt {failed}/{settings.max_failed_logins}",
            ip,
        )
        if lock:
            try:
                await mailer.send_email(
                    user.get("email", ""),
                    "Security alert: Your EvalixAI account was locked",
                    (
                        f"Hi {user.get('name', 'User')},\n\n"
                        f"Your EvalixAI account was locked for {settings.lockout_minutes} minutes after "
                        f"{settings.max_failed_logins} failed sign-ins (IP: {ip}).\n\n"
                        "If you did not attempt to sign in, please reset or update your password once the lockout expires."
                    ),
                )
            except Exception as exc:
                log.warning("Could not send lockout email: %s", exc)
            raise ApiError(
                423,
                f"Too many failed attempts. Account locked for {settings.lockout_minutes} minutes.",
            )
        raise ApiError(401, GENERIC)

    # Success. A candidate may only be signed in on one device at a time so an
    # attempt in progress cannot be shared; staff accounts may use several.
    now = datetime.now(timezone.utc)
    user_role = (user.get("role") or "RECRUITER").upper()
    if user_role == "CANDIDATE":
        await auth_service.revoke_all_user_sessions(db, redis, user_id)

    # 1. Email verification check: User must verify email via confirmation link first
    if user.get("email_verified") is False:
        # Check if the user already verified their email via Supabase confirmation link
        supa_confirmed = await mailer.check_supabase_email_confirmed(user.get("email", ""))
        if supa_confirmed:
            await db.users.update_one(
                user_filter,
                {"$set": {"email_verified": True, "email_verified_at": now, "updated_at": now}},
            )
            await db.candidates.update_one(
                {"email": user.get("email", "").lower()},
                {"$set": {"email_verified": True, "updated_at": now}},
            )
            user["email_verified"] = True
        else:
            return Resp(
                {
                    "status": "email_not_verified",
                    "requires_link_verification": True,
                    "email": user.get("email", ""),
                    "error": "Your email address has not been verified yet. Please check your inbox and click the verification link sent during signup before logging in.",
                },
                status_code=403,
            )

    # 1b. For Recruiter / Owner / Admin accounts: enforce Company ID & Owner Approval check
    if user_role != "CANDIDATE":
        user_comp_id = (user.get("company_id") or "").strip()
        if not user_comp_id:
            raise ApiError(
                403,
                "Your staff account is not linked to any company workspace.",
                code="NO_COMPANY",
            )
        raw_comp_input = (body.company_id or "").strip()
        if not raw_comp_input:
            raise ApiError(
                400,
                "Company ID is required for Recruiter, Admin, and Company Owner sign-in (e.g. comp-google or google.com).",
                code="COMPANY_ID_REQUIRED",
            )
        input_brand = extract_canonical_brand(raw_comp_input)
        if not input_brand:
            raise ApiError(
                400,
                "Enter a valid Company ID (e.g. comp-google or google.com).",
                code="COMPANY_ID_INVALID",
            )
        user_brand = user.get("canonical_brand") or extract_canonical_brand(user_comp_id) or extract_canonical_brand(user.get("company_name"))
        if (
            raw_comp_input.lower() != user_comp_id.lower()
            and input_brand != user_brand
            and f"comp-{input_brand}" != user_comp_id.lower()
        ):
            raise ApiError(
                403,
                f"Company ID '{raw_comp_input}' does not match this account's registered company ({user_comp_id or user.get('company_name')}).",
                code="COMPANY_ID_MISMATCH",
            )

        membership_status = (user.get("company_membership_status") or "APPROVED").upper()
        if membership_status == "PENDING":
            return Resp(
                {
                    "status": "pending_owner_approval",
                    "company_id": user_comp_id,
                    "company_name": user.get("company_name"),
                    "email": user.get("email", ""),
                    "error": f"Your account is pending approval from the {user.get('company_name') or 'Company'} Owner or Admin ({user_comp_id}). Once approved, you can sign in with your Company ID.",
                },
                status_code=403,
            )
        if membership_status == "REJECTED":
            raise ApiError(
                403,
                f"Your membership request for {user.get('company_name') or user_comp_id} was declined by the Company Owner.",
                code="COMPANY_MEMBERSHIP_REJECTED",
            )

    # 2. Check if this is the first login after email verification OR explicit dev bypass (allows OTP-free login)
    cfg_now = get_settings()
    is_demo_bypass = bool(
        user.get("skip_otp", False)
        and cfg_now.allow_otp_bypass
        and not cfg_now.is_production
    )
    is_first_login = not user.get("initial_login_completed", False) or is_demo_bypass

    # 3. Subsequent logins require 2-step email OTP verification (unless already verified in MFA step)
    if not is_first_login:
        mfa_otp_grace = as_utc_dt(user.get("mfa_otp_verified_at"))
        otp_recently_verified = bool(
            user.get("mfa_enabled")
            and body.totp
            and not body.otp
            and mfa_otp_grace
            and (now - mfa_otp_grace).total_seconds() <= 300
        )
        if body.otp:
            clean_code = body.otp.strip()
            record = await db.verification_tokens.find_one({
                "email": user.get("email", "").lower(),
                "otp": clean_code,
                "expires_at": {"$gt": now},
            })
            if not record:
                supa_ok = await mailer.verify_supabase_otp_or_token(user.get("email", ""), clean_code)
                if not supa_ok:
                    raise ApiError(400, "Invalid or expired verification code")
            if user.get("mfa_enabled") and not body.totp:
                await db.users.update_one(user_filter, {"$set": {"mfa_otp_verified_at": now}})
            else:
                await db.verification_tokens.delete_many({"email": user.get("email", "").lower()})
        elif not otp_recently_verified:
            verif = await _issue_and_send_verification(
                db, user.get("email", ""), user.get("name", "User"), user_id=user_id, is_signup=False
            )
            return Resp(
                {
                    "status": "otp_required",
                    "requires_otp": True,
                    "requires_totp": bool(user.get("mfa_enabled")),
                    "email": user.get("email", ""),
                    "message": f"A 6-digit sign-in code has been sent to {user.get('email', '')}.",
                    "otp": verif["otp"] if _should_expose_otp() else None,
                },
                status_code=200,
            )

    # 4. Enforce TOTP MFA when enabled on the account (FR-7.4)
    if user.get("mfa_enabled") and user.get("mfa_secret"):
        if not body.totp:
            return Resp(
                {
                    "status": "totp_required",
                    "requires_totp": True,
                    "email": user.get("email", ""),
                    "message": "Enter the 6-digit verification code from your authenticator app.",
                },
                status_code=200,
            )
        if not _verify_totp(user["mfa_secret"], body.totp, window=1):
            raise ApiError(400, "Invalid 6-digit authenticator code", code="INVALID_TOTP")
        await db.verification_tokens.delete_many({"email": user.get("email", "").lower()})

    # Check if organization requires MFA for staff accounts
    mfa_enrollment_required = False
    if user_role != "CANDIDATE" and not user.get("mfa_enabled"):
        org_settings = await db.settings.find_one(
            {"$or": [{"company_id": user.get("company_id")}, {"user_id": user_id}], "require_mfa_for_staff": True}
        )
        if org_settings:
            mfa_enrollment_required = True

    # Reset failure counters and stamp login
    update_login_fields: Dict[str, Any] = {
        "failed_login_attempts": 0,
        "locked_until": None,
        "mfa_otp_verified_at": None,
        "last_login_at": now,
    }
    if is_first_login and not is_demo_bypass:
        update_login_fields["initial_login_completed"] = True
    await db.users.update_one(user_filter, {"$set": update_login_fields})

    session = await auth_service.create_session(
        db, redis, user_id, request.headers.get("user-agent"), ip
    )
    await auth_service.log_activity(
        db,
        user_id,
        "login",
        "Signed in with password (direct login without OTP)" if is_first_login else "Signed in with password and OTP",
        ip,
    )

    resp_body: Dict[str, Any] = {"user": _user_payload(user), "status": "authenticated"}
    if is_first_login:
        resp_body["first_login"] = True
    if mfa_enrollment_required:
        resp_body["mfa_enrollment_required"] = True
        resp_body["redirect_url"] = "/dashboard?enroll_mfa=1"
    resp = Resp(resp_body)
    _set_access_cookie(resp, request, user_id, session["session_id"], user.get("email", ""), user.get("name", ""), user.get("role", "RECRUITER"))
    _set_refresh_cookie(resp, request, session["token"], persistent=body.remember)
    return resp


# ------------------------------ POST /refresh ------------------------------

@router.post("/refresh")
async def refresh(request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)

    raw = (
        request.cookies.get(settings.refresh_cookie)
        or request.headers.get("refresh_token")
        or request.headers.get("x-refresh-token")
        or request.headers.get("refresh-token")
    )
    if not raw:
        resp = Resp({"error": "No refresh token presented"}, status_code=401)
        _clear_auth_cookies(resp)
        return resp

    rotated = await auth_service.rotate_session(db, redis, raw)
    if not rotated:
        resp = Resp({"error": "Session expired or revoked. Please sign in again."}, status_code=401)
        _clear_auth_cookies(resp)
        return resp

    session = rotated["session"]
    nxt = rotated["next"]
    user = await db.users.find_one({"id": session["user_id"]})
    if not user:
        resp = Resp({"error": "Session expired or revoked. Please sign in again."}, status_code=401)
        _clear_auth_cookies(resp)
        return resp

    resp = Resp({"user": _user_payload(user), "refresh_token": nxt["token"]})
    _set_access_cookie(resp, request, user["id"], nxt["session_id"], user["email"], user["name"], user["role"])
    _set_refresh_cookie(resp, request, nxt["token"])
    return resp


# ------------------------------ POST /logout ------------------------------

@router.post("/logout")
async def logout(request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    ip = client_ip(request)

    try:
        claims = await get_payload(request)
        sid = claims.get("sid")
        if sid:
            await auth_service.revoke_session(db, redis, sid)
            await auth_service.log_activity(db, claims["sub"], "logout", "Session revoked", ip)
    except ApiError:
        # Access token already expired — still revoke the refresh session.
        raw = request.cookies.get(settings.refresh_cookie)
        if raw:
            session = await auth_service.find_live_session(db, raw)
            if session:
                await auth_service.revoke_session(db, redis, session["id"])
                await auth_service.log_activity(
                    db, session["user_id"], "logout", "Session revoked", ip
                )

    resp = Resp({"loggedOut": True})
    _clear_auth_cookies(resp)
    return resp


# ------------------------------ GET /me ------------------------------

@router.get("/me")
async def me(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    db = db_from(request)
    user = await db.users.find_one({"id": claims["sub"]})
    public = user_public(user)
    if not public:
        raise ApiError(401, "Account no longer exists")

    if user.get("role") == "CANDIDATE":
        cand = await db.candidates.find_one(
            {"$or": [{"user_id": user.get("id")}, {"email": str(user.get("email") or "").lower()}]}
        )
        if cand:
            if not cand.get("user_id"):
                await db.candidates.update_one({"slug": cand["slug"]}, {"$set": {"user_id": user["id"]}})
                cand["user_id"] = user["id"]
            public["candidate"] = serialize_candidate(cand)

    return {"user": public}


# ------------------------------ DELETE /me (right to erasure) ------------------------------

_USER_FILE_KEYS = ("resume_key", "profile_photo_key", "company_logo_key", "company_docs_key")


@router.delete("/me")
async def delete_account(
    body: DeleteAccountIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Permanently delete the signed-in account and the personal data tied
    to it (GDPR Art. 17). Requires the current password."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    redis = redis_from(request)
    user = await db.users.find_one({"id": claims["sub"]})
    if not user:
        raise ApiError(401, "Account no longer exists")
    if not verify_password(body.password, user.get("password_hash", "")):
        raise ApiError(403, "Incorrect password")

    user_id = user["id"]

    # Uploaded files (resume, photo, company logo/docs).
    minio = getattr(request.app.state, "minio", None)
    if minio is not None:
        for key in _USER_FILE_KEYS:
            object_key = user.get(key)
            if isinstance(object_key, str) and object_key and ".." not in object_key:
                try:
                    minio.remove_object(settings.minio_bucket, object_key)
                except Exception as exc:
                    log.warning("account delete: could not remove %s: %s", key, type(exc).__name__)

    # A candidate's own application record and everything derived from it.
    if user.get("role") == "CANDIDATE":
        slugs = [
            c["slug"]
            async for c in db.candidates.find(
                {"$or": [{"user_id": user_id}, {"email": user["email"]}]}, {"slug": 1}
            )
        ]
        if slugs:
            await db.assessments.delete_many({"candidate_id": {"$in": slugs}})
            await db.interview_sessions.delete_many({"candidate_id": {"$in": slugs}})
            await db.screening_results.delete_many({"candidate_id": {"$in": slugs}})
            await db.candidates.delete_many({"slug": {"$in": slugs}})

    await auth_service.revoke_all_user_sessions(db, redis, user_id)
    await db.sessions.delete_many({"user_id": user_id})
    await db.activity_log.delete_many({"user_id": user_id})
    await db.settings.delete_many({"user_id": user_id})
    await db.users.delete_one({"id": user_id})
    if redis is not None:
        try:
            await redis.delete(f"rl:login:acct:{user['email']}")
        except Exception:
            pass

    log.info("account deleted (user %s)", user_id)
    resp = Resp({"deleted": True})
    _clear_auth_cookies(resp)
    return resp


# ------------------------------ TOTP / RFC 6238 Helpers (FR-7.4) ------------------------------

def _generate_totp_secret() -> str:
    """Generate a 20-byte base32 TOTP secret string."""
    return base64.b32encode(secrets.token_bytes(20)).decode("utf-8").replace("=", "")


def _get_totp_code(secret: str, time_step: int = 30, for_time: int | None = None) -> str:
    """Compute 6-digit TOTP code for a given timestamp."""
    if for_time is None:
        for_time = int(time.time())
    counter = int(for_time // time_step)
    secret_bytes = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    counter_bytes = struct.pack(">Q", counter)
    h = hmac.new(secret_bytes, counter_bytes, hashlib.sha1).digest()
    offset = h[-1] & 0x0F
    code_int = struct.unpack(">I", h[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code_int % 1000000:06d}"


def _verify_totp(secret: str, code: str, window: int = 1) -> bool:
    """Verify TOTP with +- 1 time step drift tolerance."""
    clean_code = str(code).strip()
    now = int(time.time())
    for offset in range(-window, window + 1):
        if _get_totp_code(secret, 30, now + offset * 30) == clean_code:
            return True
    return False


# ------------------------------ Email Verification & Supabase OTP (FR-7.2) ------------------------------

@router.post("/send-otp")
async def send_otp(body: SendOtpIn, request: Request):
    """Dispatch email verification OTP / signup confirmation code."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    norm_email = body.email.strip().lower()
    user = await db.users.find_one({"email": norm_email})
    name = user.get("name") if user else "User"
    user_id = user.get("id") if user else None

    is_signup = body.action in ("signup", "register", "confirm_email") or (user is not None and not user.get("email_verified", False))
    verif = await _issue_and_send_verification(db, norm_email, name, user_id=user_id, is_signup=is_signup)
    expose = _should_expose_otp()
    return {
        "status": "ok",
        "message": f"Verification code sent to {norm_email}",
        "otp": verif["otp"] if expose else None,
        "token": verif["token"] if expose else None,
    }


@router.post("/verify-otp")
async def verify_otp(body: VerifyOtpIn, request: Request):
    """Verify 6-digit OTP code or URL token (local or Supabase Auth) and activate user email."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    norm_email = body.email.strip().lower()
    clean_code = (body.otp or "").strip()
    token = (body.token or "").strip()

    now = datetime.now(timezone.utc)
    query: Dict[str, Any] = {"email": norm_email, "expires_at": {"$gt": now}}
    if clean_code and token:
        query["$or"] = [{"otp": clean_code}, {"token": token}]
    elif clean_code:
        query["otp"] = clean_code
    elif token:
        query["token"] = token
    else:
        raise ApiError(400, "Verification code or token is required")

    record = await db.verification_tokens.find_one(query)
    if not record:
        # Also verify against Supabase Auth OTP / token
        supa_res = await mailer.verify_supabase_otp_or_token(norm_email, clean_code or token)
        if not supa_res:
            raise ApiError(400, "Invalid or expired verification code")

    # Mark user and candidate as email verified
    await db.users.update_one(
        {"email": norm_email},
        {"$set": {"email_verified": True, "email_verified_at": now, "initial_login_completed": True, "updated_at": now}},
    )
    await db.candidates.update_one(
        {"email": norm_email},
        {"$set": {"email_verified": True, "updated_at": now}},
    )
    await db.verification_tokens.delete_many({"email": norm_email})

    user = await db.users.find_one({"email": norm_email})
    if user:
        user_id = user.get("id") or str(user.get("_id", ""))
        user["id"] = user_id
        user_role = (user.get("role") or "RECRUITER").upper()
        membership_status = (user.get("company_membership_status") or "APPROVED").upper()
        if user_role != "CANDIDATE" and membership_status != "APPROVED":
            return Resp({
                "status": "pending_owner_approval",
                "verified": True,
                "email": norm_email,
                "company_id": user.get("company_id"),
                "company_name": user.get("company_name"),
                "redirect_url": f"/login?verified=1&pending_approval=1&email={norm_email}",
                "message": f"Email verified! Your recruiter account is awaiting approval from the {user.get('company_name') or 'Company'} Owner ({user.get('company_id')}).",
            })

        if user_role == "CANDIDATE":
            await auth_service.revoke_all_user_sessions(db, redis, user_id)

        await db.users.update_one(
            {"id": user_id},
            {"$set": {"failed_login_attempts": 0, "locked_until": None, "last_login_at": now}},
        )
        ip = client_ip(request)
        session = await auth_service.create_session(
            db, redis, user["id"], request.headers.get("user-agent"), ip
        )
        await auth_service.log_activity(db, user_id, "login", "Signed in with email OTP", ip)

        dest_path = "/portal" if user_role == "CANDIDATE" else "/dashboard"
        resp = Resp({"status": "ok", "verified": True, "redirect_url": dest_path, "user": _user_payload(user)})
        _set_access_cookie(resp, request, user["id"], session["session_id"], user["email"], user["name"], user["role"])
        _set_refresh_cookie(resp, request, session["token"])
        return resp

    return Resp({"status": "ok", "verified": True})


@router.get("/confirm-email")
async def confirm_email_get(
    request: Request,
    token: Optional[str] = None,
    token_hash: Optional[str] = None,
    code: Optional[str] = None,
    confirm_token: Optional[str] = None,
    access_token: Optional[str] = None,
    otp: Optional[str] = None,
    email: Optional[str] = None,
    type: Optional[str] = None,
):
    """Direct URL email confirmation endpoint supporting both Evalix tokens, Supabase hashes, codes, and OTPs."""
    db = db_from(request)
    now = datetime.now(timezone.utc)
    effective_token = token or token_hash or code or confirm_token or access_token or otp
    clean_email = email.strip().lower() if email else None

    target_email: Optional[str] = None

    if effective_token:
        query: Dict[str, Any] = {
            "$or": [{"token": effective_token}, {"otp": effective_token}],
            "expires_at": {"$gt": now},
        }
        if clean_email:
            query["email"] = clean_email
        record = await db.verification_tokens.find_one(query)
        if record:
            target_email = record.get("email")

        if not target_email:
            # Check if token is a Supabase JWT access_token or Supabase verification token
            supa_user = await mailer.get_supabase_user_by_access_token(effective_token)
            if supa_user and supa_user.get("email"):
                target_email = supa_user["email"]
            else:
                supa_ver = await mailer.verify_supabase_otp_or_token(clean_email, effective_token, verify_type=type)
                if supa_ver and supa_ver.get("email"):
                    target_email = supa_ver["email"]

    if not target_email and clean_email:
        user_check = await db.users.find_one({"email": clean_email})
        if user_check and user_check.get("email_verified") is True:
            target_email = clean_email
        elif await mailer.check_supabase_email_confirmed(clean_email):
            target_email = clean_email

    if not target_email:
        raise ApiError(400, "Invalid or expired confirmation link")

    await db.users.update_one(
        {"email": target_email},
        {"$set": {"email_verified": True, "email_verified_at": now, "initial_login_completed": True, "updated_at": now}},
    )
    await db.candidates.update_one(
        {"email": target_email},
        {"$set": {"email_verified": True, "updated_at": now}},
    )
    await db.verification_tokens.delete_many({"email": target_email})

    user = await db.users.find_one({"email": target_email})
    dest_path = "/portal" if user and (user.get("role") or "").upper() == "CANDIDATE" else "/dashboard"
    base_url = mailer.public_base_url().rstrip("/")

    if user:
        user_id = user.get("id") or str(user.get("_id", ""))
        user["id"] = user_id
        user_role = (user.get("role") or "RECRUITER").upper()
        membership_status = (user.get("company_membership_status") or "APPROVED").upper()
        if user_role != "CANDIDATE" and membership_status != "APPROVED":
            accept = request.headers.get("accept", "")
            if "text/html" in accept and not request.headers.get("x-requested-with"):
                return RedirectResponse(url=f"{base_url}/login?verified=1&pending_approval=1&email={target_email}", status_code=303)
            return Resp({
                "status": "pending_owner_approval",
                "verified": True,
                "email": target_email,
                "company_id": user.get("company_id"),
                "company_name": user.get("company_name"),
                "redirect_url": f"/login?verified=1&pending_approval=1&email={target_email}",
                "message": f"Email verified! Your recruiter account is awaiting approval from the {user.get('company_name') or 'Company'} Owner ({user.get('company_id')}).",
            })

        redis = redis_from(request)
        ip = client_ip(request)
        if user_role == "CANDIDATE":
            await auth_service.revoke_all_user_sessions(db, redis, user_id)
        session = await auth_service.create_session(
            db, redis, user["id"], request.headers.get("user-agent"), ip
        )
        await auth_service.log_activity(db, user["id"], "email_confirmed", "Email verified via confirmation link", ip)

        accept = request.headers.get("accept", "")
        if "text/html" in accept and not request.headers.get("x-requested-with"):
            redirect_url = f"{base_url}{dest_path}?confirmed=true"
            resp = RedirectResponse(url=redirect_url, status_code=303)
        else:
            resp = Resp({
                "status": "ok",
                "verified": True,
                "first_login": True,
                "redirect_url": dest_path,
                "email": target_email,
                "user": _user_payload(user),
                "message": "Email confirmed successfully. Welcome to EvalixAI.",
            })
        _set_access_cookie(resp, request, user["id"], session["session_id"], user["email"], user["name"], user["role"])
        _set_refresh_cookie(resp, request, session["token"])
        return resp

    return Resp({"status": "ok", "verified": True, "email": target_email, "redirect_url": "/login?verified=1", "message": "Email confirmed successfully. Please sign in to continue."})


@router.post("/supabase-exchange")
async def supabase_exchange(body: SupabaseExchangeIn, request: Request):
    """Exchange a Supabase confirmation redirect (#access_token, ?code, ?token) into a verified EvalixAI dashboard session."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")
    db = db_from(request)
    redis = redis_from(request)
    now = datetime.now(timezone.utc)

    target_email: Optional[str] = None
    if body.access_token:
        supa_user = await mailer.get_supabase_user_by_access_token(body.access_token)
        if supa_user and supa_user.get("email"):
            target_email = supa_user["email"]

    raw_tok = (body.token or body.token_hash or body.code or body.otp or "").strip()
    if not target_email and raw_tok:
        rec = await db.verification_tokens.find_one({
            "$or": [{"token": raw_tok}, {"otp": raw_tok}],
            "expires_at": {"$gt": now},
        })
        if rec:
            target_email = rec["email"]
        else:
            supa_ver = await mailer.verify_supabase_otp_or_token(body.email, raw_tok, verify_type=body.type)
            if supa_ver and supa_ver.get("email"):
                target_email = supa_ver["email"]

    if not target_email and body.email:
        clean_em = body.email.strip().lower()
        user_check = await db.users.find_one({"email": clean_em})
        if user_check and user_check.get("email_verified") is True:
            target_email = clean_em
        elif await mailer.check_supabase_email_confirmed(clean_em):
            target_email = clean_em

    if not target_email:
        raise ApiError(400, "Could not verify email confirmation token. Please sign in or request a new link.")

    target_email = target_email.strip().lower()
    await db.users.update_one(
        {"email": target_email},
        {"$set": {"email_verified": True, "email_verified_at": now, "initial_login_completed": True, "updated_at": now}},
    )
    await db.candidates.update_one(
        {"email": target_email},
        {"$set": {"email_verified": True, "updated_at": now}},
    )
    await db.verification_tokens.delete_many({"email": target_email})

    user = await db.users.find_one({"email": target_email})
    if not user:
        return Resp({
            "status": "ok",
            "verified": True,
            "email": target_email,
            "redirect_url": f"/login?verified=1&email={target_email}",
        })

    user_id = user.get("id") or str(user.get("_id", ""))
    user["id"] = user_id
    user_role = (user.get("role") or "RECRUITER").upper()
    membership_status = (user.get("company_membership_status") or "APPROVED").upper()
    if user_role != "CANDIDATE" and membership_status != "APPROVED":
        return Resp({
            "status": "pending_owner_approval",
            "verified": True,
            "email": target_email,
            "company_id": user.get("company_id"),
            "company_name": user.get("company_name"),
            "redirect_url": f"/login?verified=1&pending_approval=1&email={target_email}",
            "message": f"Email verified! Your recruiter account is awaiting approval from the {user.get('company_name') or 'Company'} Owner ({user.get('company_id')}).",
        })

    dest_path = "/portal" if user_role == "CANDIDATE" else "/dashboard"

    if user_role == "CANDIDATE":
        await auth_service.revoke_all_user_sessions(db, redis, user_id)

    ip = client_ip(request)
    session = await auth_service.create_session(
        db, redis, user["id"], request.headers.get("user-agent"), ip
    )
    await auth_service.log_activity(db, user["id"], "email_confirmed", "Signed in via Supabase email confirmation link", ip)

    resp = Resp({
        "status": "ok",
        "verified": True,
        "first_login": True,
        "redirect_url": dest_path,
        "email": target_email,
        "user": _user_payload(user),
    })
    _set_access_cookie(resp, request, user["id"], session["session_id"], user["email"], user["name"], user["role"])
    _set_refresh_cookie(resp, request, session["token"])
    return resp


@router.post("/verify-email/request")
async def request_email_verification(
    body: EmailVerifyRequestIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Generate email verification token and trigger notification (FR-7.2)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    target_id = claims.get("sub")
    user = await db.users.find_one({"id": target_id})
    if not user:
        raise ApiError(404, "User not found")

    email = (body.email or user.get("email", "")).lower()
    verif = await _issue_and_send_verification(db, email, user.get("name", "User"), user_id=user["id"], is_signup=False)
    expose = _should_expose_otp()
    return {
        "status": "ok",
        "message": f"Verification token dispatched to {email}",
        "otp": verif["otp"] if expose else None,
        "token": verif["token"] if expose else None,
    }


@router.post("/verify-email/confirm")
async def confirm_email_verification(body: EmailVerifyConfirmIn, request: Request):
    """Validate verification token and mark user email as verified (FR-7.2)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    now = datetime.now(timezone.utc)
    token_doc = await db.verification_tokens.find_one(
        {"$or": [{"token": body.token}, {"otp": body.token}], "expires_at": {"$gt": now}}
    )
    if not token_doc:
        raise ApiError(400, "Verification token is invalid or has expired")

    user_id = token_doc.get("user_id")
    email = token_doc.get("email")
    update_q = {"id": user_id} if user_id else {"email": email}

    await db.users.update_one(
        update_q,
        {"$set": {"email_verified": True, "email_verified_at": now, "updated_at": now}},
    )
    if email:
        await db.candidates.update_one(
            {"email": email},
            {"$set": {"email_verified": True, "updated_at": now}},
        )
        await db.verification_tokens.delete_many({"email": email})
    return {"status": "ok", "verified": True}


# ------------------------------ TOTP MFA (FR-7.4) ------------------------------

@router.post("/mfa/setup")
async def setup_mfa(request: Request, claims: Dict[str, Any] = Depends(get_payload)):
    """Initialize TOTP secret and return otpauth URI for QR codes (FR-7.4)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    user = await db.users.find_one({"id": claims["sub"]})
    if not user:
        raise ApiError(401, "Account not found")

    secret = _generate_totp_secret()
    email = user.get("email", "user@evalix.ai")
    otpauth_url = f"otpauth://totp/EvalixAI:{email}?secret={secret}&issuer=EvalixAI"

    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"mfa_pending_secret": secret, "updated_at": datetime.now(timezone.utc)}},
    )
    return {
        "status": "ok",
        "secret": secret,
        "otpauth_url": otpauth_url,
    }


@router.post("/mfa/verify")
async def verify_mfa(
    body: MfaVerifyIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Verify TOTP token and activate MFA on account (FR-7.4)."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    user = await db.users.find_one({"id": claims["sub"]})
    if not user:
        raise ApiError(401, "Account not found")

    secret = user.get("mfa_pending_secret") or user.get("mfa_secret")
    if not secret:
        raise ApiError(400, "No MFA setup pending. Call /mfa/setup first.")

    if not _verify_totp(secret, body.code):
        raise ApiError(400, "Invalid 6-digit verification code. Please check your authenticator app.")

    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"id": user["id"]},
        {
            "$set": {
                "mfa_enabled": True,
                "mfa_secret": secret,
                "mfa_pending_secret": None,
                "mfa_verified_at": now,
                "updated_at": now,
            }
        },
    )
    await auth_service.log_activity(db, user["id"], "mfa_enabled", "TOTP MFA enabled", client_ip(request))
    return {"status": "ok", "mfa_enabled": True}


@router.post("/mfa/disable")
async def disable_mfa(
    body: MfaDisableIn, request: Request, claims: Dict[str, Any] = Depends(get_payload)
):
    """Disable TOTP MFA after verifying user password."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    db = db_from(request)
    user = await db.users.find_one({"id": claims["sub"]})
    if not user:
        raise ApiError(401, "Account not found")

    if not verify_password(body.password, user.get("password_hash", "")):
        raise ApiError(403, "Incorrect password")

    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"id": user["id"]},
        {
            "$set": {
                "mfa_enabled": False,
                "mfa_secret": None,
                "mfa_pending_secret": None,
                "updated_at": now,
            }
        },
    )
    await auth_service.log_activity(db, user["id"], "mfa_disabled", "TOTP MFA disabled", client_ip(request))
    return {"status": "ok", "mfa_enabled": False}


# ------------------------------ OAuth 2.0 (Google / LinkedIn — FR-7.1) ------------------------------

OAUTH_PROVIDERS = ("google", "linkedin", "linkedin_oidc")


@router.get("/oauth/providers")
async def list_oauth_providers():
    """Return available OAuth 2.0 providers and configuration status (FR-7.1)."""
    cfg = get_settings()
    return {
        "providers": [
            {
                "id": "google",
                "name": "Google",
                "enabled": True,
                "authorize_url": f"{cfg.api_prefix}/auth/oauth/google",
            },
            {
                "id": "linkedin",
                "name": "LinkedIn",
                "enabled": True,
                "authorize_url": f"{cfg.api_prefix}/auth/oauth/linkedin",
            },
        ]
    }


@router.get("/oauth/{provider}")
async def oauth_authorize(
    provider: str,
    request: Request,
    role: str = "CANDIDATE",
    redirect_to: Optional[str] = None,
):
    """Initiate OAuth 2.0 authorization redirect for Google or LinkedIn (FR-7.1)."""
    prov = provider.strip().lower()
    if prov not in OAUTH_PROVIDERS:
        raise ApiError(400, f"Unsupported OAuth provider '{provider}'. Supported: google, linkedin.")
    cfg = get_settings()
    base_url = mailer.public_base_url().rstrip("/")
    callback_url = redirect_to or f"{base_url}/confirm-email"
    state = secrets.token_urlsafe(24)

    if cfg.supabase_url:
        supa_prov = "linkedin_oidc" if prov == "linkedin" else prov
        target = (
            f"{cfg.supabase_url.rstrip('/')}/auth/v1/authorize"
            f"?provider={supa_prov}&redirect_to={callback_url}&state={state}"
        )
    elif prov == "google" and cfg.google_client_id:
        from urllib.parse import urlencode
        params = urlencode({
            "client_id": cfg.google_client_id,
            "redirect_uri": f"{base_url}{cfg.api_prefix}/auth/oauth/google/callback",
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "select_account",
        })
        target = f"https://accounts.google.com/o/oauth2/v2/auth?{params}"
    else:
        from urllib.parse import urlencode
        params = urlencode({
            "provider": prov,
            "redirect_uri": callback_url,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
        })
        target = f"https://accounts.google.com/o/oauth2/v2/auth?{params}" if prov == "google" else f"https://www.linkedin.com/oauth/v2/authorization?{params}"

    accept = request.headers.get("accept", "")
    if "application/json" in accept and "text/html" not in accept:
        return {"provider": prov, "authorize_url": target, "state": state, "role": role.upper()}
    return RedirectResponse(url=target, status_code=302)


@router.get("/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    """Handle OAuth 2.0 callback and exchange code or redirect to frontend confirmation handler."""
    prov = provider.strip().lower()
    if prov not in OAUTH_PROVIDERS:
        raise ApiError(400, f"Unsupported OAuth provider '{provider}'.")
    if error:
        raise ApiError(400, f"OAuth authorization failed: {error}", code="OAUTH_ERROR")
    if not code:
        raise ApiError(400, "Missing OAuth authorization code", code="OAUTH_CODE_REQUIRED")
    base_url = mailer.public_base_url().rstrip("/")
    return RedirectResponse(url=f"{base_url}/confirm-email?code={code}&provider={prov}", status_code=302)

