import type { Metadata } from "next";
import { Mic } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Interview coach" };

export default function Page() {
  return (
    <ComingSoon
      icon={<Mic className="h-5 w-5" />}
      eyebrow="Interview coach"
      title="Practise until it"
      accent="flows."
      body="Role-specific practice questions with rubric-based, clearly-labelled simulated feedback."
      phase="Phase 4"
      items={["Questions generated from the job description", "Structured feedback against a rubric", "Personal study plan", "No outcome guarantees \u2014 honest coaching"]}
    />
  );
}
