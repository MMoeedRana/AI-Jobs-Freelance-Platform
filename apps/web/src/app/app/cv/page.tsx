import type { Metadata } from "next";
import { FileText } from "lucide-react";
import { ComingSoon } from "@/components/app/coming-soon";

export const metadata: Metadata = { title: "Document intelligence" };

export default function Page() {
  return (
    <ComingSoon
      icon={<FileText className="h-5 w-5" />}
      eyebrow="Document intelligence"
      title="Your CV, read"
      accent="carefully."
      body="Upload a PDF, DOCX or scan; we extract structured facts and you correct anything uncertain."
      phase="Phase 3"
      items={["Text & scanned PDF extraction with OCR", "Field-level confidence and manual correction", "Skill taxonomy with aliases", "Multiple CV versions per target role"]}
    />
  );
}
