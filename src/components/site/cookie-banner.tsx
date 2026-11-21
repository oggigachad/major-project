"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { SITE } from "@/lib/site";
import { OPEN_CONSENT_EVENT, useConsent, writeConsent } from "./consent";

/**
 * Consent banner. Only shown when the site actually has optional
 * (analytics) cookies configured — strictly necessary sign-in cookies
 * do not need consent. Both choices get equal visual weight.
 */
export function CookieBanner() {
  const consent = useConsent();
  const [reopened, setReopened] = useState(false);

  useEffect(() => {
    const reopen = () => setReopened(true);
    window.addEventListener(OPEN_CONSENT_EVENT, reopen);
    return () => window.removeEventListener(OPEN_CONSENT_EVENT, reopen);
  }, []);

  if (!SITE.gaId || consent === "pending" || (consent && !reopened)) return null;

  const choose = (value: "accepted" | "essential") => {
    setReopened(false);
    writeConsent(value);
  };

  return (
    <div
      role="dialog"
      aria-live="polite"
      aria-label="Cookie preferences"
      className="fixed inset-x-4 bottom-4 z-[60] mx-auto max-w-3xl rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-5 shadow-[0_18px_50px_-12px_rgba(29,27,21,0.35)] sm:bottom-6"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-[14px] leading-relaxed text-[#33302a]">
          We use essential cookies to keep you signed in. With your OK we also
          use Google Analytics to understand how the site is used. See our{" "}
          <Link href="/cookies" className="font-medium text-[#1d1b15] underline underline-offset-2">
            Cookie Policy
          </Link>
          .
        </p>
        <div className="flex shrink-0 gap-2">
          <button
            type="button"
            onClick={() => choose("essential")}
            className="min-h-11 flex-1 rounded-full border border-[#1d1b15]/25 px-5 text-[14px] font-medium text-[#1d1b15] transition-colors hover:bg-[#1d1b15]/[0.05] sm:flex-none"
          >
            Essential only
          </button>
          <button
            type="button"
            onClick={() => choose("accepted")}
            className="min-h-11 flex-1 rounded-full bg-[#1d1b15] px-5 text-[14px] font-medium text-[#f4f2ea] transition-colors hover:bg-[#333024] sm:flex-none"
          >
            Accept analytics
          </button>
        </div>
      </div>
    </div>
  );
}
