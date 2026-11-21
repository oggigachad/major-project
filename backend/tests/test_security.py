"""Security tests for CSRF Origin/Referer enforcement on cookie-authenticated state-changing requests (F-07)."""

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
import pytest

from app.api.deps import get_payload
from app.core.config import get_settings
from app.core.guards import ApiError, origin_allowed
from app.core.security import sign_access_token
from app.main import security_middleware

settings = get_settings()


def _build_csrf_test_app() -> FastAPI:
    test_app = FastAPI()
    test_app.state.db = None
    test_app.state.redis = None
    test_app.middleware("http")(security_middleware)

    @test_app.exception_handler(ApiError)
    async def _api_err(_req: Request, exc: ApiError):
        return JSONResponse({"error": str(exc.detail), **exc.extra}, status_code=exc.status_code)

    @test_app.post("/api/v1/protected-mutate")
    async def protected_mutate(request: Request, claims: dict = Depends(get_payload)):
        if not origin_allowed(request):
            raise ApiError(403, "Cross-origin request rejected", code="csrf")
        return {"ok": True, "sub": claims["sub"]}

    @test_app.put("/api/v1/protected-put")
    async def protected_put(claims: dict = Depends(get_payload)):
        return {"ok": True, "sub": claims["sub"]}

    @test_app.patch("/api/v1/protected-patch")
    async def protected_patch(claims: dict = Depends(get_payload)):
        return {"ok": True, "sub": claims["sub"]}

    @test_app.delete("/api/v1/protected-delete")
    async def protected_delete(claims: dict = Depends(get_payload)):
        return {"ok": True, "sub": claims["sub"]}

    @test_app.get("/api/v1/protected-read")
    async def protected_read(claims: dict = Depends(get_payload)):
        return {"ok": True, "sub": claims["sub"]}

    return test_app


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_cookie_authenticated_mutation_without_origin_or_referer_rejected(method: str):
    app = _build_csrf_test_app()
    token = sign_access_token("u-1", "sid-1", "rec@evalix.ai", "Recruiter", "RECRUITER")
    path_map = {
        "POST": "/api/v1/protected-mutate",
        "PUT": "/api/v1/protected-put",
        "PATCH": "/api/v1/protected-patch",
        "DELETE": "/api/v1/protected-delete",
    }
    with TestClient(app, base_url="http://api.evalix.test") as client:
        client.cookies.set(settings.access_cookie, token)
        res = client.request(method, path_map[method])
        assert res.status_code == 403
        assert res.json().get("code") == "csrf" or "origin" in res.json().get("error", "").lower()


def test_cookie_authenticated_mutation_with_untrusted_origin_or_referer_rejected():
    app = _build_csrf_test_app()
    token = sign_access_token("u-1", "sid-1", "rec@evalix.ai", "Recruiter", "RECRUITER")
    with TestClient(app, base_url="http://api.evalix.test") as client:
        client.cookies.set(settings.access_cookie, token)
        res_bad_origin = client.post(
            "/api/v1/protected-mutate",
            headers={"Origin": "https://evil-attacker.example"},
        )
        assert res_bad_origin.status_code == 403

        res_bad_referer = client.post(
            "/api/v1/protected-mutate",
            headers={"Referer": "https://evil-attacker.example/csrf.html"},
        )
        assert res_bad_referer.status_code == 403


def test_cookie_authenticated_mutation_with_trusted_origin_or_referer_allowed():
    app = _build_csrf_test_app()
    token = sign_access_token("u-1", "sid-1", "rec@evalix.ai", "Recruiter", "RECRUITER")
    trusted_origin = settings.frontend_origins_list[0] if settings.frontend_origins_list else "http://api.evalix.test"
    with TestClient(app, base_url="http://api.evalix.test") as client:
        client.cookies.set(settings.access_cookie, token)

        res_origin = client.post(
            "/api/v1/protected-mutate",
            headers={"Origin": trusted_origin},
        )
        assert res_origin.status_code == 200

        res_referer = client.post(
            "/api/v1/protected-mutate",
            headers={"Referer": f"{trusted_origin}/dashboard"},
        )
        assert res_referer.status_code == 200

        res_same_host_referer = client.put(
            "/api/v1/protected-put",
            headers={"Referer": "http://api.evalix.test/dashboard/jobs"},
        )
        assert res_same_host_referer.status_code == 200

        # Safe GET with cookie and no Origin/Referer remains allowed
        res_get = client.get("/api/v1/protected-read")
        assert res_get.status_code == 200


def test_bearer_authenticated_mutation_allowed_without_origin():
    app = _build_csrf_test_app()
    token = sign_access_token("u-1", "sid-1", "rec@evalix.ai", "Recruiter", "RECRUITER")
    with TestClient(app, base_url="http://api.evalix.test") as client:
        # Even if a cookie is also present, explicit Authorization: Bearer header authenticates without Origin
        client.cookies.set(settings.access_cookie, token)
        res = client.post(
            "/api/v1/protected-mutate",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        assert res.json()["ok"] is True
