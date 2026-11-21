"use client";

import { motion } from "framer-motion";
import { ArrowRight, Sprout } from "lucide-react";
import { GhostButton, PrimaryButton } from "./shared";

export function FinalCta() {
  return (
    <section id="pricing" className="mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
      <motion.div
        initial={{ opacity: 0, y: 34, scale: 0.95 }}
        whileInView={{ opacity: 1, y: 0, scale: 1 }}
        viewport={{ once: true, margin: "-80px" }}
        transition={{ type: "spring", stiffness: 110, damping: 18 }}
        className="nota-warm-glow relative overflow-hidden rounded-3xl border border-[#e5e2d2] bg-[#fffdf7] px-6 py-16 text-center sm:px-12 sm:py-24"
      >
        <p className="text-[13px] font-medium uppercase tracking-[0.14em] text-[#6b675c]">
          Pricing
        </p>
        <h2 className="font-serif-display mx-auto mt-3 max-w-2xl text-balance text-[36px] font-medium leading-[1.06] tracking-[-0.015em] text-[#1d1b15] sm:text-[52px]">
          Free during early access.
        </h2>
        <p className="mx-auto mt-5 max-w-xl text-[17px] leading-relaxed text-[#55524a]">
          Every feature is free while EvalixAI is in early access — no credit
          card and no trial timer. If we introduce paid plans later, pricing
          will be published here first and you will never be charged unless
          you choose a plan yourself.
        </p>
        <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <PrimaryButton className="h-12 px-7 text-base" href="/signup">
            Start screening free
            <ArrowRight className="size-4 transition-transform duration-300 group-hover:translate-x-0.5" aria-hidden />
          </PrimaryButton>
          <GhostButton href="/#contact" className="h-12 px-7 text-base">
            Talk to us
          </GhostButton>
        </div>
        <p className="mt-6 flex items-center justify-center gap-1.5 text-[13.5px] text-[#6b675c]">
          <Sprout className="size-4" aria-hidden />
          No credit card required
        </p>
      </motion.div>
    </section>
  );
}
