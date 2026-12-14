import type { Metadata } from "next";
import { ProposalsList } from "@/components/market/projects";

export const metadata: Metadata = { title: "Proposals" };

export default function Page() {
  return <ProposalsList />;
}
