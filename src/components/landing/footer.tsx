"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { Linkedin, Mail, MessageCircle, Phone, Twitter, Youtube } from "lucide-react";
import { EvalixLogo, EASE } from "./shared";
import { SITE, telHref, whatsappHref } from "@/lib/site";
import { openConsentSettings } from "@/components/site/consent";

const FOOTER_COLUMNS: {
  heading: string;
  links: { label: string; href: string }[];
}[] = [
  {
    heading: "Product",
    links: [
      { label: "Resume screening", href: "/#features" },
      { label: "Assessments", href: "/#assessments" },
      { label: "AI interviews", href: "/#interviews" },
      { label: "Coding assessments", href: "/#coding" },
      { label: "Analytics", href: "/#analytics" },
    ],
  },
  {
    heading: "Company",
    links: [
      { label: "Careers", href: "/careers" },
      { label: "Pricing", href: "/#pricing" },
      { label: "Contact us", href: "/#contact" },
      { label: "Sign in", href: "/login" },
      { label: "Create an account", href: "/signup" },
    ],
  },
  {
    heading: "Legal",
    links: [
      { label: "Privacy policy", href: "/privacy" },
      { label: "Terms of service", href: "/terms" },
      { label: "Refund policy", href: "/refund" },
      { label: "Cookie policy", href: "/cookies" },
    ],
  },
];

const SOCIALS = [
  { icon: Linkedin, label: "EvalixAI on LinkedIn", href: SITE.social.linkedin },
  { icon: Twitter, label: "EvalixAI on X (Twitter)", href: SITE.social.x },
  { icon: Youtube, label: "EvalixAI on YouTube", href: SITE.social.youtube },
].filter((s) => s.href);

const WORDMARK = "EvalixAI";

export function Footer() {
  return (
    <footer className="bg-[#1c1a14] pt-16 text-[#a8a293]">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-5">
          {/* Brand block */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-60px" }}
            transition={{ duration: 0.6, ease: EASE }}
          >
            <EvalixLogo invert />
            <p className="mt-4 max-w-[220px] text-[14px] leading-relaxed">
              The end-to-end AI hiring engine for startups and small
              businesses.
            </p>
            <p className="mt-3 max-w-[220px] text-[13px] italic leading-relaxed text-[#a39e8f]">
              Born as an academic project in AI assessment and proctoring —
              now a full hiring pipeline.
            </p>
            {SOCIALS.length > 0 && (
              <div className="mt-6 flex gap-2">
                {SOCIALS.map(({ icon: Icon, label, href }) => (
                  <a
                    key={label}
                    href={href}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={label}
                    className="grid size-11 place-items-center rounded-full border border-white/15 text-[#b8b3a2] transition-all duration-300 hover:-translate-y-0.5 hover:border-[#dde0b8]/60 hover:text-[#f4f2ea]"
                  >
                    <Icon className="size-4" aria-hidden />
                  </a>
                ))}
              </div>
            )}
          </motion.div>

          {FOOTER_COLUMNS.map((col, i) => (
            <motion.nav
              key={col.heading}
              aria-label={col.heading}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-60px" }}
              transition={{ duration: 0.6, delay: 0.08 + i * 0.08, ease: EASE }}
              className="text-[14px]"
            >
              <p className="text-[12.5px] font-semibold uppercase tracking-[0.12em] text-[#a39e8f]">
                {col.heading}
              </p>
              <ul className="mt-4 space-y-2.5">
                {col.links.map((link) => (
                  <li key={link.label}>
                    <Link
                      href={link.href}
                      className="inline-block py-0.5 transition-colors duration-200 hover:text-[#f4f2ea]"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
                {col.heading === "Legal" && SITE.gaId && (
                  <li>
                    <button
                      type="button"
                      onClick={openConsentSettings}
                      className="inline-block py-0.5 text-left transition-colors duration-200 hover:text-[#f4f2ea]"
                    >
                      Cookie settings
                    </button>
                  </li>
                )}
              </ul>
            </motion.nav>
          ))}

          {(SITE.contactEmail || SITE.phone || SITE.whatsapp) && (
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-60px" }}
              transition={{ duration: 0.6, delay: 0.32, ease: EASE }}
              className="text-[14px]"
            >
              <p className="text-[12.5px] font-semibold uppercase tracking-[0.12em] text-[#a39e8f]">
                Get in touch
              </p>
              <address className="mt-4 space-y-2.5 not-italic">
                {SITE.contactEmail && (
                  <a
                    href={`mailto:${SITE.contactEmail}`}
                    className="flex items-center gap-2 py-0.5 break-all transition-colors duration-200 hover:text-[#f4f2ea]"
                  >
                    <Mail className="size-4 shrink-0" aria-hidden />
                    {SITE.contactEmail}
                  </a>
                )}
                {SITE.phone && (
                  <a
                    href={telHref(SITE.phone)}
                    className="flex items-center gap-2 py-0.5 transition-colors duration-200 hover:text-[#f4f2ea]"
                  >
                    <Phone className="size-4 shrink-0" aria-hidden />
                    {SITE.phone}
                  </a>
                )}
                {SITE.whatsapp && (
                  <a
                    href={whatsappHref(SITE.whatsapp)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-2 py-0.5 transition-colors duration-200 hover:text-[#f4f2ea]"
                  >
                    <MessageCircle className="size-4 shrink-0" aria-hidden />
                    WhatsApp us
                  </a>
                )}
              </address>
            </motion.div>
          )}
        </div>

        {/* Giant wordmark — letters rise in sequence */}
        <div className="mt-16 select-none overflow-hidden" aria-hidden>
          <p className="font-serif-display -mb-[0.16em] text-center text-[clamp(56px,14vw,220px)] font-medium leading-none tracking-[-0.03em] text-[#f4f2ea]/[0.07]">
            {WORDMARK.split("").map((ch, i) => (
              <motion.span
                key={`${ch}-${i}`}
                initial={{ opacity: 0, y: 60 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.8, delay: i * 0.06, ease: EASE }}
                className="inline-block"
              >
                {ch}
              </motion.span>
            ))}
          </p>
        </div>

        <div className="flex flex-col items-center justify-between gap-3 border-t border-white/10 py-6 text-[13px] sm:flex-row">
          <p>
            © {new Date().getFullYear()} {SITE.legalName}. All rights reserved.
          </p>
          <p className="font-serif-display italic text-[#a39e8f]">
            Made for teams that hire fast.
          </p>
        </div>
      </div>
    </footer>
  );
}
