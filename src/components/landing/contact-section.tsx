"use client";

import { useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { CheckCircle2, Loader2, Mail, MessageCircle, Phone, Send } from "lucide-react";
import { apiError, apiUrl } from "@/lib/api-client";
import { SITE, telHref, whatsappHref } from "@/lib/site";
import { Kicker, EASE } from "./shared";

const TOPICS = [
  { value: "demo", label: "Book a product demo" },
  { value: "pricing", label: "Pricing question" },
  { value: "support", label: "Support with my account" },
  { value: "data_request", label: "Data access or deletion request" },
  { value: "other", label: "Something else" },
] as const;

type Fields = {
  name: string;
  email: string;
  company: string;
  topic: string;
  message: string;
  website: string; // honeypot
};

const EMPTY: Fields = { name: "", email: "", company: "", topic: "demo", message: "", website: "" };
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function validate(f: Fields): Partial<Record<keyof Fields, string>> {
  const errors: Partial<Record<keyof Fields, string>> = {};
  if (f.name.trim().length < 2) errors.name = "Please enter your name.";
  if (!EMAIL_RE.test(f.email.trim())) errors.email = "Please enter a valid email address.";
  if (f.message.trim().length < 10) errors.message = "Please write at least 10 characters.";
  return errors;
}

const inputCls =
  "mt-1.5 w-full rounded-xl border bg-white px-3.5 py-3 text-[16px] text-[#1d1b15] placeholder:text-[#6b675c] transition-colors focus:border-[#6f7c3d] focus:outline-none focus:ring-2 focus:ring-[#6f7c3d]/25 sm:text-[15px]";

export function ContactSection() {
  const [fields, setFields] = useState<Fields>(EMPTY);
  const [errors, setErrors] = useState<Partial<Record<keyof Fields, string>>>({});
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [serverError, setServerError] = useState("");

  const set = (key: keyof Fields) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
    setFields((f) => ({ ...f, [key]: e.target.value }));
    if (errors[key]) setErrors((er) => ({ ...er, [key]: undefined }));
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const found = validate(fields);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      const first = Object.keys(found)[0];
      document.getElementById(`contact-${first}`)?.focus();
      return;
    }
    setStatus("sending");
    setServerError("");
    try {
      const res = await fetch(apiUrl("/api/v1/contact"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: fields.name.trim(),
          email: fields.email.trim(),
          company: fields.company.trim() || null,
          topic: fields.topic,
          message: fields.message.trim(),
          website: fields.website,
        }),
      });
      if (!res.ok) {
        setServerError(await apiError(res, "We couldn't send your message. Please try again."));
        setStatus("error");
        return;
      }
      setStatus("sent");
      setFields(EMPTY);
    } catch {
      setServerError(
        "We couldn't reach our server. Check your connection and try again" +
          (SITE.contactEmail ? `, or email us at ${SITE.contactEmail}.` : ".")
      );
      setStatus("error");
    }
  };

  const fieldError = (key: keyof Fields) =>
    errors[key] ? (
      <p id={`contact-${key}-error`} className="mt-1.5 text-[13px] text-[#a8432c]">
        {errors[key]}
      </p>
    ) : null;

  return (
    <section id="contact" className="bg-[#eeece1] py-20 sm:py-28">
      <div className="mx-auto grid max-w-7xl gap-12 px-5 sm:px-8 lg:grid-cols-[1fr_1.2fr] lg:gap-16">
        <motion.div
          initial={{ opacity: 0, y: 22 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-80px" }}
          transition={{ duration: 0.6, ease: EASE }}
        >
          <Kicker>Contact</Kicker>
          <h2 className="font-serif-display mt-3 text-balance text-[34px] font-medium leading-[1.08] tracking-[-0.015em] text-[#1d1b15] sm:text-[46px]">
            Talk to the team behind EvalixAI.
          </h2>
          <p className="mt-5 max-w-md text-[17px] leading-relaxed text-[#55524a]">
            Want a walkthrough, have a question about your account, or need us
            to access or delete your data? Send a message and we&apos;ll reply
            by email, usually within two working days.
          </p>

          {(SITE.contactEmail || SITE.phone || SITE.whatsapp) && (
            <ul className="mt-8 space-y-3 text-[15px]">
              {SITE.contactEmail && (
                <li>
                  <a
                    href={`mailto:${SITE.contactEmail}?subject=${encodeURIComponent("Enquiry from the EvalixAI website")}`}
                    className="inline-flex min-h-11 items-center gap-3 font-medium text-[#1d1b15] underline-offset-4 hover:underline"
                  >
                    <Mail className="size-5 text-[#5a662f]" aria-hidden />
                    {SITE.contactEmail}
                  </a>
                </li>
              )}
              {SITE.phone && (
                <li>
                  <a
                    href={telHref(SITE.phone)}
                    className="inline-flex min-h-11 items-center gap-3 font-medium text-[#1d1b15] underline-offset-4 hover:underline"
                  >
                    <Phone className="size-5 text-[#5a662f]" aria-hidden />
                    {SITE.phone}
                  </a>
                </li>
              )}
              {SITE.whatsapp && (
                <li>
                  <a
                    href={whatsappHref(SITE.whatsapp)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-11 items-center gap-3 font-medium text-[#1d1b15] underline-offset-4 hover:underline"
                  >
                    <MessageCircle className="size-5 text-[#5a662f]" aria-hidden />
                    Chat with us on WhatsApp
                  </a>
                </li>
              )}
            </ul>
          )}
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 22 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-80px" }}
          transition={{ duration: 0.6, delay: 0.1, ease: EASE }}
          className="rounded-2xl border border-[#e5e2d2] bg-[#fffdf7] p-6 shadow-[0_18px_44px_-18px_rgba(29,27,21,0.2)] sm:p-8"
        >
          {status === "sent" ? (
            <div role="status" className="flex flex-col items-start gap-4 py-6">
              <CheckCircle2 className="size-10 text-[#5a662f]" aria-hidden />
              <h3 className="font-serif-display text-[26px] font-medium text-[#1d1b15]">
                Thanks — your message is on its way.
              </h3>
              <p className="text-[16px] leading-relaxed text-[#55524a]">
                We&apos;ve received it and will reply to the email address you
                gave us.
              </p>
              <button
                type="button"
                onClick={() => setStatus("idle")}
                className="mt-2 inline-flex min-h-11 items-center rounded-full border border-[#d9d5c3] px-5 text-[15px] font-medium text-[#1d1b15] hover:bg-white"
              >
                Send another message
              </button>
            </div>
          ) : (
            <form onSubmit={onSubmit} noValidate className="grid gap-5">
              <div className="grid gap-5 sm:grid-cols-2">
                <label htmlFor="contact-name" className="text-[14px] font-medium text-[#1d1b15]">
                  Your name
                  <input
                    id="contact-name"
                    name="name"
                    autoComplete="name"
                    value={fields.name}
                    onChange={set("name")}
                    aria-invalid={!!errors.name}
                    aria-describedby={errors.name ? "contact-name-error" : undefined}
                    maxLength={80}
                    className={`${inputCls} ${errors.name ? "border-[#a8432c]" : "border-[#e5e2d2]"}`}
                  />
                  {fieldError("name")}
                </label>
                <label htmlFor="contact-email" className="text-[14px] font-medium text-[#1d1b15]">
                  Work email
                  <input
                    id="contact-email"
                    name="email"
                    type="email"
                    inputMode="email"
                    autoComplete="email"
                    value={fields.email}
                    onChange={set("email")}
                    aria-invalid={!!errors.email}
                    aria-describedby={errors.email ? "contact-email-error" : undefined}
                    maxLength={254}
                    className={`${inputCls} ${errors.email ? "border-[#a8432c]" : "border-[#e5e2d2]"}`}
                  />
                  {fieldError("email")}
                </label>
              </div>

              <div className="grid gap-5 sm:grid-cols-2">
                <label htmlFor="contact-company" className="text-[14px] font-medium text-[#1d1b15]">
                  Company <span className="font-normal text-[#6b675c]">(optional)</span>
                  <input
                    id="contact-company"
                    name="company"
                    autoComplete="organization"
                    value={fields.company}
                    onChange={set("company")}
                    maxLength={120}
                    className={`${inputCls} border-[#e5e2d2]`}
                  />
                </label>
                <label htmlFor="contact-topic" className="text-[14px] font-medium text-[#1d1b15]">
                  Topic
                  <select
                    id="contact-topic"
                    name="topic"
                    value={fields.topic}
                    onChange={set("topic")}
                    className={`${inputCls} border-[#e5e2d2]`}
                  >
                    {TOPICS.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label htmlFor="contact-message" className="text-[14px] font-medium text-[#1d1b15]">
                Message
                <textarea
                  id="contact-message"
                  name="message"
                  rows={5}
                  value={fields.message}
                  onChange={set("message")}
                  aria-invalid={!!errors.message}
                  aria-describedby={errors.message ? "contact-message-error" : undefined}
                  maxLength={4000}
                  className={`${inputCls} resize-y ${errors.message ? "border-[#a8432c]" : "border-[#e5e2d2]"}`}
                />
                {fieldError("message")}
              </label>

              {/* Honeypot: invisible to people and screen readers, bots fill it. */}
              <div aria-hidden className="absolute -left-[9999px] h-px w-px overflow-hidden">
                <label>
                  Website
                  <input tabIndex={-1} autoComplete="off" value={fields.website} onChange={set("website")} />
                </label>
              </div>

              {status === "error" && (
                <p role="alert" className="rounded-xl border border-[#e8c9c0] bg-[#fbf1ee] px-4 py-3 text-[14px] text-[#8a3523]">
                  {serverError}
                </p>
              )}

              <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-[13px] leading-relaxed text-[#55524a]">
                  We only use these details to reply to you. See our{" "}
                  <Link href="/privacy" className="font-medium text-[#1d1b15] underline underline-offset-2">
                    Privacy Policy
                  </Link>
                  .
                </p>
                <button
                  type="submit"
                  disabled={status === "sending"}
                  className="inline-flex min-h-12 shrink-0 items-center justify-center gap-2 rounded-full bg-[#1d1b15] px-7 text-[15px] font-medium text-[#f4f2ea] transition-colors hover:bg-[#333024] disabled:opacity-60"
                >
                  {status === "sending" ? (
                    <Loader2 className="size-4 animate-spin" aria-hidden />
                  ) : (
                    <Send className="size-4" aria-hidden />
                  )}
                  {status === "sending" ? "Sending…" : "Send message"}
                </button>
              </div>
            </form>
          )}
        </motion.div>
      </div>
    </section>
  );
}
