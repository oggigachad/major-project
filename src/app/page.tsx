import { Navbar } from "@/components/landing/navbar";
import { Hero } from "@/components/landing/hero";
import { TabsSection } from "@/components/landing/tabs-section";
import { Features } from "@/components/landing/features";
import { FinalCta } from "@/components/landing/final-cta";
import { ContactSection } from "@/components/landing/contact-section";
import { Footer } from "@/components/landing/footer";

// Testimonials, the customer-logo band, the "EvalixAI Chat" memory section
// and the integrations (MCP) section are intentionally not mounted: they
// showed invented customers/quotes and features that don't exist yet.
// Bring them back only with real, permissioned content.

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col overflow-x-clip bg-[#f4f2ea]">
      <Navbar />
      <main id="main-content" className="flex-1">
        <Hero />
        <TabsSection />
        <Features />
        <FinalCta />
        <ContactSection />
      </main>
      <Footer />
    </div>
  );
}
