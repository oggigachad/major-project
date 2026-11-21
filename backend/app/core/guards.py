"""HTTP-level guards: client IP extraction, Origin allow-list (CSRF
defense-in-depth) and the typed API error used across handlers."""

from typing import Any, Dict
from urllib.parse import urlparse

from fastapi import HTTPException, Request

from app.core.config import get_settings

settings = get_settings()


class ApiError(HTTPException):
    """HTTPException whose detail is rendered as {"error": message, **extra}."""

    def __init__(self, status_code: int, message: str, **extra: Any) -> None:
        super().__init__(status_code=status_code, detail=message)
        self.extra: Dict[str, Any] = extra


def client_ip(request: Request) -> str:
    """Best-effort client IP. X-Forwarded-* headers are only trusted when
    TRUST_PROXY=true (i.e. behind a known reverse proxy)."""
    if settings.trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        xri = request.headers.get("x-real-ip")
        if xri:
            return xri.strip()
    return request.client.host if request.client else "unknown"


_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _is_trusted_source(source_url: str, host_header: str) -> bool:
    try:
        parsed = urlparse(source_url)
    except Exception:
        return False
    if not parsed.scheme or not parsed.hostname:
        return False
    host_name = (host_header or "").split(":")[0]
    if host_name and parsed.hostname == host_name:
        return True
    normalized_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    return normalized_origin in settings.frontend_origins_list


def origin_allowed(request: Request) -> bool:
    """CSRF defense-in-depth for state-changing verbs.

    - Requests authenticated with an explicit `Authorization: Bearer ...` header
      are immune to browser cookie-ambient CSRF and are allowed when no bad
      Origin is sent.
    - State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) carrying auth
      cookies (`evalix_at` or `evalix_rt`) MUST present a trusted `Origin` or
      `Referer` header matching either the request host or `FRONTEND_ORIGINS`.
    - Anonymous endpoints (e.g. login/register before cookies exist) still
      reject untrusted `Origin`/`Referer` headers when present.
    """
    auth_header = request.headers.get("authorization") or ""
    has_bearer = auth_header.lower().startswith("bearer ") and len(auth_header.strip()) > 7
    has_auth_cookie = bool(
        request.cookies.get(settings.access_cookie)
        or request.cookies.get(settings.refresh_cookie)
    )
    host = request.headers.get("host", "")

    origin = request.headers.get("origin")
    if origin and origin != "null":
        return _is_trusted_source(origin, host)
    if origin == "null":
        return has_bearer and not False

    referer = request.headers.get("referer")
    if referer:
        return _is_trusted_source(referer, host)

    if request.method.upper() in _MUTATING_METHODS and has_auth_cookie and not has_bearer:
        return False

    return True
