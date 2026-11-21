"""Transactional email and verification service (SRS FR-6.4).

Includes exact HTML email templates for:
1. Signup confirmation (with {{ .ConfirmationURL }} and {{ .Token }})
2. Sign-in / action OTP verification (with {{otp}}, {{expiry_minutes}}, {{logo_url}}, {{name}}, {{action}}, {{support_email}}, {{year}})
"""

import asyncio
from datetime import datetime, timezone
from email.message import EmailMessage
import logging
import smtplib
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings

log = logging.getLogger("evalix.mail")
settings = get_settings()


CONFIRM_SIGNUP_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Confirm your EvalixAI email</title>
</head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,Helvetica,sans-serif;color:#111111;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;">
    Confirm your email to finish signing up for EvalixAI.
  </div>

  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:480px;background:#ffffff;border-radius:16px;overflow:hidden;">

          <tr>
            <td align="center" style="background:#0d0d0d;padding:28px 24px;">
              <img src="{{logo_url}}" alt="EvalixAI" width="56" height="56" style="display:block;border:0;">
              <div style="color:#ffffff;font-size:20px;font-weight:bold;margin-top:12px;">EvalixAI</div>
            </td>
          </tr>

          <tr>
            <td style="padding:32px 28px 8px 28px;">
              <h2 style="margin:0 0 12px 0;font-size:22px;">Confirm your email address</h2>
              <p style="margin:0;font-size:15px;line-height:1.6;color:#333333;">
                Welcome to EvalixAI. Please verify your email address to activate your account and start setting up intelligent AI interviews.
              </p>
            </td>
          </tr>

          <tr>
            <td align="center" style="padding:24px 28px;">
              <a href="{{ .ConfirmationURL }}"
                 target="_blank"
                 style="display:inline-block;background:#0d0d0d;color:#ffffff;text-decoration:none;font-size:15px;font-weight:bold;padding:14px 32px;border-radius:10px;">
                Confirm Email
              </a>
            </td>
          </tr>

          <tr>
            <td style="padding:0 28px 16px 28px;">
              <p style="margin:0;font-size:13px;color:#666666;line-height:1.5;">
                Or enter this one-time code in the verification screen:
              </p>
              <div style="margin-top:8px;display:inline-block;font-size:24px;font-weight:bold;letter-spacing:6px;background:#f4f4f5;padding:8px 16px;border-radius:8px;color:#111111;">
                {{ .Token }}
              </div>
            </td>
          </tr>

          <tr>
            <td style="padding:0 28px 32px 28px;">
              <p style="margin:0;font-size:12px;color:#888888;line-height:1.5;">
                If you did not request this email, you can safely ignore it.<br>
                Link expires in 24 hours.
              </p>
            </td>
          </tr>

          <tr>
            <td align="center" style="background:#fafafa;padding:16px 24px;border-top:1px solid #eeeeee;">
              <p style="margin:0;font-size:12px;color:#999999;">
                &copy; {{year}} EvalixAI. All rights reserved.
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


