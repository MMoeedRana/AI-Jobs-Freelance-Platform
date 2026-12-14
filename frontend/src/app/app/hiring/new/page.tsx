import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { JobForm } from "@/components/hiring/hiring";
import { PageHeader } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Post a job" };

export default function Page() {
  return (
    <div className="space-y-5 md:space-y-6">
      <Link href="/app/hiring" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> All roles
      </Link>
      <PageHeader eyebrow="New job" title="Describe the role," accent="honestly." description="Clear pay, real requirements and an outline of the process. Candidates notice — and so does our quality check." />
      <JobForm />
    </div>
  );
}
