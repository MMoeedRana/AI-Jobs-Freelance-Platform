import type { Metadata } from "next";
import { Suspense } from "react";
import { TalentView } from "@/components/hiring/workspace";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Talent profile" };

export default function Page({ params }: PageProps<"/app/talent/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ id }) => <TalentView id={id} />)}</Suspense>;
}
