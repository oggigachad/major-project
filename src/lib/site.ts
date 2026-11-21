/* ------------------------------------------------------------------ */
/* Public site configuration — one place for brand, domain and        */
/* contact details. Everything is env-driven; anything left unset is   */
/* simply not rendered (no placeholder numbers or fake handles ship).  */
/* ------------------------------------------------------------------ */

const env = (v: string | undefined) => (v ?? "").trim();

export const SITE = {
  name: "EvalixAI",
  /** Legal entity shown in policies and the footer copyright line. */
  legalName: env(process.env.NEXT_PUBLIC_LEGAL_NAME) || "EvalixAI",
  url: (env(process.env.NEXT_PUBLIC_SITE_URL) || "http://localhost:3000").replace(/\/+$/, ""),
  title: "EvalixAI - Early-stage hiring, organised",
  tagline: "Screening, assessments and interviews. Without an HR team.",
  description:
    "EvalixAI helps startups and small businesses run early-stage hiring: resume screening, timed assessments, interviews and a ranked shortlist.",

  contactEmail: env(process.env.NEXT_PUBLIC_CONTACT_EMAIL),
  /** Display form, e.g. "+91 98765 43210". */
  phone: env(process.env.NEXT_PUBLIC_CONTACT_PHONE),
  /** Digits only with country code, e.g. "919876543210". */
  whatsapp: env(process.env.NEXT_PUBLIC_WHATSAPP_NUMBER).replace(/\D/g, ""),

  social: {
    linkedin: env(process.env.NEXT_PUBLIC_LINKEDIN_URL),
    x: env(process.env.NEXT_PUBLIC_X_URL),
    youtube: env(process.env.NEXT_PUBLIC_YOUTUBE_URL),
  },

  gaId: env(process.env.NEXT_PUBLIC_GA_ID),
  googleSiteVerification: env(process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION),

  /** Date shown on every policy page — bump it whenever a policy changes. */
  policiesUpdated: "25 October 2026",
} as const;

/** `tel:` href from a display phone number. */
export function telHref(phone: string): string {
  return `tel:${phone.replace(/[^\d+]/g, "")}`;
}

export const WHATSAPP_MESSAGE =
  "Hi EvalixAI team! I'd like to know more about using EvalixAI for our hiring.";

export function whatsappHref(number: string, message = WHATSAPP_MESSAGE): string {
  return `https://wa.me/${number}?text=${encodeURIComponent(message)}`;
}

/** Cookie-consent storage key + event name shared by banner and analytics. */
export const CONSENT_KEY = "evalix_cookie_consent";
export const CONSENT_EVENT = "evalix:consent";
export type Consent = "accepted" | "essential";
