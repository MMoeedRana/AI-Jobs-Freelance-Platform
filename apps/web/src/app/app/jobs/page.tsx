import type { Metadata } from "next";
import { Suspense } from "react";
import { JobsBrowser } from "@/components/market/jobs";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Find jobs" };

export default function Page() {
  return (
    <Suspense fallback={<ListSkeleton />}>
      <JobsBrowser />
    </Suspense>
  );
}
