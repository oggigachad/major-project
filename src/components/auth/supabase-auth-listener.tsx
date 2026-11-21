"use client";

import { useEffect, useState } from "react";
import { Loader2, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";

/**
 * Global interceptor for Supabase email verification & magic link redirects.
 * When Supabase verifies a link like:
 *   https://<project>.supabase.co/auth/v1/verify?token=...&type=signup&redirect_to=http://localhost:3000
 * the browser lands on `http://localhost:3000/#access_token=...&type=signup` (or `/confirm-email`).
 * This component catches those tokens on ANY route, exchanges them for an active
 * EvalixAI session, marks `email_verified = true`, and redirects straight to the
 * user's dashboard (/dashboard or /portal) or /login?verified=1 instead of leaving
 * them on the landing page.
 */
export function SupabaseAuthListener() {
  const [exchanging, setExchanging] = useState(false);
  const [doneMsg, setDoneMsg] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;

    // Let /confirm-email page handle verification on its own route without race conditions
    if (window.location.pathname === "/confirm-email") return;

    const rawHash = window.location.hash.startsWith("#")
      ? window.location.hash.slice(1)
      : window.location.hash;
    const hashParams = new URLSearchParams(rawHash);
    const searchParams = new URLSearchParams(window.location.search);

    const accessToken = hashParams.get("access_token") || searchParams.get("access_token");
    const refreshToken = hashParams.get("refresh_token") || searchParams.get("refresh_token");
    const code = searchParams.get("code") || hashParams.get("code");
    const tokenHash =
      hashParams.get("token_hash") ||
      searchParams.get("token_hash") ||
      code ||
      (window.location.pathname === "/" ? searchParams.get("token") : null);
    const verifyType =
      hashParams.get("type") || searchParams.get("type") || "signup";
    const emailParam =
      hashParams.get("email") || searchParams.get("email") || undefined;
    const hashError =
      hashParams.get("error") ||
      hashParams.get("error_code") ||
      searchParams.get("error") ||
      searchParams.get("error_code");

    // If Supabase redirected to '/' with an error (e.g. link clicked a second time after verification),
    // take the user straight to the dashboard login page (/login?verified=1) instead of the landing page.
    if (hashError && !accessToken && !tokenHash) {
      if (window.location.pathname === "/") {
        window.location.replace("/login?verified=1");
      }
      return;
    }

    if (!accessToken && !tokenHash) return;

    let cancelled = false;

    (async () => {
      await Promise.resolve();
      if (cancelled) return;
      setExchanging(true);
      try {
        const res = await apiFetch("/api/v1/auth/supabase-exchange", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            access_token: accessToken,
            refresh_token: refreshToken,
            token: tokenHash,
            token_hash: tokenHash,
            type: verifyType,
            email: emailParam,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (cancelled) return;

        if (res.ok && (data.status === "ok" || data.verified)) {
          setDoneMsg("Email verified! Opening your dashboard…");
          const dest =
            data.redirect_url ||
            (data.user?.role === "CANDIDATE" ? "/portal" : "/dashboard");
          window.location.replace(dest);
        } else {
          window.location.replace("/login?verified=1");
        }
      } catch {
        if (!cancelled) {
          window.location.replace("/login?verified=1");
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  if (!exchanging) return null;

  return (
    <div className="fixed inset-0 z-[200] flex flex-col items-center justify-center bg-[#f4f2ea]/95 backdrop-blur-md px-4 text-center">
      <div className="w-full max-w-md rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] p-8 shadow-2xl">
        {doneMsg ? (
          <div className="mx-auto flex size-14 items-center justify-center rounded-2xl bg-[#dde0b8]/60 text-[#454e1e]">
            <CheckCircle2 className="size-8" />
          </div>
        ) : (
          <Loader2 className="mx-auto size-12 animate-spin text-[#6f7c3d]" />
        )}
        <h2 className="mt-4 font-serif-display text-[22px] font-medium text-[#1d1b15]">
          {doneMsg || "Verifying your email & signing in…"}
        </h2>
        <p className="mt-2 text-[14px] text-[#55524a]">
          Redirecting you to your EvalixAI workspace…
        </p>
      </div>
    </div>
  );
}
