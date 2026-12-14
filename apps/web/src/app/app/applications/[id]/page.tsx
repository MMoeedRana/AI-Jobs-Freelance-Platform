import type { Metadata } from "next";
import { Suspense } from "react";
import { ApplicationDetail } from "@/components/market/applications";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Application" };

export default function Page({ params }: PageProps<"/app/applications/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <ApplicationDetail id={id} />)}</Suspense>;
}
