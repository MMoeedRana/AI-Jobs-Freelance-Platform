import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { ProjectForm } from "@/components/hiring/client";
import { PageHeader } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Post a project" };

export default function Page() {
  return (
    <div className="space-y-5 md:space-y-6">
      <Link href="/app/client" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> All projects
      </Link>
      <PageHeader eyebrow="New project" title="Scope it" accent="clearly." description="Outcome, deliverables, budget. Freelancers respond with a price and timeline you can compare side by side." />
      <ProjectForm />
    </div>
  );
}
