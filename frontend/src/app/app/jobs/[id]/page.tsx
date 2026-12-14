import type { Metadata } from "next";
import { Suspense } from "react";
import { JobDetail } from "@/components/market/jobs";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Job" };

export default function Page({ params }: PageProps<"/app/jobs/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <JobDetail id={id} />)}</Suspense>;
}