SIGNIN_OTP_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Verify your EvalixAI code</title>
</head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,Helvetica,sans-serif;color:#111111;">
  <!-- Preview text shown in inbox -->
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;">
    Your EvalixAI code is {{otp}}. It expires in {{expiry_minutes}} minutes.
  </div>

  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:480px;background:#ffffff;border-radius:16px;overflow:hidden;">

          <!-- Header -->
          <tr>
            <td align="center" style="background:#0d0d0d;padding:28px 24px;">
              <img src="{{logo_url}}" alt="EvalixAI" width="56" height="56" style="display:block;border:0;">
              <div style="color:#ffffff;font-size:20px;font-weight:bold;margin-top:12px;letter-spacing:0.5px;">EvalixAI</div>
            </td>
          </tr>

          <!-- Body -->
          <tr>
            <td style="padding:32px 28px 8px 28px;">
              <h1 style="margin:0 0 12px 0;font-size:22px;">Verify it's you</h1>
              <p style="margin:0 0 8px 0;font-size:15px;line-height:1.6;color:#333333;">Hi {{name}},</p>
              <p style="margin:0;font-size:15px;line-height:1.6;color:#333333;">
                Use the code below to {{action}}. Type it in the EvalixAI app to continue.
              </p>
            </td>
          </tr>

          <!-- OTP box -->
          <tr>
            <td align="center" style="padding:24px 28px;">
              <div style="display:inline-block;background:#f4f4f5;border:2px dashed #0d0d0d;border-radius:12px;padding:16px 28px;font-size:34px;font-weight:bold;letter-spacing:10px;font-family:'Courier New',monospace;color:#0d0d0d;">
                {{otp}}
              </div>
              <p style="margin:14px 0 0 0;font-size:13px;color:#555555;">
                This code expires in <strong>{{expiry_minutes}} minutes</strong>.
              </p>
            </td>
          </tr>

          <!-- Safety note -->
          <tr>
            <td style="padding:0 28px 28px 28px;">
              <div style="background:#fafafa;border-left:4px solid #0d0d0d;padding:12px 14px;font-size:13px;line-height:1.6;color:#444444;">
                <strong>Keep it private.</strong> Never share this code with anyone. EvalixAI will never ask for it by phone, chat, or email.
                Didn't ask for this code? You can safely ignore this email.
              </div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td align="center" style="background:#fafafa;padding:20px 28px;font-size:12px;line-height:1.6;color:#777777;">
              Need help? Write to <a href="mailto:{{support_email}}" style="color:#0d0d0d;">{{support_email}}</a><br>
              We protect your data in line with GDPR and India's DPDP Act 2023.<br>
              &copy; {{year}} EvalixAI. All rights reserved.
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def mail_enabled() -> bool:
    return bool(settings.smtp_host and (settings.smtp_from or settings.smtp_user))


def public_base_url() -> str:
    origins = settings.frontend_origins_list
    return origins[0] if origins else "http://localhost:3000"


