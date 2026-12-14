import type { Metadata } from "next";
import { Suspense } from "react";
import { ProposalsList } from "@/components/market/projects";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Proposal" };

export default function Page({ params }: PageProps<"/app/proposals/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={2} />}>{params.then(({ id }) => <ProposalsList focus={id} />)}</Suspense>;
}
