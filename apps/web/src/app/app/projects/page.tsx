import type { Metadata } from "next";
import { Handshake } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Freelance marketplace" };

export default function Page() {
  return (
    <ComingSoon
      icon={<Handshake className="h-5 w-5" />}
      eyebrow="Freelance marketplace"
      title="Win projects with"
      accent="clarity."
      body="Discover fixed-price and hourly projects, send structured proposals and manage milestones."
      phase="Phase 2"
      items={["Project discovery by skills & budget", "Structured proposals with milestones", "Offers, contracts and deliverables", "Client & freelancer reputation"]}
    />
  );
}
