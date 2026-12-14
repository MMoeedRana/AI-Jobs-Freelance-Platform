import type { Metadata } from "next";
import { Bookmark } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Saved items" };

export default function Page() {
  return (
    <ComingSoon
      icon={<Bookmark className="h-5 w-5" />}
      eyebrow="Saved items"
      title="Everything you"
      accent="kept."
      body="Saved jobs, projects and searches in one place, synced across devices."
      phase="Phase 2"
      items={["Saved jobs & projects", "Saved searches with alerts", "Notes on saved roles", "Quick apply from saved"]}
    />
  );
}
