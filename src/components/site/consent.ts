"use client";

import { useSyncExternalStore } from "react";
import { CONSENT_EVENT, CONSENT_KEY, SITE, type Consent } from "@/lib/site";

export function readConsent(): Consent | null {
  try {
    const v = window.localStorage.getItem(CONSENT_KEY);
    return v === "accepted" || v === "essential" ? v : null;
  } catch {
    return null;
  }
}

/** Drop Google Analytics cookies and stop gtag from sending anything. */
function clearAnalytics(): void {
  if (!SITE.gaId) return;
  (window as unknown as Record<string, unknown>)[`ga-disable-${SITE.gaId}`] = true;
  for (const c of document.cookie.split(";")) {
    const name = c.split("=")[0].trim();
    if (name === "_ga" || name.startsWith("_ga_")) {
      document.cookie = `${name}=; Max-Age=0; path=/; domain=.${location.hostname}`;
      document.cookie = `${name}=; Max-Age=0; path=/`;
    }
  }
}

export function writeConsent(value: Consent): void {
  try {
    window.localStorage.setItem(CONSENT_KEY, value);
  } catch {
    /* storage blocked — the choice still applies for this page view */
  }
  if (value === "essential") clearAnalytics();
  memory = value;
  window.dispatchEvent(new CustomEvent<Consent>(CONSENT_EVENT, { detail: value }));
}

// In-memory fallback so a choice sticks for the page view even when
// localStorage is unavailable (private mode, blocked site data).
let memory: Consent | null = null;

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CONSENT_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CONSENT_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Current consent; "pending" during server render/hydration. */
export function useConsent(): Consent | null | "pending" {
  return useSyncExternalStore(
    subscribe,
    () => readConsent() ?? memory,
    () => "pending"
  );
}

/** Re-open the banner (footer "Cookie settings" link). */
export const OPEN_CONSENT_EVENT = "evalix:open-consent";
export function openConsentSettings(): void {
  window.dispatchEvent(new Event(OPEN_CONSENT_EVENT));
}
