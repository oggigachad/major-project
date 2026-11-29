"""Unit tests for Email Verification, Supabase OTP delivery, and confirmation link flows."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.services import mailer
from app.schemas.requests import SupabaseExchangeIn


@pytest.mark.asyncio
async def test_send_supabase_otp_signup_template():
    """Verify that is_signup=True dispatches create_user=True to trigger Supabase Confirmation template."""
    with patch.object(mailer.settings, "supabase_url", "https://example.supabase.co"), \
         patch.object(mailer.settings, "supabase_publishable_key", "sb_pub_test_key"), \
         patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        result = await mailer.send_supabase_otp("candidate@test.com", is_signup=True)
        assert result is True
        mock_post.assert_called_once()
        sent_json = mock_post.call_args.kwargs["json"]
        assert sent_json["create_user"] is True
        assert sent_json["email"] == "candidate@test.com"
        assert "/confirm-email" in sent_json["options"]["emailRedirectTo"]


@pytest.mark.asyncio
async def test_send_supabase_otp_signin_template():
    """Verify that is_signup=False dispatches create_user=False to trigger Supabase Magic Link / Sign-in OTP template."""
    with patch.object(mailer.settings, "supabase_url", "https://example.supabase.co"), \
         patch.object(mailer.settings, "supabase_publishable_key", "sb_pub_test_key"), \
         patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        result = await mailer.send_supabase_otp("recruiter@test.com", is_signup=False)
        assert result is True
        mock_post.assert_called_once()
        sent_json = mock_post.call_args.kwargs["json"]
        assert sent_json["create_user"] is False
        assert sent_json["email"] == "recruiter@test.com"


@pytest.mark.asyncio
async def test_send_supabase_otp_fallback_when_user_not_found():
    """Verify that if sign-in OTP returns 422 (user not yet in Supabase), it retries with create_user=True."""
    with patch.object(mailer.settings, "supabase_url", "https://example.supabase.co"), \
         patch.object(mailer.settings, "supabase_publishable_key", "sb_pub_test_key"), \
         patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_resp_422 = MagicMock()
        mock_resp_422.status_code = 422
        mock_resp_200 = MagicMock()
        mock_resp_200.status_code = 200
        mock_post.side_effect = [mock_resp_422, mock_resp_200]

        result = await mailer.send_supabase_otp("new_member@test.com", is_signup=False)
        assert result is True
        assert mock_post.call_count == 2
        first_call = mock_post.call_args_list[0].kwargs["json"]
        second_call = mock_post.call_args_list[1].kwargs["json"]
        assert first_call["create_user"] is False
        assert second_call["create_user"] is True


def test_supabase_exchange_schema_accepts_code_and_otp():
    """Verify SupabaseExchangeIn schema supports PKCE code and numeric OTP."""
    obj = SupabaseExchangeIn(code="pkce-code-123", otp="123456", email="test@test.com")
    assert obj.code == "pkce-code-123"
    assert obj.otp == "123456"
    assert obj.email == "test@test.com"
