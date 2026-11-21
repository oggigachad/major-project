"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { EvalixLogo } from "@/components/landing/shared";
import { JobBoard } from "@/components/site/job-board";
import { apiFetch } from "@/lib/api-client";

export default function CareersPage() {
  const [canApply, setCanApply] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiFetch("/api/v1/auth/me")
      .then(async (res) => {
        if (cancelled || !res.ok) return;
        const data = await res.json();
        setCanApply(data?.user?.role === "CANDIDATE");
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="min-h-screen bg-[#f4f2ea] text-[#1d1b15]">
      <header className="border-b border-[#e5e2d2] bg-[#fffdf7]">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-6 py-4">
          <Link href="/" aria-label="EvalixAI home">
            <EvalixLogo />
          </Link>
          <Link href={canApply ? "/portal" : "/login?next=%2Fcareers"} className="text-[13px] font-medium text-[#55524a] hover:text-[#1d1b15]">
            {canApply ? "My portal" : "Sign in"}
          </Link>
        </div>
      </header>
      <main id="main-content" className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="font-serif-display text-[30px] leading-tight">Open positions</h1>
        <p className="mt-2 text-[14px] text-[#716d63]">Apply with your candidate account. You will be invited to any assessment or interview by email and in your portal.</p>
        <div className="mt-8">
          <JobBoard canApply={canApply} />
        </div>
      </main>
    </div>
  );
}
