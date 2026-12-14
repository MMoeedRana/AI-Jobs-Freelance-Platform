import type { Metadata } from "next";
import { Briefcase } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Jobs marketplace" };

export default function Page() {
  return (
    <ComingSoon
      icon={<Briefcase className="h-5 w-5" />}
      eyebrow="Jobs marketplace"
      title="Find roles that"
      accent="fit you."
      body="Search, filter and save real job listings with explainable match scores and alerts."
      phase="Phase 2"
      items={["Keyword, location, salary, remote & seniority filters", "Saved searches with email alerts", "One-click apply with the right CV version", "Clear reasons for every recommendation"]}
    />
  );
}
