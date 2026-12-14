import type { Metadata } from "next";
import { Suspense } from "react";
import { ProjectsBrowser } from "@/components/market/projects";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Freelance projects" };

export default function Page() {
  return (
    <Suspense fallback={<ListSkeleton />}>
      <ProjectsBrowser />
    </Suspense>
  );
}
