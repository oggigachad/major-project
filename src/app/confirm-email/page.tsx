"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, AlertCircle, Loader2, ArrowRight, Mail, KeyRound } from "lucide-react";
import { apiUrl, apiFetch } from "@/lib/api-client";
import { EvalixLogo } from "@/components/landing/shared";

function ConfirmEmailContent() {
  const params = useSearchParams();
  const tokenParam =
    params.get("token") ||
    params.get("confirm_token") ||
    params.get("token_hash") ||
    params.get("access_token") ||
    params.get("code") ||
    params.get("otp");
  const emailParam = params.get("email") || "";
  const typeParam = params.get("type") || "signup";

  const [status, setStatus] = useState<"loading" | "manual" | "success" | "error">("loading");
  const [message, setMessage] = useState<string>("Verifying your email address…");
  const [redirectDest, setRedirectDest] = useState<string>("/dashboard");

  // Manual OTP verification inputs
  const [inputEmail, setInputEmail] = useState<string>(emailParam);
  const [inputOtp, setInputOtp] = useState<string>("");
  const [manualBusy, setManualBusy] = useState<boolean>(false);
  const [manualErr, setManualErr] = useState<string | null>(null);
  const [resending, setResending] = useState<boolean>(false);
  const [resent, setResent] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    const rawHash =
      typeof window !== "undefined" && window.location.hash.startsWith("#")
        ? window.location.hash.slice(1)
        : "";
    const hashParams = new URLSearchParams(rawHash);
    const searchParams = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;

    const hashAccess = hashParams.get("access_token");
    const hashToken = hashParams.get("token_hash") || hashParams.get("token") || hashParams.get("code") || hashParams.get("otp");
    const searchToken =
      searchParams?.get("token") ||
      searchParams?.get("token_hash") ||
      searchParams?.get("access_token") ||
      searchParams?.get("code") ||
      searchParams?.get("confirm_token") ||
      searchParams?.get("otp");

    const effectiveToken = tokenParam || searchToken || hashAccess || hashToken;
    const effectiveEmail = emailParam || searchParams?.get("email") || hashParams.get("email") || "";
    const effectiveType = searchParams?.get("type") || hashParams.get("type") || typeParam;
    const hashError =
      hashParams.get("error") ||
      hashParams.get("error_code") ||
      searchParams?.get("error") ||
      searchParams?.get("error_code");

    if (effectiveEmail) {
      queueMicrotask(() => {
        if (!active) return;
        setInputEmail((prev) => prev || effectiveEmail);
      });
    }

    // If no token was found in search params or hash
    if (!effectiveToken) {
      if (hashError) {
        // Link consumed or already verified: check if email is verified and send to login
        window.location.replace("/login?verified=1");
        return;
      }
      queueMicrotask(() => {
        if (!active) return;
        setStatus("manual");
        setMessage("Please enter the 6-digit verification code sent to your email.");
      });
      return;
    }

    // Try automatic verification
    const verifyAutomatic = async () => {
      try {
        // 1. Try direct confirm-email endpoint
        const url = `/api/v1/auth/confirm-email?token=${encodeURIComponent(effectiveToken)}${
          effectiveEmail ? `&email=${encodeURIComponent(effectiveEmail)}` : ""
        }${effectiveType ? `&type=${encodeURIComponent(effectiveType)}` : ""}`;
        
        let res = await fetch(apiUrl(url), { credentials: "include" });
        let data = await res.json().catch(() => ({}));

        // 2. If confirm-email didn't succeed, try supabase-exchange
        if (!res.ok || (!data.status && !data.verified)) {
          const exchRes = await apiFetch("/api/v1/auth/supabase-exchange", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              access_token: hashAccess || (effectiveToken.length > 50 ? effectiveToken : undefined),
              token: effectiveToken,
              token_hash: effectiveToken,
              type: effectiveType,
              email: effectiveEmail || undefined,
            }),
          });
          const exchData = await exchRes.json().catch(() => ({}));
          if (exchRes.ok && (exchData.status === "ok" || exchData.verified)) {
            res = exchRes;
            data = exchData;
          }
        }

        if (!active) return;

        if (res.ok && (data.status === "ok" || data.verified)) {
          const dest =
            data.redirect_url ||
            (data.user?.role === "CANDIDATE" ? "/portal" : "/dashboard");
          setRedirectDest(dest);
          setStatus("success");
          setMessage("Your email address has been verified! Redirecting to your dashboard…");
          setTimeout(() => {
            window.location.assign(dest);
          }, 1200);
        } else {
          setStatus("manual");
          setManualErr(
            data.error ||
              data.message ||
              "This confirmation link is invalid or has expired. Enter your 6-digit code below."
          );
        }
      } catch {
        if (!active) return;
        setStatus("manual");
        setManualErr("Could not connect to verification server. Please enter your code manually.");
      }
    };

    verifyAutomatic();

    return () => {
      active = false;
    };
  }, [tokenParam, emailParam, typeParam]);

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanCode = inputOtp.trim();
    const cleanMail = inputEmail.trim().toLowerCase();

    if (!cleanMail) {
      setManualErr("Please enter your email address.");
      return;
    }
    if (!cleanCode) {
      setManualErr("Please enter your 6-digit verification code or token.");
      return;
    }

    setManualBusy(true);
    setManualErr(null);

    try {
      const res = await apiFetch("/api/v1/auth/verify-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: cleanMail,
          otp: cleanCode.length <= 12 ? cleanCode : undefined,
          token: cleanCode.length > 12 ? cleanCode : undefined,
        }),
      });
      const data = await res.json().catch(() => ({}));

      if (res.ok && (data.status === "ok" || data.verified)) {
        const dest =
          data.redirect_url ||
          (data.user?.role === "CANDIDATE" ? "/portal" : "/dashboard");
        setRedirectDest(dest);
        setStatus("success");
        setMessage("Your email address has been verified! Redirecting…");
        setTimeout(() => {
          window.location.assign(dest);
        }, 1000);
      } else {
        setManualErr(data.error || "Invalid verification code. Please check your email and try again.");
      }
    } catch {
      setManualErr("Failed to reach verification server. Please try again.");
    } finally {
      setManualBusy(false);
    }
  };

  const handleResendOtp = async () => {
    const cleanMail = inputEmail.trim().toLowerCase();
    if (!cleanMail) {
      setManualErr("Please enter your email address above to resend the code.");
      return;
    }
    setResending(true);
    setManualErr(null);
    try {
      await apiFetch("/api/v1/auth/send-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: cleanMail, action: "confirm_email" }),
      });
      setResent(true);
      setTimeout(() => setResent(false), 5000);
    } catch {
      setManualErr("Failed to resend verification code. Please try again later.");
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#f4f2ea] px-4 py-12">
      <div className="mb-8">
        <Link href="/" aria-label="EvalixAI home">
          <EvalixLogo />
        </Link>
      </div>

      <div className="w-full max-w-md rounded-[24px] border border-[#e5e2d2] bg-[#fffdf7] p-8 shadow-[0_24px_60px_-20px_rgba(29,27,21,0.2)]">
        {status === "loading" && (
          <div className="flex flex-col items-center py-6 text-center">
            <Loader2 className="size-12 animate-spin text-[#6f7c3d]" />
            <h2 className="mt-4 font-serif-display text-[22px] font-medium text-[#1d1b15]">
              Confirming your email
            </h2>
            <p className="mt-2 text-[14px] text-[#55524a]">{message}</p>
          </div>
        )}

        {status === "success" && (
          <div className="flex flex-col items-center py-4 text-center">
            <div className="flex size-14 items-center justify-center rounded-2xl bg-[#dde0b8]/50 text-[#454e1e] ring-8 ring-[#dde0b8]/20">
              <CheckCircle2 className="size-8" />
            </div>
            <h2 className="mt-4 font-serif-display text-[24px] font-medium text-[#1d1b15]">
              Email Confirmed!
            </h2>
            <p className="mt-2 text-[14px] leading-relaxed text-[#55524a]">{message}</p>
            <button
              type="button"
              onClick={() => window.location.assign(redirectDest)}
              className="mt-6 inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[14px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
            >
              Continue to your account <ArrowRight className="size-4" />
            </button>
          </div>
        )}

        {status === "manual" && (
          <div className="flex flex-col py-2">
            <div className="flex flex-col items-center text-center">
              <div className="flex size-12 items-center justify-center rounded-2xl bg-[#dde0b8]/40 text-[#454e1e]">
                <KeyRound className="size-6" />
              </div>
              <h2 className="mt-3 font-serif-display text-[22px] font-medium text-[#1d1b15]">
                Verify Your Email
              </h2>
              <p className="mt-1 text-[13.5px] leading-relaxed text-[#55524a]">
                Enter the 6-digit verification code sent to your email to activate your account.
              </p>
            </div>

            <form onSubmit={handleManualSubmit} className="mt-5 space-y-3.5">
              <div>
                <label htmlFor="confirm-email-input" className="block text-[12px] font-medium text-[#55524a]">
                  Email Address
                </label>
                <div className="mt-1 flex h-10 items-center gap-2 rounded-xl border border-[#e5e2d2] bg-white px-3 focus-within:border-[#6f7c3d]">
                  <Mail className="size-4 text-[#6b665b]" />
                  <input
                    id="confirm-email-input"
                    type="email"
                    required
                    value={inputEmail}
                    onChange={(e) => setInputEmail(e.target.value)}
                    placeholder="name@company.com"
                    className="w-full text-[13.5px] text-[#1d1b15] placeholder:text-[#a09c8f] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="confirm-otp-input" className="block text-[12px] font-medium text-[#55524a]">
                  Verification Code
                </label>
                <input
                  id="confirm-otp-input"
                  type="text"
                  maxLength={12}
                  autoFocus
                  required
                  value={inputOtp}
                  onChange={(e) => setInputOtp(e.target.value.trim())}
                  placeholder="······"
                  className="mt-1 w-full rounded-xl border-2 border-[#6f7c3d] bg-white py-2 text-center font-mono text-[24px] font-bold tracking-[8px] text-[#1d1b15] shadow-xs focus:outline-none focus:ring-4 focus:ring-[#dde0b8]/40"
                />
              </div>

              {manualErr && (
                <div className="rounded-xl border border-red-200 bg-red-50 p-2.5 text-center text-[12.5px] font-medium text-[#932724]">
                  {manualErr}
                </div>
              )}

              {resent && (
                <div className="rounded-xl border border-green-200 bg-green-50 p-2.5 text-center text-[12.5px] font-medium text-[#2d5016]">
                  A new verification code has been dispatched to {inputEmail}!
                </div>
              )}

              <button
                type="submit"
                disabled={manualBusy || inputOtp.trim().length < 4}
                className="mt-1 inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[14px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f] disabled:opacity-50"
              >
                {manualBusy ? (
                  <>
                    <Loader2 className="size-4 animate-spin" /> Verifying…
                  </>
                ) : (
                  <>
                    Verify & Continue <ArrowRight className="size-4" />
                  </>
                )}
              </button>

              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  disabled={resending}
                  onClick={handleResendOtp}
                  className="text-[12.5px] font-medium text-[#6f7c3d] hover:underline disabled:opacity-50"
                >
                  {resending ? "Sending code…" : "Resend code"}
                </button>
                <Link
                  href="/login"
                  className="text-[12.5px] font-medium text-[#55524a] hover:text-[#1d1b15] hover:underline"
                >
                  Go to Sign In
                </Link>
              </div>
            </form>
          </div>
        )}

        {status === "error" && (
          <div className="flex flex-col items-center py-4 text-center">
            <div className="flex size-14 items-center justify-center rounded-2xl bg-red-100 text-[#932724] ring-8 ring-red-50">
              <AlertCircle className="size-8" />
            </div>
            <h2 className="mt-4 font-serif-display text-[24px] font-medium text-[#1d1b15]">
              Verification Failed
            </h2>
            <p className="mt-2 text-[14px] leading-relaxed text-[#932724]">{message}</p>
            <div className="mt-6 flex w-full flex-col gap-2.5">
              <button
                type="button"
                onClick={() => setStatus("manual")}
                className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#6f7c3d] px-6 text-[14px] font-semibold text-white shadow-sm transition-colors hover:bg-[#5a662f]"
              >
                Enter Code Manually
              </button>
              <Link
                href="/login"
                className="inline-flex h-10 w-full items-center justify-center rounded-full border border-[#e5e2d2] bg-white text-[13px] font-medium text-[#55524a] hover:bg-[#f4f2ea]"
              >
                Go to Sign In
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ConfirmEmailPage() {
  return (
    <Suspense fallback={null}>
      <ConfirmEmailContent />
    </Suspense>
  );
}
