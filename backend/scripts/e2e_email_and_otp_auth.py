"""Test end-to-end authentication flow:
1. Signup requires email verification via link.
2. Sign-in requires password + OTP code.
3. Zero bypasses: Unverified emails cannot sign in. No sessions granted without OTP.
"""

import os
import sys
sys.path.insert(0, "/app")

import asyncio
from datetime import datetime, timezone
import httpx
from pymongo import MongoClient

MONGO_URI = os.getenv("MONGODB_URL", "mongodb://127.0.0.1:27017")
DB_NAME = os.getenv("MONGODB_DB_NAME", "evalixai")
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api/v1")

def run_tests():
    mongo = MongoClient(MONGO_URI)
    db = mongo[DB_NAME]

    # Clean up test accounts
    test_email = "test.verify.flow@evalix.ai"
    db.users.delete_many({"email": test_email})
    db.candidates.delete_many({"email": test_email})
    db.verification_tokens.delete_many({"email": test_email})

    client = httpx.Client(base_url=API_BASE, timeout=10.0)

    print("--- 1. Testing Candidate Signup ---")
    signup_payload = {
        "name": "Aakash Candidate",
        "email": test_email,
        "phone": "+919876543210",
        "password": "Password123!",
        "skills": "Python, React, TypeScript",
        "experience": "3 years",
        "education": "B.Tech Computer Science",
        "location": "Bengaluru, India"
    }
    res = client.post("/auth/register/candidate", json=signup_payload)
    print(f"Signup response status: {res.status_code}, data: {res.json()}")
    assert res.status_code == 201, f"Expected 201, got {res.status_code}"
    data = res.json()
    assert data.get("status") == "verification_link_sent"
    assert data.get("requires_link_verification") is True

    # Ensure no auth cookies were set
    assert "evalix_at" not in client.cookies, "Auth cookie should NOT be set on signup!"

    # Verify user in MongoDB is unverified
    user_doc = db.users.find_one({"email": test_email})
    assert user_doc is not None, "User document must exist in MongoDB"
    assert user_doc.get("email_verified") is False, "User email_verified must be False upon signup"
    print("  [PASS] Signup registered user with email_verified: False and dispatched verification link.")

    print("\n--- 2. Testing Login BEFORE Email Verification ---")
    login_payload = {
        "email": test_email,
        "password": "Password123!"
    }
    res_login_unverified = client.post("/auth/login", json=login_payload)
    print(f"Unverified login response status: {res_login_unverified.status_code}, data: {res_login_unverified.json()}")
    assert res_login_unverified.status_code == 403, "Unverified user must be blocked with 403"
    assert res_login_unverified.json().get("status") == "email_not_verified"
    assert res_login_unverified.json().get("requires_link_verification") is True
    print("  [PASS] Login rejected unverified user and prompted for link confirmation.")

    print("\n--- 3. Testing Email Link Confirmation ---")
    token_doc = db.verification_tokens.find_one({"email": test_email})
    assert token_doc is not None, "Verification token document must exist"
    confirm_token = token_doc["token"]
    print(f"Retrieved confirmation token from DB: {confirm_token[:8]}...")

    res_confirm = client.get(f"/auth/confirm-email?token={confirm_token}&email={test_email}")
    print(f"Confirmation response status: {res_confirm.status_code}, data: {res_confirm.json()}")
    assert res_confirm.status_code == 200, "Confirmation must succeed with 200"
    assert res_confirm.json().get("verified") is True

    # Verify user is now marked verified in DB
    user_doc = db.users.find_one({"email": test_email})
    assert user_doc.get("email_verified") is True, "User must be email_verified: True after confirming link"
    print("  [PASS] Email link verified user successfully.")

    # Clear session cookie from email link confirmation to test clean sign-in
    client.cookies.clear()

    print("\n--- 4. Testing Sign-In Step 1 (Credentials -> Sign-In OTP) ---")
    res_login_step1 = client.post("/auth/login", json=login_payload)
    print(f"Login Step 1 response status: {res_login_step1.status_code}, data: {res_login_step1.json()}")
    assert res_login_step1.status_code == 200
    assert res_login_step1.json().get("status") == "otp_required"
    assert res_login_step1.json().get("requires_otp") is True
    assert "evalix_at" not in client.cookies, "Auth cookie should NOT be set until OTP is verified!"
    print("  [PASS] Credentials accepted and sign-in OTP dispatched.")

    print("\n--- 5. Testing Sign-In Step 2 (Verify OTP -> Issue Session) ---")
    otp_doc = db.verification_tokens.find_one({"email": test_email})
    assert otp_doc is not None, "Sign-in OTP document must exist"
    sign_in_otp = otp_doc["otp"]
    print(f"Retrieved Sign-in OTP from DB: {sign_in_otp}")

    # Wrong OTP test
    res_bad_otp = client.post("/auth/verify-otp", json={"email": test_email, "otp": "000000"})
    assert res_bad_otp.status_code == 400, "Bad OTP must fail with 400"

    # Correct OTP test
    res_verify = client.post("/auth/verify-otp", json={"email": test_email, "otp": sign_in_otp})
    print(f"Verify OTP response status: {res_verify.status_code}, data: {res_verify.json()}")
    assert res_verify.status_code == 200
    assert res_verify.json().get("status") == "ok"
    assert "user" in res_verify.json()
    assert "evalix_at" in client.cookies, "HttpOnly access cookie must be set upon OTP verification!"
    print("  [PASS] Sign-in OTP verified and session cookies issued.")

    print("\n--- 6. Testing Authenticated Access with Session Cookies ---")
    res_me = client.get("/auth/me")
    print(f"/auth/me response status: {res_me.status_code}, user: {res_me.json().get('user', {}).get('email')}")
    assert res_me.status_code == 200
    assert res_me.json().get("user", {}).get("email") == test_email
    print("  [PASS] Session is active and authenticated user is authorized.")

    # Clean up test accounts after verification
    db.users.delete_many({"email": test_email})
    db.candidates.delete_many({"email": test_email})
    db.verification_tokens.delete_many({"email": test_email})

    print("\n=======================================================")
    print("ALL TESTS PASSED SUCCESSFULLY! FULL SPEC VERIFIED.")
    print("=======================================================")

if __name__ == "__main__":
    run_tests()

