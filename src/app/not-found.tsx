import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { EvalixLogo } from "@/components/landing/shared";

export const metadata: Metadata = {
  title: "Page not found",
  robots: { index: false },
};

export default function NotFound() {
  return (
    <main
      id="main-content"
      className="flex min-h-screen flex-col items-center justify-center bg-[#f4f2ea] px-6 text-center"
    >
      <Link href="/" aria-label="EvalixAI home" className="mb-12">
        <EvalixLogo />
      </Link>
      <p className="font-serif-display text-[96px] font-medium leading-none text-[#1d1b15] sm:text-[128px]">
        404
      </p>
      <h1 className="mt-4 text-[24px] font-semibold text-[#1d1b15]">Page not found</h1>
      <p className="mt-3 max-w-md text-[16px] leading-relaxed text-[#55524a]">
        The page you were looking for doesn&apos;t exist or has moved.
      </p>
      <div className="mt-9 flex flex-col gap-3 sm:flex-row">
        <Link
          href="/"
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full bg-[#1d1b15] px-6 text-[15px] font-medium text-[#f4f2ea] transition-colors hover:bg-[#333024]"
        >
          <ArrowLeft className="size-4" aria-hidden />
          Back to home
        </Link>
        <Link
          href="/#contact"
          className="inline-flex min-h-12 items-center justify-center rounded-full border border-[#d9d5c3] px-6 text-[15px] font-medium text-[#1d1b15] transition-colors hover:bg-white/60"
        >
          Contact us
        </Link>
      </div>
    </main>
  );
}
