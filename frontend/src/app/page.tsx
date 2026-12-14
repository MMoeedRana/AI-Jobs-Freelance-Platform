import { Agents } from "@/components/landing/agents";
import { Employers, FinalCta, Principles, SiteFooter } from "@/components/landing/closing";
import { Features, RoleMarquee } from "@/components/landing/features";
import { Hero } from "@/components/landing/hero";
import { HowItWorks } from "@/components/landing/how-it-works";
import { SiteNav } from "@/components/landing/site-nav";

export default function HomePage() {
  return (
    <>
      <SiteNav />
      <main id="main">
        <Hero />
        <RoleMarquee />
        <Features />
        <HowItWorks />
        <Agents />
        <Employers />
        <Principles />
        <FinalCta />
      </main>
      <SiteFooter />
    </>
  );
}
