import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import { Fraunces, Inter } from "next/font/google";
import "./globals.css";
import { Toaster } from "@/components/ui/toaster";
import { CookieBanner } from "@/components/site/cookie-banner";
import { Analytics } from "@/components/site/analytics";
import { WhatsAppButton } from "@/components/site/whatsapp-button";
import { SupabaseAuthListener } from "@/components/auth/supabase-auth-listener";
import { SITE } from "@/lib/site";

const fraunces = Fraunces({
  variable: "--font-fraunces",
  subsets: ["latin"],
  display: "swap",
  axes: ["opsz", "SOFT", "WONK"],
});

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE.url),
  title: {
    default: SITE.title,
    template: "%s | EvalixAI",
  },
  description: SITE.description,
  applicationName: SITE.name,
  keywords: [
    "AI recruitment",
    "hiring platform",
    "resume screening",
    "AI interviews",
    "candidate assessments",
    "hiring analytics",
    "startup hiring",
  ],
  alternates: { canonical: "/" },
  // og:image / twitter:image come from app/opengraph-image.tsx; favicon,
  // icon and apple-touch-icon from app/favicon.ico, icon.svg, apple-icon.tsx.
  openGraph: {
    type: "website",
    locale: "en_US",
    url: "/",
    siteName: SITE.name,
    title: SITE.title,
    description: SITE.tagline,
  },
  twitter: {
    card: "summary_large_image",
    title: SITE.title,
    description: SITE.tagline,
  },
  ...(SITE.googleSiteVerification
    ? { verification: { google: SITE.googleSiteVerification } }
    : {}),
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#f4f2ea",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="en" suppressHydrationWarning data-scroll-behavior="smooth">
      <body
        suppressHydrationWarning
        className={`${fraunces.variable} ${inter.variable} antialiased bg-background text-foreground`}
      >
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-full focus:bg-[#1d1b15] focus:px-5 focus:py-3 focus:text-[14px] focus:font-medium focus:text-[#f4f2ea]"
        >
          Skip to main content
        </a>
        <SupabaseAuthListener />
        {children}
        <Toaster />
        <WhatsAppButton />
        <CookieBanner />
        <Analytics nonce={nonce} />
      </body>
    </html>
  );
}