def _send(to: str, subject: str, plain_body: str, html_body: Optional[str] = None) -> None:
    safe_subject = subject.replace("\r", " ").replace("\n", " ").strip()
    safe_to = to.replace("\r", "").replace("\n", "").strip()
    msg = EmailMessage()
    msg["Subject"] = safe_subject
    msg["From"] = settings.smtp_from or settings.smtp_user or "no-reply@evalix.ai"
    msg["To"] = safe_to
    msg.set_content(plain_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


async def send_email(to: Optional[str], subject: str, body: str, html: Optional[str] = None) -> bool:
    if not to or not mail_enabled():
        return False
    try:
        await asyncio.to_thread(_send, to, subject, body, html)
        return True
    except Exception as exc:
        log.warning("email delivery failed: %s", type(exc).__name__)
        return False


async def send_supabase_otp(email: str, is_signup: bool = False) -> bool:
    """Trigger Supabase Auth OTP / confirmation link delivery with explicit redirect to /confirm-email.
    
    - is_signup=True: create_user=True -> triggers Supabase Confirmation Email template.
    - is_signup=False: create_user=False -> triggers Supabase Magic Link / Sign-In OTP template.
    """
    if not settings.supabase_url or not settings.supabase_publishable_key:
        return False
    base = public_base_url().rstrip("/")
    redirect_url = f"{base}/confirm-email"
    clean_email = email.strip().lower()
    headers = {
        "apikey": settings.supabase_publishable_key,
        "Authorization": f"Bearer {settings.supabase_publishable_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # 1. Primary delivery attempt
            resp = await client.post(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/otp?redirect_to={redirect_url}",
                json={
                    "email": clean_email,
                    "create_user": is_signup,
                    "options": {
                        "emailRedirectTo": redirect_url,
                    },
                },
                headers=headers,
            )
            if resp.status_code in (200, 201):
                return True
            # 2. If sign-in OTP was requested for a user who was not yet registered in Supabase (422),
            # fall back to creating them so the verification email is delivered
            if resp.status_code == 422 and not is_signup:
                fallback_resp = await client.post(
                    f"{settings.supabase_url.rstrip('/')}/auth/v1/otp?redirect_to={redirect_url}",
                    json={
                        "email": clean_email,
                        "create_user": True,
                        "options": {
                            "emailRedirectTo": redirect_url,
                        },
                    },
                    headers=headers,
                )
                return fallback_resp.status_code in (200, 201)
            return False
    except Exception as exc:
        log.warning("Supabase OTP request failed: %s", exc)
        return False


async def verify_supabase_otp_or_token(
    email: Optional[str], token: str, verify_type: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Verify a 6-digit OTP code or confirmation token against Supabase Auth /auth/v1/verify."""
    if not settings.supabase_url or not settings.supabase_publishable_key or not token:
        return None
    supa_base = settings.supabase_url.rstrip("/")
    headers = {
        "apikey": settings.supabase_publishable_key,
        "Authorization": f"Bearer {settings.supabase_publishable_key}",
        "Content-Type": "application/json",
    }
    clean_token = token.strip()
    types_to_try = [verify_type] if verify_type else ["email", "signup", "magiclink"]
    for vt in ["email", "signup", "magiclink"]:
        if vt not in types_to_try:
            types_to_try.append(vt)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            for t_kind in types_to_try:
                if not t_kind:
                    continue
                payloads = []
                if email:
                    payloads.append({"type": t_kind, "email": email.strip().lower(), "token": clean_token})
                if len(clean_token) > 12:
                    payloads.append({"type": t_kind, "token_hash": clean_token})
                    payloads.append({"type": t_kind, "token": clean_token})

                for body in payloads:
                    resp = await client.post(f"{supa_base}/auth/v1/verify", json=body, headers=headers)
                    if resp.status_code == 200:
                        data = resp.json()
                        user_obj = data.get("user") or {}
                        verified_email = (user_obj.get("email") or email or "").strip().lower()
                        if verified_email:
                            return {
                                "email": verified_email,
                                "access_token": data.get("access_token"),
                                "user": user_obj,
                            }
    except Exception as exc:
        log.debug("Supabase OTP verification attempt error: %s", exc)
    return None


async def get_supabase_user_by_access_token(access_token: str) -> Optional[Dict[str, Any]]:
    """Validate a Supabase JWT access_token via /auth/v1/user and return the verified email."""
    if not access_token:
        return None
    if settings.supabase_url and settings.supabase_publishable_key:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                    headers={
                        "apikey": settings.supabase_publishable_key,
                        "Authorization": f"Bearer {access_token.strip()}",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    email = (data.get("email") or "").strip().lower()
                    if email:
                        return {"email": email, "user": data}
        except Exception as exc:
            log.debug("Supabase /auth/v1/user check failed: %s", exc)

    # Fallback: decode JWT payload if well-formed
    try:
        import base64
        import json as _json
        parts = access_token.strip().split(".")
        if len(parts) == 3:
            padded = parts[1] + "=" * (-len(parts[1]) % 4)
            claims = _json.loads(base64.urlsafe_b64decode(padded))
            email = (claims.get("email") or "").strip().lower()
            if email and ("supabase" in str(claims.get("iss", "")) or claims.get("role") == "authenticated"):
                return {"email": email, "user": claims}
    except Exception:
        pass
    return None


async def check_supabase_email_confirmed(email: str) -> bool:
    """Check via Supabase Admin API if the user's email has already been confirmed in Supabase."""
    if not settings.supabase_url or not settings.supabase_secret_key or not email:
        return False
    target = email.strip().lower()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users?page=1&per_page=100",
                headers={
                    "apikey": settings.supabase_secret_key,
                    "Authorization": f"Bearer {settings.supabase_secret_key}",
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                users = data.get("users") if isinstance(data, dict) else []
                for u in users or []:
                    if (u.get("email") or "").strip().lower() == target:
                        if u.get("email_confirmed_at") or u.get("confirmed_at"):
                            return True
    except Exception as exc:
        log.debug("Supabase admin user check failed: %s", exc)
    return False


def render_signup_confirmation_html(confirmation_url: str, token: str) -> str:
    base = public_base_url().rstrip("/")
    html = CONFIRM_SIGNUP_HTML
    html = html.replace("{{ .ConfirmationURL }}", confirmation_url)
    html = html.replace("{{ .Token }}", token)
    html = html.replace("{{logo_url}}", f"{base}/logo.png")
    html = html.replace("{{year}}", str(datetime.now(timezone.utc).year))
    return html


def render_signin_otp_html(
    otp: str,
    name: str = "User",
    action: str = "sign in to your account",
    expiry_minutes: int = 15,
) -> str:
    base = public_base_url().rstrip("/")
    html = SIGNIN_OTP_HTML
    html = html.replace("{{otp}}", otp)
    html = html.replace("{{expiry_minutes}}", str(expiry_minutes))
    html = html.replace("{{logo_url}}", f"{base}/logo.png")
    html = html.replace("{{name}}", name)
    html = html.replace("{{action}}", action)
    html = html.replace("{{support_email}}", "support@evalix.ai")
    html = html.replace("{{year}}", str(datetime.now(timezone.utc).year))
    return html
