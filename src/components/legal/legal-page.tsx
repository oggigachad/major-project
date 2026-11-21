import Link from "next/link";
import { Navbar } from "@/components/landing/navbar";
import { Footer } from "@/components/landing/footer";
import { SITE } from "@/lib/site";

/** Shared shell for the policy pages: same chrome as the landing page. */
export function LegalPage({
  title,
  summary,
  children,
}: {
  title: string;
  summary: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col overflow-x-clip bg-[#f4f2ea]">
      <Navbar />
      <main id="main-content" className="flex-1 px-5 pb-24 pt-28 sm:px-8 sm:pt-36">
        <article className="mx-auto max-w-3xl">
          <p className="text-[13px] font-medium uppercase tracking-[0.14em] text-[#6b675c]">
            Last updated {SITE.policiesUpdated}
          </p>
          <h1 className="font-serif-display mt-3 text-balance text-[40px] font-medium leading-[1.06] tracking-[-0.02em] text-[#1d1b15] sm:text-[54px]">
            {title}
          </h1>
          <p className="mt-5 text-[18px] leading-relaxed text-[#55524a]">{summary}</p>
          <div className="mt-12 space-y-5 text-[16px] leading-[1.75] text-[#33302a] [&_a]:font-medium [&_a]:text-[#1d1b15] [&_a]:underline [&_a]:underline-offset-2 [&_h2]:font-serif-display [&_h2]:mt-12 [&_h2]:text-[26px] [&_h2]:font-medium [&_h2]:leading-tight [&_h2]:text-[#1d1b15] [&_h3]:mt-6 [&_h3]:text-[17px] [&_h3]:font-semibold [&_h3]:text-[#1d1b15] [&_li]:pl-1 [&_strong]:font-semibold [&_strong]:text-[#1d1b15] [&_table]:w-full [&_table]:text-left [&_table]:text-[14.5px] [&_td]:border-t [&_td]:border-[#e5e2d2] [&_td]:py-3 [&_td]:pr-4 [&_td]:align-top [&_th]:pb-2 [&_th]:pr-4 [&_th]:text-[13px] [&_th]:font-semibold [&_th]:uppercase [&_th]:tracking-wide [&_th]:text-[#55524a] [&_ul]:list-disc [&_ul]:space-y-2 [&_ul]:pl-6">
            {children}
          </div>
          <p className="mt-16 border-t border-[#e5e2d2] pt-6 text-[14px] text-[#55524a]">
            Questions about this policy? <ContactLine />
          </p>
        </article>
      </main>
      <Footer />
    </div>
  );
}

/** "Email us at … or use the contact form" — adapts to what is configured. */
export function ContactLine() {
  return SITE.contactEmail ? (
    <>
      Email{" "}
      <a href={`mailto:${SITE.contactEmail}`} className="font-medium text-[#1d1b15] underline underline-offset-2">
        {SITE.contactEmail}
      </a>{" "}
      or use our{" "}
      <Link href="/#contact" className="font-medium text-[#1d1b15] underline underline-offset-2">
        contact form
      </Link>
      .
    </>
  ) : (
    <>
      Use our{" "}
      <Link href="/#contact" className="font-medium text-[#1d1b15] underline underline-offset-2">
        contact form
      </Link>{" "}
      and choose &ldquo;Data access or deletion request&rdquo; where relevant.
    </>
  );
}
