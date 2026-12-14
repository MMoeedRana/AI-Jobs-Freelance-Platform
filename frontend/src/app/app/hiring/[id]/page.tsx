import type { Metadata } from "next";
import { Suspense } from "react";
import { HiringJob } from "@/components/hiring/hiring";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Hiring pipeline" };

export default function Page({ params, searchParams }: PageProps<"/app/hiring/[id]">) {
  return (
    <Suspense fallback={<ListSkeleton rows={3} />}>
      {Promise.all([params, searchParams]).then(([{ id }, sp]) => (
        <HiringJob id={id} initialTab={typeof sp.tab === "string" ? sp.tab : undefined} />
      ))}
    </Suspense>
  );
}
