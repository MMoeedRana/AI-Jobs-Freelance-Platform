import type { Metadata } from "next";
import { Compass } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Career knowledge assistant" };

export default function Page() {
  return (
    <ComingSoon
      icon={<Compass className="h-5 w-5" />}
      eyebrow="Career knowledge assistant"
      title="Answers with"
      accent="sources."
      body="A RAG assistant that answers only from approved career guides and your selected documents \u2014 with citations."
      phase="Phase 4"
      items={["Grounded answers with citations", "Uses only documents you authorise", "Says when evidence is insufficient", "Hand-off to human support"]}
    />
  );
}
