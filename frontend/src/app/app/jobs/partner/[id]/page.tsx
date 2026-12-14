import type { Metadata } from "next";
import { Suspense } from "react";
import { ExternalJobDetail } from "@/components/market/discover";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Partner listing" };

export default function Page({ params }: PageProps<"/app/jobs/partner/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <ExternalJobDetail id={id} />)}</Suspense>;
}
