"use client";

import Script from "next/script";
import { SITE } from "@/lib/site";
import { useConsent } from "./consent";

/** Google Analytics 4 — loaded only after the visitor accepts analytics. */
export function Analytics({ nonce }: { nonce?: string }) {
  const consent = useConsent();
  if (!SITE.gaId || consent !== "accepted") return null;

  return (
    <>
      <Script
        src={`https://www.googletagmanager.com/gtag/js?id=${SITE.gaId}`}
        strategy="afterInteractive"
        nonce={nonce}
      />
      <Script id="ga4-init" strategy="afterInteractive" nonce={nonce}>
        {`window['ga-disable-${SITE.gaId}']=false;window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','${SITE.gaId}');`}
      </Script>
    </>
  );
}
