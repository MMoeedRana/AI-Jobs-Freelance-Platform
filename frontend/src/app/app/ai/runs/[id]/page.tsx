import type { Metadata } from "next";
import { Suspense } from "react";
import { RunTrace } from "@/components/ai/runs";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Run trace" };

export default function Page({ params }: PageProps<"/app/ai/runs/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <RunTrace id={id} />)}</Suspense>;
}
